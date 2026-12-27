# Publicação em VPS com Docker Compose

Esta configuração executa Django/Gunicorn, PostgreSQL e Caddy. Caddy solicita e renova certificados HTTPS automaticamente. Use uma VPS Linux com Docker Engine e Docker Compose v2 instalados.

## Pré-requisitos

- Um domínio/subdomínio público apontando por DNS (registro A e, se usado, AAAA) para o IP da VPS.
- Portas TCP 80 e 443 liberadas no firewall da VPS e do provedor. UDP 443 é opcional, para HTTP/3.
- Docker e `docker compose` instalados e atualizados.
- Uma senha SMTP de aplicação, se o serviço de email exigir; credenciais da Meta só são necessárias para WhatsApp.

## Configurar

Na VPS, clone o repositório, entre na pasta do projeto e crie o arquivo de ambiente privado:

```sh
cp .env.production.example .env.production
python3 -c 'import secrets; print(secrets.token_urlsafe(64))'
python3 -c 'import secrets; print(secrets.token_hex(32))'
```

Use o primeiro valor em `DJANGO_SECRET_KEY` e o segundo em `POSTGRES_PASSWORD`. Edite `.env.production` e substitua `DOMAIN`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, o remetente e todos os dados de SMTP. `DJANGO_ALLOWED_HOSTS` contém nomes sem protocolo; origens CSRF precisam conter `https://`. Mantenha `DJANGO_DEBUG=false`, restrinja o arquivo com `chmod 600 .env.production` e não o envie ao GitHub. Se uma senha SMTP tiver `$`, coloque o valor entre aspas simples no arquivo de ambiente para impedir interpolação do Compose.

Configure SMTP com host, usuário, senha, remetente e porta 587 com STARTTLS (`EMAIL_USE_TLS=true`). Para testar o envio, crie uma conta staff com email e use a funcionalidade que gera alertas de atendimento humano. As credenciais SMTP nunca devem ser colocadas no código ou no painel.

## Primeira publicação

Execute na pasta do projeto:

```sh
docker compose --env-file .env.production build
docker compose --env-file .env.production up -d db
docker compose --env-file .env.production run --rm web python manage.py migrate
docker compose --env-file .env.production run --rm web python manage.py createsuperuser
docker compose --env-file .env.production up -d
docker compose --env-file .env.production exec web python manage.py check --deploy
```

`collectstatic` roda durante a criação da imagem, e WhiteNoise serve os arquivos estáticos pelo Gunicorn. Caddy só poderá obter certificado quando DNS e portas estiverem corretos. Verifique `https://SEU_DOMINIO/` e os logs com `docker compose --env-file .env.production logs -f caddy web`.

Com `DJANGO_HSTS_SECONDS=0`, `check --deploy` reporta o aviso `security.W004`; isso é intencional até confirmar HTTPS. Corrija quaisquer outros avisos de deploy antes de publicar.

Depois de confirmar HTTPS em todos os nomes configurados, considere definir `DJANGO_HSTS_SECONDS=31536000`. Só habilite `DJANGO_HSTS_INCLUDE_SUBDOMAINS=true` se todos os subdomínios também estiverem permanentemente em HTTPS. Faça o deploy, teste login e formulários antes de ativar HSTS; navegadores armazenam essa política.

## Atualizações

Faça backup antes de atualizar. Depois:

```sh
git pull
docker compose --env-file .env.production build web
docker compose --env-file .env.production run --rm web python manage.py migrate
docker compose --env-file .env.production up -d
docker compose --env-file .env.production exec web python manage.py check --deploy
```

Mantenha a VPS com atualizações de segurança e revise mudanças de migração antes de implantá-las. O Compose mantém o banco e os certificados em volumes persistentes; uma atualização de imagem não substitui backup.

## Backups e restauração

Crie um dump PostgreSQL consistente:

```sh
sh deploy/backup.sh
```

O arquivo `.dump` é salvo em `backups/` com permissões restritas e não é versionado. Para recuperação, primeiro copie o backup para a VPS, confirme que ele é válido e interrompa a aplicação para evitar gravações durante a restauração:

```sh
docker compose --env-file .env.production stop web
sh deploy/restore.sh backups/ARQUIVO.dump
docker compose --env-file .env.production up -d
```

Para agendar um backup diário às 03:00, adicione uma entrada ao `crontab` do usuário que administra o Docker, substituindo o caminho pelo diretório real do projeto:

```cron
0 3 * * * cd /opt/bode-lavajato && sh deploy/backup.sh >> /var/log/lavajato-backup.log 2>&1
```

O script valida o arquivo e exige digitar `RESTAURAR`; a operação substitui os dados atuais do banco. Teste a restauração periodicamente em um ambiente separado. Mantenha cópias criptografadas fora da VPS e defina retenção conforme a política de privacidade/LGPD. O backup local no mesmo servidor não protege contra perda ou comprometimento da VPS.

## Limites e segredos

- `.env.production`, `.env`, banco local e diretório `backups/` são ignorados pelo Git e pelo contexto do Docker.
- Armazene as credenciais de produção com acesso restrito; não cole segredos em tickets, logs ou commits. Rotacione segredos se houver exposição.
- WhatsApp Cloud API requer credenciais e configuração próprias no painel da Meta. SMTP é independente e não habilita WhatsApp.
- Os backups contêm dados pessoais e devem ser criptografados, controlados e excluídos conforme a política de retenção.
- Esta configuração não provisiona a VPS, DNS, regras de firewall, SMTP nem credenciais de terceiros.
