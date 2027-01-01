# Lava-Jato do Bodinho

Sistema de gestão com Django, SQLite por padrão e suporte opcional a PostgreSQL. Inclui catálogo de serviços, reservas públicas, painel interno, gestão de conversas e webhook para WhatsApp Business Cloud API.

## 1. Preparar o ambiente

Requer Python 3.10 ou superior.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edite `.env` e gere `DJANGO_SECRET_KEY` para o ambiente. No desenvolvimento, o SQLite é criado automaticamente. Não publique o arquivo `.env`.

## 2. Criar banco e usuário do painel

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Abra `http://127.0.0.1:8000/` para a página pública, `/agendar/` para reservar e `/painel/login/` para o painel da equipe. Após entrar com uma conta marcada como staff, a equipe encontra as reservas aguardando confirmação em `/painel/pedidos/` ou no atalho **Pedidos pendentes** do painel; a agenda completa fica em `/painel/agendamentos/`. O catálogo inicial e os horários padrão são criados pela migração. Preços não configurados aparecem como **A definir** e não podem ser reservados; cadastre os valores reais em **Serviços** e **Preços por veículo** no painel antes de disponibilizar esses serviços. Ajuste também **Horários de funcionamento** à operação real.

O menu **Clientes** do painel abre `/painel/clientes/`, com busca por nome, telefone ou email e acesso ao histórico de reservas. O horário inicial de funcionamento é de segunda a sábado, das 08:00 às 12:00; domingo fica fechado. Esses horários podem ser alterados em **Horários de funcionamento** no Django Admin.

Em **Configurações** (`/painel/configuracoes/`), a equipe pode salvar o WhatsApp público, o endereço e os links de Instagram/Google Maps, conferir a conta conectada e encerrar a sessão. O número inicial do WhatsApp é **(84) 99837-1177** e pode ser alterado pelo painel ou pela variável `WHATSAPP_PUBLIC_PHONE`. Fotos reais de antes e depois podem ser cadastradas em **Galeria antes e depois** no Django Admin; a página fica sem imagens enquanto não houver fotos cadastradas.

O site e a página de reserva usam as formas de pagamento definidas em `LAVA_PAYMENT_METHODS` no `.env` (separadas por vírgula). Por padrão, o cliente pode escolher **Pix** ou **Cartão** ao agendar, e a preferência aparece para a equipe nos pedidos. Em **Faturamento** (`/painel/faturamento/`), a equipe pode salvar a chave Pix; quando o cliente escolhe Pix, a confirmação mostra a chave e o sinal de 50% do preço registrado no agendamento. A equipe marca manualmente o sinal como recebido na agenda. Isso não confirma automaticamente a transferência nem cobra cartão. O checkout NuPay continua pendente; sua integração depende da documentação oficial, e credenciais devem ficar no ambiente do servidor, nunca em campos do painel.

As reservas começam como **pendentes**. A equipe confirma, conclui ou cancela em **Agendamentos** no painel. O sistema verifica sobreposição de horários, respeita a duração de cada serviço e grava o preço vigente no momento da reserva. Clientes, funcionários, serviços, agenda, mensagens e conversas também podem ser geridos no Django Admin. Para habilitar alertas de atendimento humano, cadastre uma conta em **Usuários**, marque-a como staff, informe o email e crie o perfil ativo correspondente em **Funcionários**.

## 3. Estrutura

- `clientes`: cadastro e validação de telefone.
- `servicos`: catálogo, preço, duração e disponibilidade.
- `agendamentos`: horários, agenda, validação contra conflitos e reserva pública.
- `funcionarios`: perfil associado à conta de usuário Django.
- `chatbot`: conversa, mensagens, atendimento humano e webhook da Meta.
- `relatorios`: painel com clientes, agenda, pendências, serviços realizados e faturamento.
- `config`: configurações, URLs e escolha entre SQLite e PostgreSQL.
- `templates/`, `static/`: interface responsiva em Bootstrap 5.

## 4. PostgreSQL (opcional)

Instale as dependências e defina `DATABASE_URL` no ambiente:

```text
DATABASE_URL=postgresql://usuario:senha@host:5432/lavajato
```

Depois execute `python manage.py migrate`. Sem `DATABASE_URL`, o projeto usa SQLite. Faça backup e teste a migração de dados antes de trocar o banco em produção.

## 5. Publicação em VPS com Docker

Há uma configuração de produção com Docker Compose, PostgreSQL, Caddy/HTTPS automático, SMTP e scripts de backup/restore. Consulte [`deploy/README.md`](deploy/README.md) antes de publicar; ela requer domínio apontado para a VPS, portas 80/443 abertas e configurações próprias de produção.

## 6. WhatsApp Business Cloud API

1. Configure uma aplicação Meta com WhatsApp Business Cloud API e obtenha o token de acesso, o ID do número e o segredo do aplicativo.
2. Preencha `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_APP_SECRET` e `WHATSAPP_VERIFY_TOKEN` no ambiente. Use o token de verificação que você mesmo gerou; nunca o compartilhe.
3. Publique o Django atrás de HTTPS, com `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY` forte, `DJANGO_ALLOWED_HOSTS` e `DJANGO_CSRF_TRUSTED_ORIGINS` configurados. HTTPS redirects são ativados por padrão fora do modo debug. Defina `DJANGO_HSTS_SECONDS` somente após confirmar que todo o domínio está permanentemente em HTTPS; atrás de proxy TLS, configure `DJANGO_TRUST_X_FORWARDED_PROTO=true` somente se o proxy remover e definir esse cabeçalho com segurança.
4. Cadastre na Meta a URL HTTPS `https://seu-dominio/webhooks/whatsapp/`, use o mesmo `WHATSAPP_VERIFY_TOKEN` e assine o campo `messages`.
5. Configure SMTP caso queira que os funcionários recebam alertas por email. Contas da equipe precisam estar marcadas como **staff** e ter email para acessar o painel e receber notificações.

O webhook atende à verificação GET e às notificações POST no mesmo endereço, valida `X-Hub-Signature-256` com o segredo do app, evita reprocessar IDs de mensagem já recebidos e registra falhas de envio para nova tentativa quando a Meta repetir o webhook. Mensagens de texto e respostas de lista/botão são aceitas. A primeira mensagem apresenta o menu; o bot consulta preços, inicia agendamentos, consulta reservas e oferece atendimento humano. Durante o atendimento humano o bot pausa. A equipe responde em **WhatsApp** e pode usar **Retomar bot** ao concluir. Respostas livres só são enviadas dentro da janela de atendimento de 24 horas da Meta; depois dela é necessário usar um modelo aprovado pela Meta. Para cancelar ou remarcar, o cliente envia `cancelar` ou `remarcar` na conversa.

A página pública também tem um chat do site: as mensagens entram na mesma caixa da equipe, identificadas como **Site**, e as respostas da equipe aparecem no navegador do cliente. Esse canal não envia mensagens automaticamente pelo WhatsApp. Para exibir o botão **Continuar no WhatsApp**, salve o número comercial em **Configurações**; se não houver número salvo, `WHATSAPP_PUBLIC_PHONE` no ambiente é usado como alternativa. O cliente precisa tocar no botão e enviar a mensagem no próprio WhatsApp; isso inicia a conversa oficial e respeita a janela de atendimento da Meta.

A API de envio precisa de credenciais reais e permissões aprovadas pela Meta; o projeto não inclui tokens de demonstração. Verifique a versão Graph API suportada pela sua conta e ajuste `WHATSAPP_API_VERSION` quando necessário.

## 7. Verificações

```powershell
python manage.py check
python manage.py test
```

Antes de publicar, revise `python manage.py check --deploy`, configure HTTPS, SMTP, backups e política de privacidade/LGPD para os dados pessoais tratados.
