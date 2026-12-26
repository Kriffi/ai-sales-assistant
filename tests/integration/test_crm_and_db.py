"""Live integration tests against Local PostgreSQL 18 and n8n CRM REST API."""
import os
import urllib.parse
import uuid
import psycopg
import requests
from dotenv import load_dotenv

ROOT = r"C:\jun-go\ai-sales-assistant"
load_dotenv(os.path.join(ROOT, ".env"))

BASE_API = "http://localhost:5678/webhook/api"
HEADERS = {"X-API-Key": os.environ["CRM_API_KEY"]}


def test_crm_auth_rejects_bad_key():
    r = requests.get(f"{BASE_API}/products", headers={"X-API-Key": "bad-key"}, timeout=10)
    assert r.status_code == 401


def test_crm_products_and_tariffs_ground_truth():
    r = requests.get(f"{BASE_API}/products", headers=HEADERS, timeout=10)
    assert r.status_code == 200
    assert r.json()["count"] == 4

    rt = requests.get(f"{BASE_API}/tariffs?product=FlowDocs&employees=25&operations=1500", headers=HEADERS, timeout=10)
    assert rt.status_code == 200
    tariffs = rt.json()["data"]
    assert len(tariffs) >= 1
    assert tariffs[0]["tariff_name"] == "Бизнес"
    assert float(tariffs[0]["price_monthly"]) == 7900.0


def test_crm_subscription_deterministic_quote_and_discount_guard():
    r = requests.get(f"{BASE_API}/subscriptions/15?period=year", headers=HEADERS, timeout=10)
    assert r.status_code == 200
    d = r.json()["data"]
    assert float(d["final_price"]) == 75050.0
    assert d["needs_manager_approval"] is False

    r2 = requests.get(f"{BASE_API}/subscriptions/15?period=year&discount_pct=25", headers=HEADERS, timeout=10)
    assert r2.status_code == 200
    assert r2.json()["data"]["needs_manager_approval"] is True


def test_crm_lead_idempotency_prevents_duplicates():
    ikey = "pytest-lead-" + str(uuid.uuid4())[:10]
    payload = {"idempotency_key": ikey, "customer_id": 12, "product_code": "FlowCRM", "stage": "qualifying"}
    r1 = requests.post(f"{BASE_API}/leads", headers=HEADERS, json=payload, timeout=10)
    r2 = requests.post(f"{BASE_API}/leads", headers=HEADERS, json=payload, timeout=10)
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r1.json()["data"]["id"] == r2.json()["data"]["id"]
    assert r2.json()["idempotent_replay"] is True


def test_crm_double_booking_blocked_with_409():
    r = requests.post(
        f"{BASE_API}/meetings",
        headers=HEADERS,
        json={"idempotency_key": "pytest-409-" + str(uuid.uuid4())[:8], "customer_id": 12, "slot_id": 1, "topic": "Double book check"},
        timeout=10,
    )
    assert r.status_code == 409


def test_db_least_privilege_roles_enforced():
    db = os.environ["LOCAL_PG_DB"]
    ro_u = os.environ["FLOWDESK_RO_USER"]
    ro_p = urllib.parse.quote(os.environ["FLOWDESK_RO_PASSWORD"], safe="")
    with psycopg.connect(f"postgresql://{ro_u}:{ro_p}@127.0.0.1:5433/{db}") as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM flowdesk.tariffs;")
            assert cur.fetchone()[0] == 16
            failed_write = False
            try:
                cur.execute("DELETE FROM flowdesk.tariffs WHERE id = 1;")
            except psycopg.errors.InsufficientPrivilege:
                conn.rollback()
                failed_write = True
            assert failed_write, "Read-only role must NOT be able to DELETE"
