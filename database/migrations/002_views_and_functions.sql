-- ============================================================================
-- Migration 002: Deterministic Business Functions & Redash Analytical Views
-- ============================================================================

SET search_path TO flowdesk, public;

-- 1. Детерминированный расчёт стоимости продления подписки (без галлюцинаций LLM)
CREATE OR REPLACE FUNCTION flowdesk.calculate_renewal_quote(
    p_subscription_id INT,
    p_billing_period VARCHAR DEFAULT 'year',
    p_requested_discount_pct NUMERIC DEFAULT NULL
)
RETURNS TABLE (
    subscription_id INT,
    customer_id INT,
    company_name VARCHAR,
    product_code VARCHAR,
    tariff_name VARCHAR,
    current_status VARCHAR,
    end_date DATE,
    days_until_expiry INT,
    base_price NUMERIC(12, 2),
    applied_discount_pct NUMERIC(5, 2),
    max_allowed_discount_pct NUMERIC(5, 2),
    final_price NUMERIC(12, 2),
    currency VARCHAR,
    needs_manager_approval BOOLEAN,
    renewal_rules TEXT
)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_sub RECORD;
    v_base NUMERIC(12, 2);
    v_auto_disc NUMERIC(5, 2);
    v_applied_disc NUMERIC(5, 2);
    v_needs_mgr BOOLEAN := FALSE;
BEGIN
    SELECT
        s.id, s.customer_id, c.company_name, p.code AS product_code,
        t.name AS tariff_name, s.status, s.end_date,
        (s.end_date - CURRENT_DATE)::INT AS days_left,
        t.price_monthly, t.price_yearly, t.max_discount_pct,
        t.currency, t.renewal_rules
    INTO v_sub
    FROM flowdesk.subscriptions s
    JOIN flowdesk.customers c ON c.id = s.customer_id
    JOIN flowdesk.products p ON p.id = s.product_id
    JOIN flowdesk.tariffs t ON t.id = s.tariff_id
    WHERE s.id = p_subscription_id;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    v_base := CASE WHEN LOWER(p_billing_period) = 'month' THEN v_sub.price_monthly ELSE v_sub.price_yearly END;

    -- Бизнес-правило FlowDesk: раннее продление на год до истечения даёт 5% (в пределах max_discount_pct)
    IF LOWER(p_billing_period) = 'year' AND v_sub.days_left >= 0 THEN
        v_auto_disc := LEAST(5.00, v_sub.max_discount_pct);
    ELSE
        v_auto_disc := 0.00;
    END IF;

    IF p_requested_discount_pct IS NOT NULL THEN
        IF p_requested_discount_pct > v_sub.max_discount_pct THEN
            v_applied_disc := v_sub.max_discount_pct;
            v_needs_mgr := TRUE;
        ELSE
            v_applied_disc := GREATEST(0.00, p_requested_discount_pct);
        END IF;
    ELSE
        v_applied_disc := v_auto_disc;
    END IF;

    RETURN QUERY SELECT
        v_sub.id,
        v_sub.customer_id,
        v_sub.company_name,
        v_sub.product_code,
        v_sub.tariff_name,
        v_sub.status,
        v_sub.end_date,
        v_sub.days_left,
        v_base,
        v_applied_disc,
        v_sub.max_discount_pct,
        ROUND(v_base * (1 - v_applied_disc / 100.0), 2),
        v_sub.currency,
        v_needs_mgr,
        v_sub.renewal_rules;
END;
$$;

-- 2. Транзакционное бронирование слота встречи с защитой от двойного бронирования (FOR UPDATE)
CREATE OR REPLACE FUNCTION flowdesk.book_meeting_atomic(
    p_idempotency_key VARCHAR,
    p_customer_id INT,
    p_slot_id INT,
    p_topic VARCHAR,
    p_client_timezone VARCHAR DEFAULT 'Europe/Moscow',
    p_lead_id INT DEFAULT NULL,
    p_conversation_id UUID DEFAULT NULL
)
RETURNS TABLE (
    ok BOOLEAN,
    status_code INT,
    message TEXT,
    meeting_id INT,
    manager_name VARCHAR,
    scheduled_start TIMESTAMPTZ,
    scheduled_end TIMESTAMPTZ
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_existing RECORD;
    v_slot RECORD;
    v_new_id INT;
    v_mgr_name VARCHAR;
BEGIN
    -- Проверка идемпотентности (повторная доставка того же запроса)
    IF p_idempotency_key IS NOT NULL THEN
        SELECT m.id, mgr.full_name, m.scheduled_start, m.scheduled_end
        INTO v_existing
        FROM flowdesk.meetings m
        JOIN flowdesk.managers mgr ON mgr.id = m.manager_id
        WHERE m.idempotency_key = p_idempotency_key;

        IF FOUND THEN
            RETURN QUERY SELECT TRUE, 200, 'Встреча уже была создана ранее (идемпотентный ответ).'::TEXT,
                v_existing.id, v_existing.full_name, v_existing.scheduled_start, v_existing.scheduled_end;
            RETURN;
        END IF;
    END IF;

    -- Блокируем строку слота на время транзакции (FOR UPDATE)
    SELECT ms.id, ms.manager_id, ms.slot_start, ms.slot_end, ms.is_booked, mgr.full_name
    INTO v_slot
    FROM flowdesk.meeting_slots ms
    JOIN flowdesk.managers mgr ON mgr.id = ms.manager_id
    WHERE ms.id = p_slot_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 404, 'Указанный интервал времени не найден.'::TEXT,
            NULL::INT, NULL::VARCHAR, NULL::TIMESTAMPTZ, NULL::TIMESTAMPTZ;
        RETURN;
    END IF;

    IF v_slot.is_booked THEN
        RETURN QUERY SELECT FALSE, 409, 'Выбранный интервал уже занят. Пожалуйста, выберите другое свободное время.'::TEXT,
            NULL::INT, v_slot.full_name, v_slot.slot_start, v_slot.slot_end;
        RETURN;
    END IF;

    INSERT INTO flowdesk.meetings (
        idempotency_key, customer_id, lead_id, conversation_id,
        manager_id, slot_id, topic, scheduled_start, scheduled_end,
        client_timezone, status
    ) VALUES (
        p_idempotency_key, p_customer_id, p_lead_id, p_conversation_id,
        v_slot.manager_id, v_slot.id, p_topic, v_slot.slot_start, v_slot.slot_end,
        COALESCE(NULLIF(p_client_timezone, ''), 'Europe/Moscow'), 'scheduled'
    )
    RETURNING id INTO v_new_id;

    UPDATE flowdesk.meeting_slots SET is_booked = TRUE WHERE id = v_slot.id;

    RETURN QUERY SELECT TRUE, 201, 'Встреча успешно забронирована.'::TEXT,
        v_new_id, v_slot.full_name, v_slot.slot_start, v_slot.slot_end;
EXCEPTION
    WHEN unique_violation THEN
        RETURN QUERY SELECT FALSE, 409, 'Обнаружен конфликт двойного бронирования. Интервал уже занят.'::TEXT,
            NULL::INT, NULL::VARCHAR, NULL::TIMESTAMPTZ, NULL::TIMESTAMPTZ;
END;
$$;

-- 3. Представление каталога продуктов и актуальных тарифов (удобно для Sales Agent и Redash)
CREATE OR REPLACE VIEW flowdesk.v_active_tariffs AS
SELECT
    t.id AS tariff_id,
    p.id AS product_id,
    p.code AS product_code,
    p.name AS product_name,
    p.category AS product_category,
    t.code AS tariff_code,
    t.name AS tariff_name,
    t.description,
    t.price_monthly,
    t.price_yearly,
    t.currency,
    t.max_employees,
    t.max_operations,
    t.features,
    t.renewal_rules,
    t.max_discount_pct,
    t.valid_from,
    t.valid_to,
    t.is_demo_pricing
FROM flowdesk.tariffs t
JOIN flowdesk.products p ON p.id = t.product_id
WHERE t.is_active = TRUE
  AND p.is_active = TRUE
  AND CURRENT_DATE BETWEEN t.valid_from AND t.valid_to;

-- 4. Представление для дашборда Redash (сводные метрики по дням и источникам данных)
CREATE OR REPLACE VIEW flowdesk.v_analytics_requests AS
SELECT
    al.id,
    al.request_id,
    al.conversation_id,
    c.customer_id,
    al.workflow_name,
    al.agent_name,
    COALESCE(al.intent, 'unknown') AS intent,
    COALESCE(al.product_code, c.selected_product_code, 'unspecified') AS product_code,
    COALESCE(al.model, 'deterministic') AS model,
    COALESCE(al.prompt_version, 'none') AS prompt_version,
    al.started_at,
    al.finished_at,
    al.duration_ms,
    (al.duration_ms <= 30000) AS is_under_30s,
    al.status,
    al.error_type,
    COALESCE(al.tokens_used, 0) AS tokens_used,
    al.handoff_reason,
    al.data_source
FROM flowdesk.agent_logs al
LEFT JOIN flowdesk.conversations c ON c.id = al.conversation_id;

GRANT EXECUTE ON FUNCTION flowdesk.calculate_renewal_quote(INT, VARCHAR, NUMERIC) TO flowdesk_app, flowdesk_readonly;
GRANT EXECUTE ON FUNCTION flowdesk.book_meeting_atomic(VARCHAR, INT, INT, VARCHAR, VARCHAR, INT, UUID) TO flowdesk_app;
GRANT SELECT ON flowdesk.v_active_tariffs, flowdesk.v_analytics_requests TO flowdesk_app, flowdesk_readonly;

INSERT INTO flowdesk.schema_migrations (version, description)
VALUES ('002_views_and_functions', 'Deterministic renewal quote calculation, atomic meeting booking, and Redash views')
ON CONFLICT (version) DO NOTHING;
