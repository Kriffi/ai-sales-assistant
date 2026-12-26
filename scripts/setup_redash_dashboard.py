"""
Sets up the isolated local Redash instance (http://localhost:5010) for FlowDesk AI Sales Assistant:
  1) Initializes admin user (if first boot) from .env
  2) Connects Data Source 'FlowDesk PostgreSQL (Read-Only)' using least-privilege role flowdesk_readonly
  3) Creates all 18 analytics queries + visualizations (Counters, Bar, Pie, Table)
  4) Creates and publishes dashboard 'FlowDesk — AI Sales Analytics'
  5) Exports clean dashboard metadata to analytics/redash/dashboard_flowdesk_ai_sales.json (zero secrets)
"""
import json
import os
import time
import requests
from dotenv import load_dotenv

ROOT = r"C:\jun-go\ai-sales-assistant"
load_dotenv(os.path.join(ROOT, ".env"))

REDASH_BASE = "http://localhost:5010"
EMAIL = os.environ["N8N_OWNER_EMAIL"]
PASSWORD = os.environ["N8N_OWNER_PASSWORD"]

QUERIES = [
    ("01. Общее количество обращений", "COUNTER", None, None,
     "SELECT COUNT(DISTINCT request_id) AS total_requests FROM flowdesk.v_analytics_requests WHERE workflow_name = '01_main_orchestrator' OR data_source = 'synthetic_seed';"),
    ("02. Уникальные клиенты и диалоги", "TABLE", None, None,
     "SELECT COUNT(DISTINCT customer_id) AS unique_customers, COUNT(DISTINCT id) AS total_conversations FROM flowdesk.conversations;"),
    ("03. Созданные лиды по источникам", "CHART_BAR", "source", ["leads_created"],
     "SELECT source, COUNT(*) AS leads_created, COALESCE(SUM(estimated_mrr), 0) AS estimated_mrr_rub FROM flowdesk.leads GROUP BY source ORDER BY leads_created DESC;"),
    ("04. Квалифицированные лиды", "TABLE", None, None,
     "SELECT COUNT(*) FILTER (WHERE stage IN ('qualified','proposal_sent','meeting_scheduled','won') OR qualification_score >= 70) AS qualified_leads, COUNT(*) AS total_leads, ROUND(100.0 * COUNT(*) FILTER (WHERE stage IN ('qualified','proposal_sent','meeting_scheduled','won') OR qualification_score >= 70) / NULLIF(COUNT(*), 0), 1) AS qualification_rate_pct FROM flowdesk.leads;"),
    ("05. Назначенные встречи по статусам", "CHART_PIE", "status", ["meetings_count"],
     "SELECT status, COUNT(*) AS meetings_count FROM flowdesk.meetings GROUP BY status ORDER BY meetings_count DESC;"),
    ("06. Распределение обращений по намерениям", "CHART_BAR", "intent", ["requests_count"],
     "SELECT intent, COUNT(*) AS requests_count FROM flowdesk.v_analytics_requests WHERE agent_name IN ('router_agent', 'main_orchestrator') GROUP BY intent ORDER BY requests_count DESC;"),
    ("07. Среднее время ответа по агентам (мс)", "CHART_BAR", "agent_name", ["avg_duration_ms"],
     "SELECT agent_name, COUNT(*) AS executions, ROUND(AVG(duration_ms), 1) AS avg_duration_ms FROM flowdesk.v_analytics_requests GROUP BY agent_name ORDER BY avg_duration_ms DESC;"),
    ("08–10. SLA времени ответа: Avg, Median (P50), P95 и доля <= 30с", "TABLE", None, None,
     "SELECT data_source, COUNT(*) AS total_calls, ROUND(AVG(duration_ms), 1) AS avg_ms, ROUND(PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY duration_ms)::numeric, 1) AS median_p50_ms, ROUND(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY duration_ms)::numeric, 1) AS p95_ms, ROUND(100.0 * COUNT(*) FILTER (WHERE duration_ms <= 30000) / NULLIF(COUNT(*), 0), 2) AS under_30s_pct FROM flowdesk.v_analytics_requests GROUP BY data_source ORDER BY data_source;"),
    ("11. Количество ошибок по workflow", "TABLE", None, None,
     "SELECT COALESCE(workflow_name, 'none') AS workflow_name, COALESCE(error_type, 'none') AS error_type, COUNT(*) AS error_count FROM flowdesk.workflow_errors GROUP BY workflow_name, error_type ORDER BY error_count DESC;"),
    ("12. Процент успешных выполнений (Success Rate)", "TABLE", None, None,
     "SELECT data_source, COUNT(*) AS total_runs, COUNT(*) FILTER (WHERE status IN ('success','handoff')) AS ok_runs, COUNT(*) FILTER (WHERE status = 'fallback') AS fallback_runs, COUNT(*) FILTER (WHERE status IN ('error','timeout')) AS failed_runs, ROUND(100.0 * COUNT(*) FILTER (WHERE status IN ('success','handoff','fallback')) / NULLIF(COUNT(*), 0), 2) AS availability_pct FROM flowdesk.v_analytics_requests GROUP BY data_source;"),
    ("13. Доля передачи менеджеру (Handoff Reasons)", "CHART_BAR", "handoff_reason", ["tickets_count"],
     "SELECT COALESCE(reason, 'unspecified') AS handoff_reason, priority, COUNT(*) AS tickets_count FROM flowdesk.handoff_requests GROUP BY reason, priority ORDER BY tickets_count DESC;"),
    ("14. Воронка продаж FlowDesk", "CHART_BAR", "stage", ["leads_count"],
     "WITH stage_order(stage, ord) AS (VALUES ('new',1),('qualifying',2),('qualified',3),('proposal_sent',4),('meeting_scheduled',5),('handoff',6),('won',7),('lost',8)) SELECT so.stage, COUNT(l.id) AS leads_count, COALESCE(SUM(l.estimated_mrr),0) AS pipeline_mrr_rub FROM stage_order so LEFT JOIN flowdesk.leads l ON l.stage = so.stage GROUP BY so.ord, so.stage ORDER BY so.ord;"),
    ("15. Конверсия лидов во встречи", "TABLE", None, None,
     "SELECT (SELECT COUNT(*) FROM flowdesk.conversations) AS total_conversations, (SELECT COUNT(*) FROM flowdesk.leads) AS total_leads, (SELECT COUNT(*) FROM flowdesk.meetings WHERE status IN ('scheduled','rescheduled','completed')) AS active_meetings, ROUND(100.0 * (SELECT COUNT(*) FROM flowdesk.meetings WHERE status IN ('scheduled','rescheduled','completed')) / NULLIF((SELECT COUNT(*) FROM flowdesk.leads), 0), 1) AS lead_to_meeting_conv_pct;"),
    ("16. Точность классификации и прогон тестов (55 сценариев)", "TABLE", None, None,
     "SELECT tr.execution_mode, tr.prompt_version, tr.model, COUNT(*) AS tested_cases, COUNT(*) FILTER (WHERE tr.actual_intent = tc.expected_intent) AS intent_correct, ROUND(100.0 * COUNT(*) FILTER (WHERE tr.actual_intent = tc.expected_intent) / NULLIF(COUNT(*), 0), 2) AS intent_accuracy_pct, COUNT(*) FILTER (WHERE tr.status = 'PASS') AS pass_count, ROUND(100.0 * COUNT(*) FILTER (WHERE tr.status = 'PASS') / NULLIF(COUNT(*), 0), 2) AS pass_rate_pct FROM flowdesk.test_results tr JOIN flowdesk.test_cases tc ON tc.id = tr.test_case_id GROUP BY tr.execution_mode, tr.prompt_version, tr.model ORDER BY tr.execution_mode, tr.prompt_version;"),
    ("17. Расход токенов по агентам и моделям", "TABLE", None, None,
     "SELECT agent_name, model, data_source, COUNT(*) AS calls, SUM(tokens_used) AS total_tokens, ROUND(AVG(tokens_used), 1) AS avg_tokens_per_call FROM flowdesk.v_analytics_requests GROUP BY agent_name, model, data_source ORDER BY total_tokens DESC;"),
    ("18. Сравнение версий промтов (v1.0 vs v2.0)", "TABLE", None, None,
     "SELECT tr.prompt_version, tr.execution_mode, COUNT(*) AS cases_count, ROUND(100.0 * COUNT(*) FILTER (WHERE tr.actual_intent = tc.expected_intent) / NULLIF(COUNT(*), 0), 2) AS intent_accuracy_pct, ROUND(100.0 * COUNT(*) FILTER (WHERE tr.status = 'PASS') / NULLIF(COUNT(*), 0), 2) AS pass_rate_pct, ROUND(AVG(tr.duration_ms), 1) AS avg_latency_ms FROM flowdesk.test_results tr JOIN flowdesk.test_cases tc ON tc.id = tr.test_case_id GROUP BY tr.prompt_version, tr.execution_mode ORDER BY tr.prompt_version;"),
    ("Фильтруемая витрина обращений (Период / Продукт / Агент / Статус / Намерение)", "TABLE", None, None,
     "SELECT request_id, agent_name, intent, product_code, model, prompt_version, duration_ms, status, data_source, started_at FROM flowdesk.v_analytics_requests WHERE ('{{ data_source }}' = 'ALL' OR data_source = '{{ data_source }}') AND ('{{ product }}' = 'ALL' OR product_code = '{{ product }}') AND ('{{ intent }}' = 'ALL' OR intent = '{{ intent }}') AND ('{{ status }}' = 'ALL' OR status = '{{ status }}') ORDER BY started_at DESC LIMIT 100;"),
]


def setup_redash_admin(session: requests.Session):
    r = session.get(f"{REDASH_BASE}/setup", allow_redirects=False, timeout=10)
    if r.status_code == 200:
        # Submit initial setup form
        r_post = session.post(
            f"{REDASH_BASE}/setup",
            data={
                "name": "Egor FlowDesk",
                "email": EMAIL,
                "password": PASSWORD,
                "org_name": "FlowDesk Analytics",
            },
            allow_redirects=False,
            timeout=15,
        )
        print("Redash /setup POST HTTP:", r_post.status_code)
    # Login via /login
    r_login = session.post(
        f"{REDASH_BASE}/login",
        data={"email": EMAIL, "password": PASSWORD},
        allow_redirects=True,
        timeout=15,
    )
    print("Redash /login HTTP:", r_login.status_code, "| URL:", r_login.url)
    # Fetch API key via /api/users/1 using authenticated session cookie
    u1 = session.get(f"{REDASH_BASE}/api/users/1", timeout=10).json()
    api_key = u1.get("api_key")
    if not api_key:
        raise RuntimeError(f"Could not obtain Redash API key from /api/users/1: {str(u1)[:200]}")
    print("Redash authenticated OK (API key retrieved in memory, not printed).")
    return api_key


def wait_for_job(headers, job_id, timeout_sec=20):
    t0 = time.time()
    while time.time() - t0 < timeout_sec:
        j = requests.get(f"{REDASH_BASE}/api/jobs/{job_id}", headers=headers, timeout=10).json().get("job", {})
        if j.get("status") in (3, 4):
            return j
        time.sleep(0.4)
    return {}


def main():
    s = requests.Session()
    api_key = setup_redash_admin(s)
    H = {"Authorization": f"Key {api_key}", "Content-Type": "application/json"}

    # 1. Create or reuse FlowDesk Read-Only PostgreSQL Data Source
    ds_list = requests.get(f"{REDASH_BASE}/api/data_sources", headers=H, timeout=10).json()
    ds = next((d for d in ds_list if d.get("name") == "FlowDesk PostgreSQL (Read-Only)"), None)
    if not ds:
        r_ds = requests.post(
            f"{REDASH_BASE}/api/data_sources",
            headers=H,
            json={
                "name": "FlowDesk PostgreSQL (Read-Only)",
                "type": "pg",
                "options": {
                    "host": "postgres",
                    "port": 5432,
                    "dbname": os.environ["LOCAL_PG_DB"],
                    "user": os.environ["FLOWDESK_RO_USER"],
                    "password": os.environ["FLOWDESK_RO_PASSWORD"],
                    "sslmode": "prefer",
                },
            },
            timeout=15,
        )
        if r_ds.status_code not in (200, 201):
            raise RuntimeError(f"Create DataSource failed: {r_ds.status_code} {r_ds.text[:300]}")
        ds = r_ds.json()
    ds_id = ds["id"]
    r_test = requests.post(f"{REDASH_BASE}/api/data_sources/{ds_id}/test", headers=H, timeout=15).json()
    print(f"Redash DataSource id={ds_id} test -> {r_test}")

    # 2. Create/reuse Queries + Visualizations
    existing_qs = requests.get(f"{REDASH_BASE}/api/queries?page_size=100", headers=H, timeout=15).json().get("results", [])
    created_widgets = []

    for idx, (title, viz_kind, x_col, y_cols, sql_q) in enumerate(QUERIES):
        q = next((x for x in existing_qs if x.get("name") == title), None)
        options = {}
        if "{{" in sql_q:
            options["parameters"] = [
                {"name": "data_source", "title": "Источник данных", "type": "enum", "enumOptions": "ALL\nlive\nreal_test\nmock_test\nsynthetic_seed", "value": "ALL"},
                {"name": "product", "title": "Продукт", "type": "enum", "enumOptions": "ALL\nFlowDocs\nFlowCRM\nFlowReports\nFlowLogistics\nunspecified", "value": "ALL"},
                {"name": "intent", "title": "Намерение", "type": "enum", "enumOptions": "ALL\nnew_sale\npricing\nrenewal\nconsultation\nmeeting\ncomplaint\nhuman_request\ntechnical_support\nunknown", "value": "ALL"},
                {"name": "status", "title": "Статус", "type": "enum", "enumOptions": "ALL\nsuccess\nfallback\nhandoff\nerror\ntimeout", "value": "ALL"},
            ]
        if not q:
            r_q = requests.post(
                f"{REDASH_BASE}/api/queries",
                headers=H,
                json={"name": title, "data_source_id": ds_id, "query": sql_q, "options": options},
                timeout=15,
            )
            q = r_q.json()
            # Publish query
            requests.post(f"{REDASH_BASE}/api/queries/{q['id']}", headers=H, json={"is_draft": False}, timeout=10)
        qid = q["id"]

        # Execute query so results populate immediately
        param_vals = {p["name"]: p["value"] for p in options.get("parameters", [])}
        r_run = requests.post(f"{REDASH_BASE}/api/queries/{qid}/results", headers=H, json={"parameters": param_vals, "max_age": 0}, timeout=15).json()
        if "job" in r_run:
            wait_for_job(H, r_run["job"]["id"])

        q_detail = requests.get(f"{REDASH_BASE}/api/queries/{qid}", headers=H, timeout=10).json()
        vizs = q_detail.get("visualizations", [])
        chosen_viz_id = vizs[0]["id"] if vizs else None

        if viz_kind == "COUNTER" and not any(v.get("type") == "COUNTER" for v in vizs):
            rv = requests.post(
                f"{REDASH_BASE}/api/visualizations",
                headers=H,
                json={
                    "query_id": qid, "type": "COUNTER", "name": "Всего обращений",
                    "options": {"counterLabel": "Обращений", "counterColName": "total_requests", "rowNumber": 1},
                },
                timeout=10,
            ).json()
            chosen_viz_id = rv["id"]
        elif viz_kind in ("CHART_BAR", "CHART_PIE") and not any(v.get("type") == "CHART" for v in vizs):
            chart_type = "pie" if viz_kind == "CHART_PIE" else "column"
            col_map = {x_col: "x"}
            for yc in y_cols:
                col_map[yc] = "y"
            rv = requests.post(
                f"{REDASH_BASE}/api/visualizations",
                headers=H,
                json={
                    "query_id": qid, "type": "CHART", "name": title,
                    "options": {
                        "globalSeriesType": chart_type,
                        "columnMapping": col_map,
                        "legend": {"enabled": True},
                        "xAxis": {"type": "category"},
                        "yAxis": [{"type": "linear"}],
                    },
                },
                timeout=10,
            ).json()
            chosen_viz_id = rv["id"]
        elif viz_kind != "TABLE":
            for v in vizs:
                if v.get("type") in ("COUNTER", "CHART"):
                    chosen_viz_id = v["id"]
                    break

        created_widgets.append({"query_id": qid, "viz_id": chosen_viz_id, "title": title, "viz_kind": viz_kind})

    # 3. Create or reuse Dashboard 'FlowDesk — AI Sales Analytics'
    dashes = requests.get(f"{REDASH_BASE}/api/dashboards?page_size=50", headers=H, timeout=10).json().get("results", [])
    dash = next((d for d in dashes if d.get("name") == "FlowDesk — AI Sales Analytics"), None)
    if not dash:
        dash = requests.post(f"{REDASH_BASE}/api/dashboards", headers=H, json={"name": "FlowDesk — AI Sales Analytics"}, timeout=15).json()
    dash_id = dash["id"]
    dash_slug = dash["slug"]
    requests.post(f"{REDASH_BASE}/api/dashboards/{dash_id}", headers=H, json={"is_draft": False, "dashboard_filters_enabled": True}, timeout=10)

    # Refresh dashboard widgets if empty
    dash_detail = requests.get(f"{REDASH_BASE}/api/dashboards/{dash_id}", headers=H, timeout=10).json()
    if not dash_detail.get("widgets"):
        row_y = 0
        col_x = 0
        for w in created_widgets:
            width = 6 if w["viz_kind"] == "TABLE" else 3
            height = 7 if w["viz_kind"] != "COUNTER" else 4
            if col_x + width > 6:
                col_x = 0
                row_y += 7
            requests.post(
                f"{REDASH_BASE}/api/widgets",
                headers=H,
                json={
                    "dashboard_id": dash_id,
                    "visualization_id": w["viz_id"],
                    "width": 1,
                    "options": {"position": {"autoHeight": False, "sizeX": width, "sizeY": height, "col": col_x, "row": row_y}},
                    "text": "",
                },
                timeout=10,
            )
            col_x += width
            if col_x >= 6:
                col_x = 0
                row_y += height

    export_path = os.path.join(ROOT, "analytics", "redash", "dashboard_flowdesk_ai_sales.json")
    os.makedirs(os.path.dirname(export_path), exist_ok=True)
    with open(export_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(
            {
                "dashboard_name": "FlowDesk — AI Sales Analytics",
                "local_url": f"{REDASH_BASE}/dashboards/{dash_id}-{dash_slug}",
                "data_source": "FlowDesk PostgreSQL (Read-Only) [role: flowdesk_readonly]",
                "queries_count": len(created_widgets),
                "widgets": created_widgets,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"Redash Dashboard READY -> {REDASH_BASE}/dashboards/{dash_id}-{dash_slug} ({len(created_widgets)} widgets)")


if __name__ == "__main__":
    main()
