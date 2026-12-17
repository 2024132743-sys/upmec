import os
from datetime import datetime, date, timedelta
from email.message import EmailMessage
import smtplib
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from functools import wraps
from urllib.parse import urlparse

from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from sqlalchemy import text

load_dotenv()

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
public_url = os.getenv("PUBLIC_BASE_URL", "")
is_production = bool(os.getenv("RENDER")) or public_url.startswith("https://")
secret_key = os.getenv("SECRET_KEY")
if is_production and not secret_key:
    raise RuntimeError("Configure uma SECRET_KEY forte nas variáveis de ambiente.")
app.config["SECRET_KEY"] = secret_key or "chave-local-apenas-para-desenvolvimento"
database_url = os.getenv("DATABASE_URL", "sqlite:///upmec.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
cookie_secure = os.getenv("COOKIE_SECURE", "true" if public_url.startswith("https://") else "false").lower() == "true"
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=cookie_secure,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)
app.jinja_env.globals["getattr"] = getattr
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True} if database_url.startswith("postgresql") else {}

db = SQLAlchemy(app)
csrf = CSRFProtect(app)


class Cliente(db.Model):
    __tablename__ = "clientes"
    id = db.Column("id_cliente", db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    telefone = db.Column(db.String(30))
    email = db.Column(db.String(120))
    senha_hash = db.Column(db.String(255), nullable=True)
    email_verificado = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    veiculos = db.relationship("Veiculo", back_populates="cliente", cascade="all, delete-orphan")
    agendamentos = db.relationship("Agendamento", back_populates="cliente")


class Veiculo(db.Model):
    __tablename__ = "veiculos"
    id = db.Column("id_veiculo", db.Integer, primary_key=True)
    modelo = db.Column(db.String(100), nullable=False)
    placa = db.Column(db.String(12), nullable=False, unique=True)
    ano = db.Column(db.Integer)
    cliente_id = db.Column("id_cliente", db.Integer, db.ForeignKey("clientes.id_cliente"), nullable=False)
    cliente = db.relationship("Cliente", back_populates="veiculos")
    agendamentos = db.relationship("Agendamento", back_populates="veiculo")


class Servico(db.Model):
    __tablename__ = "servicos"
    id = db.Column("id_servico", db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    descricao = db.Column(db.Text)
    preco = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    agendamentos = db.relationship("Agendamento", back_populates="servico")


class Agendamento(db.Model):
    __tablename__ = "agendamentos"
    id = db.Column("id_agendamento", db.Integer, primary_key=True)
    data = db.Column(db.Date, nullable=False)
    horario = db.Column(db.String(5), nullable=False)
    status = db.Column(db.String(30), nullable=False, default="Agendado")
    cliente_id = db.Column("id_cliente", db.Integer, db.ForeignKey("clientes.id_cliente"), nullable=False)
    veiculo_id = db.Column("id_veiculo", db.Integer, db.ForeignKey("veiculos.id_veiculo"), nullable=False)
    servico_id = db.Column("id_servico", db.Integer, db.ForeignKey("servicos.id_servico"), nullable=False)
    cliente = db.relationship("Cliente", back_populates="agendamentos")
    veiculo = db.relationship("Veiculo", back_populates="agendamentos")
    servico = db.relationship("Servico", back_populates="agendamentos")
    orcamento = db.relationship("Orcamento", back_populates="agendamento", uselist=False,
                                cascade="all, delete-orphan")


class Orcamento(db.Model):
    __tablename__ = "orcamentos"
    id = db.Column("id_orcamento", db.Integer, primary_key=True)
    data = db.Column(db.Date, nullable=False, default=date.today)
    valor_total = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    status = db.Column(db.String(30), nullable=False, default="Pendente")
    agendamento_id = db.Column("id_agendamento", db.Integer, db.ForeignKey("agendamentos.id_agendamento"), nullable=False, unique=True)
    agendamento = db.relationship("Agendamento", back_populates="orcamento")


def safe_next_url(target, fallback):
    """Aceita somente caminhos locais, evitando redirecionamento para sites externos."""
    if not target:
        return fallback
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/") or target.startswith("//"):
        return fallback
    return target


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.is_secure or cookie_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@app.context_processor
def inject_globals():
    return {"csrf_token": __import__("flask_wtf.csrf", fromlist=["generate_csrf"]).generate_csrf}


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = os.getenv("ADMIN_USERNAME", "admin")
        password_hash = os.getenv("ADMIN_PASSWORD_HASH")
        password = os.getenv("ADMIN_PASSWORD", "")
        supplied_user = request.form.get("username", "")
        supplied_password = request.form.get("password", "")
        valid_password = check_password_hash(password_hash, supplied_password) if password_hash else (
            bool(password) and supplied_password == password
        )
        if supplied_user == username and valid_password:
            session.clear()
            session["logged_in"] = True
            session.permanent = True
            return redirect(safe_next_url(request.args.get("next"), url_for("dashboard")))
        flash("Usuário ou senha incorretos.", "danger")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    hoje = date.today()
    fila = Agendamento.query.filter(Agendamento.data >= hoje).order_by(
        Agendamento.data, Agendamento.horario
    ).limit(12).all()
    total_orcamentos_valor = db.session.query(
        db.func.coalesce(db.func.sum(Orcamento.valor_total), 0)
    ).scalar()
    return render_template(
        "dashboard.html",
        total_clientes=Cliente.query.count(),
        total_veiculos=Veiculo.query.count(),
        total_agendamentos=Agendamento.query.count(),
        agendamentos_hoje=Agendamento.query.filter_by(data=hoje).count(),
        pendentes=Agendamento.query.filter(
            db.func.lower(Agendamento.status).in_(["pendente", "aguardando aprovação"])
        ).count(),
        total_orcamentos=Orcamento.query.count(),
        total_orcamentos_valor=total_orcamentos_valor,
        fila=fila
    )


@app.route("/financeiro")
@login_required
def financeiro():
    total_emitido = db.session.query(
        db.func.coalesce(db.func.sum(Orcamento.valor_total), 0)
    ).scalar()
    pendentes_financeiros = Orcamento.query.filter(
        db.func.lower(Orcamento.status).in_(["pendente", "aguardando pagamento"])
    ).all()
    return render_template(
        "financeiro.html",
        orcamentos=Orcamento.query.order_by(Orcamento.data.desc()).all(),
        total_emitido=total_emitido,
        total_pendente=sum((o.valor_total for o in pendentes_financeiros), start=0),
        quantidade=Orcamento.query.count()
    )


CONFIG = {
    "clientes": {
        "title": "Clientes", "model": Cliente, "fields": [
            ("nome", "Nome", "text", True), ("telefone", "Telefone", "text", False),
            ("email", "E-mail", "email", False)],
        "columns": ["id", "nome", "telefone", "email"]
    },
    "veiculos": {
        "title": "Motocicletas", "model": Veiculo, "fields": [
            ("modelo", "Modelo", "text", True), ("placa", "Placa", "text", True),
            ("ano", "Ano", "number", False), ("cliente_id", "Proprietário", "cliente", True)],
        "columns": ["id", "modelo", "placa", "ano", "cliente"]
    },
    "servicos": {
        "title": "Serviços", "model": Servico, "fields": [
            ("nome", "Nome", "text", True), ("descricao", "Descrição", "textarea", False),
            ("preco", "Preço (R$)", "money", True)],
        "columns": ["id", "nome", "descricao", "preco"]
    },
    "agendamentos": {
        "title": "Agendamentos", "model": Agendamento, "fields": [
            ("data", "Data", "date", True), ("horario", "Horário", "time", True),
            ("status", "Status", "status_agendamento", True), ("cliente_id", "Cliente", "cliente", True),
            ("veiculo_id", "Motocicleta", "veiculo", True), ("servico_id", "Serviço", "servico", True)],
        "columns": ["id", "data", "horario", "cliente", "veiculo", "servico", "status"]
    },
    "orcamentos": {
        "title": "Orçamentos", "model": Orcamento, "fields": [
            ("data", "Data", "date", True), ("valor_total", "Valor total (R$)", "money", True),
            ("status", "Status", "status_orcamento", True), ("agendamento_id", "Agendamento", "agendamento", True)],
        "columns": ["id", "data", "agendamento", "valor_total", "status"]
    }
}


def get_options(kind):
    return {
        "cliente": [(x.id, f"{x.nome} — #{x.id}") for x in Cliente.query.order_by(Cliente.nome).all()],
        "veiculo": [(x.id, f"{x.modelo} ({x.placa})") for x in Veiculo.query.order_by(Veiculo.modelo).all()],
        "servico": [(x.id, f"{x.nome} — R$ {x.preco:.2f}") for x in Servico.query.order_by(Servico.nome).all()],
        "agendamento": [(x.id, f"#{x.id} — {x.data:%d/%m/%Y} {x.horario}") for x in Agendamento.query.order_by(Agendamento.data.desc()).all()]
    }.get(kind, [])


def format_value(obj, column):
    value = getattr(obj, column)
    if column == "cliente": return obj.cliente.nome if obj.cliente else "—"
    if column == "veiculo": return f"{obj.veiculo.modelo} ({obj.veiculo.placa})" if obj.veiculo else "—"
    if column == "servico": return obj.servico.nome if obj.servico else "—"
    if column == "agendamento": return f"#{obj.agendamento.id} — {obj.agendamento.data:%d/%m/%Y}" if obj.agendamento else "—"
    if column in ("preco", "valor_total"): return f"R$ {value:.2f}"
    if isinstance(value, (date, datetime)): return value.strftime("%d/%m/%Y")
    return value if value is not None else "—"


@app.route("/<entity>")
@login_required
def list_records(entity):
    cfg = CONFIG.get(entity)
    if not cfg: return redirect(url_for("dashboard"))
    q = request.args.get("q", "").strip()
    query = cfg["model"].query
    if q:
        if entity == "clientes": query = query.filter(Cliente.nome.ilike(f"%{q}%"))
        elif entity == "veiculos": query = query.filter(db.or_(Veiculo.modelo.ilike(f"%{q}%"), Veiculo.placa.ilike(f"%{q}%")))
        elif entity == "servicos": query = query.filter(Servico.nome.ilike(f"%{q}%"))
    records = query.order_by(cfg["model"].id.desc()).all()
    return render_template("list.html", entity=entity, cfg=cfg, records=records, format_value=format_value, q=q)


@app.route("/<entity>/novo", methods=["GET", "POST"])
@app.route("/<entity>/<int:record_id>/editar", methods=["GET", "POST"])
@login_required
def edit_record(entity, record_id=None):
    cfg = CONFIG.get(entity)
    if not cfg: return redirect(url_for("dashboard"))
    obj = db.session.get(cfg["model"], record_id) if record_id else cfg["model"]()
    if record_id and not obj:
        flash("Registro não encontrado.", "danger")
        return redirect(url_for("list_records", entity=entity))
    if request.method == "POST":
        try:
            for name, label, kind, required in cfg["fields"]:
                raw = request.form.get(name, "").strip()
                if required and not raw:
                    raise ValueError(f"O campo {label} é obrigatório.")
                if not raw:
                    value = None
                elif kind == "number":
                    value = int(raw)
                elif kind == "money":
                    from decimal import Decimal, InvalidOperation
                    try:
                        value = Decimal(raw.replace(",", ".")).quantize(Decimal("0.01"))
                    except InvalidOperation:
                        raise ValueError(f"O campo {label} deve conter um valor válido.")
                    if value < 0:
                        raise ValueError(f"O campo {label} não pode ser negativo.")
                elif kind == "date":
                    value = datetime.strptime(raw, "%Y-%m-%d").date()
                elif kind in ("cliente", "veiculo", "servico", "agendamento"):
                    value = int(raw)
                else:
                    value = raw
                if kind == "number" and value is not None and name == "ano" and not 1950 <= value <= date.today().year + 1:
                    raise ValueError("Informe um ano de fabricação válido.")
                if kind == "status_agendamento" and value not in {"Agendado", "Em andamento", "Concluído", "Cancelado", "Pendente"}:
                    raise ValueError("Status de agendamento inválido.")
                if kind == "status_orcamento" and value not in {"Pendente", "Aprovado", "Recusado", "Concluído"}:
                    raise ValueError("Status de orçamento inválido.")
                setattr(obj, name, value)
            if entity == "agendamentos":
                veiculo = db.session.get(Veiculo, obj.veiculo_id)
                if not veiculo or veiculo.cliente_id != obj.cliente_id:
                    raise ValueError("A motocicleta selecionada não pertence ao cliente informado.")
            db.session.add(obj)
            db.session.commit()
            flash("Registro salvo com sucesso!", "success")
            return redirect(url_for("list_records", entity=entity))
        except Exception as exc:
            db.session.rollback()
            flash(str(exc) if isinstance(exc, ValueError) else "Não foi possível salvar. Confira os dados e os relacionamentos.", "danger")
    return render_template("form.html", entity=entity, cfg=cfg, obj=obj, get_options=get_options)


@app.route("/<entity>/<int:record_id>/excluir", methods=["POST"])
@login_required
def delete_record(entity, record_id):
    cfg = CONFIG.get(entity)
    if not cfg: return redirect(url_for("dashboard"))
    obj = db.session.get(cfg["model"], record_id)
    if not obj:
        flash("Registro não encontrado.", "danger")
    else:
        relacionados = False
        if entity == "clientes":
            relacionados = bool(obj.veiculos or obj.agendamentos)
        elif entity == "veiculos":
            relacionados = bool(obj.agendamentos)
        elif entity == "servicos":
            relacionados = bool(obj.agendamentos)
        elif entity == "agendamentos":
            relacionados = obj.orcamento is not None
        if relacionados:
            flash("Não é possível excluir: este registro possui dados relacionados. Preserve o histórico da oficina.", "danger")
        else:
            try:
                db.session.delete(obj)
                db.session.commit()
                flash("Registro excluído.", "success")
            except Exception:
                db.session.rollback()
                flash("Não é possível excluir: existem registros vinculados a este item.", "danger")
    return redirect(url_for("list_records", entity=entity))


@app.route("/orcamentos/novo-do-agendamento/<int:agendamento_id>", methods=["POST"])
@login_required
def quote_from_appointment(agendamento_id):
    ag = db.session.get(Agendamento, agendamento_id)
    if ag and not ag.orcamento:
        db.session.add(Orcamento(agendamento=ag, valor_total=ag.servico.preco, status="Pendente"))
        db.session.commit()
        flash("Orçamento criado com o valor inicial do serviço.", "success")
    return redirect(url_for("list_records", entity="agendamentos"))




# Área exclusiva dos clientes
def cliente_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("cliente_id"):
            return redirect(url_for("cliente_entrar", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def email_configurado():
    return all(os.getenv(k) for k in ("MAIL_SERVER", "MAIL_USERNAME", "MAIL_PASSWORD", "MAIL_DEFAULT_SENDER"))


def enviar_verificacao(cliente):
    if not email_configurado():
        raise RuntimeError("O envio de e-mail ainda não foi configurado pela oficina.")
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    token = serializer.dumps({"cliente_id": cliente.id, "email": cliente.email}, salt="upmec-email-verification")
    base_url = os.getenv("PUBLIC_BASE_URL", request.url_root).rstrip("/")
    link = base_url + url_for("cliente_verificar_email", token=token)
    mensagem = EmailMessage()
    mensagem["Subject"] = "Confirme seu e-mail - UpMec"
    mensagem["From"] = os.getenv("MAIL_DEFAULT_SENDER")
    mensagem["To"] = cliente.email
    mensagem.set_content(
        f"Olá, {cliente.nome}!\n\nConfirme seu e-mail para ativar sua conta UpMec acessando:\n{link}\n\n"
        "O link expira em 24 horas. Se você não solicitou este cadastro, ignore esta mensagem."
    )
    servidor = os.getenv("MAIL_SERVER")
    porta = int(os.getenv("MAIL_PORT", "587"))
    if porta == 465:
        with smtplib.SMTP_SSL(servidor, porta, timeout=20) as smtp:
            smtp.login(os.getenv("MAIL_USERNAME"), os.getenv("MAIL_PASSWORD"))
            smtp.send_message(mensagem)
    else:
        with smtplib.SMTP(servidor, porta, timeout=20) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(os.getenv("MAIL_USERNAME"), os.getenv("MAIL_PASSWORD"))
            smtp.send_message(mensagem)


@app.route("/privacidade")
def politica_privacidade():
    return render_template("privacidade.html")


@app.route("/cliente/verificar/<token>")
def cliente_verificar_email(token):
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    try:
        dados = serializer.loads(token, salt="upmec-email-verification", max_age=86400)
        cliente = db.session.get(Cliente, dados.get("cliente_id"))
        if not cliente or cliente.email != dados.get("email"):
            raise BadSignature("Conta não encontrada.")
        cliente.email_verificado = True
        db.session.commit()
        flash("E-mail confirmado! Agora você pode entrar na sua conta.", "success")
        return redirect(url_for("cliente_entrar"))
    except SignatureExpired:
        flash("O link expirou. Solicite um novo e-mail de confirmação.", "danger")
    except BadSignature:
        flash("Link de confirmação inválido. Solicite um novo link.", "danger")
    return redirect(url_for("cliente_entrar"))


@app.route("/cliente/verificar-novamente", methods=["POST"])
def cliente_verificar_novamente():
    email = request.form.get("email", "").strip().lower()
    cliente = Cliente.query.filter(db.func.lower(Cliente.email) == email).first()
    if cliente and not cliente.email_verificado:
        try:
            enviar_verificacao(cliente)
        except Exception:
            app.logger.exception("Falha ao reenviar verificação de e-mail")
    flash("Se houver uma conta pendente para esse e-mail, enviaremos uma nova confirmação.", "info")
    return redirect(url_for("cliente_entrar"))


@app.route("/cliente/cadastro", methods=["GET", "POST"])
def cliente_cadastro():
    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        telefone = request.form.get("telefone", "").strip()
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        confirmar = request.form.get("confirmar_senha", "")
        if not nome or not telefone or not email or len(senha) < 8:
            flash("Preencha nome, telefone e e-mail. A senha deve ter pelo menos 8 caracteres.", "danger")
        elif senha != confirmar:
            flash("As senhas não conferem.", "danger")
        elif Cliente.query.filter(db.func.lower(Cliente.email) == email).first():
            flash("Este e-mail já está cadastrado. Faça seu login ou solicite nova confirmação.", "danger")
        else:
            cliente = Cliente(nome=nome, telefone=telefone, email=email,
                              senha_hash=generate_password_hash(senha), email_verificado=False)
            db.session.add(cliente)
            db.session.commit()
            try:
                enviar_verificacao(cliente)
                flash("Cadastro criado! Enviamos um link de confirmação para seu e-mail. Verifique também o spam.", "success")
            except Exception:
                app.logger.exception("Conta criada, mas o e-mail de confirmação não foi enviado")
                flash("Cadastro salvo, mas o envio do e-mail ainda não está configurado. A oficina precisa configurar o serviço de e-mail.", "danger")
            return render_template("cliente_verificacao_pendente.html", email=email)
    return render_template("cliente_cadastro.html")


@app.route("/cliente/entrar", methods=["GET", "POST"])
def cliente_entrar():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        cliente = Cliente.query.filter(db.func.lower(Cliente.email) == email).first()
        if cliente and cliente.senha_hash and check_password_hash(cliente.senha_hash, senha):
            if not cliente.email_verificado:
                flash("Confirme seu e-mail antes de entrar. Você pode solicitar um novo link abaixo.", "warning")
                return render_template("cliente_login.html", email_pendente=email)
            session.clear()
            session["cliente_id"] = cliente.id
            session.permanent = True
            return redirect(safe_next_url(request.args.get("next"), url_for("cliente_painel")))
        flash("E-mail ou senha incorretos.", "danger")
    return render_template("cliente_login.html")


@app.route("/cliente/sair", methods=["POST"])
@cliente_required
def cliente_sair():
    session.clear()
    return redirect(url_for("cliente_entrar"))


@app.route("/cliente")
@cliente_required
def cliente_painel():
    cliente = db.session.get(Cliente, session["cliente_id"])
    if not cliente:
        session.clear()
        return redirect(url_for("cliente_entrar"))
    return render_template("cliente_painel.html", cliente=cliente,
                           servicos=Servico.query.order_by(Servico.nome).all())


@app.route("/cliente/motocicletas/nova", methods=["GET", "POST"])
@cliente_required
def cliente_nova_moto():
    if request.method == "POST":
        modelo = request.form.get("modelo", "").strip()
        placa = request.form.get("placa", "").strip().upper()
        ano_raw = request.form.get("ano", "").strip()
        try:
            ano = int(ano_raw) if ano_raw else None
            if not modelo or not placa or len(placa) not in (7, 8):
                raise ValueError()
            if ano is not None and not 1950 <= ano <= date.today().year + 1:
                raise ValueError()
            moto = Veiculo(modelo=modelo, placa=placa, ano=ano,
                           cliente_id=session["cliente_id"])
            db.session.add(moto)
            db.session.commit()
            flash("Motocicleta cadastrada!", "success")
            return redirect(url_for("cliente_painel"))
        except Exception:
            db.session.rollback()
            flash("Não foi possível cadastrar. Confira os dados e se a placa já está em uso.", "danger")
    return render_template("cliente_moto_form.html")


@app.route("/cliente/agendamento/novo", methods=["GET", "POST"])
@cliente_required
def cliente_novo_agendamento():
    cliente_id = session["cliente_id"]
    motos = Veiculo.query.filter_by(cliente_id=cliente_id).order_by(Veiculo.modelo).all()
    servicos = Servico.query.order_by(Servico.nome).all()
    if request.method == "POST":
        try:
            moto = Veiculo.query.filter_by(id=int(request.form.get("veiculo_id", 0)),
                                           cliente_id=cliente_id).first()
            servico = db.session.get(Servico, int(request.form.get("servico_id", 0)))
            data = datetime.strptime(request.form.get("data", ""), "%Y-%m-%d").date()
            horario = request.form.get("horario", "")
            if not moto or not servico or data < date.today():
                raise ValueError()
            datetime.strptime(horario, "%H:%M")
            ag = Agendamento(data=data, horario=horario, status="Pendente",
                             cliente_id=cliente_id, veiculo_id=moto.id, servico_id=servico.id)
            db.session.add(ag)
            db.session.commit()
            flash("Solicitação enviada! A oficina confirmará seu agendamento.", "success")
            return redirect(url_for("cliente_painel"))
        except Exception:
            db.session.rollback()
            flash("Confira a motocicleta, o serviço, a data e o horário.", "danger")
    return render_template("cliente_agendamento_form.html", motos=motos, servicos=servicos,
                           hoje=date.today().isoformat())



@app.route("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected", "app": "UpMec"}, 200
    except Exception:
        db.session.rollback()
        app.logger.exception("Health check: banco de dados indisponível")
        return {"status": "error", "database": "unavailable", "app": "UpMec"}, 503


with app.app_context():
    db.create_all()
    # Atualiza bancos já existentes sem apagar os cadastros atuais.
    from sqlalchemy import inspect
    colunas_cliente = {col["name"] for col in inspect(db.engine).get_columns("clientes")}
    if "senha_hash" not in colunas_cliente:
        with db.engine.begin() as conexao:
            conexao.exec_driver_sql("ALTER TABLE clientes ADD COLUMN senha_hash VARCHAR(255)")
    if "email_verificado" not in colunas_cliente:
        with db.engine.begin() as conexao:
            conexao.exec_driver_sql("ALTER TABLE clientes ADD COLUMN email_verificado BOOLEAN NOT NULL DEFAULT TRUE")


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "false").lower() == "true",
            host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
