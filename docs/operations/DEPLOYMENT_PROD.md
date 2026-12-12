# Развёртывание «По Следу» в production

[Архитектура рабочего сервера](../prototype/architecture/deployment-production.mmd). Конфигурация рассчитана на один Linux-сервер с systemd. Для запуска нужны Nginx, PostgreSQL 16 с клиентскими утилитами, Python 3.12 с `venv`, Node.js 22.12+ и npm для сборки. Подготовьте DNS-запись для домена, TLS-сертификат и его обновление, доступ к выбранным сервисам карт и закрытое хранилище копий. Для приложения снаружи открываются 80 и 443, PostgreSQL слушает `127.0.0.1`.

## Первая выкладка

1. Создайте системного пользователя `posledu` и постоянный каталог загрузок.

   ```bash
   sudo useradd --system --no-create-home --shell /usr/sbin/nologin posledu
   sudo install -d -m 0755 /opt/posledu/releases
   sudo install -d -o posledu -g posledu -m 0750 /var/lib/posledu/uploads
   sudo install -d -m 0750 /etc/posledu
   ```

2. Создайте базу и роль приложения. `--pwprompt` запрашивает пароль интерактивно.

   ```bash
   sudo -u postgres createuser --pwprompt --no-createdb --no-createrole --no-superuser posledu
   sudo -u postgres createdb --owner=posledu posledu
   sudo install -m 0600 /dev/null /etc/posledu/app.env
   sudoedit /etc/posledu/app.env
   ```

   Заполните файл окружения. Подставьте пароль роли, закодировав специальные символы для URL. При необходимости задайте `TILE_URL`, `TILE_ATTRIBUTION`, `GEOCODER_URL` и `GEOCODER_USER_AGENT` для выбранных поставщиков. Для геокодера укажите свой контакт.

   ```dotenv
   DATABASE_URL=postgresql+psycopg://posledu:PASSWORD@127.0.0.1:5432/posledu
   FRONTEND_DIST=/opt/posledu/current/frontend/dist
   UPLOAD_DIR=/var/lib/posledu/uploads
   ```

   Чтобы хранить фото в приватном бакете, добавьте `S3_BUCKET`, `S3_ENDPOINT`, `S3_REGION`, `S3_ACCESS_KEY` и `S3_SECRET_KEY`. Пока `S3_BUCKET` пустой, API пишет в `UPLOAD_DIR`. Бакет не должен быть публичным: сервер проверяет права и только потом читает объект.

3. Выложите исходники выбранного коммита в отдельный каталог. Пример из чистого клона репозитория.

   ```bash
   release=$(git rev-parse HEAD)
   release_dir="/opt/posledu/releases/$release"
   sudo install -d -o "$(id -un)" -g "$(id -gn)" -m 0755 "$release_dir"
   git archive "$release" | tar -x -C "$release_dir"
   python3.12 -m venv "$release_dir/.venv"
   "$release_dir/.venv/bin/python" -m pip install -r "$release_dir/backend/requirements.txt"
   npm --prefix "$release_dir/frontend" ci
   npm --prefix "$release_dir/frontend" run build
   sudo ln -s "$release_dir" /opt/posledu/current
   ```

4. Запустите миграции из выбранной версии. Рабочая БД наполняется через регистрацию и штатные операции приложения. Команда `app.seed` удаляет данные и предназначена для демонстрационной базы.

   ```bash
   sudo systemd-run --wait --pipe --collect \
     -p User=posledu -p EnvironmentFile=/etc/posledu/app.env \
     -p WorkingDirectory=/opt/posledu/current/backend \
     /opt/posledu/current/.venv/bin/alembic upgrade head
   ```

5. Сохраните два юнита в `/etc/systemd/system/`. Для воркера используйте тот же блок `[Service]` и замените `ExecStart` на команду ниже.

   ```ini
   # posledu-api.service
   [Unit]
   Description=Po Sledu API
   After=network.target postgresql.service

   [Service]
   User=posledu
   WorkingDirectory=/opt/posledu/current/backend
   EnvironmentFile=/etc/posledu/app.env
   ExecStart=/opt/posledu/current/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1
   Restart=on-failure

   [Install]
   WantedBy=multi-user.target
   ```

   ```ini
   # posledu-worker.service: Description и ExecStart
   Description=Po Sledu notification worker
   ExecStart=/opt/posledu/current/.venv/bin/python -m app.worker
   ```

   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now posledu-api posledu-worker
   curl -fsS http://127.0.0.1:8000/api/health
   ```

6. Подключите конфигурацию Nginx. Замените домен и пути к выданным TLS-файлам. Диагностическую выгрузку замеров оставьте доступной только на loopback.

   ```nginx
   server {
       listen 80;
       server_name posledu.example.org;
       return 301 https://posledu.example.org$request_uri;
   }

   server {
       listen 443 ssl;
       server_name posledu.example.org;
       ssl_certificate /etc/posledu/tls/fullchain.pem;
       ssl_certificate_key /etc/posledu/tls/privkey.pem;
       client_max_body_size 32m;

       location = /api/perf.csv {
           return 404;
       }

       location / {
           proxy_pass http://127.0.0.1:8000;
           proxy_set_header Host $host;
           proxy_set_header X-Forwarded-Proto $scheme;
           proxy_set_header X-Forwarded-For $remote_addr;
       }
   }
   ```

   ```bash
   sudo nginx -t
   sudo systemctl enable --now nginx
   sudo systemctl reload nginx
   curl -fsS https://posledu.example.org/api/health
   sudo systemctl is-active posledu-api posledu-worker
   ```

7. В браузере по HTTPS проверьте регистрацию, карту, публикацию, загрузку фотографии и повторное открытие сохранённого места. Проверьте карточку под другом и посторонним. Для проверки воркера откройте уведомление друга о новой публикации. Журналы доступны через `sudo journalctl -u posledu-api -u posledu-worker`.

## Обновление и откат

Соберите новую версию в отдельном каталоге. В окно обслуживания остановите API и воркер. Сделайте `pg_dump -Fc` базы и архив каталога `/var/lib/posledu/uploads`, сохраните обе копии вместе вне сервера. Проверьте чтение архива и `pg_restore --list`. Регулярно проверяйте восстановление в отдельную базу и каталог. [Политика восстановления](../../quests/quest_7.md).

Запомните предыдущую цель ссылки `/opt/posledu/current`. Переключите ссылку на новую версию через создание временной ссылки в том же каталоге и `mv -Tf`. Выполните `alembic upgrade head` и запустите оба юнита. Повторите проверки после выкладки.

Если новая версия не проходит проверки, остановите оба юнита. Верните ссылку на прежний каталог. Если схема изменилась и несовместима с прежним кодом, восстановите согласованные копии базы и загрузок, сделанные до обновления. Запустите прежнюю версию и повторите проверку HTTPS и основного сценария.
