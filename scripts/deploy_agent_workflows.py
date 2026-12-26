"""
Deploys, activates, and exports all 9 FlowDesk Multi-Agent workflows into live n8n 3.7.6:
  - 02 — Router Agent          -> workflows/agents/02_router_agent.json
  - 03 — Qualification Agent   -> workflows/agents/03_qualification_agent.json
  - 04 — Sales Agent           -> workflows/agents/04_sales_agent.json
  - 05 — Renewal Agent         -> workflows/agents/05_renewal_agent.json
  - 06 — Knowledge Agent (RAG) -> workflows/agents/06_knowledge_agent.json
  - 07 — Meeting Agent         -> workflows/agents/07_meeting_agent.json
  - 08 — Handoff Agent         -> workflows/agents/08_handoff_agent.json
  - 09 — Quality Control       -> workflows/agents/09_quality_control.json
  - 01 — Main Orchestrator     -> workflows/main/01_main_orchestrator.json
  - 01b — Telegram Gateway     -> workflows/integrations/01b_telegram_gateway.json (template/ready for BotFather token)
"""
import json
import os
import sys
import requests
from dotenv import load_dotenv

ROOT = r"C:\jun-go\ai-sales-assistant"
sys.path.insert(0, os.path.join(ROOT, "scripts"))
load_dotenv(os.path.join(ROOT, ".env"))

from deploy_core_workflows import upsert_workflow, PG_CRED, N8N_BASE, API_KEY
from agent_builders_part1 import (
    nid, sticky,
    build_02_router_agent,
    build_03_qualification_agent,
    build_04_sales_agent,
    build_05_renewal_agent,
    build_06_knowledge_agent,
)
from agent_builders_part2 import (
    build_07_meeting_agent,
    build_08_handoff_agent,
    build_09_quality_control,
    build_01_main_orchestrator,
)


def build_01b_telegram_gateway(error_wf_id: str, tg_cred: dict | None = None) -> dict:
    """
    Telegram Bot API gateway workflow:
      Telegram Trigger -> Code (extract chat_id, telegram_user_id, update_id, text)
      -> HTTP Request (POST /webhook/flowdesk/chat on same n8n instance)
      -> IF (not duplicate_ignored) -> Telegram Send Message (with Russian inline keyboard)
    """
    trig_node = {
        "id": nid("tg.trig"),
        "name": "Telegram Trigger",
        "type": "n8n-nodes-base.telegramTrigger",
        "typeVersion": 1.2,
        "position": [160, 300],
        "webhookId": "flowdesk-tg-bot",
        "parameters": {"updates": ["message", "callback_query"], "additionalFields": {}},
    }
    send_node = {
        "id": nid("tg.send"),
        "name": "Send Telegram Reply",
        "type": "n8n-nodes-base.telegram",
        "typeVersion": 1.2,
        "position": [1160, 260],
        "parameters": {
            "resource": "message",
            "operation": "sendMessage",
            "chatId": "={{ $('Normalize Telegram Update').first().json.chat_id }}",
            "text": "={{ $json.reply || 'Спасибо за обращение! Напишите /help для списка команд.' }}",
            "replyMarkup": "inlineKeyboard",
            "inlineKeyboard": {
                "rows": [
                    {
                        "row": {
                            "buttons": [
                                {"text": "1️⃣ FlowDocs", "additionalFields": {"callback_data": "1"}},
                                {"text": "2️⃣ FlowCRM", "additionalFields": {"callback_data": "2"}},
                            ]
                        }
                    },
                    {
                        "row": {
                            "buttons": [
                                {"text": "3️⃣ FlowReports", "additionalFields": {"callback_data": "3"}},
                                {"text": "4️⃣ FlowLogistics", "additionalFields": {"callback_data": "4"}},
                            ]
                        }
                    },
                    {
                        "row": {
                            "buttons": [
                                {"text": "📦 Продукты", "additionalFields": {"callback_data": "/products"}},
                                {"text": "🔄 Продление", "additionalFields": {"callback_data": "/renew"}},
                                {"text": "📅 Встреча", "additionalFields": {"callback_data": "/meeting"}},
                                {"text": "👤 Менеджер", "additionalFields": {"callback_data": "/manager"}},
                            ]
                        }
                    },
                ]
            },
            "additionalFields": {"parse_mode": "Markdown", "appendAttribution": False},
        },
    }
    if tg_cred:
        trig_node["credentials"] = tg_cred
        send_node["credentials"] = tg_cred

    nodes = [
        sticky(
            "Note_TG",
            "## 01b — Telegram Bot Gateway\n1. Telegram Trigger получает сообщения и нажатия inline-кнопок\n2. Передаёт update_id, chat_id, telegram_user_id и текст в 01 — Main Orchestrator\n3. Игнорирует дубликаты update_id (idempotency)\n4. Отправляет ответ с удобной русскоязычной навигацией",
            120, 40, 820, 165, color=5
        ),
        trig_node,
        {
            "id": nid("tg.norm"),
            "name": "Normalize Telegram Update",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [420, 300],
            "parameters": {
                "jsCode": (
                    "const u = $input.first().json || {};\n"
                    "const msg = u.message || u.callback_query?.message || {};\n"
                    "const from = u.message?.from || u.callback_query?.from || {};\n"
                    "const text = u.callback_query?.data || u.message?.text || '/start';\n"
                    "return [{ json: {\n"
                    "  channel: 'telegram',\n"
                    "  update_id: String(u.update_id || Date.now()),\n"
                    "  chat_id: String(msg.chat?.id || from.id || ''),\n"
                    "  telegram_user_id: Number(from.id || 0),\n"
                    "  message: String(text).trim()\n"
                    "} }];"
                )
            },
        },
        {
            "id": nid("tg.call_orch"),
            "name": "Call Main Orchestrator Webhook",
            "type": "n8n-nodes-base.httpRequest",
            "typeVersion": 4.2,
            "position": [680, 300],
            "parameters": {
                "method": "POST",
                "url": "={{ ($env.N8N_WEBHOOK_URL || 'http://localhost:5678/').replace(/\\/$/, '') + '/webhook/flowdesk/chat' }}",
                "sendHeaders": True,
                "headerParameters": {
                    "parameters": [
                        {"name": "X-API-Key", "value": "={{ $env.FLOWDESK_CRM_API_KEY }}"},
                        {"name": "Content-Type", "value": "application/json"},
                    ]
                },
                "sendBody": True,
                "specifyBody": "json",
                "jsonBody": "={{ JSON.stringify($json) }}",
                "options": {"timeout": 28000},
            },
        },
        {
            "id": nid("tg.if_dup"),
            "name": "Not Duplicate?",
            "type": "n8n-nodes-base.if",
            "typeVersion": 2.2,
            "position": [920, 300],
            "parameters": {
                "conditions": {
                    "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                    "conditions": [
                        {
                            "id": "tg_d1",
                            "leftValue": "={{ Boolean($json.duplicate_ignored) }}",
                            "rightValue": False,
                            "operator": {"type": "boolean", "operation": "equals"},
                        }
                    ],
                    "combinator": "and",
                }
            },
        },
        send_node,
    ]
    connections = {
        "Telegram Trigger": {"main": [[{"node": "Normalize Telegram Update", "type": "main", "index": 0}]]},
        "Normalize Telegram Update": {"main": [[{"node": "Call Main Orchestrator Webhook", "type": "main", "index": 0}]]},
        "Call Main Orchestrator Webhook": {"main": [[{"node": "Not Duplicate?", "type": "main", "index": 0}]]},
        "Not Duplicate?": {"main": [[{"node": "Send Telegram Reply", "type": "main", "index": 0}], []]},
    }
    return {
        "name": "01b — Telegram Bot Gateway",
        "nodes": nodes,
        "connections": connections,
        "settings": {"executionOrder": "v1", "errorWorkflow": error_wf_id},
    }


def main():
    headers = {"X-N8N-API-KEY": API_KEY}
    wfs = requests.get(f"{N8N_BASE}/api/v1/workflows?limit=100", headers=headers, timeout=15).json().get("data", [])
    err_wf = next((w for w in wfs if w["name"] == "11 — Error Handler & DB Maintenance"), None)
    if not err_wf:
        raise RuntimeError("Error workflow 11 not found! Run deploy_core_workflows.py first.")
    err_id = err_wf["id"]

    sub_ids = {
        "router": upsert_workflow(build_02_router_agent(PG_CRED, err_id), "workflows/agents/02_router_agent.json", activate=True),
        "qualification": upsert_workflow(build_03_qualification_agent(PG_CRED, err_id), "workflows/agents/03_qualification_agent.json", activate=True),
        "sales": upsert_workflow(build_04_sales_agent(PG_CRED, err_id), "workflows/agents/04_sales_agent.json", activate=True),
        "renewal": upsert_workflow(build_05_renewal_agent(PG_CRED, err_id), "workflows/agents/05_renewal_agent.json", activate=True),
        "knowledge": upsert_workflow(build_06_knowledge_agent(PG_CRED, err_id), "workflows/agents/06_knowledge_agent.json", activate=True),
        "meeting": upsert_workflow(build_07_meeting_agent(PG_CRED, err_id), "workflows/agents/07_meeting_agent.json", activate=True),
        "handoff": upsert_workflow(build_08_handoff_agent(PG_CRED, err_id), "workflows/agents/08_handoff_agent.json", activate=True),
        "qc": upsert_workflow(build_09_quality_control(PG_CRED, err_id), "workflows/agents/09_quality_control.json", activate=True),
    }
    orch_id = upsert_workflow(build_01_main_orchestrator(PG_CRED, sub_ids, err_id), "workflows/main/01_main_orchestrator.json", activate=True)

    # Also deploy Telegram Gateway (inactive until TELEGRAM_BOT_TOKEN credential is attached)
    tg_cred_id = os.environ.get("N8N_TG_CREDENTIAL_ID", "").strip()
    tg_cred = {"telegramApi": {"id": tg_cred_id, "name": "FlowDesk Telegram Bot"}} if tg_cred_id else None
    upsert_workflow(build_01b_telegram_gateway(err_id, tg_cred), "workflows/integrations/01b_telegram_gateway.json", activate=bool(tg_cred))

    print(f"\nALL MULTI-AGENT WORKFLOWS DEPLOYED! Main Orchestrator ID = {orch_id}")


if __name__ == "__main__":
    main()
