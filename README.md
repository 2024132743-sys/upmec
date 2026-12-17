# UpMec — Sistema de gestão para oficina de motocicletas

Aplicação web responsiva em Flask, com banco relacional e integração opcional/real com a OpenAI Responses API.

## O que está incluído

- Login administrativo (um usuário configurado por variáveis de ambiente).
- Dashboard com indicadores.
- CRUD de clientes, motocicletas, serviços, agendamentos e orçamentos.
- Relacionamentos por chaves estrangeiras.
- Geração de orçamento a partir de um agendamento, usando o preço inicial do serviço.
- Assistente de IA via OpenAI Responses API.
- SQLite para desenvolvimento e PostgreSQL por `DATABASE_URL` em hospedagem.

## Requisitos

- Python 3.10 ou superior.
- Uma chave de API da OpenAI para usar o assistente de IA. A API é cobrada separadamente da assinatura do ChatGPT.
- Para publicar online: uma conta em uma plataforma de hospedagem e um banco PostgreSQL persistente.

## Executar no Windows

1. Extraia o ZIP para uma pasta, por exemplo `C:\UpMec`.
2. Instale Python 3.10+ se ainda não tiver.
3. Abra a pasta no Explorador de Arquivos.
4. Clique na barra de endereço, digite `cmd` e pressione Enter.
5. Crie e ative o ambiente virtual:

   ```bat
   py -m venv .venv
   .venv\Scripts\activate
   ```

6. Instale as dependências:

   ```bat
   pip install -r requirements.txt
   ```

7. Copie `.env.example` para um novo arquivo chamado `.env`.
8. Edite `.env` e defina `SECRET_KEY`, `ADMIN_USERNAME` e `ADMIN_PASSWORD`.
   - Use uma senha forte.
   - Para ativar a IA, coloque sua chave em `OPENAI_API_KEY`.
   - Não compartilhe o arquivo `.env` e não o envie ao GitHub.
9. Inicie:

   ```bat
   python app.py
   ```

10. Abra `http://127.0.0.1:5000` no navegador e entre com o usuário e senha definidos no `.env`.

O arquivo `upmec.db` será criado automaticamente na primeira execução.

## Publicar para acessar pelo computador e celular

O projeto inclui `render.yaml` como ponto de partida para publicar na Render:

1. Crie um repositório privado no GitHub e envie os arquivos do projeto, **sem o `.env`**.
2. Crie uma conta na Render e conecte o repositório.
3. Use o Blueprint (`render.yaml`) para criar o serviço web e o banco PostgreSQL.
4. Configure as variáveis `ADMIN_USERNAME`, `ADMIN_PASSWORD` e `OPENAI_API_KEY` no painel da hospedagem.
5. Aguarde a publicação e abra o endereço HTTPS fornecido pela plataforma no computador ou celular.

Antes de usar dados reais, confirme no painel da hospedagem que o banco PostgreSQL persistente foi criado e conectado. Não use o SQLite local como banco de produção em hospedagem com disco efêmero. O plano e os recursos da plataforma podem ter custos e mudar.

Para produção, use HTTPS, senha forte, backups do banco e acesso restrito. O servidor de desenvolvimento do Flask não deve ser usado como servidor público.

## Integração OpenAI

O assistente chama a Responses API pelo SDK oficial Python. A chave fica no servidor em `OPENAI_API_KEY`, nunca no JavaScript do navegador. O modelo pode ser alterado pela variável `OPENAI_MODEL`, caso o modelo configurado não esteja habilitado na sua conta.

A utilização da API gera cobrança separada do ChatGPT. Consulte os limites e preços no painel da API antes de ativar.

Documentação oficial:
- https://developers.openai.com/api/docs/quickstart
- https://developers.openai.com/api/reference/python

## Estrutura do banco

| Entidade | Campos principais |
|---|---|
| CLIENTE | id, nome, telefone, email |
| VEICULO | id, modelo, placa, ano, cliente_id |
| AGENDAMENTO | id, data, horario, status, cliente_id, veiculo_id, servico_id |
| SERVICO | id, nome, descricao, preco |
| ORCAMENTO | id, data, valor_total, status, agendamento_id |

`ORCAMENTO.agendamento_id` é único, garantindo no máximo um orçamento por agendamento nesta versão.

## Limitações importantes desta primeira versão

- Login administrativo único; ainda não há cadastro de funcionários, permissões por função ou recuperação de senha.
- A IA orienta, mas não altera cadastros nem realiza diagnósticos mecânicos definitivos.
- Não há emissão fiscal, pagamento online, envio automático de WhatsApp ou controle de estoque.
- Exclusões podem ser bloqueadas quando houver registros relacionados, para proteger a integridade dos dados.
- Antes de operar comercialmente com dados pessoais, implemente política de privacidade, rotina de backup e controles adequados à LGPD.

## Ajuda

Se o aplicativo apresentar erro, confira o terminal onde `python app.py` está rodando. Não envie sua chave da API nem a senha para ninguém.
