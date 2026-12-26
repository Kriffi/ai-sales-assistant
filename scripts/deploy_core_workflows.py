"""
Builds, deploys, activates, and exports the Core & Integration n8n 3.7.6 workflows:
  - workflows/main/00_demo_onboarding_routing.json   (Stages 3-5 learning workflow)
  - workflows/integrations/10_crm_rest_api.json      (Stage 12: all 9 Internal CRM REST API endpoints)
  - workflows/errors/11_error_handler_and_cleanup.json (Stage 23: Error Trigger + Schedule Maintenance)
  - workflows/integrations/12_kb_reindex_pipeline.json (Stage 18: Loop Over Items + Wait KB pipeline)

All exported JSON files have credential IDs replaced with placeholder names and zero secrets.
"""
import json
import os
import uuid
import requests
from dotenv import load_dotenv

ROOT = r"C:\jun-go\ai-sales-assistant"
load_dotenv(os.path.join(ROOT, ".env"))

N8N_BASE = "http://localhost:5678"
API_KEY = os.environ["N8N_LOCAL_API_KEY"]
PG_CRED_ID = os.environ["N8N_PG_CREDENTIAL_ID"]
PG_CRED = {"postgres": {"id": PG_CRED_ID, "name": "FlowDesk PostgreSQL"}}


def nid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"flowdesk.n8n.{seed}"))


def sticky(name: str, content: str, x: int, y: int, w: int = 380, h: int = 180, color: int = 4):
    return {
        "id": nid(f"sticky.{name}"),
        "name": name,
        "type": "n8n-nodes-base.stickyNote",
        "typeVersion": 1,
        "position": [x, y],
        "parameters": {"content": content, "height": h, "width": w, "color": color},
    }


def upsert_workflow(wf: dict, export_rel_path: str, activate: bool = True) -> str:
    headers = {"X-N8N-API-KEY": API_KEY, "Content-Type": "application/json"}
    existing = requests.get(f"{N8N_BASE}/api/v1/workflows?limit=100", headers=headers, timeout=15).json().get("data", [])
    match = next((w for w in existing if w.get("name") == wf["name"]), None)

    payload = {
        "name": wf["name"],
        "nodes": wf["nodes"],
        "connections": wf["connections"],
        "settings": wf.get("settings", {"executionOrder": "v1"}),
    }

    if match:
        wf_id = match["id"]
        r = requests.put(f"{N8N_BASE}/api/v1/workflows/{wf_id}", headers=headers, json=payload, timeout=20)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"PUT workflow {wf['name']} failed ({r.status_code}): {r.text[:400]}")
        action = "UPDATED"
    else:
        r = requests.post(f"{N8N_BASE}/api/v1/workflows", headers=headers, json=payload, timeout=20)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"POST workflow {wf['name']} failed ({r.status_code}): {r.text[:400]}")
        wf_id = r.json()["id"]
        action = "CREATED"

    if activate:
        ra = requests.post(f"{N8N_BASE}/api/v1/workflows/{wf_id}/activate", headers=headers, timeout=15)
        if ra.status_code not in (200, 201):
            print(f"  WARN activate {wf['name']}: HTTP {ra.status_code} {ra.text[:200]}")

    # Export clean, sanitized JSON to repo (strip live instance-specific credential IDs)
    clean_export = json.loads(json.dumps(payload, ensure_ascii=False))
    for node in clean_export["nodes"]:
        if "credentials" in node:
            for ctype, cval in node["credentials"].items():
                cval["id"] = f"REPLACE_WITH_{ctype.upper()}_CREDENTIAL_ID"
    out_path = os.path.join(ROOT, export_rel_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(clean_export, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"[{action}] {wf['name']} (id={wf_id}, active={activate}) -> {export_rel_path}")
    return wf_id


def build_00_demo_onboarding_routing() -> dict:
    """Stages 3-5 learning workflow demonstrating Manual Trigger, Set, Switch, IF, Code, Merge."""
    nodes = [
        sticky(
            "Note_Overview",
            "## Учебный сценарий (Этапы 3–5)\nДемонстрация базовых нод n8n:\n1. Manual Trigger → Edit Fields (Set)\n2. Switch по типу запроса\n3. IF для проверки лимита сотрудников\n4. Code (JS) и Merge для сборки ответа",
            160, 80, 560, 170, color=4
        ),
        {
            "id": nid("demo.trigger"),
            "name": "Manual Trigger",
            "type": "n8n-nodes-base.manualTrigger",
            "typeVersion": 1,
            "position": [200, 320],
            "parameters": {},
        },
        {
            "id": nid("demo.set"),
            "name": "Prepare Demo Payload",
            "type": "n8n-nodes-base.set",
            "typeVersion": 3.4,
            "position": [440, 320],
            "parameters": {
                "assignments": {
                    "assignments": [
                        {"id": "a1", "name": "client_name", "value": "ООО ВекторТрейд", "type": "string"},
                        {"id": "a2", "name": "product", "value": "FlowDocs", "type": "string"},
                        {"id": "a3", "name": "employees", "value": 35, "type": "number"},
                        {"id": "a4", "name": "intent", "value": "pricing", "type": "string"},
                        {"id": "a5", "name": "received_at", "value": "={{ $now.toISO() }}", "type": "string"},
                    ]
                }
            },
        },
        {
            "id": nid("demo.switch"),
            "name": "Route by Intent",
            "type": "n8n-nodes-base.switch",
            "typeVersion": 3.2,
            "position": [700, 320],
            "parameters": {
                "rules": {
                    "values": [
                        {
                            "outputKey": "pricing",
                            "conditions": {
                                "options": {"caseSensitive": False, "leftValue": "", "typeValidation": "strict"},
                                "conditions": [
                                    {
                                        "id": "c1",
                                        "leftValue": "={{ $json.intent }}",
                                        "rightValue": "pricing",
                                        "operator": {"type": "string", "operation": "equals"},
                                    }
                                ],
                                "combinator": "and",
                            },
                        },
                        {
                            "outputKey": "support",
                            "conditions": {
                                "options": {"caseSensitive": False, "leftValue": "", "typeValidation": "strict"},
                                "conditions": [
                                    {
                                        "id": "c2",
                                        "leftValue": "={{ $json.intent }}",
                                        "rightValue": "technical_support",
                                        "operator": {"type": "string", "operation": "equals"},
                                    }
                                ],
                                "combinator": "and",
                            },
                        },
                    ]
                },
                "options": {"fallbackOutput": "extra"},
            },
        },
        {
            "id": nid("demo.if"),
            "name": "Is Small Team (<= 50)?",
            "type": "n8n-nodes-base.if",
            "typeVersion": 2.2,
            "position": [960, 260],
            "parameters": {
                "conditions": {
                    "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                    "conditions": [
                        {
                            "id": "i1",
                            "leftValue": "={{ $json.employees }}",
                            "rightValue": 50,
                            "operator": {"type": "number", "operation": "lte"},
                        }
                    ],
                    "combinator": "and",
                }
            },
        },
        {
            "id": nid("demo.code_smb"),
            "name": "Recommend SMB Tier",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [1220, 200],
            "parameters": {
                "jsCode": (
                    "const item = $input.first().json;\n"
                    "const tier = item.employees <= 10 ? 'Старт' : 'Бизнес';\n"
                    "return [{ json: { ...item, recommended_tier: tier, route: 'smb_auto' } }];"
                )
            },
        },
        {
            "id": nid("demo.code_ent"),
            "name": "Recommend Enterprise Tier",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [1220, 360],
            "parameters": {
                "jsCode": (
                    "const item = $input.first().json;\n"
                    "const tier = item.employees <= 200 ? 'Профессиональный' : 'Корпоративный';\n"
                    "return [{ json: { ...item, recommended_tier: tier, route: 'enterprise_review' } }];"
                )
            },
        },
        {
            "id": nid("demo.merge"),
            "name": "Merge Branches",
            "type": "n8n-nodes-base.merge",
            "typeVersion": 3.2,
            "position": [1480, 280],
            "parameters": {"mode": "append"},
        },
    ]
    connections = {
        "Manual Trigger": {"main": [[{"node": "Prepare Demo Payload", "type": "main", "index": 0}]]},
        "Prepare Demo Payload": {"main": [[{"node": "Route by Intent", "type": "main", "index": 0}]]},
        "Route by Intent": {"main": [[{"node": "Is Small Team (<= 50)?", "type": "main", "index": 0}], [], []]},
        "Is Small Team (<= 50)?": {
            "main": [
                [{"node": "Recommend SMB Tier", "type": "main", "index": 0}],
                [{"node": "Recommend Enterprise Tier", "type": "main", "index": 0}],
            ]
        },
        "Recommend SMB Tier": {"main": [[{"node": "Merge Branches", "type": "main", "index": 0}]]},
        "Recommend Enterprise Tier": {"main": [[{"node": "Merge Branches", "type": "main", "index": 1}]]},
    }
    return {"name": "00 — Demo Onboarding & Routing", "nodes": nodes, "connections": connections}


def build_11_error_handler_and_cleanup() -> dict:
    """Stage 23: Global Error Workflow + Daily Maintenance Schedule."""
    nodes = [
        sticky(
            "Note_Errors",
            "## 11 — Обработчик ошибок (Error Workflow)\n1. Error Trigger ловит сбой любого сценария\n2. Code очищает текст ошибки от возможных токенов и паролей\n3. PostgreSQL сохраняет запись в flowdesk.workflow_errors",
            160, 80, 660, 160, color=3
        ),
        sticky(
            "Note_Cleanup",
            "## Плановая очистка старых логов\nЗапускается раз в сутки в 03:00 МСК для экономии лимита 1 ГБ в Neon Free.",
            160, 420, 660, 120, color=5
        ),
        {
            "id": nid("err.trigger"),
            "name": "Error Trigger",
            "type": "n8n-nodes-base.errorTrigger",
            "typeVersion": 1,
            "position": [200, 280],
            "parameters": {},
        },
        {
            "id": nid("err.sanitize"),
            "name": "Sanitize Error Payload",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [460, 280],
            "parameters": {
                "jsCode": (
                    "const data = $input.first().json || {};\n"
                    "const wfName = data.workflow?.name || 'unknown_workflow';\n"
                    "const nodeName = data.execution?.lastNodeExecuted || 'unknown_node';\n"
                    "let rawMsg = data.execution?.error?.message || data.message || 'Unknown workflow error';\n"
                    "// Удаляем любые потенциальные секреты из текста ошибки\n"
                    "rawMsg = String(rawMsg)\n"
                    "  .replace(/postgresql:\\/\\/[^\\s]+/gi, 'postgresql://***REDACTED***')\n"
                    "  .replace(/(gsk_|sk-or-v1-|npg_|fd_crm_)[A-Za-z0-9_-]+/g, '$1***REDACTED***')\n"
                    "  .replace(/[0-9]{8,11}:AA[A-Za-z0-9_-]{20,}/g, '***TELEGRAM_TOKEN_REDACTED***')\n"
                    "  .slice(0, 800);\n"
                    "const errType = data.execution?.error?.name || 'WorkflowError';\n"
                    "return [{ json: { workflow_name: wfName, node_name: nodeName, error_type: errType, error_message: rawMsg } }];"
                )
            },
        },
        {
            "id": nid("err.pg_insert"),
            "name": "Log Error to PostgreSQL",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [740, 280],
            "credentials": PG_CRED,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "INSERT INTO flowdesk.workflow_errors (workflow_name, node_name, error_type, error_message, data_source)\n"
                    "VALUES ($1, $2, $3, $4, 'live')\n"
                    "RETURNING id, created_at;"
                ),
                "options": {
                    "queryReplacement": "={{ [$json.workflow_name, $json.node_name, $json.error_type, $json.error_message] }}"
                },
            },
        },
        {
            "id": nid("clean.schedule"),
            "name": "Daily 03:00 MSK Cleanup",
            "type": "n8n-nodes-base.scheduleTrigger",
            "typeVersion": 1.2,
            "position": [200, 580],
            "parameters": {
                "rule": {"interval": [{"field": "cronExpression", "expression": "0 3 * * *"}]}
            },
        },
        {
            "id": nid("clean.pg"),
            "name": "Prune Expired Test Logs (>90d)",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [480, 580],
            "credentials": PG_CRED,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "WITH del_logs AS (\n"
                    "  DELETE FROM flowdesk.agent_logs WHERE created_at < NOW() - INTERVAL '90 days' RETURNING id\n"
                    "), del_errs AS (\n"
                    "  DELETE FROM flowdesk.workflow_errors WHERE created_at < NOW() - INTERVAL '90 days' AND resolved = TRUE RETURNING id\n"
                    ")\n"
                    "SELECT (SELECT count(*) FROM del_logs) AS deleted_logs, (SELECT count(*) FROM del_errs) AS deleted_errors, NOW() AS cleaned_at;"
                ),
                "options": {},
            },
        },
    ]
    connections = {
        "Error Trigger": {"main": [[{"node": "Sanitize Error Payload", "type": "main", "index": 0}]]},
        "Sanitize Error Payload": {"main": [[{"node": "Log Error to PostgreSQL", "type": "main", "index": 0}]]},
        "Daily 03:00 MSK Cleanup": {"main": [[{"node": "Prune Expired Test Logs (>90d)", "type": "main", "index": 0}]]},
    }
    return {"name": "11 — Error Handler & DB Maintenance", "nodes": nodes, "connections": connections}


def build_12_kb_reindex_pipeline() -> dict:
    """Stage 18: Demonstrates Loop Over Items + Wait + PostgreSQL for KB verification/re-indexing."""
    nodes = [
        sticky(
            "Note_KB",
            "## 12 — Индексация и проверка базы знаний (RAG)\nПоказывает работу нод:\n- Manual Trigger\n- PostgreSQL (чтение документов)\n- Loop Over Items (пакетная обработка)\n- Wait (ограничение частоты запросов / rate limit)\n- Code (контроль чанков и статистики)",
            160, 80, 680, 180, color=6
        ),
        {
            "id": nid("kb.trigger"),
            "name": "Manual Trigger",
            "type": "n8n-nodes-base.manualTrigger",
            "typeVersion": 1,
            "position": [200, 320],
            "parameters": {},
        },
        {
            "id": nid("kb.load"),
            "name": "Load Active KB Documents",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [440, 320],
            "credentials": PG_CRED,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "SELECT d.id, d.doc_code, d.title, d.category, COUNT(c.id)::int AS chunks_count,\n"
                    "       COUNT(c.embedding)::int AS embedded_chunks\n"
                    "FROM flowdesk.knowledge_documents d\n"
                    "LEFT JOIN flowdesk.knowledge_chunks c ON c.document_id = d.id\n"
                    "WHERE d.is_active = TRUE\n"
                    "GROUP BY d.id, d.doc_code, d.title, d.category\n"
                    "ORDER BY d.doc_code ASC;"
                ),
                "options": {},
            },
        },
        {
            "id": nid("kb.loop"),
            "name": "Loop Over Documents",
            "type": "n8n-nodes-base.splitInBatches",
            "typeVersion": 3,
            "position": [700, 320],
            "parameters": {"batchSize": 5, "options": {}},
        },
        {
            "id": nid("kb.wait"),
            "name": "Rate Limit Wait (0.2s)",
            "type": "n8n-nodes-base.wait",
            "typeVersion": 1.1,
            "position": [960, 380],
            "parameters": {"amount": 0.2, "unit": "seconds"},
        },
        {
            "id": nid("kb.summary"),
            "name": "Build KB Audit Summary",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [960, 220],
            "parameters": {
                "jsCode": (
                    "const docs = $input.all().map(i => i.json);\n"
                    "const totalChunks = docs.reduce((acc, d) => acc + Number(d.chunks_count || 0), 0);\n"
                    "const embedded = docs.reduce((acc, d) => acc + Number(d.embedded_chunks || 0), 0);\n"
                    "return [{ json: { total_documents: docs.length, total_chunks: totalChunks, embedded_chunks: embedded, "
                    "search_mode: embedded > 0 ? 'hybrid_pgvector_fts' : 'postgresql_russian_fts_trgm', checked_at: new Date().toISOString() } }];"
                )
            },
        },
    ]
    connections = {
        "Manual Trigger": {"main": [[{"node": "Load Active KB Documents", "type": "main", "index": 0}]]},
        "Load Active KB Documents": {"main": [[{"node": "Loop Over Documents", "type": "main", "index": 0}]]},
        "Loop Over Documents": {
            "main": [
                [{"node": "Build KB Audit Summary", "type": "main", "index": 0}],
                [{"node": "Rate Limit Wait (0.2s)", "type": "main", "index": 0}],
            ]
        },
        "Rate Limit Wait (0.2s)": {"main": [[{"node": "Loop Over Documents", "type": "main", "index": 0}]]},
    }
    return {"name": "12 — KB Audit & Reindex Pipeline", "nodes": nodes, "connections": connections}


def build_10_crm_rest_api(error_wf_id: str) -> dict:
    """
    Stage 12: Internal Mock CRM REST API implemented cleanly via n8n Webhooks + PostgreSQL.
    Implements ALL 9 required REST operations with X-API-Key authentication, input validation,
    idempotency, double-booking protection, and proper HTTP status codes (200/201/400/401/404/409).

    Endpoints under /webhook/api/v1/:
      1. GET   /webhook/api/v1/customers/:id
      2. GET   /webhook/api/v1/products
      3. GET   /webhook/api/v1/tariffs
      4. GET   /webhook/api/v1/subscriptions/:id
      5. GET   /webhook/api/v1/meetings/available
      6. POST  /webhook/api/v1/leads
      7. PATCH /webhook/api/v1/leads/:id
      8. POST  /webhook/api/v1/meetings
      9. POST  /webhook/api/v1/handoff
    """
    nodes = [
        sticky(
            "Note_CRM_Header",
            "## 10 — FlowDesk Internal CRM REST API (9 Endpoints)\nРеализация учебной CRM через n8n Webhooks + PostgreSQL.\nРаботает одинаково локально (localhost:5678) и в облаке Render без второго сервиса.\n- Авторизация: заголовок `X-API-Key`\n- Параметризованные SQL-запросы (защита от SQL-инъекций)\n- Идемпотентность для POST /leads, /meetings, /handoff\n- Защита от двойного бронирования (HTTP 409)",
            120, 20, 960, 175, color=5
        ),
        sticky("Note_CRM_Read", "### Группа READ (GET): Customers, Products, Tariffs, Subscriptions, Slots", 120, 210, 420, 70, color=4),
        sticky("Note_CRM_Write", "### Группа WRITE (POST / PATCH): Leads, Meetings, Handoff + Idempotency", 120, 1010, 460, 70, color=2),
    ]
    connections = {}

    def add_endpoint_chain(
        key: str,
        label: str,
        http_method: str,
        path: str,
        y: int,
        validate_js: str,
        sql_query: str,
        sql_params_expr: str,
        format_js: str,
        custom_webhook_id: str | None = None,
    ):
        wh_name = f"{http_method} {label}"
        val_name = f"Auth & Validate ({key})"
        if_name = f"Valid? ({key})"
        pg_name = f"PG {label}"
        fmt_name = f"Format Response ({key})"
        resp_ok_name = f"Respond OK ({key})"
        resp_err_name = f"Respond Error ({key})"

        nodes.extend([
            {
                "id": nid(f"crm.wh.{key}"),
                "name": wh_name,
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 2.1,
                "webhookId": custom_webhook_id or nid(f"crm.whid.{key}"),
                "position": [160, y],
                "parameters": {
                    "httpMethod": http_method,
                    "path": path,
                    "responseMode": "responseNode",
                    "options": {},
                },
            },
            {
                "id": nid(f"crm.val.{key}"),
                "name": val_name,
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [420, y],
                "parameters": {
                    "jsCode": (
                        "const req = $input.first().json;\n"
                        "const headers = req.headers || {};\n"
                        "const providedKey = headers['x-api-key'] || headers['X-API-Key'] || '';\n"
                        "const expectedKey = $env.FLOWDESK_CRM_API_KEY || '';\n"
                        "if (!expectedKey || providedKey !== expectedKey) {\n"
                        "  return [{ json: { _valid: false, _status: 401, _body: { ok: false, error: 'unauthorized', message: 'Invalid or missing X-API-Key header' } } }];\n"
                        "}\n"
                        "const params = req.params || {};\n"
                        "const query = req.query || {};\n"
                        "const body = req.body || {};\n"
                        + validate_js
                    )
                },
            },
            {
                "id": nid(f"crm.if.{key}"),
                "name": if_name,
                "type": "n8n-nodes-base.if",
                "typeVersion": 2.2,
                "position": [680, y],
                "parameters": {
                    "conditions": {
                        "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                        "conditions": [
                            {
                                "id": f"cond_{key}",
                                "leftValue": "={{ $json._valid }}",
                                "rightValue": True,
                                "operator": {"type": "boolean", "operation": "equals"},
                            }
                        ],
                        "combinator": "and",
                    }
                },
            },
            {
                "id": nid(f"crm.pg.{key}"),
                "name": pg_name,
                "type": "n8n-nodes-base.postgres",
                "typeVersion": 2.6,
                "position": [940, y - 40],
                "credentials": PG_CRED,
                "alwaysOutputData": True,
                "parameters": {
                    "operation": "executeQuery",
                    "query": sql_query,
                    "options": {"queryReplacement": sql_params_expr} if sql_params_expr else {},
                },
            },
            {
                "id": nid(f"crm.fmt.{key}"),
                "name": fmt_name,
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [1200, y - 40],
                "parameters": {"jsCode": format_js},
            },
            {
                "id": nid(f"crm.rok.{key}"),
                "name": resp_ok_name,
                "type": "n8n-nodes-base.respondToWebhook",
                "typeVersion": 1.1,
                "position": [1460, y - 40],
                "parameters": {
                    "respondWith": "json",
                    "responseBody": "={{ $json._body }}",
                    "options": {"responseCode": "={{ $json._status || 200 }}"},
                },
            },
            {
                "id": nid(f"crm.rerr.{key}"),
                "name": resp_err_name,
                "type": "n8n-nodes-base.respondToWebhook",
                "typeVersion": 1.1,
                "position": [940, y + 60],
                "parameters": {
                    "respondWith": "json",
                    "responseBody": "={{ $json._body }}",
                    "options": {"responseCode": "={{ $json._status || 400 }}"},
                },
            },
        ])

        connections[wh_name] = {"main": [[{"node": val_name, "type": "main", "index": 0}]]}
        connections[val_name] = {"main": [[{"node": if_name, "type": "main", "index": 0}]]}
        connections[if_name] = {
            "main": [
                [{"node": pg_name, "type": "main", "index": 0}],
                [{"node": resp_err_name, "type": "main", "index": 0}],
            ]
        }
        connections[pg_name] = {"main": [[{"node": fmt_name, "type": "main", "index": 0}]]}
        connections[fmt_name] = {"main": [[{"node": resp_ok_name, "type": "main", "index": 0}]]}

    # 1. GET /customers/:id  (URL: /webhook/api/customers/:id)
    add_endpoint_chain(
        "get_customer", "/customers/:id", "GET", "customers/:id", 310,
        validate_js=(
            "const rawId = String(params.id || '').trim();\n"
            "if (!rawId || (!/^\\d+$/.test(rawId) && !/^CUST-\\d{4}$/i.test(rawId))) {\n"
            "  return [{ json: { _valid: false, _status: 400, _body: { ok: false, error: 'validation_error', message: 'Customer id must be numeric or CUST-XXXX' } } }];\n"
            "}\n"
            "return [{ json: { _valid: true, lookup: rawId.toUpperCase() } }];"
        ),
        sql_query=(
            "SELECT id, external_code, company_name, contact_name, email, phone, company_size, employees_count, industry, timezone, is_synthetic\n"
            "FROM flowdesk.customers\n"
            "WHERE id::text = $1 OR UPPER(external_code) = $1\n"
            "LIMIT 1;"
        ),
        sql_params_expr="={{ [$json.lookup] }}",
        format_js=(
            "const rows = $input.all().map(i => i.json).filter(r => r && r.id);\n"
            "if (!rows.length) return [{ json: { _status: 404, _body: { ok: false, error: 'not_found', message: 'Customer not found' } } }];\n"
            "return [{ json: { _status: 200, _body: { ok: true, data: rows[0] } } }];"
        ),
        custom_webhook_id="api",
    )

    # 2. GET /products  (URL: /webhook/api/products)
    add_endpoint_chain(
        "get_products", "/products", "GET", "api/products", 470,
        validate_js="return [{ json: { _valid: true } }];",
        sql_query=(
            "SELECT id, code, name, category, short_description, full_description\n"
            "FROM flowdesk.products WHERE is_active = TRUE ORDER BY id ASC;"
        ),
        sql_params_expr="",
        format_js=(
            "const rows = $input.all().map(i => i.json).filter(r => r && r.id);\n"
            "return [{ json: { _status: 200, _body: { ok: true, count: rows.length, data: rows } } }];"
        ),
    )

    # 3. GET /tariffs  (URL: /webhook/api/tariffs)
    add_endpoint_chain(
        "get_tariffs", "/tariffs", "GET", "api/tariffs", 630,
        validate_js=(
            "const product = (query.product || '').trim() || null;\n"
            "const emp = query.employees ? Number(query.employees) : null;\n"
            "const ops = query.operations ? Number(query.operations) : null;\n"
            "if ((emp !== null && (!Number.isFinite(emp) || emp <= 0)) || (ops !== null && (!Number.isFinite(ops) || ops < 0))) {\n"
            "  return [{ json: { _valid: false, _status: 400, _body: { ok: false, error: 'validation_error', message: 'employees and operations must be positive numbers' } } }];\n"
            "}\n"
            "return [{ json: { _valid: true, product, employees: emp, operations: ops } }];"
        ),
        sql_query=(
            "SELECT tariff_id, product_code, product_name, tariff_code, tariff_name, description,\n"
            "       price_monthly, price_yearly, currency, max_employees, max_operations, features,\n"
            "       renewal_rules, max_discount_pct, valid_from, valid_to, is_demo_pricing\n"
            "FROM flowdesk.v_active_tariffs\n"
            "WHERE ($1::text IS NULL OR LOWER(product_code) = LOWER($1))\n"
            "  AND ($2::int IS NULL OR max_employees >= $2)\n"
            "  AND ($3::int IS NULL OR max_operations >= $3)\n"
            "ORDER BY product_code ASC, price_monthly ASC;"
        ),
        sql_params_expr="={{ [$json.product, $json.employees, $json.operations] }}",
        format_js=(
            "const rows = $input.all().map(i => i.json).filter(r => r && r.tariff_id);\n"
            "return [{ json: { _status: 200, _body: { ok: true, count: rows.length, data: rows } } }];"
        ),
    )

    # 4. GET /subscriptions/:id  (URL: /webhook/api/subscriptions/:id)
    add_endpoint_chain(
        "get_sub", "/subscriptions/:id", "GET", "subscriptions/:id", 790,
        validate_js=(
            "const subId = Number(params.id);\n"
            "if (!Number.isInteger(subId) || subId <= 0) {\n"
            "  return [{ json: { _valid: false, _status: 400, _body: { ok: false, error: 'validation_error', message: 'Subscription id must be a positive integer' } } }];\n"
            "}\n"
            "const period = (query.period === 'month' || query.period === 'year') ? query.period : 'year';\n"
            "const disc = query.discount_pct !== undefined && query.discount_pct !== '' ? Number(query.discount_pct) : null;\n"
            "return [{ json: { _valid: true, sub_id: subId, period, discount_pct: disc } }];"
        ),
        sql_query="SELECT * FROM flowdesk.calculate_renewal_quote($1::int, $2::varchar, $3::numeric);",
        sql_params_expr="={{ [$json.sub_id, $json.period, $json.discount_pct] }}",
        format_js=(
            "const rows = $input.all().map(i => i.json).filter(r => r && r.subscription_id);\n"
            "if (!rows.length) return [{ json: { _status: 404, _body: { ok: false, error: 'not_found', message: 'Subscription not found' } } }];\n"
            "return [{ json: { _status: 200, _body: { ok: true, data: rows[0] } } }];"
        ),
        custom_webhook_id="api",
    )

    # 5. GET /meetings/available  (URL: /webhook/api/meetings/available)
    add_endpoint_chain(
        "get_slots", "/meetings/available", "GET", "api/meetings/available", 950,
        validate_js=(
            "const lim = Math.min(Math.max(Number(query.limit || 10), 1), 30);\n"
            "const tz = (query.timezone || 'Europe/Moscow').trim();\n"
            "return [{ json: { _valid: true, limit: lim, timezone: tz } }];"
        ),
        sql_query=(
            "SELECT ms.id AS slot_id, m.full_name AS manager_name, m.specialization,\n"
            "       ms.slot_start, ms.slot_end, ms.timezone,\n"
            "       to_char(ms.slot_start AT TIME ZONE $2, 'YYYY-MM-DD HH24:MI') AS local_start\n"
            "FROM flowdesk.meeting_slots ms\n"
            "JOIN flowdesk.managers m ON m.id = ms.manager_id\n"
            "WHERE ms.is_booked = FALSE AND ms.slot_start > NOW()\n"
            "ORDER BY ms.slot_start ASC\n"
            "LIMIT $1::int;"
        ),
        sql_params_expr="={{ [$json.limit, $json.timezone] }}",
        format_js=(
            "const rows = $input.all().map(i => i.json).filter(r => r && r.slot_id);\n"
            "return [{ json: { _status: 200, _body: { ok: true, count: rows.length, data: rows } } }];"
        ),
    )

    # 6. POST /leads  (URL: /webhook/api/leads)
    add_endpoint_chain(
        "post_leads", "/leads", "POST", "api/leads", 1120,
        validate_js=(
            "const customerId = Number(body.customer_id);\n"
            "if (!Number.isInteger(customerId) || customerId <= 0) {\n"
            "  return [{ json: { _valid: false, _status: 400, _body: { ok: false, error: 'validation_error', message: 'customer_id (positive int) is required' } } }];\n"
            "}\n"
            "const ikey = String(body.idempotency_key || headers['idempotency-key'] || '').trim() || null;\n"
            "return [{ json: {\n"
            "  _valid: true, idempotency_key: ikey, customer_id: customerId,\n"
            "  product_code: body.product_code || null, tariff_code: body.tariff_code || null,\n"
            "  stage: body.stage || 'new', company_size: body.company_size || null,\n"
            "  employees_count: body.employees_count ? Number(body.employees_count) : null,\n"
            "  monthly_operations: body.monthly_operations !== undefined && body.monthly_operations !== null ? Number(body.monthly_operations) : null,\n"
            "  timeline: body.timeline || null, need_summary: body.need_summary || null,\n"
            "  qualification_score: Math.min(Math.max(Number(body.qualification_score || 0), 0), 100),\n"
            "  source: body.source || 'crm_rest_api'\n"
            "} }];"
        ),
        sql_query=(
            "WITH ins AS (\n"
            "  INSERT INTO flowdesk.leads (\n"
            "    idempotency_key, customer_id, product_id, recommended_tariff_id, stage, company_size,\n"
            "    employees_count, monthly_operations, timeline, need_summary, qualification_score, estimated_mrr, source\n"
            "  )\n"
            "  SELECT $1, $2::int,\n"
            "         (SELECT id FROM flowdesk.products WHERE LOWER(code) = LOWER($3)),\n"
            "         (SELECT id FROM flowdesk.tariffs WHERE LOWER(code) = LOWER($4)),\n"
            "         $5, $6, $7::int, $8::int, $9, $10, $11::int,\n"
            "         (SELECT price_monthly FROM flowdesk.tariffs WHERE LOWER(code) = LOWER($4)), $12\n"
            "  ON CONFLICT (idempotency_key) DO NOTHING\n"
            "  RETURNING id, idempotency_key, customer_id, stage, qualification_score, estimated_mrr, created_at, TRUE AS created_new\n"
            ")\n"
            "SELECT * FROM ins\n"
            "UNION ALL\n"
            "SELECT id, idempotency_key, customer_id, stage, qualification_score, estimated_mrr, created_at, FALSE AS created_new\n"
            "FROM flowdesk.leads WHERE idempotency_key = $1 AND NOT EXISTS (SELECT 1 FROM ins)\n"
            "LIMIT 1;"
        ),
        sql_params_expr=(
            "={{ [$json.idempotency_key, $json.customer_id, $json.product_code, $json.tariff_code, "
            "$json.stage, $json.company_size, $json.employees_count, $json.monthly_operations, "
            "$json.timeline, $json.need_summary, $json.qualification_score, $json.source] }}"
        ),
        format_js=(
            "const rows = $input.all().map(i => i.json).filter(r => r && r.id);\n"
            "if (!rows.length) return [{ json: { _status: 400, _body: { ok: false, error: 'create_failed', message: 'Could not create lead (check customer_id)' } } }];\n"
            "const r = rows[0];\n"
            "return [{ json: { _status: r.created_new ? 201 : 200, _body: { ok: true, idempotent_replay: !r.created_new, data: r } } }];"
        ),
    )

    # 7. PATCH /leads/:id  (URL: /webhook/api/leads/:id)
    add_endpoint_chain(
        "patch_leads", "/leads/:id", "PATCH", "leads/:id", 1280,
        validate_js=(
            "const leadId = Number(params.id);\n"
            "if (!Number.isInteger(leadId) || leadId <= 0) {\n"
            "  return [{ json: { _valid: false, _status: 400, _body: { ok: false, error: 'validation_error', message: 'Lead id must be a positive integer' } } }];\n"
            "}\n"
            "const allowedStages = ['new','qualifying','qualified','proposal_sent','meeting_scheduled','handoff','won','lost'];\n"
            "if (body.stage && !allowedStages.includes(body.stage)) {\n"
            "  return [{ json: { _valid: false, _status: 400, _body: { ok: false, error: 'validation_error', message: 'Invalid lead stage' } } }];\n"
            "}\n"
            "return [{ json: {\n"
            "  _valid: true, lead_id: leadId, stage: body.stage || null,\n"
            "  employees_count: body.employees_count ? Number(body.employees_count) : null,\n"
            "  monthly_operations: body.monthly_operations !== undefined ? Number(body.monthly_operations) : null,\n"
            "  timeline: body.timeline || null, need_summary: body.need_summary || null,\n"
            "  qualification_score: body.qualification_score !== undefined ? Number(body.qualification_score) : null,\n"
            "  tariff_code: body.tariff_code || null\n"
            "} }];"
        ),
        sql_query=(
            "UPDATE flowdesk.leads SET\n"
            "  stage = COALESCE($2, stage),\n"
            "  employees_count = COALESCE($3::int, employees_count),\n"
            "  monthly_operations = COALESCE($4::int, monthly_operations),\n"
            "  timeline = COALESCE($5, timeline),\n"
            "  need_summary = COALESCE($6, need_summary),\n"
            "  qualification_score = COALESCE($7::int, qualification_score),\n"
            "  recommended_tariff_id = COALESCE((SELECT id FROM flowdesk.tariffs WHERE LOWER(code) = LOWER($8)), recommended_tariff_id),\n"
            "  updated_at = NOW()\n"
            "WHERE id = $1::int\n"
            "RETURNING id, customer_id, stage, employees_count, monthly_operations, timeline, qualification_score, updated_at;"
        ),
        sql_params_expr="={{ [$json.lead_id, $json.stage, $json.employees_count, $json.monthly_operations, $json.timeline, $json.need_summary, $json.qualification_score, $json.tariff_code] }}",
        format_js=(
            "const rows = $input.all().map(i => i.json).filter(r => r && r.id);\n"
            "if (!rows.length) return [{ json: { _status: 404, _body: { ok: false, error: 'not_found', message: 'Lead not found' } } }];\n"
            "return [{ json: { _status: 200, _body: { ok: true, data: rows[0] } } }];"
        ),
        custom_webhook_id="api",
    )

    # 8. POST /meetings  (URL: /webhook/api/meetings)
    add_endpoint_chain(
        "post_meetings", "/meetings", "POST", "api/meetings", 1440,
        validate_js=(
            "const customerId = Number(body.customer_id);\n"
            "const slotId = Number(body.slot_id);\n"
            "const topic = String(body.topic || '').trim();\n"
            "if (!Number.isInteger(customerId) || !Number.isInteger(slotId) || !topic) {\n"
            "  return [{ json: { _valid: false, _status: 400, _body: { ok: false, error: 'validation_error', message: 'customer_id, slot_id and topic are required' } } }];\n"
            "}\n"
            "const ikey = String(body.idempotency_key || headers['idempotency-key'] || '').trim() || null;\n"
            "return [{ json: {\n"
            "  _valid: true, idempotency_key: ikey, customer_id: customerId, slot_id: slotId,\n"
            "  topic: topic.slice(0, 200), timezone: body.client_timezone || 'Europe/Moscow',\n"
            "  lead_id: body.lead_id ? Number(body.lead_id) : null\n"
            "} }];"
        ),
        sql_query="SELECT * FROM flowdesk.book_meeting_atomic($1, $2::int, $3::int, $4, $5, $6::int, NULL);",
        sql_params_expr="={{ [$json.idempotency_key, $json.customer_id, $json.slot_id, $json.topic, $json.timezone, $json.lead_id] }}",
        format_js=(
            "const r = $input.first().json || {};\n"
            "return [{ json: { _status: r.status_code || 500, _body: { ok: Boolean(r.ok), message: r.message, data: r.meeting_id ? r : null } } }];"
        ),
    )

    # 9. POST /handoff  (URL: /webhook/api/handoff)
    add_endpoint_chain(
        "post_handoff", "/handoff", "POST", "api/handoff", 1600,
        validate_js=(
            "const reason = String(body.reason || '').trim();\n"
            "const summary = String(body.dialog_summary || '').trim();\n"
            "if (!reason || !summary) {\n"
            "  return [{ json: { _valid: false, _status: 400, _body: { ok: false, error: 'validation_error', message: 'reason and dialog_summary are required' } } }];\n"
            "}\n"
            "const prio = ['low','normal','high','urgent'].includes(body.priority) ? body.priority : 'normal';\n"
            "const ikey = String(body.idempotency_key || headers['idempotency-key'] || '').trim() || null;\n"
            "return [{ json: {\n"
            "  _valid: true, idempotency_key: ikey, customer_id: body.customer_id ? Number(body.customer_id) : null,\n"
            "  reason: reason.slice(0, 100), priority: prio, dialog_summary: summary.slice(0, 2000),\n"
            "  collected_data: JSON.stringify(body.collected_data || {}),\n"
            "  specialization: body.product_code || (reason === 'renewal' ? 'renewals' : 'general')\n"
            "} }];"
        ),
        sql_query=(
            "WITH mgr AS (\n"
            "  SELECT id, full_name FROM flowdesk.managers\n"
            "  WHERE is_active = TRUE\n"
            "  ORDER BY CASE WHEN specialization = $7 THEN 0 ELSE 1 END, id ASC LIMIT 1\n"
            "), ins AS (\n"
            "  INSERT INTO flowdesk.handoff_requests (idempotency_key, customer_id, manager_id, reason, priority, dialog_summary, collected_data, status)\n"
            "  SELECT $1, $2::int, (SELECT id FROM mgr), $3, $4, $5, $6::jsonb, 'open'\n"
            "  ON CONFLICT (idempotency_key) DO NOTHING\n"
            "  RETURNING id, idempotency_key, manager_id, reason, priority, status, created_at, TRUE AS created_new\n"
            ")\n"
            "SELECT i.*, m.full_name AS manager_name FROM ins i LEFT JOIN flowdesk.managers m ON m.id = i.manager_id\n"
            "UNION ALL\n"
            "SELECT h.id, h.idempotency_key, h.manager_id, h.reason, h.priority, h.status, h.created_at, FALSE AS created_new, m.full_name\n"
            "FROM flowdesk.handoff_requests h LEFT JOIN flowdesk.managers m ON m.id = h.manager_id\n"
            "WHERE h.idempotency_key = $1 AND NOT EXISTS (SELECT 1 FROM ins)\n"
            "LIMIT 1;"
        ),
        sql_params_expr="={{ [$json.idempotency_key, $json.customer_id, $json.reason, $json.priority, $json.dialog_summary, $json.collected_data, $json.specialization] }}",
        format_js=(
            "const rows = $input.all().map(i => i.json).filter(r => r && r.id);\n"
            "if (!rows.length) return [{ json: { _status: 500, _body: { ok: false, error: 'handoff_failed' } } }];\n"
            "const r = rows[0];\n"
            "return [{ json: { _status: r.created_new ? 201 : 200, _body: { ok: true, idempotent_replay: !r.created_new, data: r } } }];"
        ),
    )

    return {
        "name": "10 — FlowDesk Internal CRM REST API",
        "nodes": nodes,
        "connections": connections,
        "settings": {"executionOrder": "v1", "errorWorkflow": error_wf_id},
    }


def main():
    err_id = upsert_workflow(build_11_error_handler_and_cleanup(), "workflows/errors/11_error_handler_and_cleanup.json", activate=True)
    upsert_workflow(build_00_demo_onboarding_routing(), "workflows/main/00_demo_onboarding_routing.json", activate=False)
    upsert_workflow(build_12_kb_reindex_pipeline(), "workflows/integrations/12_kb_reindex_pipeline.json", activate=False)
    upsert_workflow(build_10_crm_rest_api(err_id), "workflows/integrations/10_crm_rest_api.json", activate=True)


if __name__ == "__main__":
    main()
