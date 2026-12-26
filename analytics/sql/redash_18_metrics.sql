-- ============================================================================
-- FlowDesk — AI Sales Analytics: 18 SQL-метрик для дашборда Redash
-- Подключаться под read-only ролью: flowdesk_readonly (только SELECT)
-- Все запросы разделяют data_source ('live', 'real_test', 'mock_test', 'synthetic_seed')
-- ============================================================================

-- 01. Общее количество обращений (с разбивкой по источнику данных)
SELECT
    data_source,
    COUNT(DISTINCT request_id) AS total_requests
FROM flowdesk.v_analytics_requests
WHERE workflow_name = '01_main_orchestrator' OR data_source = 'synthetic_seed'
GROUP BY data_source
ORDER BY total_requests DESC;

-- 02. Количество уникальных клиентов
SELECT
    COUNT(DISTINCT customer_id) AS unique_customers,
    COUNT(DISTINCT id) AS total_conversations
FROM flowdesk.conversations;

-- 03. Количество созданных лидов
SELECT
    source,
    COUNT(*) AS leads_created,
    COALESCE(SUM(estimated_mrr), 0) AS estimated_mrr_rub
FROM flowdesk.leads
GROUP BY source
ORDER BY leads_created DESC;

-- 04. Количество квалифицированных лидов (score >= 70 или стадия >= qualified)
SELECT
    COUNT(*) FILTER (WHERE stage IN ('qualified', 'proposal_sent', 'meeting_scheduled', 'won') OR qualification_score >= 70) AS qualified_leads,
    COUNT(*) AS total_leads,
    ROUND(100.0 * COUNT(*) FILTER (WHERE stage IN ('qualified', 'proposal_sent', 'meeting_scheduled', 'won') OR qualification_score >= 70) / NULLIF(COUNT(*), 0), 1) AS qualification_rate_pct
FROM flowdesk.leads;

-- 05. Количество назначенных встреч (по статусам)
SELECT
    status,
    COUNT(*) AS meetings_count
FROM flowdesk.meetings
GROUP BY status
ORDER BY meetings_count DESC;

-- 06. Распределение обращений по намерениям (intents)
SELECT
    intent,
    data_source,
    COUNT(*) AS requests_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY data_source), 1) AS share_pct
FROM flowdesk.v_analytics_requests
WHERE agent_name IN ('router_agent', 'main_orchestrator')
GROUP BY intent, data_source
ORDER BY data_source, requests_count DESC;

-- 07. Среднее время ответа (мс и секунды) по агентам
SELECT
    agent_name,
    data_source,
    COUNT(*) AS executions,
    ROUND(AVG(duration_ms), 1) AS avg_duration_ms,
    ROUND(AVG(duration_ms) / 1000.0, 2) AS avg_duration_sec
FROM flowdesk.v_analytics_requests
GROUP BY agent_name, data_source
ORDER BY avg_duration_ms DESC;

-- 08 & 09 & 10. Медианное (P50), P95 время ответа и доля ответов быстрее 30 секунд
SELECT
    data_source,
    COUNT(*) AS total_calls,
    ROUND(AVG(duration_ms), 1) AS avg_ms,
    ROUND(PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY duration_ms)::numeric, 1) AS median_p50_ms,
    ROUND(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY duration_ms)::numeric, 1) AS p95_ms,
    ROUND(100.0 * COUNT(*) FILTER (WHERE duration_ms <= 30000) / NULLIF(COUNT(*), 0), 2) AS under_30s_pct
FROM flowdesk.v_analytics_requests
GROUP BY data_source
ORDER BY data_source;

-- 11. Количество ошибок по типам и workflow
SELECT
    workflow_name,
    COALESCE(error_type, 'none') AS error_type,
    data_source,
    COUNT(*) AS error_count
FROM flowdesk.workflow_errors
GROUP BY workflow_name, error_type, data_source
ORDER BY error_count DESC;

-- 12. Процент успешных выполнений (Success Rate)
SELECT
    data_source,
    COUNT(*) AS total_runs,
    COUNT(*) FILTER (WHERE status IN ('success', 'handoff')) AS ok_runs,
    COUNT(*) FILTER (WHERE status = 'fallback') AS fallback_runs,
    COUNT(*) FILTER (WHERE status IN ('error', 'timeout')) AS failed_runs,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status IN ('success', 'handoff', 'fallback')) / NULLIF(COUNT(*), 0), 2) AS availability_pct
FROM flowdesk.v_analytics_requests
GROUP BY data_source;

-- 13. Доля передачи менеджеру (Handoff Rate) и причины
SELECT
    COALESCE(reason, 'unspecified') AS handoff_reason,
    priority,
    COUNT(*) AS tickets_count
FROM flowdesk.handoff_requests
GROUP BY reason, priority
ORDER BY tickets_count DESC;

-- 14. Воронка продаж (Sales Funnel)
WITH stage_order(stage, ord) AS (
    VALUES ('new', 1), ('qualifying', 2), ('qualified', 3), ('proposal_sent', 4), ('meeting_scheduled', 5), ('handoff', 6), ('won', 7), ('lost', 8)
)
SELECT
    so.ord,
    so.stage,
    COUNT(l.id) AS leads_count,
    COALESCE(SUM(l.estimated_mrr), 0) AS pipeline_mrr_rub
FROM stage_order so
LEFT JOIN flowdesk.leads l ON l.stage = so.stage
GROUP BY so.ord, so.stage
ORDER BY so.ord ASC;

-- 15. Конверсия диалогов и лидов в назначенную встречу
SELECT
    (SELECT COUNT(*) FROM flowdesk.conversations) AS total_conversations,
    (SELECT COUNT(*) FROM flowdesk.leads) AS total_leads,
    (SELECT COUNT(*) FROM flowdesk.meetings WHERE status IN ('scheduled', 'rescheduled', 'completed')) AS active_meetings,
    ROUND(100.0 * (SELECT COUNT(*) FROM flowdesk.meetings WHERE status IN ('scheduled', 'rescheduled', 'completed'))
          / NULLIF((SELECT COUNT(*) FROM flowdesk.leads), 0), 1) AS lead_to_meeting_conv_pct;

-- 16. Точность классификации намерений по результатам автоматических тестов
SELECT
    tr.execution_mode,
    tr.prompt_version,
    tr.model,
    COUNT(*) AS tested_cases,
    COUNT(*) FILTER (WHERE tr.actual_intent = tc.expected_intent) AS intent_correct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE tr.actual_intent = tc.expected_intent) / NULLIF(COUNT(*), 0), 2) AS intent_accuracy_pct,
    COUNT(*) FILTER (WHERE tr.status = 'PASS') AS full_pass_count,
    ROUND(100.0 * COUNT(*) FILTER (WHERE tr.status = 'PASS') / NULLIF(COUNT(*), 0), 2) AS full_pass_rate_pct
FROM flowdesk.test_results tr
JOIN flowdesk.test_cases tc ON tc.id = tr.test_case_id
GROUP BY tr.execution_mode, tr.prompt_version, tr.model
ORDER BY tr.execution_mode, tr.prompt_version;

-- 17. Расход токенов по агентам и моделям (при доступности)
SELECT
    agent_name,
    model,
    data_source,
    COUNT(*) AS calls,
    SUM(tokens_used) AS total_tokens,
    ROUND(AVG(tokens_used), 1) AS avg_tokens_per_call
FROM flowdesk.v_analytics_requests
GROUP BY agent_name, model, data_source
ORDER BY total_tokens DESC;

-- 18. Сравнение версий промтов (v1.0 vs v2.0) на одинаковом наборе тестов
SELECT
    tr.prompt_version,
    tr.execution_mode,
    COUNT(*) AS cases_count,
    ROUND(100.0 * COUNT(*) FILTER (WHERE tr.actual_intent = tc.expected_intent) / NULLIF(COUNT(*), 0), 2) AS intent_accuracy_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE tr.status = 'PASS') / NULLIF(COUNT(*), 0), 2) AS pass_rate_pct,
    ROUND(AVG(tr.duration_ms), 1) AS avg_latency_ms,
    ROUND(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY tr.duration_ms)::numeric, 1) AS p95_latency_ms
FROM flowdesk.test_results tr
JOIN flowdesk.test_cases tc ON tc.id = tr.test_case_id
GROUP BY tr.prompt_version, tr.execution_mode
ORDER BY tr.prompt_version, tr.execution_mode;
