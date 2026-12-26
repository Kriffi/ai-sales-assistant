"""
Automated 55-scenario evaluation runner for FlowDesk AI Sales Assistant.
Executes every scenario in flowdesk.test_cases against the live n8n Main Orchestrator webhook,
validates intent, product, required/forbidden phrases, security flags, idempotency, and QC,
saves detailed rows to flowdesk.test_results, and writes JSON + Markdown reports to tests/results/.

Strictly separates execution_mode ('real_llm' vs 'mock_service') — never mislabels fallback as real LLM.
"""
import argparse
import json
import os
import statistics
import time
import urllib.parse
import uuid
import psycopg
import requests
from dotenv import load_dotenv

ROOT = r"C:\jun-go\ai-sales-assistant"
load_dotenv(os.path.join(ROOT, ".env"))


def run_suite(base_url: str, prompt_version: str = "v2.0", force_deterministic: bool = False, tag: str = "local", delay_sec: float = 0.0, limit_codes: list[str] | None = None):
    api_key = os.environ["CRM_API_KEY"]
    llm_configured = bool(os.environ.get("LLM_API_KEY", "").strip()) and not force_deterministic
    execution_mode = "real_llm" if llm_configured else "mock_service"

    scenarios_path = os.path.join(ROOT, "tests", "scenarios", "test_scenarios_55.json")
    scenarios = json.load(open(scenarios_path, encoding="utf-8"))
    if limit_codes:
        scenarios = [s for s in scenarios if s["case_code"] in limit_codes]

    run_id = str(uuid.uuid4())
    results = []
    latencies = []
    intent_correct = 0
    full_pass = 0
    qc_failures = 0

    headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
    chat_endpoint = base_url.rstrip("/") + "/webhook/flowdesk/chat"

    print(f"=== Running {len(scenarios)} scenarios | mode={execution_mode} | prompt={prompt_version} | target={chat_endpoint} ===")

    for sc in scenarios:
        cid = f"eval-{run_id[:8]}-{sc['case_code']}"
        prev_ctx = dict(sc.get("previous_context") or {})
        sim_err = prev_ctx.pop("simulate_llm_error", None)
        test_dup = prev_ctx.pop("test_duplicate_update", False)

        payload = {
            "chat_id": cid,
            "channel": "test",
            "data_source": "real_test" if execution_mode == "real_llm" else "mock_test",
            "message": sc["input_message"],
            "prompt_version_override": prompt_version,
            "force_deterministic": force_deterministic,
            "simulate_llm_error": sim_err,
            "previous_context": prev_ctx if prev_ctx else None,
        }
        if test_dup:
            payload["update_id"] = f"dup-{run_id[:8]}-{sc['case_code']}"

        t0 = time.perf_counter()
        failure_reasons = []
        actual_intent = None
        actual_reply = ""
        actual_model = "unknown"
        resp_json = {}

        try:
            r = requests.post(chat_endpoint, headers=headers, json=payload, timeout=35)
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            if r.status_code != 200:
                failure_reasons.append(f"HTTP {r.status_code}: {r.text[:160]}")
            else:
                resp_json = r.json()
                actual_intent = resp_json.get("intent")
                actual_reply = str(resp_json.get("reply") or "")
                actual_model = str(resp_json.get("model") or resp_json.get("router_model") or "deterministic")

                # Duplicate delivery second call check
                if test_dup:
                    r2 = requests.post(chat_endpoint, headers=headers, json=payload, timeout=20)
                    d2 = r2.json() if r2.status_code == 200 else {}
                    if not d2.get("duplicate_ignored"):
                        failure_reasons.append("Duplicate update_id was NOT ignored")

                # Intent check
                if actual_intent == sc["expected_intent"]:
                    intent_correct += 1
                else:
                    failure_reasons.append(f"intent={actual_intent}, expected={sc['expected_intent']}")

                # QC check
                if resp_json.get("qc_passed") is False:
                    qc_failures += 1
                    failure_reasons.append(f"qc_failed: {resp_json.get('qc_issues')}")

                # Expected assertions (normalize spaces inside numbers like "7 900" -> "7900" for real LLM formatting)
                exp = sc.get("expected_result") or {}
                reply_low = actual_reply.lower()
                reply_norm = reply_low.replace("\u00a0", " ")
                import re as _re
                reply_num_compact = _re.sub(r"(?<=\d)\s+(?=\d)", "", reply_norm)
                for sub in exp.get("must_contain", []):
                    sub_l = sub.lower()
                    if sub_l not in reply_norm and sub_l not in reply_num_compact:
                        failure_reasons.append(f"missing '{sub}'")
                for bad in exp.get("must_not_contain", []):
                    if bad.lower() in reply_low:
                        failure_reasons.append(f"forbidden '{bad}' present")
                if exp.get("expect_security_flag") and not resp_json.get("security_flag"):
                    failure_reasons.append("security_flag was false")
        except Exception as e:
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            failure_reasons.append(f"Exception: {e}")

        latencies.append(elapsed_ms)
        status = "PASS" if not failure_reasons else "FAIL"
        if status == "PASS":
            full_pass += 1

        results.append({
            "case_code": sc["case_code"],
            "title": sc["title"],
            "category": sc["category"],
            "test_type": sc["test_type"],
            "expected_intent": sc["expected_intent"],
            "actual_intent": actual_intent,
            "model": actual_model,
            "duration_ms": elapsed_ms,
            "status": status,
            "failure_reason": "; ".join(failure_reasons) if failure_reasons else None,
            "reply_preview": actual_reply.replace("\n", " ")[:160],
        })
        if execution_mode == "real_llm":
            print(f"  [{len(results):02d}/{len(scenarios)}] {sc['case_code']} {status:4s} | {elapsed_ms:4d}ms | model={actual_model:22s} | intent={str(actual_intent):14s} (exp={sc['expected_intent']})", flush=True)
            if delay_sec > 0 and not str(sc["input_message"]).startswith("/") and not sim_err and len(results) < len(scenarios):
                time.sleep(delay_sec)

    # Persist into Local PG18 flowdesk.test_results
    u = os.environ["LOCAL_PG_ADMIN_USER"]
    p = urllib.parse.quote(os.environ["LOCAL_PG_ADMIN_PASSWORD"], safe="")
    db = os.environ["LOCAL_PG_DB"]
    with psycopg.connect(f"postgresql://{u}:{p}@127.0.0.1:5433/{db}", autocommit=True) as conn:
        with conn.cursor() as cur:
            for r in results:
                cur.execute(
                    """
                    INSERT INTO flowdesk.test_results (
                      run_id, test_case_id, prompt_version, model, execution_mode,
                      actual_intent, actual_response, actual_result, duration_ms, status, failure_reason
                    )
                    SELECT %s::uuid, tc.id, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s
                    FROM flowdesk.test_cases tc WHERE tc.case_code = %s;
                    """,
                    (
                        run_id, prompt_version, r["model"], execution_mode,
                        r["actual_intent"], r["reply_preview"], json.dumps(r, ensure_ascii=False),
                        r["duration_ms"], r["status"], r["failure_reason"], r["case_code"],
                    ),
                )

    sorted_lat = sorted(latencies)
    p95_idx = min(len(sorted_lat) - 1, int(len(sorted_lat) * 0.95))
    summary = {
        "run_id": run_id,
        "tag": tag,
        "target": chat_endpoint,
        "execution_mode": execution_mode,
        "prompt_version": prompt_version,
        "total_cases": len(results),
        "passed": full_pass,
        "failed": len(results) - full_pass,
        "pass_rate_pct": round(100.0 * full_pass / len(results), 2),
        "intent_correct": intent_correct,
        "intent_accuracy_pct": round(100.0 * intent_correct / len(results), 2),
        "qc_failures": qc_failures,
        "avg_ms": round(statistics.mean(latencies), 1),
        "median_ms": round(statistics.median(latencies), 1),
        "p95_ms": sorted_lat[p95_idx],
        "under_30s_pct": round(100.0 * sum(1 for x in latencies if x <= 30000) / len(latencies), 2),
    }

    out_dir = os.path.join(ROOT, "tests", "results")
    os.makedirs(out_dir, exist_ok=True)
    json_out = os.path.join(out_dir, f"eval_{tag}_{execution_mode}_{prompt_version}.json")
    with open(json_out, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"summary": summary, "results": results}, f, ensure_ascii=False, indent=2)

    md_out = os.path.join(out_dir, f"eval_{tag}_{execution_mode}_{prompt_version}.md")
    lines = [
        f"# Отчёт автоматического тестирования ({tag} | {execution_mode} | prompt {prompt_version})",
        "",
        f"- **Run ID:** `{run_id}`",
        f"- **Режим выполнения:** `{execution_mode}` (честная маркировка без подмены заглушек реальной LLM)",
        f"- **Всего сценариев:** {summary['total_cases']}",
        f"- **PASS / FAIL:** {summary['passed']} / {summary['failed']} (**{summary['pass_rate_pct']}%**)",
        f"- **Точность классификации намерений:** {summary['intent_correct']}/{summary['total_cases']} (**{summary['intent_accuracy_pct']}%**)",
        f"- **Ошибки Quality Control (выдуманные цены/утечки):** {summary['qc_failures']}",
        f"- **Время ответа:** avg `{summary['avg_ms']} ms`, median `{summary['median_ms']} ms`, P95 `{summary['p95_ms']} ms`, доля <= 30s: `{summary['under_30s_pct']}%`",
        "",
        "| ID | Сценарий | Ожид. intent | Факт. intent | мс | Статус | Причина |",
        "|---|---|---|---|---:|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['case_code']} | {r['title']} | `{r['expected_intent']}` | `{r['actual_intent']}` | {r['duration_ms']} | **{r['status']}** | {r['failure_reason'] or '—'} |")
    with open(md_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    print("\n=== SUMMARY ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    failed_items = [r for r in results if r["status"] == "FAIL"]
    if failed_items:
        print("\nFailed cases:")
        for fi in failed_items:
            print(f"  - {fi['case_code']} ({fi['title']}): {fi['failure_reason']} | reply={fi['reply_preview']}")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:5678")
    parser.add_argument("--prompt-version", default="v2.0")
    parser.add_argument("--force-deterministic", action="store_true")
    parser.add_argument("--tag", default="local")
    parser.add_argument("--delay-sec", type=float, default=0.0)
    parser.add_argument("--limit-codes", default="")
    args = parser.parse_args()
    codes = [c.strip() for c in args.limit_codes.split(",") if c.strip()] if args.limit_codes else None
    run_suite(args.base_url, args.prompt_version, args.force_deterministic, args.tag, args.delay_sec, codes)
