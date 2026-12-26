-- ============================================================================
-- FlowDesk AI Sales Assistant — Учебная коллекция SQL-запросов с объяснениями
-- Охватывает: SELECT, INSERT, UPDATE, DELETE, WHERE, INNER JOIN, LEFT JOIN,
-- GROUP BY, HAVING, ORDER BY, COUNT, SUM, AVG, CASE WHEN, COALESCE, CTE,
-- Оконные функции (ROW_NUMBER, RANK, PERCENTILE_CONT / OVER).
-- Все запросы безопасны и работают на синтетических данных схемы flowdesk.
-- ============================================================================

SET search_path TO flowdesk, public;

-- 1. SELECT + WHERE + ORDER BY:
-- Бизнес-задача: подобрать активные тарифы FlowDocs, которые подходят под 25 сотрудников и 1500 документов/мес.
SELECT code, name, price_monthly, price_yearly, max_employees, max_operations, max_discount_pct
FROM flowdesk.v_active_tariffs
WHERE product_code = 'FlowDocs'
  AND max_employees >= 25
  AND max_operations >= 1500
ORDER BY price_monthly ASC;

-- 2. INNER JOIN:
-- Бизнес-задача: получить список всех истекающих подписок с контактами клиентов, продуктом и тарифом.
SELECT
    s.id AS subscription_id,
    c.external_code,
    c.company_name,
    p.code AS product_code,
    t.name AS tariff_name,
    s.end_date,
    (s.end_date - CURRENT_DATE) AS days_left,
    s.current_price
FROM flowdesk.subscriptions s
INNER JOIN flowdesk.customers c ON c.id = s.customer_id
INNER JOIN flowdesk.products p ON p.id = s.product_id
INNER JOIN flowdesk.tariffs t ON t.id = s.tariff_id
WHERE s.status = 'expiring_soon'
ORDER BY s.end_date ASC;

-- 3. LEFT JOIN + COALESCE:
-- Бизнес-задача: показать всех клиентов и наличие у них подписки (если подписки нет — вывести 'Нет подписки').
SELECT
    c.external_code,
    c.company_name,
    COALESCE(p.code, 'Нет подписки') AS product_code,
    COALESCE(s.status, 'potential') AS subscription_status,
    COALESCE(s.current_price, 0) AS current_revenue_rub
FROM flowdesk.customers c
LEFT JOIN flowdesk.subscriptions s ON s.customer_id = c.id
LEFT JOIN flowdesk.products p ON p.id = s.product_id
ORDER BY c.id ASC
LIMIT 20;

-- 4. GROUP BY + HAVING + COUNT + SUM + AVG:
-- Бизнес-задача: найти продукты, у которых больше 5 подписок, и посчитать выручку и средний чек.
SELECT
    p.code AS product_code,
    COUNT(s.id) AS subscriptions_count,
    SUM(s.current_price) AS total_contract_value_rub,
    ROUND(AVG(s.current_price), 2) AS avg_contract_rub
FROM flowdesk.subscriptions s
INNER JOIN flowdesk.products p ON p.id = s.product_id
GROUP BY p.code
HAVING COUNT(s.id) > 5
ORDER BY total_contract_value_rub DESC;

-- 5. CASE WHEN:
-- Бизнес-задача: сегментировать клиентов по срочности продления подписки.
SELECT
    c.company_name,
    s.status,
    s.end_date,
    CASE
        WHEN s.status = 'expired' THEN 'Критично: просрочена'
        WHEN s.end_date <= CURRENT_DATE + INTERVAL '7 days' THEN 'Срочно: <= 7 дней'
        WHEN s.end_date <= CURRENT_DATE + INTERVAL '30 days' THEN 'Планово: <= 30 дней'
        ELSE 'Стабильно: > 30 дней'
    END AS renewal_priority
FROM flowdesk.subscriptions s
INNER JOIN flowdesk.customers c ON c.id = s.customer_id
ORDER BY s.end_date ASC;

-- 6. CTE (Common Table Expression) + Оконные функции (ROW_NUMBER, SUM OVER):
-- Бизнес-задача: для каждого продукта определить самый популярный тариф по подпискам и его долю.
WITH tariff_stats AS (
    SELECT
        p.code AS product_code,
        t.name AS tariff_name,
        COUNT(s.id) AS subs_count,
        SUM(s.current_price) AS revenue_rub
    FROM flowdesk.subscriptions s
    INNER JOIN flowdesk.products p ON p.id = s.product_id
    INNER JOIN flowdesk.tariffs t ON t.id = s.tariff_id
    GROUP BY p.code, t.name
)
SELECT
    product_code,
    tariff_name,
    subs_count,
    revenue_rub,
    ROW_NUMBER() OVER (PARTITION BY product_code ORDER BY subs_count DESC, revenue_rub DESC) AS rank_in_product,
    ROUND(100.0 * subs_count / SUM(subs_count) OVER (PARTITION BY product_code), 1) AS share_pct
FROM tariff_stats
ORDER BY product_code, rank_in_product;

-- 7. Полнотекстовый поиск RAG по базе знаний (Russian FTS + pg_trgm):
-- Бизнес-задача: найти топ-3 фрагмента базы знаний на вопрос «Есть ли интеграция с 1С и API?».
SELECT
    d.doc_code,
    d.title,
    c.chunk_title,
    ROUND(ts_rank(c.search_tsv, websearch_to_tsquery('russian', 'интеграция 1С REST API'))::numeric, 4) AS fts_rank,
    LEFT(c.chunk_text, 240) AS snippet
FROM flowdesk.knowledge_chunks c
INNER JOIN flowdesk.knowledge_documents d ON d.id = c.document_id
WHERE c.search_tsv @@ websearch_to_tsquery('russian', 'интеграция 1С REST API')
ORDER BY fts_rank DESC
LIMIT 3;

-- 8. INSERT + UPDATE + DELETE в одной транзакции (безопасный учебный пример на тестовой строке):
BEGIN;

INSERT INTO flowdesk.feedback (rating, qc_passed, comment)
VALUES (5, TRUE, 'Учебная тестовая запись для демонстрации INSERT/UPDATE/DELETE');

UPDATE flowdesk.feedback
SET comment = 'Обновлённая учебная тестовая запись'
WHERE comment = 'Учебная тестовая запись для демонстрации INSERT/UPDATE/DELETE';

DELETE FROM flowdesk.feedback
WHERE comment = 'Обновлённая учебная тестовая запись';

COMMIT;
