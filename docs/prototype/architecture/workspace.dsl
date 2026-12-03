workspace "По Следу" "Фактическая архитектура локальной сборки для защиты" {
    !impliedRelationships false

    model {
        guest = person "Гость" "Регистрируется или входит в свой аккаунт."
        member = person "Пользователь" "Смотрит места друзей, сохраняет их и публикует свои рекомендации."
        posledu = softwareSystem "По Следу" "Социальная сеть рекомендаций мест." {
            web = container "Веб-клиент" "Показывает карту, ленту, карточки, избранное, профили и формы." "Vue 3, Leaflet, сборка Vite" "Браузер"
            api = container "Backend API" "Отдаёт сборку интерфейса, проверяет сессии и видимость, обслуживает HTTP API и хранит медиа в локальном каталоге uploads." "Python, FastAPI, Uvicorn, SQLAlchemy"
            db = container "База данных" "Хранит аккаунты, сессии, связи друзей, места, рекомендации, списки, кэш геокодера и очередь уведомлений." "PostgreSQL 16" "База данных"
            worker = container "Воркер уведомлений" "Забирает задания из базы и создаёт записи уведомлений для получателей." "Python, SQLAlchemy"
        }
        tiles = softwareSystem "OpenStreetMap Tiles" "Поставляет подложку карты." "Внешний сервис"
        nominatim = softwareSystem "Nominatim" "Ищет координаты по адресу и адрес по координатам." "Внешний сервис"

        guest -> posledu "Регистрируется и входит" "HTTP"
        member -> posledu "Открывает, сохраняет и публикует рекомендации" "HTTP"
        posledu -> tiles "Запрашивает фрагменты подложки" "HTTPS / PNG"
        posledu -> nominatim "Выполняет прямое и обратное геокодирование" "HTTPS / JSON"

        guest -> web "Вводит данные для регистрации и входа"
        member -> web "Работает с картой, карточками и формами"
        web -> api "Загружает HTML, JavaScript и CSS. Отправляет запросы API, загружает фото" "HTTP / JSON, multipart, медиа"
        api -> db "Читает и сохраняет данные, ставит задания уведомлений" "PostgreSQL wire protocol / TCP"
        worker -> db "Захватывает задания, записывает уведомления и завершает задания" "PostgreSQL wire protocol / TCP"
        web -> tiles "Запрашивает тайлы напрямую из браузера" "HTTPS / PNG"
        api -> nominatim "Ищет адрес или координаты при промахе кэша" "HTTPS / JSON"
    }

    views {
        systemContext posledu "Context" {
            title "C4 · Контекст «По Следу»"
            description "Роли и внешние сервисы локального прототипа."
            include *
            autoLayout lr
        }

        container posledu "Containers" {
            title "C4 · Контейнеры «По Следу»"
            description "Граница приложения, браузерный клиент, API, PostgreSQL и фоновый процесс."
            include *
            autoLayout lr
        }

        terminology {
            person "Роль"
            softwareSystem "Программная система"
            container "Контейнер C4"
        }

        styles {
            element "Person" {
                shape Person
                background #173654
                color #ffffff
            }
            element "Software System" {
                background #286796
                color #ffffff
            }
            element "Container" {
                background #286796
                color #ffffff
            }
            element "Внешний сервис" {
                background #595959
                color #ffffff
            }
            element "Браузер" {
                shape WebBrowser
            }
            element "База данных" {
                shape Cylinder
            }
            relationship "Relationship" {
                color #555555
            }
        }
    }
}
