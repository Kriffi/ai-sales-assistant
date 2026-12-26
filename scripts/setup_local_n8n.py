"""
Sets up the local n8n 3.7.6 instance programmatically (idempotent):
  1) Creates owner account from .env (N8N_OWNER_EMAIL / N8N_OWNER_PASSWORD) if not already set up
  2) Logs in and obtains session cookie
  3) Creates/ensures an n8n Public API key and saves N8N_LOCAL_API_KEY to .env (never printed!)
  4) Creates/ensures the 'FlowDesk PostgreSQL (App)' credential using least-privilege role flowdesk_app
"""
import os
import requests
from dotenv import load_dotenv

ENV_PATH = r"C:\jun-go\ai-sales-assistant\.env"
load_dotenv(ENV_PATH)

BASE = "http://localhost:5678"
EMAIL = os.environ["N8N_OWNER_EMAIL"]
PASSWORD = os.environ["N8N_OWNER_PASSWORD"]


def set_env_var(key: str, value: str):
    lines = open(ENV_PATH, encoding="utf-8").read().splitlines()
    found = False
    out = []
    for line in lines:
        if line.startswith(f"{key}="):
            out.append(f"{key}={value}")
            found = True
        else:
            out.append(line)
    if not found:
        out.append(f"{key}={value}")
    with open(ENV_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")


def main():
    s = requests.Session()
    # 1. Check settings to see if owner setup is needed
    st = s.get(f"{BASE}/rest/settings", timeout=10).json()
    data = st.get("data", st)
    um = data.get("userManagement", {})
    if um.get("showSetupOnFirstLoad", False):
        r = s.post(
            f"{BASE}/rest/owner/setup",
            json={
                "email": EMAIL,
                "firstName": "Egor",
                "lastName": "FlowDesk",
                "password": PASSWORD,
            },
            timeout=15,
        )
        print("Owner setup HTTP:", r.status_code)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"Owner setup failed: {r.text[:300]}")
    else:
        print("Owner account already initialized.")

    # 2. Login
    r = s.post(
        f"{BASE}/rest/login",
        json={"emailOrLdapLoginId": EMAIL, "password": PASSWORD},
        timeout=15,
    )
    print("Login HTTP:", r.status_code)
    if r.status_code != 200:
        raise RuntimeError(f"Login failed: {r.text[:300]}")

    # 3. Create API key if not already present in .env
    existing_key = os.environ.get("N8N_LOCAL_API_KEY", "").strip()
    if not existing_key:
        r_scopes = s.get(f"{BASE}/rest/api-keys/scopes", timeout=10)
        scopes = []
        if r_scopes.status_code == 200:
            sd = r_scopes.json()
            scopes = sd.get("data", sd) if isinstance(sd, dict) else sd
        payload = {"label": "flowdesk-automation", "expiresAt": None}
        if scopes and isinstance(scopes, list):
            payload["scopes"] = scopes
        r_key = s.post(f"{BASE}/rest/api-keys", json=payload, timeout=15)
        print("Create API key HTTP:", r_key.status_code)
        if r_key.status_code in (200, 201):
            kd = r_key.json().get("data", {})
            raw_key = kd.get("rawApiKey") or kd.get("apiKey")
            if raw_key:
                set_env_var("N8N_LOCAL_API_KEY", raw_key)
                existing_key = raw_key
                print("Saved N8N_LOCAL_API_KEY to .env (redacted).")

    # 4. Ensure FlowDesk PostgreSQL credential (least-privilege role flowdesk_app!)
    r_creds = s.get(f"{BASE}/rest/credentials", timeout=15)
    creds = r_creds.json().get("data", []) if r_creds.status_code == 200 else []
    pg_cred = next((c for c in creds if c.get("name") == "FlowDesk PostgreSQL"), None)
    if not pg_cred:
        r_create = s.post(
            f"{BASE}/rest/credentials",
            json={
                "name": "FlowDesk PostgreSQL",
                "type": "postgres",
                "data": {
                    "host": "postgres",
                    "database": os.environ["LOCAL_PG_DB"],
                    "user": os.environ["FLOWDESK_APP_USER"],
                    "password": os.environ["FLOWDESK_APP_PASSWORD"],
                    "port": 5432,
                    "ssl": "disable",
                    "allowUnauthorizedCerts": False,
                    "sshTunnel": False,
                },
            },
            timeout=15,
        )
        print("Create PostgreSQL credential HTTP:", r_create.status_code)
        if r_create.status_code in (200, 201):
            pg_cred = r_create.json().get("data", {})
    if pg_cred:
        set_env_var("N8N_PG_CREDENTIAL_ID", str(pg_cred["id"]))
        print(f"PostgreSQL credential ready: id={pg_cred['id']}, name={pg_cred['name']}")

    # 5. Verify Public API v1 works with key
    if existing_key:
        r_v1 = requests.get(
            f"{BASE}/api/v1/workflows",
            headers={"X-N8N-API-KEY": existing_key},
            timeout=10,
        )
        print("Public API /api/v1/workflows HTTP:", r_v1.status_code, "| count:", len(r_v1.json().get("data", [])))


if __name__ == "__main__":
    main()
