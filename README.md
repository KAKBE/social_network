# По Следу

Социальная сеть рекомендаций мест: пользователь отмечает место на карте, пишет отзыв и видит, что советуют его друзья. Курсовой проект НИУ ВШЭ МИЭМ.

Стек: FastAPI, SQLAlchemy, Alembic, PostgreSQL, Vue 3, Vite, Leaflet и карта OpenStreetMap. Уведомления создаёт отдельный процесс-воркер.

## Установка

Нужны Python 3.12+, Node.js 22+ и Docker Desktop. Один раз после клонирования:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
cd frontend; npm install; cd ..
```

## Запуск

```powershell
docker compose up -d                                  # PostgreSQL и воркер уведомлений
cd backend
..\.venv\Scripts\python -m app.seed                   # миграции и демонстрационные данные
..\.venv\Scripts\python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Во втором терминале запустите интерфейс: `cd frontend; npm run dev`, затем откройте http://localhost:5173. Без Vite сервер на порту 8000 сам отдаёт собранный интерфейс после `npm run build`.

Вход: логин `lesha`, пароль `demo1234`. Остальные демонстрационные пользователи перечислены на экране входа.

## Проверки

```powershell
cd backend; ..\.venv\Scripts\python -m pytest -q; cd ..       # нужна база posledu_test
.venv\Scripts\python -m ruff check backend checks
cd frontend; npm run lint; npm test; npm run build
```

База `posledu_test` создаётся скриптом `backend/initdb` при первом запуске контейнера с пустым томом. Если том уже был, создайте её вручную: `docker compose exec db createdb -U posledu posledu_test`.

Те же проверки запускает GitHub Actions на каждый push в `main` и на каждый pull request (`.github/workflows/ci.yml`).

## Настройки

Переменные окружения читает `backend/app/config.py`:

| Переменная | По умолчанию |
| --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://posledu:posledu@localhost:5432/posledu` |
| `SESSION_TTL_DAYS` | `30`, после этого срока нужно войти заново |
| `TILE_URL`, `TILE_ATTRIBUTION` | тайлы и подпись OpenStreetMap |
| `GEOCODER_URL`, `GEOCODER_USER_AGENT` | Nominatim |
| `GEOCODER_MIN_INTERVAL_S` | `1.0`, пауза между запросами к геокодеру |
| `UPLOAD_DIR` | `uploads/` в корне репозитория |
| `FRONTEND_DIST` | `frontend/dist`, собранный интерфейс |
| `NOTIFY_LEASE_SECONDS` | `30`, сколько воркер держит задание уведомлений |

Схема базы меняется только миграциями в `backend/migrations/versions`. Сервер не стартует, если база отстаёт от последней миграции: запустите `python -m app.seed` или `alembic upgrade head` в `backend/`.

## Структура

- `backend/app` — API (пакет `app/api`), модели, воркер уведомлений и демонстрационные данные.
- `backend/migrations` — миграции Alembic.
- `backend/tests` — тесты API на отдельной базе `posledu_test`.
- `frontend/src` — интерфейс на Vue, рядом с модулями лежат их тесты `*.test.js`.
- `checks` — скрипты проверок RAT: геокодирование и замеры скорости.
- `docs` — документы курсового проекта.
