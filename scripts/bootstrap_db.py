"""
Idempotent bootstrap script for PostgreSQL schemas, extensions, and least-privilege roles.
Runs identically against:
  1) Local Docker PostgreSQL 18 (flowdesk-postgres, 127.0.0.1:5433) via psycopg
  2) Cloud Neon PostgreSQL 18 (ai-sales-assistant) via Neon Serverless HTTPS /sql API
Never prints passwords or connection strings.
"""
import os
import sys
import urllib.parse
import psycopg
import requests
from dotenv import load_dotenv

ENV_PATH = r"C:\jun-go\ai-sales-assistant\.env"
load_dotenv(ENV_PATH)


def build_bootstrap_statements(db_name: str, n8n_user: str, n8n_pass: str, app_user: str, app_pass: str, ro_user: str, ro_pass: str):
    # Escape single quotes for SQL literals
    def q(v: str) -> str:
        return "'" + v.replace("'", "''") + "'"

    return [
        # Extensions
        "CREATE EXTENSION IF NOT EXISTS pgcrypto;",
        "CREATE EXTENSION IF NOT EXISTS pg_trgm;",
        "CREATE EXTENSION IF NOT EXISTS unaccent;",
        "CREATE EXTENSION IF NOT EXISTS vector;",
        # Roles (idempotent)
        f"""
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = {q(n8n_user)}) THEN
            EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE', {q(n8n_user)}, {q(n8n_pass)});
          ELSE
            EXECUTE format('ALTER ROLE %I WITH LOGIN PASSWORD %L', {q(n8n_user)}, {q(n8n_pass)});
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = {q(app_user)}) THEN
            EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE', {q(app_user)}, {q(app_pass)});
          ELSE
            EXECUTE format('ALTER ROLE %I WITH LOGIN PASSWORD %L', {q(app_user)}, {q(app_pass)});
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = {q(ro_user)}) THEN
            EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE', {q(ro_user)}, {q(ro_pass)});
          ELSE
            EXECUTE format('ALTER ROLE %I WITH LOGIN PASSWORD %L', {q(ro_user)}, {q(ro_pass)});
          END IF;
        END $$;
        """,
        # Separate schemas: n8n (n8n internal metadata) and flowdesk (business data)
        "CREATE SCHEMA IF NOT EXISTS n8n;",
        "CREATE SCHEMA IF NOT EXISTS flowdesk;",
        # Database connect privileges (n8n runs CREATE SCHEMA IF NOT EXISTS on startup, requiring CREATE on database)
        f"GRANT CONNECT, CREATE ON DATABASE {db_name} TO {n8n_user};",
        f"GRANT CONNECT ON DATABASE {db_name} TO {app_user}, {ro_user};",
        # Isolate n8n schema strictly to n8n service role
        "REVOKE ALL ON SCHEMA n8n FROM PUBLIC;",
        f"GRANT ALL PRIVILEGES ON SCHEMA n8n TO {n8n_user};",
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA n8n GRANT ALL ON TABLES TO {n8n_user};",
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA n8n GRANT ALL ON SEQUENCES TO {n8n_user};",
        f"ALTER ROLE {n8n_user} SET search_path = n8n, public;",
        # FlowDesk schema privileges
        "REVOKE ALL ON SCHEMA flowdesk FROM PUBLIC;",
        f"GRANT USAGE ON SCHEMA flowdesk TO {app_user}, {ro_user};",
        f"GRANT USAGE ON SCHEMA public TO {n8n_user}, {app_user}, {ro_user};",
        f"ALTER ROLE {app_user} SET search_path = flowdesk, public;",
        f"ALTER ROLE {ro_user} SET search_path = flowdesk, public;",
    ]


def run_local(stmts):
    u = os.environ["LOCAL_PG_ADMIN_USER"]
    p = urllib.parse.quote(os.environ["LOCAL_PG_ADMIN_PASSWORD"], safe="")
    db = os.environ["LOCAL_PG_DB"]
    conn_str = f"postgresql://{u}:{p}@127.0.0.1:5433/{db}"
    with psycopg.connect(conn_str, autocommit=True) as conn:
        with conn.cursor() as cur:
            for s in stmts:
                cur.execute(s)
            cur.execute("SELECT extname, extversion FROM pg_extension WHERE extname IN ('vector','pg_trgm','unaccent','pgcrypto') ORDER BY extname;")
            exts = cur.fetchall()
            cur.execute("SELECT schema_name FROM information_schema.schemata WHERE schema_name IN ('n8n','flowdesk') ORDER BY schema_name;")
            schemas = [r[0] for r in cur.fetchall()]
    print(f"[LOCAL PG18] Bootstrap OK | schemas={schemas} | extensions={exts}")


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
        timeout=20,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Neon SQL HTTP {r.status_code}: {r.text[:300]}")
    return r.json()


def run_neon(stmts):
    for s in stmts:
        neon_sql(s)
    exts = neon_sql("SELECT extname, extversion FROM pg_extension WHERE extname IN ('vector','pg_trgm','unaccent','pgcrypto') ORDER BY extname;").get("rows", [])
    schemas = [r["schema_name"] for r in neon_sql("SELECT schema_name FROM information_schema.schemata WHERE schema_name IN ('n8n','flowdesk') ORDER BY schema_name;").get("rows", [])]
    print(f"[NEON  PG18] Bootstrap OK | schemas={schemas} | extensions={exts}")


def main():
    targets = sys.argv[1:] or ["local", "neon"]
    n8n_u, n8n_p = os.environ["FLOWDESK_N8N_USER"], os.environ["FLOWDESK_N8N_PASSWORD"]
    app_u, app_p = os.environ["FLOWDESK_APP_USER"], os.environ["FLOWDESK_APP_PASSWORD"]
    ro_u, ro_p = os.environ["FLOWDESK_RO_USER"], os.environ["FLOWDESK_RO_PASSWORD"]

    if "local" in targets:
        stmts_local = build_bootstrap_statements(os.environ["LOCAL_PG_DB"], n8n_u, n8n_p, app_u, app_p, ro_u, ro_p)
        run_local(stmts_local)
    if "neon" in targets:
        stmts_neon = build_bootstrap_statements(os.environ["NEON_DB"], n8n_u, n8n_p, app_u, app_p, ro_u, ro_p)
        run_neon(stmts_neon)


if __name__ == "__main__":
    main()
