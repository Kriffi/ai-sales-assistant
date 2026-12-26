# -*- coding: utf-8 -*-
"""
One-command post-key activator for FlowDesk AI Sales Assistant:
  1. Verifies GroqCloud (LLM_API_KEY) and optional OpenRouter (LLM_FALLBACK_API_KEY)
  2. Configures Telegram Bot via official Bot API (commands, short/full description)
  3. Attaches Telegram credential to Cloud Render n8n & activates 01b — Telegram Bot Gateway (production HTTPS webhook)
  4. Runs 55-scenario evaluation in REAL_LLM mode (v1.0 & v2.0) and prints exact token/latency/accuracy stats
"""
import os
import subprocess
import sys
import requests
from dotenv import load_dotenv

ROOT = r"C:\jun-go\ai-sales-assistant"
ENV_PATH = os.path.join(ROOT, ".env")
CLOUD_BASE = "https://kriffi-ai-sales-assistant.onrender.com"
load_dotenv(ENV_PATH)


def verify_llm():
    key = os.environ.get("LLM_API_KEY", "").strip()
    base = os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    model = os.environ.get("LLM_MODEL", "llama-3.3-70b-versatile").strip()
    if not key:
        print("[SKIP] LLM_API_KEY is empty in .env — skipping real LLM check.")
        return False
    r = requests.post(
        f"{base}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": model, "temperature": 0, "max_tokens": 30, "messages": [{"role": "user", "content": "Ответь одним словом: ОК"}]},
        timeout=20,
    )
    print(f"[LLM CHECK] {model} -> HTTP {r.status_code}")
    if r.status_code == 200:
        d = r.json()
        print("  Reply:", d["choices"][0]["message"]["content"].strip(), "| usage:", d.get("usage"))
        return True
    print("  Error:", r.text[:250])
    return False


def configure_telegram_and_cloud_webhook():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("[SKIP] TELEGRAM_BOT_TOKEN is empty in .env — skipping Telegram setup.")
        return False

    tg_api = f"https://api.telegram.org/bot{token}"
    me = requests.get(f"{tg_api}/getMe", timeout=15).json()
    if not me.get("ok"):
        raise RuntimeError(f"Telegram getMe failed: {me}")
    bot_user = me["result"]["username"]
    print(f"[TELEGRAM] Connected to @{bot_user}")

    commands = [
        {"command": "start", "description": "Начало работы и приветствие"},
        {"command": "products", "description": "Список продуктов FlowDesk"},
        {"command": "tariffs", "description": "Подбор и сравнение тарифов"},
        {"command": "renew", "description": "Продление подписки и расчёт"},
        {"command": "meeting", "description": "Запись, перенос или отмена встречи"},
        {"command": "manager", "description": "Связаться с менеджером"},
        {"command": "help", "description": "Справка по возможностям бота"},
        {"command": "reset", "description": "Сбросить контекст диалога"},
    ]
    requests.post(f"{tg_api}/setMyCommands", json={"commands": commands}, timeout=15).raise_for_status()
    requests.post(
        f"{tg_api}/setMyShortDescription",
        json={"short_description": "FlowDesk AI Sales Assistant — подбор тарифов, консультации (RAG), продления и запись на демо."},
        timeout=15,
    )
    requests.post(
        f"{tg_api}/setMyDescription",
        json={
            "description": (
                "Учебный мультиагентный ИИ-ассистент продаж компании FlowDesk (n8n + PostgreSQL + RAG + LLM).\n"
                "Пишите обычным языком или используйте команды /products, /tariffs, /renew, /meeting, /manager.\n"
                "Все данные и цены являются синтетическими (демо-проект)."
            )
        },
        timeout=15,
    )
    print("[TELEGRAM] Commands and descriptions configured.")

    # Attach credential to Cloud Render n8n & activate 01b — Telegram Bot Gateway
    s = requests.Session()
    r_login = s.post(
        f"{CLOUD_BASE}/rest/login",
        json={"emailOrLdapLoginId": os.environ["N8N_OWNER_EMAIL"], "password": os.environ["N8N_OWNER_PASSWORD"]},
        timeout=30,
    )
    r_login.raise_for_status()

    creds = s.get(f"{CLOUD_BASE}/rest/credentials", timeout=20).json().get("data", [])
    tg_cred = next((c for c in creds if c.get("name") == "FlowDesk Telegram Bot"), None)
    if not tg_cred:
        rc = s.post(
            f"{CLOUD_BASE}/rest/credentials",
            json={"name": "FlowDesk Telegram Bot", "type": "telegramApi", "data": {"accessToken": token}},
            timeout=20,
        )
        rc.raise_for_status()
        tg_cred = rc.json().get("data", {})
    tg_cred_ref = {"telegramApi": {"id": str(tg_cred["id"]), "name": "FlowDesk Telegram Bot"}}

    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from deploy_agent_workflows import build_01b_telegram_gateway
    from setup_and_deploy_cloud_n8n import upsert_cloud_wf

    cloud_api_key = os.environ["N8N_CLOUD_API_KEY"]
    H = {"X-N8N-API-KEY": cloud_api_key}
    wfs = requests.get(f"{CLOUD_BASE}/api/v1/workflows?limit=100", headers=H, timeout=20).json().get("data", [])
    err_wf = next(w for w in wfs if w["name"] == "11 — Error Handler & DB Maintenance")
    wf_tg = build_01b_telegram_gateway(err_wf["id"], tg_cred_ref)
    upsert_cloud_wf(cloud_api_key, wf_tg, activate=True)

    wh = requests.get(f"{tg_api}/getWebhookInfo", timeout=15).json()
    print("[TELEGRAM WEBHOOK INFO]", wh.get("result", {}).get("url"), "| pending:", wh.get("result", {}).get("pending_update_count"))
    return True


def main():
    llm_ok = verify_llm()
    tg_ok = configure_telegram_and_cloud_webhook()
    if llm_ok:
        py = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
        print("\n=== Running 55-scenario REAL_LLM evaluation (v2.0) against local n8n ===")
        subprocess.run([py, os.path.join(ROOT, "tests", "run_evaluation.py"), "--base-url", "http://localhost:5678", "--prompt-version", "v2.0", "--tag", "local_real_v2"], check=True)
        print("\n=== Running 55-scenario REAL_LLM evaluation (v1.0) for A/B comparison ===")
        subprocess.run([py, os.path.join(ROOT, "tests", "run_evaluation.py"), "--base-url", "http://localhost:5678", "--prompt-version", "v1.0", "--tag", "local_real_v1"], check=True)
    print(f"\nDONE! llm_ok={llm_ok}, telegram_ok={tg_ok}")


if __name__ == "__main__":
    main()
