"""
Applies SQL migrations in database/migrations/*.sql idempotently to BOTH:
  - Local Docker PostgreSQL 18 (flowdesk-postgres)
  - Cloud Neon PostgreSQL 18 (via Neon Serverless HTTPS /sql API)
Also verifies least-privilege access for flowdesk_app and flowdesk_readonly.
"""
import glob
import os
import re
import sys
import urllib.parse
import psycopg
import requests
from dotenv import load_dotenv

ENV_PATH = r"C:\jun-go\ai-sales-assistant\.env"
MIGRATIONS_DIR = r"C:\jun-go\ai-sales-assistant\database\migrations"
load_dotenv(ENV_PATH)


def split_sql_statements(sql_text: str):
    """Split SQL file into executable statements respecting $$ dollar-quoted blocks and single quotes."""
    stmts = []
    buf = []
    in_single = False
    in_line_comment = False
    dollar_tag = None
    i = 0
    n = len(sql_text)
    while i < n:
        ch = sql_text[i]
        nxt = sql_text[i + 1] if i + 1 < n else ""
        if in_line_comment:
            buf.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        if dollar_tag is not None:
            if sql_text.startswith(dollar_tag, i):
                buf.append(dollar_tag)
                i += len(dollar_tag)
                dollar_tag = None
                continue
            buf.append(ch)
            i += 1
            continue
        if in_single:
            buf.append(ch)
            if ch == "'" and nxt == "'":
                buf.append(nxt)
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue
        if ch == "-" and nxt == "-":
            in_line_comment = True
            buf.append("--")
            i += 2
            continue
        if ch == "'":
            in_single = True
            buf.append(ch)
            i += 1
            continue
        if ch == "$":
            m = re.match(r"\$[A-Za-z0-9_]*\$", sql_text[i:])
            if m:
                dollar_tag = m.group(0)
                buf.append(dollar_tag)
                i += len(dollar_tag)
                continue
        if ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                stmts.append(stmt + ";")
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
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
        raise RuntimeError(f"Neon SQL HTTP {r.status_code}: {r.text[:400]}\nQuery: {query[:200]}")
    return r.json()


def apply_local(files):
    u = os.environ["LOCAL_PG_ADMIN_USER"]
    p = urllib.parse.quote(os.environ["LOCAL_PG_ADMIN_PASSWORD"], safe="")
    db = os.environ["LOCAL_PG_DB"]
    conn_str = f"postgresql://{u}:{p}@127.0.0.1:5433/{db}"
    with psycopg.connect(conn_str, autocommit=True) as conn:
        with conn.cursor() as cur:
            for path in files:
                sql_text = open(path, encoding="utf-8").read()
                for stmt in split_sql_statements(sql_text):
                    cur.execute(stmt)
            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'flowdesk' AND table_type = 'BASE TABLE' ORDER BY table_name;"
            )
            tables = [r[0] for r in cur.fetchall()]
    print(f"[LOCAL PG18] Applied {len(files)} migrations -> {len(tables)} tables: {', '.join(tables)}")

    # Verify least-privilege app role works and readonly role cannot write
    app_u = os.environ["FLOWDESK_APP_USER"]
    app_p = urllib.parse.quote(os.environ["FLOWDESK_APP_PASSWORD"], safe="")
    ro_u = os.environ["FLOWDESK_RO_USER"]
    ro_p = urllib.parse.quote(os.environ["FLOWDESK_RO_PASSWORD"], safe="")
    with psycopg.connect(f"postgresql://{app_u}:{app_p}@127.0.0.1:5433/{db}") as c:
        with c.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM products;")
            print(f"[LOCAL PG18] Role {app_u} SELECT OK (products={cur.fetchone()[0]})")
            try:
                cur.execute("DROP TABLE products;")
                raise RuntimeError("SECURITY FAIL: flowdesk_app should NOT be able to DROP TABLE!")
            except psycopg.errors.InsufficientPrivilege:
                c.rollback()
                print(f"[LOCAL PG18] Role {app_u} DROP TABLE blocked OK")
    with psycopg.connect(f"postgresql://{ro_u}:{ro_p}@127.0.0.1:5433/{db}") as c:
        with c.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM products;")
            try:
                cur.execute("INSERT INTO products (code, name, category, short_description, full_description) VALUES ('X','X','X','X','X');")
                raise RuntimeError("SECURITY FAIL: flowdesk_readonly should NOT be able to INSERT!")
            except psycopg.errors.InsufficientPrivilege:
                c.rollback()
                print(f"[LOCAL PG18] Role {ro_u} read-only enforcement OK")


def apply_neon(files):
    for path in files:
        sql_text = open(path, encoding="utf-8").read()
        for stmt in split_sql_statements(sql_text):
            neon_sql(stmt)
    rows = neon_sql(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'flowdesk' AND table_type = 'BASE TABLE' ORDER BY table_name;"
    ).get("rows", [])
    tables = [r["table_name"] for r in rows]
    print(f"[NEON  PG18] Applied {len(files)} migrations -> {len(tables)} tables: {', '.join(tables)}")


def main():
    targets = sys.argv[1:] or ["local", "neon"]
    files = sorted(glob.glob(os.path.join(MIGRATIONS_DIR, "*.sql")))
    if "local" in targets:
        apply_local(files)
    if "neon" in targets:
        apply_neon(files)


if __name__ == "__main__":
    main()
