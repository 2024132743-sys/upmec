# UpMec — Sistema de gestão para oficina de motocicletas

Aplicação web responsiva em Flask, com banco de dados relacional, área administrativa e portal do cliente. A integração com inteligência artificial foi removida.

## Recursos

- Login administrativo por credenciais configuradas no ambiente do servidor.
- Cadastro de clientes com confirmação de senha e senha armazenada em hash.
- Confirmação de e-mail por link com validade de 24 horas.
- Portal do cliente para cadastrar motocicletas e solicitar agendamentos.
- Painel administrativo para clientes, motos, serviços, agendamentos e orçamentos.
- Exclusões bloqueadas quando há registros relacionados, preservando o histórico.
- Política de privacidade inicial em `/privacidade`.
- SQLite para desenvolvimento e PostgreSQL recomendado para produção.

## Configuração local

1. Instale Python 3.10 ou superior.
2. Crie e ative um ambiente virtual: `py -m venv .venv` e `.venv\Scripts\activate`.
3. Execute `pip install -r requirements.txt`.
4. Copie `.env.example` para `.env` e configure os dados.
5. Execute `python app.py` e abra `http://127.0.0.1:5000`.

## Variáveis necessárias

- `SECRET_KEY`: chave aleatória longa e secreta.
- `ADMIN_USERNAME` e `ADMIN_PASSWORD` (ou `ADMIN_PASSWORD_HASH`): acesso administrativo.
- `DATABASE_URL`: URL do PostgreSQL na hospedagem. Sem ela, o projeto usa SQLite local.
- `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`: dados SMTP para enviar confirmação de e-mail.

O cadastro cria uma conta pendente e envia um link de confirmação. O login do cliente só é liberado após confirmar o e-mail. Sem as variáveis SMTP, o envio não funciona e o cliente não consegue ativar a conta; configure o serviço de e-mail antes de divulgar o cadastro.

As senhas dos clientes nunca são armazenadas em texto aberto: o sistema guarda apenas hashes. O administrador continua sendo uma conta configurada no servidor, não um cadastro público.

## Publicação na Render

O arquivo `render.yaml` descreve o serviço e um banco PostgreSQL. Confirme no painel da Render que o banco foi realmente criado e que `DATABASE_URL` está conectado ao serviço. Não use SQLite em filesystem efêmero para dados reais: os dados podem desaparecer após reinícios ou deploys.

Configure as variáveis SMTP na aba Environment do serviço. Após alterar variáveis, escolha salvar e fazer deploy. Use HTTPS, mantenha a chave `SECRET_KEY` estável e não publique o arquivo `.env`.

## Dados, exclusões e LGPD

O sistema bloqueia a exclusão de clientes, motocicletas, serviços ou agendamentos quando existem vínculos que precisam ser preservados. Isso evita apagar histórico de atendimento e orçamentos por acidente.

A página de privacidade é um modelo inicial e precisa ser revisada e preenchida com a identidade, contatos, finalidades e prazos reais da oficina antes do uso comercial. Configure backups periódicos do PostgreSQL e teste a restauração. A adequação à LGPD depende também dos processos reais da oficina, controles de acesso, retenção e atendimento aos direitos dos titulares; o software sozinho não certifica conformidade.

## Limitações ainda existentes

- Há um único acesso administrativo configurado por variáveis de ambiente; não há cadastro de funcionários, permissões detalhadas ou recuperação de senha administrativa.
- O sistema não emite nota fiscal, não processa pagamentos e não envia mensagens de WhatsApp.
- A confirmação de e-mail depende de um provedor SMTP válido.
- Antes de operar comercialmente, faça testes completos, configure backups e revise a política de privacidade com orientação apropriada.

Não compartilhe sua senha, credenciais SMTP ou chaves secretas.