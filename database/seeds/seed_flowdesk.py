"""
Idempotent synthetic data seeder for FlowDesk AI Sales Assistant.
Seeds BOTH Local Docker PostgreSQL 18 and Cloud Neon PostgreSQL 18:
  - 6 synthetic managers
  - 4 products (FlowDocs, FlowCRM, FlowReports, FlowLogistics)
  - 16 demo tariffs (4 per product)
  - 55 synthetic customers (CUST-0001 .. CUST-0055)
  - 32 subscriptions (active, expiring_soon, expired)
  - 72 meeting slots + 8 booked meetings
  - 20 knowledge_documents + chunked knowledge_chunks (FTS ready)
  - 9 versioned prompts from prompts/*.md
  - Baseline synthetic leads/conversations/messages/logs (tagged data_source='synthetic_seed')
Also exports database/seeds/001_seed_synthetic_data.sql for transparent review.
"""
import datetime
import glob
import json
import os
import re
import sys
import urllib.parse
import psycopg
import requests
from dotenv import load_dotenv

ROOT = r"C:\jun-go\ai-sales-assistant"
load_dotenv(os.path.join(ROOT, ".env"))


def sql_str(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def sql_json(obj) -> str:
    return sql_str(json.dumps(obj, ensure_ascii=False)) + "::jsonb"


def chunk_markdown(doc_code: str, title: str, content: str):
    """Split markdown document by ## headings into meaningful overlapping chunks."""
    sections = re.split(r"\n(?=## )", content.strip())
    chunks = []
    idx = 0
    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue
        lines = sec.splitlines()
        first = lines[0].lstrip("#").strip()
        chunk_title = f"{title} — {first}" if first and first != title else title
        chunk_title = chunk_title[:195]
        # Keep chunks compact (~200-900 chars)
        if len(sec) > 1000:
            parts = [sec[i:i + 850] for i in range(0, len(sec), 750)]
        else:
            parts = [sec]
        for p in parts:
            idx += 1
            chunks.append({
                "chunk_index": idx,
                "chunk_title": chunk_title,
                "chunk_text": p.strip(),
                "token_estimate": max(10, len(p.split()) * 2),
                "metadata": {"doc_code": doc_code, "section": first},
            })
    return chunks


def build_seed_statements():
    stmts = ["SET search_path TO flowdesk, public;"]

    # 1. 6 Managers
    managers = [
        ("Алексей Соколов", "a.sokolov@flowdesk-demo.example", "FlowDocs", "Europe/Moscow"),
        ("Марина Волкова", "m.volkova@flowdesk-demo.example", "FlowCRM", "Europe/Moscow"),
        ("Дмитрий Орлов", "d.orlov@flowdesk-demo.example", "FlowReports", "Europe/Moscow"),
        ("Екатерина Морозова", "e.morozova@flowdesk-demo.example", "FlowLogistics", "Asia/Yekaterinburg"),
        ("Сергей Кузнецов", "s.kuznetsov@flowdesk-demo.example", "enterprise", "Europe/Moscow"),
        ("Ольга Павлова", "o.pavlova@flowdesk-demo.example", "renewals", "Europe/Moscow"),
    ]
    for name, email, spec, tz in managers:
        stmts.append(
            f"INSERT INTO flowdesk.managers (full_name, email, specialization, timezone) "
            f"VALUES ({sql_str(name)}, {sql_str(email)}, {sql_str(spec)}, {sql_str(tz)}) "
            f"ON CONFLICT (email) DO NOTHING;"
        )

    # 2. 4 Products
    products = [
        ("FlowDocs", "FlowDocs", "ЭДО",
         "Электронный документооборот с контрагентами и внутри компании.",
         "Облачный сервис ЭДО для обмена УПД, актами, счетами-фактурами, договорами и электронными накладными с поддержкой API и 1С."),
        ("FlowCRM", "FlowCRM", "CRM",
         "Управление клиентами, лидами, сделками и воронкой продаж.",
         "B2B CRM-платформа для фиксации обращений из Telegram/почты, скоринга лидов, календаря встреч и контроля SLA менеджеров."),
        ("FlowReports", "FlowReports", "BI и отчётность",
         "Бизнес-аналитика, интерактивные дашборды и управленческая отчётность.",
         "BI-инструмент с коннекторами к PostgreSQL и продуктам FlowDesk для расчёта KPI, воронок, P95 и плановых рассылок отчётов."),
        ("FlowLogistics", "FlowLogistics", "Логистика",
         "Управление перевозками, рейсами, транспортом и ставками.",
         "Платформа транспортной логистики для учёта заявок на перевозку, контроля статусов рейсов, простоев и связки с ЭДО."),
    ]
    for code, name, cat, short_d, full_d in products:
        stmts.append(
            f"INSERT INTO flowdesk.products (code, name, category, short_description, full_description) "
            f"VALUES ({sql_str(code)}, {sql_str(name)}, {sql_str(cat)}, {sql_str(short_d)}, {sql_str(full_d)}) "
            f"ON CONFLICT (code) DO NOTHING;"
        )

    # 3. 16 Tariffs (4 per product, realistic educational RUB pricing)
    tariff_specs = [
        # FlowDocs (operations = документов/мес)
        ("FlowDocs", "FLOWDOCS_START", "Старт", "Учебный базовый тариф ЭДО для небольших команд до 10 сотрудников и до 500 документов/мес.",
         2900, 29000, 10, 500, ["Веб-интерфейс ЭДО", "Подписание КЭП", "Архив 3 мес", "Поддержка по email"],
         "Продление по базовой цене, скидки на тарифе Старт не предусмотрены (0%).", 0),
        ("FlowDocs", "FLOWDOCS_BUSINESS", "Бизнес", "Учебный тариф ЭДО для растущих компаний до 50 сотрудников и до 3 000 документов/мес.",
         7900, 79000, 50, 3000, ["Всё из Старт", "REST API (60 req/min)", "Webhooks", "Маршруты согласования", "Архив 12 мес", "Поддержка в чате"],
         "При раннем годовом продлении до даты окончания действует автоматическая скидка 5%.", 5),
        ("FlowDocs", "FLOWDOCS_PRO", "Профессиональный", "Учебный тариф ЭДО для средних компаний до 200 сотрудников и до 15 000 документов/мес.",
         18900, 189000, 200, 15000, ["Всё из Бизнес", "Модуль интеграции с 1С", "Пакетное подписание", "REST API (300 req/min)", "Архив 36 мес", "Приоритетная поддержка"],
         "Годовое продление со скидкой 5% автоматически; до 10% при пакете 2+ продуктов.", 10),
        ("FlowDocs", "FLOWDOCS_CORP", "Корпоративный", "Учебный корпоративный тариф ЭДО до 5 000 сотрудников и до 100 000 документов/мес.",
         49000, 490000, 5000, 100000, ["Всё из Профессиональный", "Выделенный менеджер", "SSO / SAML", "SLA 99.9% 24/7", "Аудит-логи 5+ лет", "REST API (1000 req/min)"],
         "Индивидуальное продление, скидка до 15% при годовом контракте и объёме от 500 сотрудников.", 15),

        # FlowCRM (operations = новых сделок/лидов в мес)
        ("FlowCRM", "FLOWCRM_START", "Старт", "Учебный базовый тариф CRM для отделов продаж до 10 сотрудников и до 500 сделок/мес.",
         3500, 35000, 10, 500, ["1 воронка продаж", "Карточка клиента", "Задачи и напоминания", "Экспорт CSV"],
         "Продление по базовой цене, скидка 0%.", 0),
        ("FlowCRM", "FLOWCRM_BUSINESS", "Бизнес", "Учебный тариф CRM до 50 сотрудников и до 3 000 сделок/мес с Telegram и API.",
         8900, 89000, 50, 3000, ["До 5 воронок", "Интеграция Telegram и почты", "REST API и Webhooks", "Календарь встреч", "Контроль SLA ответа"],
         "Раннее годовое продление со скидкой 5%.", 5),
        ("FlowCRM", "FLOWCRM_PRO", "Профессиональный", "Учебный тариф CRM до 200 сотрудников и до 15 000 сделок/мес с автоматизацией и 1С.",
         21900, 219000, 200, 15000, ["Безлимит воронок", "Скоринг лидов", "Интеграция с 1С и FlowDocs", "Гибкие роли доступа", "Приоритетная поддержка"],
         "Скидка до 10% при годовом продлении или пакете продуктов.", 10),
        ("FlowCRM", "FLOWCRM_CORP", "Корпоративный", "Учебный корпоративный тариф CRM до 5 000 сотрудников и до 100 000 сделок/мес.",
         54000, 540000, 5000, 100000, ["Всё из Профессиональный", "Мультифилиальность", "SSO и аудит безопасности", "Выделенный менеджер", "SLA 99.9% 24/7"],
         "Скидка до 15% при годовом корпоративном продлении.", 15),

        # FlowReports (operations = обновлений витрин и отчётов в мес)
        ("FlowReports", "FLOWREPORTS_START", "Старт", "Учебный базовый BI-тариф до 10 пользователей и до 300 обновлений отчётов/мес.",
         3900, 39000, 10, 300, ["До 10 дашбордов", "Загрузка CSV/Excel", "Базовые графики", "Поддержка по email"],
         "Продление по базовой цене, скидка 0%.", 0),
        ("FlowReports", "FLOWREPORTS_BUSINESS", "Бизнес", "Учебный BI-тариф до 50 пользователей и до 2 000 обновлений/мес с PostgreSQL и Telegram.",
         9900, 99000, 50, 2000, ["Коннекторы PostgreSQL / REST API", "SQL-редактор", "Рассылка отчётов в Telegram", "До 50 дашбордов"],
         "Раннее годовое продление со скидкой 5%.", 5),
        ("FlowReports", "FLOWREPORTS_PRO", "Профессиональный", "Учебный BI-тариф до 200 пользователей и до 10 000 обновлений/мес с когортным анализом.",
         24900, 249000, 200, 10000, ["Безлимит дашбордов", "Когортный анализ и P95", "Интеграция с 1С и FlowCRM", "Ролевой доступ", "Приоритетная поддержка"],
         "Скидка до 10% при годовом продлении.", 10),
        ("FlowReports", "FLOWREPORTS_CORP", "Корпоративный", "Учебный корпоративный BI-тариф до 5 000 пользователей и до 50 000 обновлений/мес.",
         59000, 590000, 5000, 50000, ["Выделенный BI-кластер", "SSO / Row-Level Security", "SLA 99.9% 24/7", "Выделенный аналитик внедрения"],
         "Скидка до 15% при годовом контракте.", 15),

        # FlowLogistics (operations = рейсов/перевозок в мес)
        ("FlowLogistics", "FLOWLOGISTICS_START", "Старт", "Учебный базовый тариф логистики до 10 сотрудников и до 300 рейсов/мес.",
         4900, 49000, 10, 300, ["Реестр заявок и рейсов", "Учёт водителей и ТС", "Статусы доставки", "Экспорт Excel"],
         "Продление по базовой цене, скидка 0%.", 0),
        ("FlowLogistics", "FLOWLOGISTICS_BUSINESS", "Бизнес", "Учебный тариф логистики до 50 сотрудников и до 2 000 рейсов/мес с API и контролем простоев.",
         12900, 129000, 50, 2000, ["Всё из Старт", "Контроль простоев и SLA", "REST API и Webhooks", "Уведомления в Telegram", "Сверка ставок"],
         "Раннее годовое продление со скидкой 5%.", 5),
        ("FlowLogistics", "FLOWLOGISTICS_PRO", "Профессиональный", "Учебный тариф логистики до 200 сотрудников и до 10 000 рейсов/мес с 1С и ЭТрН (FlowDocs).",
         29900, 299000, 200, 10000, ["Всё из Бизнес", "Интеграция с 1С", "Связка с FlowDocs (ЭТрН)", "Аналитика маршрутов", "Приоритетная поддержка"],
         "Скидка до 10% при годовом продлении или связке с FlowDocs.", 10),
        ("FlowLogistics", "FLOWLOGISTICS_CORP", "Корпоративный", "Учебный корпоративный тариф логистики до 5 000 сотрудников и до 50 000 рейсов/мес.",
         69000, 690000, 5000, 50000, ["Всё из Профессиональный", "Мультисклад и филиалы", "SSO / аудит", "SLA 99.9% 24/7", "Выделенная команда внедрения"],
         "Скидка до 15% при годовом корпоративном продлении.", 15),
    ]
    for p_code, t_code, t_name, desc, pm, py, max_emp, max_ops, feats, r_rules, max_disc in tariff_specs:
        stmts.append(
            f"INSERT INTO flowdesk.tariffs (product_id, code, name, description, price_monthly, price_yearly, currency, "
            f"billing_period, max_employees, max_operations, features, renewal_rules, max_discount_pct, valid_from, valid_to, is_active, is_demo_pricing) "
            f"VALUES ((SELECT id FROM flowdesk.products WHERE code = {sql_str(p_code)}), {sql_str(t_code)}, {sql_str(t_name)}, "
            f"{sql_str(desc)}, {pm}, {py}, 'RUB', 'month', {max_emp}, {max_ops}, {sql_json(feats)}, {sql_str(r_rules)}, "
            f"{max_disc}, DATE '2026-01-01', DATE '2027-12-31', TRUE, TRUE) "
            f"ON CONFLICT (code) DO NOTHING;"
        )

    # 4. 55 Synthetic Customers (CUST-0001 .. CUST-0055)
    company_prefixes = [
        "СеверЛогистика", "ВекторТрейд", "АльфаСнаб", "ГрандПоставка", "УралТранс",
        "БалтКарго", "СибирьОпт", "ВостокФрахт", "ТехноПартнёр", "МегаСклад",
        "ПрогрессСбыт", "ПромСервис", "РегионДистрибуция", "СмартРитейл", "АгроПоток",
        "СтройЛогист", "ФармаТрек", "ЭнергоКомплект", "АвтоЛиния", "МеталлБаза",
        "ПакетПлюс", "ОфисЭкспресс", "ФинКонсалтинг", "МедиаГрупп", "ФрешФуд",
        "НордТранзит", "ЮгЭкспресс", "ЗападСнаб", "ЦентрГруз", "ДельтаТрейд",
        "ОмегаСервис", "КапиталОпт", "ИмпульсТех", "ОрбитаЛогист", "СфераСбыт",
        "АтлантКарго", "РубинТрейд", "КварцПром", "НеваТранс", "КамаСнаб",
        "ВолгаОпт", "ДонФрахт", "АмурЛогистика", "ЕнисейГруз", "ОбьТрейд",
        "ТайгаПром", "СтепьАгро", "ГоризонтТех", "МодульСтрой", "ЛидерСбыт",
        "ПрайдЛогистик", "АспектКонсалт", "МатрицаИТ", "ФокусРитейл", "ГлобусКарго"
    ]
    first_names = ["Иван", "Анна", "Павел", "Елена", "Николай", "Татьяна", "Андрей", "Светлана", "Максим", "Юлия", "Роман"]
    last_names = ["Петров", "Смирнова", "Козлов", "Новикова", "Фёдоров", "Морозова", "Волков", "Лебедева", "Семёнов", "Егорова", "Васильев"]
    industries = ["Транспорт и логистика", "Оптовая торговля", "Производство", "Ритейл", "Строительство", "Дистрибуция", "ИТ и услуги"]
    sizes_and_emps = [
        ("micro", 7), ("small", 25), ("small", 42), ("medium", 95), ("medium", 160), ("enterprise", 420)
    ]
    timezones = ["Europe/Moscow", "Europe/Moscow", "Europe/Moscow", "Asia/Yekaterinburg", "Asia/Novosibirsk", "Europe/Samara"]

    for i, cname in enumerate(company_prefixes, start=1):
        ext_code = f"CUST-{i:04d}"
        contact = f"{first_names[(i - 1) % len(first_names)]} {last_names[(i * 3) % len(last_names)]}"
        email = f"client{i:02d}@flowdesk-demo.example"
        phone = f"+7-900-000-{1000 + i:04d}"
        csize, base_emp = sizes_and_emps[(i - 1) % len(sizes_and_emps)]
        emp_count = base_emp + (i % 7)
        industry = industries[(i - 1) % len(industries)]
        tz = timezones[(i - 1) % len(timezones)]
        stmts.append(
            f"INSERT INTO flowdesk.customers (external_code, company_name, contact_name, email, phone, company_size, employees_count, industry, timezone, is_synthetic) "
            f"VALUES ({sql_str(ext_code)}, {sql_str('ООО ' + cname)}, {sql_str(contact)}, {sql_str(email)}, {sql_str(phone)}, "
            f"{sql_str(csize)}, {emp_count}, {sql_str(industry)}, {sql_str(tz)}, TRUE) "
            f"ON CONFLICT (external_code) DO NOTHING;"
        )

    # 5. 32 Subscriptions (14 active, 10 expiring_soon, 8 expired) — idempotent via check on customer+tariff
    today = datetime.date(2026, 12, 26)
    sub_plan = [
        # (cust_idx, product_code, tariff_code, status, days_offset_end, period, disc)
        # Active (> 30 days left)
        (1, "FlowDocs", "FLOWDOCS_BUSINESS", "active", 145, "year", 5),
        (2, "FlowCRM", "FLOWCRM_PRO", "active", 210, "year", 10),
        (3, "FlowReports", "FLOWREPORTS_BUSINESS", "active", 95, "year", 5),
        (4, "FlowLogistics", "FLOWLOGISTICS_PRO", "active", 180, "year", 10),
        (5, "FlowDocs", "FLOWDOCS_START", "active", 60, "month", 0),
        (6, "FlowCRM", "FLOWCRM_CORP", "active", 300, "year", 15),
        (7, "FlowReports", "FLOWREPORTS_PRO", "active", 120, "year", 5),
        (8, "FlowLogistics", "FLOWLOGISTICS_BUSINESS", "active", 88, "year", 5),
        (9, "FlowDocs", "FLOWDOCS_PRO", "active", 240, "year", 10),
        (10, "FlowCRM", "FLOWCRM_BUSINESS", "active", 75, "year", 5),
        (11, "FlowReports", "FLOWREPORTS_START", "active", 45, "month", 0),
        (12, "FlowLogistics", "FLOWLOGISTICS_CORP", "active", 330, "year", 15),
        (13, "FlowDocs", "FLOWDOCS_CORP", "active", 280, "year", 12),
        (14, "FlowCRM", "FLOWCRM_START", "active", 50, "month", 0),
        # Expiring soon (3..14 days left) — ideal for Renewal Agent demo!
        (15, "FlowDocs", "FLOWDOCS_BUSINESS", "expiring_soon", 5, "year", 5),
        (16, "FlowCRM", "FLOWCRM_BUSINESS", "expiring_soon", 7, "year", 5),
        (17, "FlowReports", "FLOWREPORTS_PRO", "expiring_soon", 10, "year", 5),
        (18, "FlowLogistics", "FLOWLOGISTICS_PRO", "expiring_soon", 3, "year", 10),
        (19, "FlowDocs", "FLOWDOCS_START", "expiring_soon", 6, "month", 0),
        (20, "FlowCRM", "FLOWCRM_PRO", "expiring_soon", 12, "year", 5),
        (21, "FlowLogistics", "FLOWLOGISTICS_BUSINESS", "expiring_soon", 9, "year", 5),
        (22, "FlowDocs", "FLOWDOCS_PRO", "expiring_soon", 4, "year", 5),
        (23, "FlowReports", "FLOWREPORTS_BUSINESS", "expiring_soon", 11, "year", 5),
        (24, "FlowCRM", "FLOWCRM_CORP", "expiring_soon", 14, "year", 10),
        # Expired (-5..-40 days ago)
        (25, "FlowDocs", "FLOWDOCS_BUSINESS", "expired", -7, "year", 0),
        (26, "FlowCRM", "FLOWCRM_START", "expired", -15, "month", 0),
        (27, "FlowReports", "FLOWREPORTS_BUSINESS", "expired", -22, "year", 0),
        (28, "FlowLogistics", "FLOWLOGISTICS_START", "expired", -5, "month", 0),
        (29, "FlowDocs", "FLOWDOCS_PRO", "expired", -30, "year", 0),
        (30, "FlowCRM", "FLOWCRM_PRO", "expired", -12, "year", 0),
        (31, "FlowLogistics", "FLOWLOGISTICS_PRO", "expired", -19, "year", 0),
        (32, "FlowReports", "FLOWREPORTS_PRO", "expired", -40, "year", 0),
    ]
    for c_idx, p_code, t_code, status, offset_days, period, disc in sub_plan:
        ext_code = f"CUST-{c_idx:04d}"
        end_d = today + datetime.timedelta(days=offset_days)
        start_d = end_d - datetime.timedelta(days=365 if period == "year" else 30)
        stmts.append(
            f"INSERT INTO flowdesk.subscriptions (customer_id, product_id, tariff_id, status, start_date, end_date, auto_renew, billing_period, current_price, discount_pct, notes) "
            f"SELECT c.id, p.id, t.id, {sql_str(status)}, DATE {sql_str(start_d.isoformat())}, DATE {sql_str(end_d.isoformat())}, "
            f"{sql_str(status == 'active')}, {sql_str(period)}, "
            f"CASE WHEN {sql_str(period)} = 'year' THEN t.price_yearly ELSE t.price_monthly END, {disc}, "
            f"{sql_str('Синтетическая тестовая подписка (' + status + ')')} "
            f"FROM flowdesk.customers c "
            f"JOIN flowdesk.products p ON p.code = {sql_str(p_code)} "
            f"JOIN flowdesk.tariffs t ON t.code = {sql_str(t_code)} "
            f"WHERE c.external_code = {sql_str(ext_code)} "
            f"AND NOT EXISTS (SELECT 1 FROM flowdesk.subscriptions s WHERE s.customer_id = c.id AND s.tariff_id = t.id);"
        )

    # 6. 72 Meeting Slots across next 12 business days (starting 2026-12-28)
    base_day = datetime.date(2026, 12, 28)
    slot_hours = [10, 12, 14, 16]  # Europe/Moscow (+03:00)
    mgr_emails = [m[1] for m in managers]
    days_added = 0
    day_cursor = base_day
    slot_counter = 0
    while days_added < 12:
        if day_cursor.weekday() < 5:  # Mon-Fri
            for idx_h, hr in enumerate(slot_hours):
                m_email = mgr_emails[(days_added + idx_h) % len(mgr_emails)]
                start_iso = f"{day_cursor.isoformat()}T{hr:02d}:00:00+03:00"
                end_iso = f"{day_cursor.isoformat()}T{hr:02d}:30:00+03:00"
                slot_counter += 1
                is_prebooked = (slot_counter <= 6)  # First 6 slots pre-booked for double-booking tests!
                stmts.append(
                    f"INSERT INTO flowdesk.meeting_slots (manager_id, slot_start, slot_end, timezone, is_booked) "
                    f"SELECT id, TIMESTAMPTZ {sql_str(start_iso)}, TIMESTAMPTZ {sql_str(end_iso)}, 'Europe/Moscow', {sql_str(is_prebooked)} "
                    f"FROM flowdesk.managers WHERE email = {sql_str(m_email)} "
                    f"ON CONFLICT (manager_id, slot_start) DO NOTHING;"
                )
            days_added += 1
        day_cursor += datetime.timedelta(days=1)

    # Create 6 matching pre-booked meetings for the 6 pre-booked slots
    stmts.append("""
        WITH booked_slots AS (
            SELECT id, manager_id, slot_start, slot_end, ROW_NUMBER() OVER (ORDER BY id) AS rn
            FROM flowdesk.meeting_slots
            WHERE is_booked = TRUE
        )
        INSERT INTO flowdesk.meetings (idempotency_key, customer_id, manager_id, slot_id, topic, scheduled_start, scheduled_end, client_timezone, status)
        SELECT
            'seed-meeting-' || bs.id,
            c.id,
            bs.manager_id,
            bs.id,
            'Демонстрация продуктов FlowDesk (синтетическая бронь)',
            bs.slot_start,
            bs.slot_end,
            'Europe/Moscow',
            'scheduled'
        FROM booked_slots bs
        JOIN flowdesk.customers c ON c.external_code = 'CUST-' || LPAD(bs.rn::text, 4, '0')
        ON CONFLICT (idempotency_key) DO NOTHING;
    """)

    # 7. Knowledge Base (20 markdown files -> knowledge_documents + knowledge_chunks)
    kb_files = sorted(glob.glob(os.path.join(ROOT, "knowledge-base", "kb-*.md")))
    for path in kb_files:
        fname = os.path.basename(path)
        parts = fname[:-3].split("-")
        doc_code = f"KB-{parts[1]}"
        category = parts[2]
        prod_map = {"flowdocs": "FlowDocs", "flowcrm": "FlowCRM", "flowreports": "FlowReports", "flowlogistics": "FlowLogistics"}
        product_code = prod_map.get(parts[3], None) if len(parts) > 3 else None
        content = open(path, encoding="utf-8").read().strip()
        title_line = content.splitlines()[0].lstrip("#").strip() if content else doc_code
        rel_path = f"knowledge-base/{fname}"
        stmts.append(
            f"INSERT INTO flowdesk.knowledge_documents (doc_code, title, category, product_code, source_path, version, content, metadata, is_active) "
            f"VALUES ({sql_str(doc_code)}, {sql_str(title_line)}, {sql_str(category)}, {sql_str(product_code)}, {sql_str(rel_path)}, '1.0', "
            f"{sql_str(content)}, {sql_json({'source': rel_path, 'category': category, 'product': product_code})}, TRUE) "
            f"ON CONFLICT (doc_code) DO UPDATE SET title = EXCLUDED.title, content = EXCLUDED.content, updated_at = NOW();"
        )
        for ch in chunk_markdown(doc_code, title_line, content):
            stmts.append(
                f"INSERT INTO flowdesk.knowledge_chunks (document_id, chunk_index, chunk_title, chunk_text, token_estimate, metadata) "
                f"SELECT id, {ch['chunk_index']}, {sql_str(ch['chunk_title'])}, {sql_str(ch['chunk_text'])}, {ch['token_estimate']}, {sql_json(ch['metadata'])} "
                f"FROM flowdesk.knowledge_documents WHERE doc_code = {sql_str(doc_code)} "
                f"ON CONFLICT (document_id, chunk_index) DO UPDATE SET chunk_title = EXCLUDED.chunk_title, chunk_text = EXCLUDED.chunk_text;"
            )

    # 8. Prompt versions loaded directly from prompts/*.md
    prompt_specs = [
        ("router_agent", "v1.0", "01_router_agent_v1.md", "Baseline router prompt (control for A/B comparison)", False),
        ("router_agent", "v2.0", "01_router_agent_v2.md", "Improved router prompt with entity extraction, context continuity, and injection defense", True),
        ("qualification_agent", "v1.0", "02_qualification_agent_v1.md", "Initial B2B qualification prompt without repeated questions", True),
        ("sales_agent", "v1.0", "03_sales_agent_v1.md", "DB-grounded tariff recommendation and objection handling prompt", True),
        ("renewal_agent", "v1.0", "04_renewal_agent_v1.md", "Deterministic renewal quote presentation prompt", True),
        ("knowledge_agent", "v1.0", "05_knowledge_agent_v1.md", "Strict RAG consultation prompt with mandatory source citation", True),
        ("meeting_agent", "v1.0", "06_meeting_agent_v1.md", "Timezone-aware meeting booking/reschedule/cancel prompt", True),
        ("handoff_agent", "v1.0", "07_handoff_agent_v1.md", "Manager handoff summary and empathetic client reply prompt", True),
        ("quality_control", "v1.0", "08_quality_control_v1.md", "Deterministic + LLM quality verification ruleset", True),
    ]
    for agent_name, ver, fname, notes, is_act in prompt_specs:
        ptxt = open(os.path.join(ROOT, "prompts", fname), encoding="utf-8").read().strip()
        stmts.append(
            f"INSERT INTO flowdesk.prompt_versions (agent_name, version, system_prompt, change_notes, is_active) "
            f"VALUES ({sql_str(agent_name)}, {sql_str(ver)}, {sql_str(ptxt)}, {sql_str(notes)}, {sql_str(is_act)}) "
            f"ON CONFLICT (agent_name, version) DO UPDATE SET system_prompt = EXCLUDED.system_prompt, is_active = EXCLUDED.is_active;"
        )

    # 9. Synthetic baseline funnel/logs for Redash (explicitly tagged data_source='synthetic_seed')
    seed_logs = [
        ("seed-req-001", "01_main_orchestrator", "router_agent", "new_sale", "FlowDocs", "llama-3.3-70b-versatile", "v2.0", 1420, "success", None, 410, None),
        ("seed-req-002", "04_sales_agent", "sales_agent", "pricing", "FlowCRM", "llama-3.3-70b-versatile", "v1.0", 2180, "success", None, 620, None),
        ("seed-req-003", "05_renewal_agent", "renewal_agent", "renewal", "FlowLogistics", "deterministic", "v1.0", 310, "success", None, 0, None),
        ("seed-req-004", "06_knowledge_agent", "knowledge_agent", "consultation", "FlowReports", "llama-3.3-70b-versatile", "v1.0", 1950, "success", None, 580, None),
        ("seed-req-005", "07_meeting_agent", "meeting_agent", "meeting", "FlowDocs", "llama-3.3-70b-versatile", "v1.0", 1640, "success", None, 490, None),
        ("seed-req-006", "08_handoff_agent", "handoff_agent", "complaint", "FlowCRM", "deterministic", "v1.0", 240, "handoff", None, 0, "complaint"),
        ("seed-req-007", "08_handoff_agent", "handoff_agent", "human_request", "FlowDocs", "deterministic", "v1.0", 190, "handoff", None, 0, "human_request"),
        ("seed-req-008", "02_router_agent", "router_agent", "pricing", "FlowLogistics", "llama-3.3-70b-versatile", "v1.0", 1850, "success", None, 440, None),
        ("seed-req-009", "04_sales_agent", "sales_agent", "new_sale", "FlowDocs", "llama-3.3-70b-versatile", "v1.0", 2640, "success", None, 710, None),
        ("seed-req-010", "01_main_orchestrator", "router_agent", "technical_support", "FlowReports", "deterministic", "v2.0", 280, "handoff", None, 0, "technical_support"),
    ]
    for idx, (req_id, wf, ag, intent, prod, mdl, pver, dur, st, err, tok, h_reason) in enumerate(seed_logs, start=1):
        stmts.append(
            f"INSERT INTO flowdesk.agent_logs (request_id, workflow_name, agent_name, intent, product_code, model, prompt_version, "
            f"started_at, finished_at, duration_ms, status, error_type, tokens_used, handoff_reason, data_source) "
            f"SELECT {sql_str(req_id)}, {sql_str(wf)}, {sql_str(ag)}, {sql_str(intent)}, {sql_str(prod)}, {sql_str(mdl)}, {sql_str(pver)}, "
            f"NOW() - INTERVAL '{idx * 3} hours', NOW() - INTERVAL '{idx * 3} hours' + INTERVAL '{dur} milliseconds', {dur}, "
            f"{sql_str(st)}, {sql_str(err)}, {tok}, {sql_str(h_reason)}, 'synthetic_seed' "
            f"WHERE NOT EXISTS (SELECT 1 FROM flowdesk.agent_logs WHERE request_id = {sql_str(req_id)});"
        )

    # Seed baseline synthetic leads across funnel stages
    seed_leads = [
        ("seed-lead-01", "CUST-0001", "FlowDocs", "FLOWDOCS_BUSINESS", "qualified", "small", 32, 1800, "в этом месяце", "Переход на ЭДО с 1С", 82, 7900),
        ("seed-lead-02", "CUST-0002", "FlowCRM", "FLOWCRM_PRO", "proposal_sent", "medium", 85, 6000, "через 2 недели", "Автоматизация отдела продаж", 88, 21900),
        ("seed-lead-03", "CUST-0003", "FlowReports", "FLOWREPORTS_BUSINESS", "meeting_scheduled", "small", 40, 1200, "с января", "BI-отчётность для директора", 90, 9900),
        ("seed-lead-04", "CUST-0004", "FlowLogistics", "FLOWLOGISTICS_PRO", "qualified", "medium", 120, 4500, "в Q1", "Учёт рейсов и ЭТрН", 85, 29900),
        ("seed-lead-05", "CUST-0005", "FlowDocs", "FLOWDOCS_START", "new", "micro", 8, 350, "тестируем", "Базовый ЭДО для 8 человек", 55, 2900),
        ("seed-lead-06", "CUST-0006", "FlowCRM", "FLOWCRM_CORP", "handoff", "enterprise", 450, 40000, "в Q1", "Корпоративное внедрение CRM", 95, 54000),
    ]
    for ikey, cust, p_code, t_code, stage, csize, emp, ops, tl, summ, score, mrr in seed_leads:
        stmts.append(
            f"INSERT INTO flowdesk.leads (idempotency_key, customer_id, product_id, recommended_tariff_id, stage, company_size, "
            f"employees_count, monthly_operations, timeline, need_summary, qualification_score, estimated_mrr, source) "
            f"SELECT {sql_str(ikey)}, c.id, p.id, t.id, {sql_str(stage)}, {sql_str(csize)}, {emp}, {ops}, {sql_str(tl)}, {sql_str(summ)}, {score}, {mrr}, 'synthetic_seed' "
            f"FROM flowdesk.customers c JOIN flowdesk.products p ON p.code = {sql_str(p_code)} JOIN flowdesk.tariffs t ON t.code = {sql_str(t_code)} "
            f"WHERE c.external_code = {sql_str(cust)} ON CONFLICT (idempotency_key) DO NOTHING;"
        )

    return stmts


def neon_sql(query: str):
    u = os.environ["NEON_OWNER_USER"]
    p = urllib.parse.quote(os.environ["NEON_OWNER_PASSWORD"], safe="")
    h = os.environ["NEON_HOST_DIRECT"]
    db = os.environ["NEON_DB"]
    r = requests.post(
        f"https://{h}/sql",
        headers={
            "Neon-Connection-String": f"postgresql://{u}:{p}@{h}/{db}?sslmode=require",
            "Content-Type": "application/json",
        },
        json={"query": query},
        timeout=30,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Neon SQL HTTP {r.status_code}: {r.text[:300]}\nQuery: {query[:180]}")
    return r.json()


def run_local(stmts):
    u = os.environ["LOCAL_PG_ADMIN_USER"]
    p = urllib.parse.quote(os.environ["LOCAL_PG_ADMIN_PASSWORD"], safe="")
    db = os.environ["LOCAL_PG_DB"]
    with psycopg.connect(f"postgresql://{u}:{p}@127.0.0.1:5433/{db}", autocommit=True) as conn:
        with conn.cursor() as cur:
            for s in stmts:
                cur.execute(s)
            cur.execute("""
                SELECT
                  (SELECT count(*) FROM flowdesk.managers) AS managers,
                  (SELECT count(*) FROM flowdesk.products) AS products,
                  (SELECT count(*) FROM flowdesk.tariffs) AS tariffs,
                  (SELECT count(*) FROM flowdesk.customers) AS customers,
                  (SELECT count(*) FROM flowdesk.subscriptions) AS subscriptions,
                  (SELECT count(*) FROM flowdesk.meeting_slots) AS slots,
                  (SELECT count(*) FROM flowdesk.meetings) AS meetings,
                  (SELECT count(*) FROM flowdesk.knowledge_documents) AS kb_docs,
                  (SELECT count(*) FROM flowdesk.knowledge_chunks) AS kb_chunks,
                  (SELECT count(*) FROM flowdesk.prompt_versions) AS prompts,
                  (SELECT count(*) FROM flowdesk.leads) AS leads
            """)
            print("[LOCAL PG18] Seeded counts:", dict(zip([d.name for d in cur.description], cur.fetchone())))


def run_neon(stmts):
    # Batch via Neon transaction API? /sql executes single statements; wrap small batches in DO/BEGIN or run sequentially
    for s in stmts:
        neon_sql(s)
    res = neon_sql("""
        SELECT
          (SELECT count(*) FROM flowdesk.managers) AS managers,
          (SELECT count(*) FROM flowdesk.products) AS products,
          (SELECT count(*) FROM flowdesk.tariffs) AS tariffs,
          (SELECT count(*) FROM flowdesk.customers) AS customers,
          (SELECT count(*) FROM flowdesk.subscriptions) AS subscriptions,
          (SELECT count(*) FROM flowdesk.meeting_slots) AS slots,
          (SELECT count(*) FROM flowdesk.meetings) AS meetings,
          (SELECT count(*) FROM flowdesk.knowledge_documents) AS kb_docs,
          (SELECT count(*) FROM flowdesk.knowledge_chunks) AS kb_chunks,
          (SELECT count(*) FROM flowdesk.prompt_versions) AS prompts,
          (SELECT count(*) FROM flowdesk.leads) AS leads
    """)
    print("[NEON  PG18] Seeded counts:", res.get("rows", [{}])[0])


def main():
    stmts = build_seed_statements()
    # Export transparent SQL seed file (zero secrets!)
    out_sql = os.path.join(ROOT, "database", "seeds", "001_seed_synthetic_data.sql")
    with open(out_sql, "w", encoding="utf-8", newline="\n") as f:
        f.write("-- Auto-generated synthetic seed data for FlowDesk AI Sales Assistant (100% fictional)\n\n")
        f.write("\n".join(stmts) + "\n")
    print(f"Exported {len(stmts)} idempotent SQL seed statements to {out_sql}")

    targets = sys.argv[1:] or ["local", "neon"]
    if "local" in targets:
        run_local(stmts)
    if "neon" in targets:
        run_neon(stmts)


if __name__ == "__main__":
    main()
