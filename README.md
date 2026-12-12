# По Следу

Проект НИУ ВШЭ МИЭМ.

"По Следу" помогает студентам и компаниям друзей выбрать место для встречи, прогулки или учёбы по советам знакомых. На карте можно открыть рекомендацию, узнать, кто и почему советует место, и сохранить его в свою подборку. Пользователь также может добавить место и выбрать, кто увидит рекомендацию.

Интерфейс работает на Vue 3 и Leaflet. API на FastAPI хранит данные в PostgreSQL. Уведомления создаёт отдельный воркер.

[Порядок показа, тестовые данные и результаты проверок](docs/prototype/README.md).

## Запуск версии для защиты

Понадобятся Python 3.12 или новее с модулем venv, Node.js 22 с npm (для Vite 8 — версия 22.12 или новее в ветке 22), Docker с Compose v2 и браузер. Нужен доступ к реестрам зависимостей при установке и к OpenStreetMap и Nominatim для подложки карты и поиска адресов. На компьютере должны быть свободны порты `5432` и `8000`.

`app.seed` применяет миграции и заполняет локальную базу демонстрационными данными. Команда очищает пользовательские данные и ранее загруженные фото в выбранной базе и каталоге загрузок. Запускайте её на отдельном демонстрационном стенде.

Из корня репозитория в PowerShell:
```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
docker compose up -d --wait db
cd backend
..\.venv\Scripts\python -m app.seed
cd ..
docker compose up -d worker
cd backend
..\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
В Bash на Linux или macOS:
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
docker compose up -d --wait db
(cd backend && ../.venv/bin/python -m app.seed)
docker compose up -d worker
cd backend
../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Откройте [http://localhost:8000](http://localhost:8000) и войдите как lesha с паролем demo1234. Откроется карта. Сервер отдаёт собранный интерфейс из frontend/dist. Спецификация API доступна по [http://localhost:8000/docs](http://localhost:8000/docs).

Для разработки можно запустить `npm --prefix frontend run dev` в отдельном терминале и открыть [http://localhost:5173](http://localhost:5173). Vite передаёт запросы `/api` запущенному серверу на порту `8000`.

## Проверки
```bash
cd backend; ..\.venv\Scripts\python -m pytest -q; cd .. # нужна база posledu_test
.venv\Scripts\python -m ruff check backend checks
cd frontend; npm run lint; npm test; npm run build
```
База `posledu_test` создаётся скриптом `backend/initdb` при первом запуске контейнера с пустым томом. Если том уже был, создайте её вручную: `docker compose exec db createdb -U posledu posledu_test`.

Те же проверки запускает GitHub Actions на каждый push в main и на каждый pull request (`.github/workflows/ci.yml`).

## Настройки

Переменные окружения читает `backend/app/config.py`:

| Переменная | По умолчанию |
| --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://posledu:posledu@localhost:5432/posledu` |
| `SESSION_TTL_DAYS` | `30`, после этого срока нужно войти заново |
| `TILE_URL`, `TILE_ATTRIBUTION` | тайлы и подпись OpenStreetMap |
| `GEOCODER_URL`, `GEOCODER_USER_AGENT` | Nominatim |
| `GEOCODER_MIN_INTERVAL_S` | 1.0, пауза между запросами к геокодеру |
| `UPLOAD_DIR` | `uploads/` в корне репозитория. Используется, пока `S3_BUCKET` пустой |
| `S3_BUCKET` | пусто: фото остаются в `UPLOAD_DIR`. Имя бакета переключает аватары и фото рекомендаций в приватный S3 |
| `S3_ENDPOINT` | пусто для AWS. Локальный бакет: `docker compose --profile s3 up -d`, адрес `http://127.0.0.1:9090`, имя `posledu-photos`. Корневой `.env` заполняет только те переменные, которых ещё нет в окружении |
| `S3_REGION` | пусто, тогда `us-east-1`. Для другого региона укажите его |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | обязательны, если задан `S3_BUCKET`. Достаточно чтения, записи и удаления объектов. Создание отсутствующего бакета при старте дополнительно требует `s3:ListBucket` и `s3:CreateBucket` |
| `FRONTEND_DIST` | `frontend/dist`, собранный интерфейс |
| `NOTIFY_LEASE_SECONDS` | 30, сколько воркер держит задание уведомлений |

Уже лежащие в `UPLOAD_DIR` фото сами в бакет не переезжают. После настройки переменных скопируйте их один раз из каталога `backend`: `..\.venv\Scripts\python -m app.storage`. Повторный запуск не затирает объекты, которые уже есть в бакете. Пока переменные не заданы, команда завершается и ничего не копирует.

Схема базы меняется только миграциями в `backend/migrations/versions`. Сервер не стартует, если база отстаёт от последней миграции: запустите `python -m app.seed` или `alembic upgrade head` в `backend/`.

## Структура

- `backend/app` — API (пакет `app/api`), модели, воркер уведомлений и демонстрационные данные.
- `backend/migrations` — миграции Alembic.
- `backend/tests` — тесты API на отдельной базе posledu_test.
- `frontend/src` — интерфейс на Vue, рядом с модулями лежат их тесты `*.test.js`.
- `checks` — скрипты проверок RAT: геокодирование и замеры скорости.
- `docs` — документы курсового проекта.

## Развёртывание в production

Для пилотного окружения предусмотрен один Linux-сервер. Браузер обращается по HTTPS к Nginx, который передаёт запросы FastAPI на `127.0.0.1:8000`. FastAPI отдаёт собранный интерфейс и обслуживает API. FastAPI и отдельный воркер работают под systemd и подключаются к PostgreSQL по loopback. Каталог фотографий сохраняется между выкладками, база и фотографии резервируются во внешнее закрытое хранилище. Тайлы браузер загружает напрямую, к геокодеру обращается FastAPI.

- [Инструкция для рабочего сервера](docs/operations/DEPLOYMENT_PROD.md)
- [Диаграмма production](docs/prototype/architecture/deployment-production.mmd)
- [Схема локального стенда для защиты](docs/prototype/architecture/deployment.mmd)
