# ADR-001: Выбор облачной и локальной инфраструктуры, изоляции БД и реализации учебной CRM

- **Дата:** 2026-12-26
- **Статус:** Принято

## Контекст

Необходимо развернуть **FlowDesk AI Sales Assistant** с бюджетом **0 рублей** в двух средах:
1. Локальная среда разработки на Windows (Docker Desktop) — не затрагивая существующие проекты (`TodoApp`, `CopyCheck`, `Telegram Calorie Diary` и локальный Redash проекта `TodoApp`).
2. Облачная production-среда на **Render Free** + **Neon PostgreSQL Free** + **Telegram Bot API** — полностью независимая от домашнего компьютера.

## Ключевые наблюдения при проверке окружения

1. **Актуальная стабильная версия n8n:** `n8nio/n8n:3.7.6` (зафиксирована точно). Переменная `WEBHOOK_URL` устарела начиная с n8n `2.35.0`; используется актуальная **`N8N_WEBHOOK_URL`**.
2. **Neon PostgreSQL (`ai-sales-assistant`, AWS US East 2 Ohio):** PostgreSQL 18 с доступным расширением `pgvector` `0.8.7`, `pg_trgm`, `unaccent`, `pgcrypto`.
   - При проверке с домашнего ПК провайдер сбрасывает исходящие TCP-соединения к AWS на порт `5432`, тогда как Neon Serverless HTTPS API (`/sql`, порт `443`) стабильно отвечает `200 OK`.
   - При размещении n8n на **Render Free в регионе `ohio` (US East)** сервис и Neon находятся в одном регионе AWS (`us-east-2`), что даёт минимальную сетевую задержку и стабильное TCP+SSL соединение без ограничений домашнего провайдера.
3. **Лимиты памяти Render Free (512 МБ RAM) и часов workspace (750 ч/мес):** запуск отдельного второго Web Service для Python CRM увеличил бы расход бесплатных часов вдвое и добавил бы риск независимого «холодного старта» двух сервисов.

## Принятые решения

1. **Двухуровневая БД с идентичной схемой:**
   - В облаке: **Neon PostgreSQL 18** (`bitter-feather-73408415`, AWS Ohio) с разделением на две схемы (`n8n` для служебных таблиц n8n и `flowdesk` для бизнес-данных FlowDesk) и три роли с минимальными правами (`flowdesk_n8n_svc`, `flowdesk_app`, `flowdesk_readonly`).
   - Локально: контейнер `flowdesk-postgres` (`pgvector/pgvector:pg18`, порт `127.0.0.1:5433`, отдельный volume `flowdesk_pg_data`) с теми же схемами, ролями и миграциями для быстрой локальной разработки, работы `pgAdmin` и локального `Redash`; те же миграции и сиды синхронно применяются в Neon через HTTPS `/sql`.
2. **Реализация учебной CRM REST API внутри n8n (Webhook workflows):**
   - Все 9 REST-эндпоинтов (`GET /customers/{id}`, `GET /products`, `GET /tariffs`, `GET /subscriptions/{id}`, `GET /meetings/available`, `POST /leads`, `POST /meetings`, `PATCH /leads/{id}`, `POST /handoff`) реализуются на базе n8n `Webhook` + `Respond to Webhook` + `Code`/`IF` валидации `X-API-Key` + параметризованных запросов к PostgreSQL.
   - Преимущество: работает одинаково локально (`http://localhost:5678/webhook/api/v1/...`) и в облаке (`https://kriffi-ai-sales-assistant.onrender.com/webhook/api/v1/...`) без второго сервиса на Render и без зависимости от ПК.
3. **Изоляция локального Redash:**
   - Поднят в отдельном Docker Compose профиле `--profile analytics` на порту `127.0.0.1:5010` со своими контейнерами `flowdesk-redash-*` и volume `flowdesk_redash_pg_data`. Существующие контейнеры `todoapp-redash-*` не затрагиваются.
4. **Оптимизация памяти n8n на Render Free:**
   - `NODE_OPTIONS="--max-old-space-size=384"`, `DB_POSTGRESDB_POOL_SIZE=3`, включённая очистка истории `EXECUTIONS_DATA_PRUNE=true` (`MAX_AGE=168`, `MAX_COUNT=2500`), отключённая телеметрия.

## Осознанные ограничения (честная фиксация)

- Render Free «засыпает» после ~15 минут без входящих HTTP-запросов; первый запрос после простоя требует холодного старта (измерим фактически на Этапе 31).
- Neon Free переводит compute в режим suspend после ~5 минут простоя (автопробуждение за ~0.5–1.5 с).
- Локальный Redash не дублируется в облачный Render, чтобы не конкурировать с существующим `kriffi-todoapp-redash` и не расходовать общий лимит бесплатных часов workspace.
