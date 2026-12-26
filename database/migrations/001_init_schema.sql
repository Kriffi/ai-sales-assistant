-- ============================================================================
-- Migration 001: FlowDesk AI Sales Assistant — Core Relational Schema
-- Target: PostgreSQL 18 + pgvector + pg_trgm + pgcrypto
-- Schema: flowdesk (strictly isolated from n8n internal schema)
-- Idempotent: safe to re-run without dropping existing data
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS flowdesk;
SET search_path TO flowdesk, public;

-- 0. Журнал применённых миграций
CREATE TABLE IF NOT EXISTS flowdesk.schema_migrations (
    version         VARCHAR(64) PRIMARY KEY,
    description     TEXT NOT NULL,
    applied_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 1. Менеджеры отдела продаж FlowDesk (синтетические)
CREATE TABLE IF NOT EXISTS flowdesk.managers (
    id                  SERIAL PRIMARY KEY,
    full_name           VARCHAR(120) NOT NULL,
    email               VARCHAR(160) NOT NULL UNIQUE,
    specialization      VARCHAR(64) NOT NULL DEFAULT 'general'
                        CHECK (specialization IN ('general', 'FlowDocs', 'FlowCRM', 'FlowReports', 'FlowLogistics', 'enterprise', 'renewals')),
    timezone            VARCHAR(64) NOT NULL DEFAULT 'Europe/Moscow',
    telegram_chat_id    VARCHAR(64),
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Клиенты (синтетические компании и тестовые Telegram-пользователи)
CREATE TABLE IF NOT EXISTS flowdesk.customers (
    id                  SERIAL PRIMARY KEY,
    external_code       VARCHAR(32) NOT NULL UNIQUE,
    telegram_user_id    BIGINT UNIQUE,
    telegram_username   VARCHAR(64),
    company_name        VARCHAR(160) NOT NULL,
    contact_name        VARCHAR(120) NOT NULL,
    email               VARCHAR(160) NOT NULL,
    phone               VARCHAR(32),
    company_size        VARCHAR(32) CHECK (company_size IN ('micro', 'small', 'medium', 'enterprise')),
    employees_count     INT CHECK (employees_count IS NULL OR employees_count > 0),
    industry            VARCHAR(100),
    timezone            VARCHAR(64) NOT NULL DEFAULT 'Europe/Moscow',
    is_synthetic        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_customers_company_size ON flowdesk.customers (company_size);
CREATE INDEX IF NOT EXISTS idx_customers_telegram_user_id ON flowdesk.customers (telegram_user_id) WHERE telegram_user_id IS NOT NULL;

-- 3. Продукты вымышленной компании FlowDesk (4 продукта)
CREATE TABLE IF NOT EXISTS flowdesk.products (
    id                  SERIAL PRIMARY KEY,
    code                VARCHAR(32) NOT NULL UNIQUE,
    name                VARCHAR(80) NOT NULL,
    category            VARCHAR(80) NOT NULL,
    short_description   TEXT NOT NULL,
    full_description    TEXT NOT NULL,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Тарифы продуктов (16 учебных тарифов — единый источник правды по ценам)
CREATE TABLE IF NOT EXISTS flowdesk.tariffs (
    id                  SERIAL PRIMARY KEY,
    product_id          INT NOT NULL REFERENCES flowdesk.products(id) ON DELETE RESTRICT,
    code                VARCHAR(64) NOT NULL UNIQUE,
    name                VARCHAR(64) NOT NULL
                        CHECK (name IN ('Старт', 'Бизнес', 'Профессиональный', 'Корпоративный')),
    description         TEXT NOT NULL,
    price_monthly       NUMERIC(12, 2) NOT NULL CHECK (price_monthly > 0),
    price_yearly        NUMERIC(12, 2) NOT NULL CHECK (price_yearly > 0),
    currency            VARCHAR(8) NOT NULL DEFAULT 'RUB' CHECK (currency IN ('RUB')),
    billing_period      VARCHAR(16) NOT NULL DEFAULT 'month' CHECK (billing_period IN ('month', 'year')),
    max_employees       INT NOT NULL CHECK (max_employees > 0),
    max_operations      INT NOT NULL CHECK (max_operations > 0),
    features            JSONB NOT NULL DEFAULT '[]'::jsonb,
    renewal_rules       TEXT NOT NULL,
    max_discount_pct    NUMERIC(5, 2) NOT NULL DEFAULT 0 CHECK (max_discount_pct >= 0 AND max_discount_pct <= 30),
    valid_from          DATE NOT NULL DEFAULT DATE '2026-01-01',
    valid_to            DATE NOT NULL DEFAULT DATE '2027-12-31',
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    is_demo_pricing     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_tariff_dates CHECK (valid_to >= valid_from)
);

CREATE INDEX IF NOT EXISTS idx_tariffs_product_active ON flowdesk.tariffs (product_id, is_active);
CREATE INDEX IF NOT EXISTS idx_tariffs_limits ON flowdesk.tariffs (product_id, max_employees, max_operations);

-- 5. Подписки клиентов (действующие, истекающие, просроченные)
CREATE TABLE IF NOT EXISTS flowdesk.subscriptions (
    id                  SERIAL PRIMARY KEY,
    customer_id         INT NOT NULL REFERENCES flowdesk.customers(id) ON DELETE RESTRICT,
    product_id          INT NOT NULL REFERENCES flowdesk.products(id) ON DELETE RESTRICT,
    tariff_id           INT NOT NULL REFERENCES flowdesk.tariffs(id) ON DELETE RESTRICT,
    status              VARCHAR(24) NOT NULL
                        CHECK (status IN ('active', 'expiring_soon', 'expired', 'cancelled', 'pending_renewal')),
    start_date          DATE NOT NULL,
    end_date            DATE NOT NULL,
    auto_renew          BOOLEAN NOT NULL DEFAULT FALSE,
    billing_period      VARCHAR(16) NOT NULL DEFAULT 'year' CHECK (billing_period IN ('month', 'year')),
    current_price       NUMERIC(12, 2) NOT NULL CHECK (current_price > 0),
    discount_pct        NUMERIC(5, 2) NOT NULL DEFAULT 0 CHECK (discount_pct >= 0 AND discount_pct <= 30),
    notes               TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_sub_dates CHECK (end_date >= start_date)
);

CREATE INDEX IF NOT EXISTS idx_subscriptions_customer_status ON flowdesk.subscriptions (customer_id, status);
CREATE INDEX IF NOT EXISTS idx_subscriptions_end_date ON flowdesk.subscriptions (end_date);

-- 6. Диалоги (память состояния, защита от смешивания диалогов)
CREATE TABLE IF NOT EXISTS flowdesk.conversations (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id             INT REFERENCES flowdesk.customers(id) ON DELETE SET NULL,
    channel                 VARCHAR(24) NOT NULL DEFAULT 'telegram' CHECK (channel IN ('telegram', 'api', 'test')),
    external_chat_id        VARCHAR(100) NOT NULL,
    telegram_user_id        BIGINT,
    status                  VARCHAR(32) NOT NULL DEFAULT 'active'
                            CHECK (status IN ('active', 'waiting_clarification', 'handed_off', 'closed')),
    current_intent          VARCHAR(50),
    selected_product_code   VARCHAR(32),
    collected_slots         JSONB NOT NULL DEFAULT '{}'::jsonb,
    last_message_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    context_reset_at        TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conversations_chat_active ON flowdesk.conversations (channel, external_chat_id, status);
CREATE INDEX IF NOT EXISTS idx_conversations_tg_user ON flowdesk.conversations (telegram_user_id) WHERE telegram_user_id IS NOT NULL;

-- 7. Лиды (с защитой от повторного создания через idempotency_key)
CREATE TABLE IF NOT EXISTS flowdesk.leads (
    id                      SERIAL PRIMARY KEY,
    idempotency_key         VARCHAR(128) UNIQUE,
    customer_id             INT NOT NULL REFERENCES flowdesk.customers(id) ON DELETE RESTRICT,
    conversation_id         UUID REFERENCES flowdesk.conversations(id) ON DELETE SET NULL,
    product_id              INT REFERENCES flowdesk.products(id) ON DELETE SET NULL,
    recommended_tariff_id   INT REFERENCES flowdesk.tariffs(id) ON DELETE SET NULL,
    manager_id              INT REFERENCES flowdesk.managers(id) ON DELETE SET NULL,
    stage                   VARCHAR(32) NOT NULL DEFAULT 'new'
                            CHECK (stage IN ('new', 'qualifying', 'qualified', 'proposal_sent', 'meeting_scheduled', 'handoff', 'won', 'lost')),
    company_size            VARCHAR(32),
    employees_count         INT CHECK (employees_count IS NULL OR employees_count > 0),
    monthly_operations      INT CHECK (monthly_operations IS NULL OR monthly_operations >= 0),
    timeline                VARCHAR(64),
    need_summary            TEXT,
    qualification_score     INT NOT NULL DEFAULT 0 CHECK (qualification_score BETWEEN 0 AND 100),
    estimated_mrr           NUMERIC(12, 2) CHECK (estimated_mrr IS NULL OR estimated_mrr >= 0),
    source                  VARCHAR(32) NOT NULL DEFAULT 'telegram_ai_bot',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_leads_customer_stage ON flowdesk.leads (customer_id, stage);
CREATE INDEX IF NOT EXISTS idx_leads_conversation ON flowdesk.leads (conversation_id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_leads_active_conv_product
    ON flowdesk.leads (conversation_id, COALESCE(product_id, 0))
    WHERE conversation_id IS NOT NULL AND stage NOT IN ('won', 'lost');

-- 8. Сообщения диалогов (с защитой от дублирования Telegram update_id)
CREATE TABLE IF NOT EXISTS flowdesk.messages (
    id                  BIGSERIAL PRIMARY KEY,
    conversation_id     UUID NOT NULL REFERENCES flowdesk.conversations(id) ON DELETE CASCADE,
    channel             VARCHAR(24) NOT NULL DEFAULT 'telegram',
    external_update_id  VARCHAR(100),
    role                VARCHAR(16) NOT NULL CHECK (role IN ('user', 'assistant', 'system', 'manager')),
    content             TEXT NOT NULL,
    intent              VARCHAR(50),
    metadata            JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation_time ON flowdesk.messages (conversation_id, created_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS ux_messages_channel_update_id
    ON flowdesk.messages (channel, external_update_id)
    WHERE external_update_id IS NOT NULL;

-- 9. Свободные интервалы встреч менеджеров
CREATE TABLE IF NOT EXISTS flowdesk.meeting_slots (
    id                  SERIAL PRIMARY KEY,
    manager_id          INT NOT NULL REFERENCES flowdesk.managers(id) ON DELETE CASCADE,
    slot_start          TIMESTAMPTZ NOT NULL,
    slot_end            TIMESTAMPTZ NOT NULL,
    timezone            VARCHAR(64) NOT NULL DEFAULT 'Europe/Moscow',
    is_booked           BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_slot_order CHECK (slot_end > slot_start),
    CONSTRAINT ux_manager_slot_start UNIQUE (manager_id, slot_start)
);

CREATE INDEX IF NOT EXISTS idx_meeting_slots_available ON flowdesk.meeting_slots (slot_start) WHERE is_booked = FALSE;

-- 10. Встречи (строгий запрет двойного бронирования на уровне БД)
CREATE TABLE IF NOT EXISTS flowdesk.meetings (
    id                  SERIAL PRIMARY KEY,
    idempotency_key     VARCHAR(128) UNIQUE,
    customer_id         INT NOT NULL REFERENCES flowdesk.customers(id) ON DELETE RESTRICT,
    lead_id             INT REFERENCES flowdesk.leads(id) ON DELETE SET NULL,
    conversation_id     UUID REFERENCES flowdesk.conversations(id) ON DELETE SET NULL,
    manager_id          INT NOT NULL REFERENCES flowdesk.managers(id) ON DELETE RESTRICT,
    slot_id             INT REFERENCES flowdesk.meeting_slots(id) ON DELETE SET NULL,
    topic               VARCHAR(200) NOT NULL,
    scheduled_start     TIMESTAMPTZ NOT NULL,
    scheduled_end       TIMESTAMPTZ NOT NULL,
    client_timezone     VARCHAR(64) NOT NULL DEFAULT 'Europe/Moscow',
    status              VARCHAR(24) NOT NULL DEFAULT 'scheduled'
                        CHECK (status IN ('scheduled', 'rescheduled', 'cancelled', 'completed')),
    cancel_reason       TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_meeting_order CHECK (scheduled_end > scheduled_start)
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_meetings_no_double_booking
    ON flowdesk.meetings (manager_id, scheduled_start)
    WHERE status IN ('scheduled', 'rescheduled');
CREATE INDEX IF NOT EXISTS idx_meetings_customer ON flowdesk.meetings (customer_id, scheduled_start);

-- 11. Очередь передачи обращений менеджерам (Handoff Queue)
CREATE TABLE IF NOT EXISTS flowdesk.handoff_requests (
    id                  SERIAL PRIMARY KEY,
    idempotency_key     VARCHAR(128) UNIQUE,
    conversation_id     UUID REFERENCES flowdesk.conversations(id) ON DELETE SET NULL,
    customer_id         INT REFERENCES flowdesk.customers(id) ON DELETE SET NULL,
    manager_id          INT REFERENCES flowdesk.managers(id) ON DELETE SET NULL,
    reason              VARCHAR(100) NOT NULL,
    priority            VARCHAR(16) NOT NULL DEFAULT 'normal'
                        CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
    dialog_summary      TEXT NOT NULL,
    collected_data      JSONB NOT NULL DEFAULT '{}'::jsonb,
    status              VARCHAR(24) NOT NULL DEFAULT 'open'
                        CHECK (status IN ('open', 'in_progress', 'resolved')),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_handoff_status_priority ON flowdesk.handoff_requests (status, priority, created_at DESC);

-- 12. Документы базы знаний FlowDesk (минимум 20 синтетических документов)
CREATE TABLE IF NOT EXISTS flowdesk.knowledge_documents (
    id                  SERIAL PRIMARY KEY,
    doc_code            VARCHAR(64) NOT NULL UNIQUE,
    title               VARCHAR(200) NOT NULL,
    category            VARCHAR(64) NOT NULL,
    product_code        VARCHAR(32),
    source_path         VARCHAR(255) NOT NULL,
    version             VARCHAR(16) NOT NULL DEFAULT '1.0',
    content             TEXT NOT NULL,
    metadata            JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kb_docs_category_product ON flowdesk.knowledge_documents (category, product_code);

-- 13. Фрагменты базы знаний (гибридный поиск: PostgreSQL FTS + pg_trgm + pgvector)
CREATE TABLE IF NOT EXISTS flowdesk.knowledge_chunks (
    id                  SERIAL PRIMARY KEY,
    document_id         INT NOT NULL REFERENCES flowdesk.knowledge_documents(id) ON DELETE CASCADE,
    chunk_index         INT NOT NULL,
    chunk_title         VARCHAR(200) NOT NULL,
    chunk_text          TEXT NOT NULL,
    token_estimate      INT NOT NULL DEFAULT 0,
    metadata            JSONB NOT NULL DEFAULT '{}'::jsonb,
    search_tsv          tsvector GENERATED ALWAYS AS (
                            setweight(to_tsvector('russian', COALESCE(chunk_title, '')), 'A') ||
                            setweight(to_tsvector('russian', COALESCE(chunk_text, '')), 'B')
                        ) STORED,
    embedding           vector(1024),
    embedding_model     VARCHAR(100),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ux_doc_chunk_idx UNIQUE (document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_kb_chunks_tsv ON flowdesk.knowledge_chunks USING GIN (search_tsv);
CREATE INDEX IF NOT EXISTS idx_kb_chunks_trgm ON flowdesk.knowledge_chunks USING GIN (chunk_text gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_kb_chunks_embedding_hnsw
    ON flowdesk.knowledge_chunks USING hnsw (embedding vector_cosine_ops)
    WHERE embedding IS NOT NULL;

-- 14. Структурированные логи агентов и workflow (без секретов и лишних ПДн)
CREATE TABLE IF NOT EXISTS flowdesk.agent_logs (
    id                  BIGSERIAL PRIMARY KEY,
    request_id          VARCHAR(64) NOT NULL,
    conversation_id     UUID REFERENCES flowdesk.conversations(id) ON DELETE SET NULL,
    workflow_name       VARCHAR(100) NOT NULL,
    agent_name          VARCHAR(64) NOT NULL,
    intent              VARCHAR(50),
    product_code        VARCHAR(32),
    model               VARCHAR(100),
    prompt_version      VARCHAR(32),
    started_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    duration_ms         INT NOT NULL CHECK (duration_ms >= 0),
    status              VARCHAR(24) NOT NULL CHECK (status IN ('success', 'error', 'fallback', 'timeout', 'handoff')),
    error_type          VARCHAR(64),
    tokens_used         INT CHECK (tokens_used IS NULL OR tokens_used >= 0),
    handoff_reason      VARCHAR(120),
    data_source         VARCHAR(24) NOT NULL DEFAULT 'live'
                        CHECK (data_source IN ('live', 'real_test', 'mock_test', 'synthetic_seed')),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_agent_logs_request_id ON flowdesk.agent_logs (request_id);
CREATE INDEX IF NOT EXISTS idx_agent_logs_started_at ON flowdesk.agent_logs (started_at DESC);
CREATE INDEX IF NOT EXISTS idx_agent_logs_analytics ON flowdesk.agent_logs (data_source, agent_name, intent, status, prompt_version);

-- 15. Журнал ошибок Error Workflow
CREATE TABLE IF NOT EXISTS flowdesk.workflow_errors (
    id                  BIGSERIAL PRIMARY KEY,
    request_id          VARCHAR(64),
    conversation_id     UUID REFERENCES flowdesk.conversations(id) ON DELETE SET NULL,
    workflow_name       VARCHAR(100) NOT NULL,
    node_name           VARCHAR(100),
    error_type          VARCHAR(64) NOT NULL,
    error_message       TEXT NOT NULL,
    retry_count         INT NOT NULL DEFAULT 0,
    resolved            BOOLEAN NOT NULL DEFAULT FALSE,
    data_source         VARCHAR(24) NOT NULL DEFAULT 'live'
                        CHECK (data_source IN ('live', 'real_test', 'mock_test', 'synthetic_seed')),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_workflow_errors_created ON flowdesk.workflow_errors (created_at DESC, workflow_name);

-- 16. Обратная связь и результаты Quality Control
CREATE TABLE IF NOT EXISTS flowdesk.feedback (
    id                  BIGSERIAL PRIMARY KEY,
    conversation_id     UUID REFERENCES flowdesk.conversations(id) ON DELETE SET NULL,
    message_id          BIGINT REFERENCES flowdesk.messages(id) ON DELETE SET NULL,
    customer_id         INT REFERENCES flowdesk.customers(id) ON DELETE SET NULL,
    rating              INT CHECK (rating IS NULL OR rating BETWEEN 1 AND 5),
    qc_passed           BOOLEAN,
    qc_issues           JSONB NOT NULL DEFAULT '[]'::jsonb,
    comment             TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 17. Версии системных промтов агентов
CREATE TABLE IF NOT EXISTS flowdesk.prompt_versions (
    id                  SERIAL PRIMARY KEY,
    agent_name          VARCHAR(64) NOT NULL,
    version             VARCHAR(32) NOT NULL,
    system_prompt       TEXT NOT NULL,
    change_notes        TEXT,
    is_active           BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ux_prompt_agent_version UNIQUE (agent_name, version)
);

-- 18. Тестовые сценарии (50+ уникальных сценариев)
CREATE TABLE IF NOT EXISTS flowdesk.test_cases (
    id                  SERIAL PRIMARY KEY,
    case_code           VARCHAR(32) NOT NULL UNIQUE,
    title               VARCHAR(200) NOT NULL,
    category            VARCHAR(64) NOT NULL,
    test_type           VARCHAR(24) NOT NULL
                        CHECK (test_type IN ('unit', 'integration', 'e2e', 'real_llm', 'mock_service')),
    input_message       TEXT NOT NULL,
    previous_context    JSONB NOT NULL DEFAULT '{}'::jsonb,
    expected_intent     VARCHAR(50) NOT NULL,
    expected_product    VARCHAR(32),
    expected_result     JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 19. Результаты автоматизированных прогонов тестов
CREATE TABLE IF NOT EXISTS flowdesk.test_results (
    id                  BIGSERIAL PRIMARY KEY,
    run_id              UUID NOT NULL,
    test_case_id        INT NOT NULL REFERENCES flowdesk.test_cases(id) ON DELETE CASCADE,
    prompt_version      VARCHAR(32) NOT NULL,
    model               VARCHAR(100) NOT NULL,
    execution_mode      VARCHAR(24) NOT NULL
                        CHECK (execution_mode IN ('real_llm', 'mock_service', 'hybrid')),
    actual_intent       VARCHAR(50),
    actual_response     TEXT,
    actual_result       JSONB NOT NULL DEFAULT '{}'::jsonb,
    duration_ms         INT NOT NULL CHECK (duration_ms >= 0),
    status              VARCHAR(8) NOT NULL CHECK (status IN ('PASS', 'FAIL')),
    failure_reason      TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_test_results_run ON flowdesk.test_results (run_id, status);
CREATE INDEX IF NOT EXISTS idx_test_results_prompt_mode ON flowdesk.test_results (prompt_version, execution_mode, status);

-- Минимальные права для прикладной роли (workflow n8n) и read-only роли (Redash)
GRANT USAGE ON SCHEMA flowdesk TO flowdesk_app, flowdesk_readonly;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA flowdesk TO flowdesk_app;
GRANT DELETE ON flowdesk.messages, flowdesk.test_results TO flowdesk_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA flowdesk TO flowdesk_app;
GRANT SELECT ON ALL TABLES IN SCHEMA flowdesk TO flowdesk_readonly;

ALTER DEFAULT PRIVILEGES IN SCHEMA flowdesk GRANT SELECT, INSERT, UPDATE ON TABLES TO flowdesk_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA flowdesk GRANT USAGE, SELECT ON SEQUENCES TO flowdesk_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA flowdesk GRANT SELECT ON TABLES TO flowdesk_readonly;

INSERT INTO flowdesk.schema_migrations (version, description)
VALUES ('001_init_schema', 'Core 19-table relational schema for FlowDesk AI Sales Assistant with pgvector and FTS')
ON CONFLICT (version) DO NOTHING;
