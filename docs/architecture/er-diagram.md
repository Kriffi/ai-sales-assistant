# ER-диаграмма и описание базы данных FlowDesk AI Sales Assistant

База данных развёрнута на **PostgreSQL 18** с расширениями `pgvector`, `pg_trgm`, `unaccent`, `pgcrypto`.
Служебные таблицы n8n полностью изолированы в схеме **`n8n`** (роль `flowdesk_n8n_svc`), а бизнес-данные приложения находятся в схеме **`flowdesk`** (рабочая роль `flowdesk_app` с минимальными правами, аналитическая роль `flowdesk_readonly` строго на `SELECT`).

## ER-диаграмма (Mermaid)

```mermaid
erDiagram
    managers ||--o{ leads : "assigned_to"
    managers ||--o{ meeting_slots : "owns"
    managers ||--o{ meetings : "hosts"
    managers ||--o{ handoff_requests : "handles"

    customers ||--o{ subscriptions : "has"
    customers ||--o{ conversations : "starts"
    customers ||--o{ leads : "generates"
    customers ||--o{ meetings : "attends"
    customers ||--o{ handoff_requests : "escalates"
    customers ||--o{ feedback : "leaves"

    products ||--o{ tariffs : "offers"
    products ||--o{ subscriptions : "subscribed_to"
    products ||--o{ leads : "interested_in"

    tariffs ||--o{ subscriptions : "billed_by"
    tariffs ||--o{ leads : "recommended"

    conversations ||--o{ messages : "contains"
    conversations ||--o{ leads : "produces"
    conversations ||--o{ meetings : "books"
    conversations ||--o{ handoff_requests : "transfers"
    conversations ||--o{ agent_logs : "traced_in"
    conversations ||--o{ workflow_errors : "errors_in"
    conversations ||--o{ feedback : "rated_in"

    leads ||--o{ meetings : "schedules"
    meeting_slots ||--o| meetings : "reserved_by"

    knowledge_documents ||--o{ knowledge_chunks : "split_into"
    test_cases ||--o{ test_results : "evaluated_in"
```

## Назначение таблиц, ключи и защита целостности

| Таблица | Назначение | PK / Ключевые ограничения | Индексы и защита |
|---|---|---|---|
| `managers` | Тестовые менеджеры продаж и их специализация | `id` (PK), `email` (UNIQUE), `CHECK (specialization ...)` | Быстрый подбор профильного менеджера при Handoff |
| `customers` | 55+ синтетических компаний и Telegram-клиенты | `id` (PK), `external_code` (UNIQUE), `telegram_user_id` (UNIQUE) | Изоляция данных по `telegram_user_id` |
| `products` | 4 продукта FlowDesk (`FlowDocs`, `FlowCRM`, `FlowReports`, `FlowLogistics`) | `id` (PK), `code` (UNIQUE) | Справочник продуктов |
| `tariffs` | 16 учебных тарифов (единственный источник правды по ценам) | `id` (PK), `product_id` (FK), `code` (UNIQUE), `CHECK (max_discount_pct <= 30)` | Индекс `(product_id, max_employees, max_operations)` для быстрого подбора |
| `subscriptions` | Действующие, истекающие и просроченные подписки | `id` (PK), `customer_id/product_id/tariff_id` (FK), `CHECK (end_date >= start_date)` | Индекс `(customer_id, status)` и `end_date` |
| `conversations` | Диалоги и состояние памяти (`collected_slots JSONB`) | `id` (UUID PK), `customer_id` (FK) | Защита от смешивания диалогов по `(channel, external_chat_id)` |
| `leads` | Квалифицированные лиды и воронка продаж | `id` (PK), `idempotency_key` (UNIQUE), `CHECK (qualification_score 0..100)` | Частичный UNIQUE `(conversation_id, product_id)` — **исключает дубли лидов** |
| `messages` | История сообщений пользователя и бота | `id` (BIGSERIAL PK), `conversation_id` (FK CASCADE) | Частичный UNIQUE `(channel, external_update_id)` — **защита от повторного Telegram `update_id`** |
| `meeting_slots` | Свободные 30-минутные интервалы менеджеров | `id` (PK), `UNIQUE (manager_id, slot_start)` | Частичный индекс по `is_booked = FALSE` |
| `meetings` | Забронированные, перенесённые и отменённые встречи | `id` (PK), `idempotency_key` (UNIQUE) | Частичный UNIQUE `(manager_id, scheduled_start) WHERE status IN ('scheduled','rescheduled')` + `FOR UPDATE` — **исключает двойное бронирование** |
| `handoff_requests` | Очередь обращений к менеджерам с резюме диалога | `id` (PK), `idempotency_key` (UNIQUE), `CHECK (priority ...)` | Индекс `(status, priority, created_at DESC)` |
| `knowledge_documents` | 20 оригинальных документов базы знаний FlowDesk | `id` (PK), `doc_code` (UNIQUE) | Индекс `(category, product_code)` |
| `knowledge_chunks` | Фрагменты документов для RAG | `id` (PK), `document_id` (FK), `UNIQUE (document_id, chunk_index)` | GIN `search_tsv` (Russian FTS), GIN `pg_trgm`, HNSW `vector(1024)` (`pgvector`) |
| `agent_logs` | Логи каждого вызова агента для Redash | `id` (BIGSERIAL PK), `request_id`, `duration_ms >= 0`, `data_source` | Индекс `(data_source, agent_name, intent, status, prompt_version)` |
| `workflow_errors` | Логи ошибок из `Error Workflow` (без секретов) | `id` (BIGSERIAL PK) | Индекс `(created_at DESC, workflow_name)` |
| `feedback` | Оценки клиентов и результаты Quality Control | `id` (PK), `CHECK (rating 1..5)` | Связь с `conversations` и `messages` |
| `prompt_versions` | Версионирование системных промтов агентов | `id` (PK), `UNIQUE (agent_name, version)` | Позволяет A/B сравнивать `v1.0` vs `v2.0` |
| `test_cases` | 50+ уникальных тестовых сценариев | `id` (PK), `case_code` (UNIQUE) | Разделение `unit`/`integration`/`e2e`/`real_llm`/`mock_service` |
| `test_results` | Результаты прогонов тестов (PASS/FAIL, время, ошибки) | `id` (BIGSERIAL PK), `test_case_id` (FK) | Индекс `(prompt_version, execution_mode, status)` |
