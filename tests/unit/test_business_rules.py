"""Unit tests for FlowDesk project artifacts, security hygiene, prompts, and workflow JSONs."""
import glob
import json
import os
import re

ROOT = r"C:\jun-go\ai-sales-assistant"


def test_no_secrets_in_tracked_files():
    secret_rx = re.compile(
        r"(npg_[A-Za-z0-9]{8,}|gsk_[A-Za-z0-9]{15,}|sk-or-v1-[A-Za-z0-9]{15,}|fd_crm_[A-Za-z0-9]{16,}|[0-9]{8,11}:AA[A-Za-z0-9_-]{30,})"
    )
    checked = 0
    for folder in ["workflows", "prompts", "database", "postman", "api", "analytics", "docs", "knowledge-base"]:
        for path in glob.glob(os.path.join(ROOT, folder, "**", "*.*"), recursive=True):
            if path.endswith((".png", ".jpg", ".docx", ".pdf")):
                continue
            txt = open(path, encoding="utf-8", errors="ignore").read()
            assert not secret_rx.search(txt), f"Secret pattern found in {path}"
            checked += 1
    assert checked >= 30


def test_all_exported_workflows_valid_json():
    wf_files = glob.glob(os.path.join(ROOT, "workflows", "**", "*.json"), recursive=True)
    assert len(wf_files) >= 12, f"Expected >= 12 workflows, got {len(wf_files)}"
    for path in wf_files:
        data = json.load(open(path, encoding="utf-8"))
        assert "name" in data and "nodes" in data and "connections" in data, f"Invalid workflow JSON: {path}"
        assert len(data["nodes"]) >= 3, f"Too few nodes in {path}"
        # Verify sanitized credential IDs
        for n in data["nodes"]:
            for ctype, cval in (n.get("credentials") or {}).items():
                assert str(cval.get("id", "")).startswith("REPLACE_WITH_"), f"Unsanitized cred id in {path}"


def test_knowledge_base_has_20_documents():
    kb_files = glob.glob(os.path.join(ROOT, "knowledge-base", "kb-*.md"))
    assert len(kb_files) >= 20, f"Expected >= 20 KB docs, got {len(kb_files)}"
    for p in kb_files:
        content = open(p, encoding="utf-8").read().strip()
        assert len(content) >= 300, f"KB doc too short: {p}"


def test_prompts_have_mandatory_sections():
    prompt_files = glob.glob(os.path.join(ROOT, "prompts", "*.md"))
    assert len(prompt_files) >= 9
    required_headings = ["Роль", "Цель", "Входные данные", "Ограничения", "Формат ответа", "Примеры"]
    for p in prompt_files:
        txt = open(p, encoding="utf-8").read()
        for h in required_headings:
            assert h in txt, f"Prompt {p} missing mandatory section: {h}"


def test_55_unique_test_scenarios():
    sc_path = os.path.join(ROOT, "tests", "scenarios", "test_scenarios_55.json")
    scenarios = json.load(open(sc_path, encoding="utf-8"))
    assert len(scenarios) >= 50
    codes = [s["case_code"] for s in scenarios]
    msgs = [s["input_message"] for s in scenarios]
    assert len(set(codes)) == len(codes), "Duplicate case_code"
    assert len(set(msgs)) >= 50, "Test messages should be unique"
