# -*- coding: utf-8 -*-
"""
Generates:
  1. docs/interview/INTERVIEW.md (52 structured questions + 1/3/10-min pitches + employer demo + self-study checklist)
  2. AI-Sales-Assistant-Полное-руководство.docx (saved to docs/learning/ AND C:\\Users\\epods\\Desktop\\)
  3. AI-Sales-Assistant-Interview.docx (saved to docs/interview/ AND C:\\Users\\epods\\Desktop\\)
"""
import os
import re
import shutil
import sys
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = r"C:\jun-go\ai-sales-assistant"
DESKTOP = r"C:\Users\epods\Desktop"
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from interview_data_part1 import INTERVIEW_Q_PART1
from interview_data_part2 import INTERVIEW_Q_PART2

ALL_QUESTIONS = INTERVIEW_Q_PART1 + INTERVIEW_Q_PART2
assert len(ALL_QUESTIONS) == 52, f"Expected 52 questions, got {len(ALL_QUESTIONS)}"


PITCHES_MD = """## Самопрезентация проекта на собеседовании

### Питч на 1 минуту (для HR / первичного знакомства)
«Я разработал портфолио-проект **FlowDesk AI Sales Assistant** — мультиагентную систему автоматизации B2B-продаж на базе **n8n, PostgreSQL 18 (Neon), REST API, RAG и Redash** с нулевым бюджетом.
Система принимает обращения клиентов, классифицирует 9 типов намерений, квалифицирует лиды без повторных вопросов, подбирает тарифы и считает продления строго по данным из PostgreSQL (ИИ не придумывает цены), отвечает по базе знаний из 20 документов со ссылками на источники, атомарно бронирует встречи без двойных записей и передаёт сложные обращения менеджеру.
Архитектура включает 14 workflow в n8n, 20 таблиц БД, 9 эндпоинтов внутренней CRM API, 55 автоматизированных тестовых сценариев, дашборд Redash на 17 виджетов и облачное развёртывание на Render + Neon.»

### Питч на 3 минуты (для технического руководителя / тимлида)
«Моя цель была построить не игрушечного бота на одной ноде, а приближенную к продакшену мультиагентную систему под задачи Middle Low-code разработчика:
1. **Архитектура в n8n:** главный `01 — Main Orchestrator` + 8 дочерних sub-workflow (`Router`, `Qualification`, `Sales`, `Renewal`, `Knowledge/RAG`, `Meeting`, `Handoff`, `Quality Control`), плюс `10 — CRM REST API` (9 эндпоинтов), `01b — Telegram Gateway` и глобальный `11 — Error Handler`.
2. **Данные и надёжность:** PostgreSQL 18 с изолированными схемами `n8n` и `flowdesk` и тремя ролями по принципу наименьших привилегий (`flowdesk_n8n_svc`, `flowdesk_app`, `flowdesk_readonly`). Защита от двойного бронирования — транзакция `SELECT ... FOR UPDATE` (`409 Conflict`). Защита от дублей лидов и повторной доставки Telegram — `idempotency_key` и проверка `update_id`.
3. **Инженерная дисциплина:** мы не зовём LLM там, где надёжнее SQL/IF/JS — эксперимент H3 показал ускорение fast-path в **3.63 раза** (`72 мс` против `261.5 мс`). Реализовали защиту от Prompt Injection, независимый `Quality Control` сверяет цены с БД, а при деплое на Render Free (512 МБ RAM) диагностировали OOM на n8n 3.7.6 (659 MiB) и оптимизировали контейнер до `295.6 MiB` через `NODES_INCLUDE` и лимиты V8 heap.
4. **Тестирование и аналитика:** 11/11 pytest + 16/16 живых CRM API тестов + 55 сквозных сценариев с честным разделением режимов `mock_service` и `real_llm`, 3 проверенные бизнес-гипотезы и 17 виджетов в Redash.»

### Питч на 10 минут (глубокий технический разбор)
1. **Бизнес-задача (1 мин):** автоматизация продаж 4 B2B-продуктов (16 тарифов), снятие рутины с менеджеров, соблюдение SLA ≤ 30 с и 0% выдуманных цен.
2. **Схема данных PostgreSQL + Neon (2 мин):** 20 таблиц, ER-диаграмма, разделение схем и ролей, `calculate_renewal_quote`, `book_meeting_atomic` (`FOR UPDATE`), GIN-индекс FTS + `pgvector`.
3. **Оркестрация в n8n (2 мин):** путь сообщения от входа до QC, item linking, почему вынесли 8 агентов в sub-workflows, как настроен `11 — Error Handler`.
4. **LLM, RAG и безопасность (2 мин):** версионирование промтов `v1.0`/`v2.0`, Primary -> Fallback -> честный `deterministic_fallback`, улучшение RAG с 25% до 87.5% попаданий, блокировка prompt injection и изоляция по `chat_id`.
5. **Тесты, гипотезы, Redash и облако (3 мин):** 55 сценариев, H1/H2/H3, дашборд Redash, реальный кейс снижения RAM с 659 до 295 MiB на Render Free, честные ограничения бесплатного тарифа и план масштабирования в 10–100x (Queue Mode + Redis + PgBouncer).

---

## Сценарий живой демонстрации проекта работодателю (7–10 минут)

1. **GitHub и документация (1 мин):** открыть `https://github.com/Kriffi/ai-sales-assistant`, показать чистый `README.md`, 14 Topics, структуру папок, историю осмысленных Conventional Commits и отсутствие секретов.
2. **Визуальный оркестратор n8n (2 мин):** открыть `01 — Main Orchestrator` и `02 — Router Agent`, показать аккуратную раскладку слева направо, Sticky Notes, ветвление `Switch` на 9 намерений, цепочку Primary/Fallback LLM и `09 — Quality Control`.
3. **CRM REST API и защита от гонок (1.5 мин):** в Postman выполнить `GET /tariffs?product=FlowDocs`, `GET /subscriptions/15?period=year` (`75 050 ₽`), затем дважды `POST /leads` с одним `idempotency_key` (показать отсутствие дубля) и `POST /meetings` на занятый `slot_id=1` (показать `409 Conflict`).
4. **Живой диалог + Executions (2 мин):** отправить последовательно подбор тарифа -> вопрос по интеграции с 1С (показать ссылку `[KB-07]`) -> попытку Prompt Injection (показать безопасный отказ), затем открыть *Executions* и показать вход/выход нод.
5. **PostgreSQL + Redash (1.5 мин):** показать дашборд Redash (`17 виджетов`), SQL-запрос с P95 и сравнение гипотез H1/H2/H3.

---

## Честный план самостоятельной проработки для Егора

> Значительную часть кода и сборки workflow в этом проекте помог выполнить ИИ в режиме автопилота. Чтобы уверенно защитить проект на собеседовании и самостоятельно развивать его в работе, рекомендуется проработать руками 6 коротких практик:

1. **Прочитать и воспроизвести 3 ключевых workflow в редакторе n8n:** открыть `01 — Main Orchestrator`, `02 — Router Agent`, `04 — Sales Agent`; кликнуть в каждую ноду, посмотреть Expressions и `queryReplacement`.
2. **Сделать 1 живое изменение своими руками:** например, добавить новый тестовый тариф в `flowdesk.tariffs` через pgAdmin и убедиться, что бот сразу начал его предлагать без правки промтов.
3. **Поймать и разобрать учебную ошибку в Executions:** отправить некорректный JSON или неверный ключ, найти запуск в `Executions` и таблицу `flowdesk.workflow_errors`.
4. **Прогнать Postman Collection самостоятельно:** выполнить все 9 эндпоинтов локально и против облачного Render URL.
5. **Повторить вслух 1-мин и 3-мин питчи** и прогнать с ИИ тренировочное интервью по 10–15 вопросам из разделов 1–6.
6. **Подключить свой бесплатный ключ Groq и токен `@BotFather`** (инструкция в конце `README.md`) и прогнать 55 тестов в режиме `real_llm`, сравнив реальные цифры с `mock_service`.
"""


def build_interview_md() -> str:
    lines = [
        "# Подготовка к собеседованию — FlowDesk AI Sales Assistant (52 вопроса)",
        "",
        "Полное практическое руководство для подготовки Егора к собеседованию на позицию **Middle Low-code / AI Automation Developer**.",
        "Каждый из 52 вопросов привязан к реальным файлам, таблицам, нодам, метрикам и инженерным кейсам нашего проекта.",
        "",
        "---",
        "",
        PITCHES_MD.strip(),
        "",
        "---",
        "",
    ]
    current_sec = None
    for item in ALL_QUESTIONS:
        if item["section"] != current_sec:
            current_sec = item["section"]
            lines.append(f"## Раздел {current_sec}")
            lines.append("")
        lines.append(f"### {item['num']}. {item['q']}")
        lines.append("")
        lines.append(f"1. **Короткий ответ для собеседования:** {item['short']}")
        lines.append(f"2. **Подробное объяснение:** {item['detail']}")
        lines.append(f"3. **Реальный пример из проекта FlowDesk:** {item['example']}")
        lines.append(f"4. **Возможный уточняющий вопрос и ответ:** {item['followup']}")
        lines.append(f"5. **Типичная ошибка кандидата:** {item['mistake']}")
        lines.append(f"6. **Что показать вживую на демо:** {item['demo']}")
        lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines)


def setup_doc_styles(doc: Document):
    section = doc.sections[0]
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)

    for level, (size, color) in {
        "Heading 1": (18, RGBColor(0x0F, 0x3D, 0x6E)),
        "Heading 2": (14, RGBColor(0x1E, 0x5A, 0x8A)),
        "Heading 3": (11.5, RGBColor(0x11, 0x4B, 0x5F)),
    }.items():
        st = doc.styles[level]
        st.font.name = "Calibri"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = color


def shade_cell(cell, hex_color: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def add_code_block(doc: Document, code_lines: list[str]):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.2)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(6)
    pPr = p._p.get_or_add_pPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F3F4F6"/>')
    pPr.append(shd)
    run = p.add_run("\n".join(code_lines))
    run.font.name = "Consolas"
    run.font.size = Pt(8.8)
    run.font.color.rgb = RGBColor(0x11, 0x18, 0x27)


def add_formatted_runs(p, text: str):
    # Supports **bold** and `code` inline markdown
    tokens = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            r = p.add_run(tok[2:-2])
            r.bold = True
        elif tok.startswith("`") and tok.endswith("`"):
            r = p.add_run(tok[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(9.5)
            r.font.color.rgb = RGBColor(0x99, 0x1B, 0x1B)
        else:
            p.add_run(tok)


def render_markdown_to_docx(doc: Document, md_text: str):
    lines = md_text.splitlines()
    i = 0
    in_code = False
    code_buf = []
    table_buf = []

    def flush_table():
        nonlocal table_buf
        if len(table_buf) < 2:
            table_buf = []
            return
        rows = []
        for raw in table_buf:
            cells = [c.strip() for c in raw.strip().strip("|").split("|")]
            if all(re.match(r"^:?-+:?$", c.replace(" ", "")) for c in cells):
                continue
            rows.append(cells)
        if not rows:
            table_buf = []
            return
        ncols = max(len(r) for r in rows)
        tbl = doc.add_table(rows=len(rows), cols=ncols)
        tbl.style = "Table Grid"
        for r_idx, row in enumerate(rows):
            for c_idx in range(ncols):
                val = row[c_idx] if c_idx < len(row) else ""
                cell = tbl.cell(r_idx, c_idx)
                cell.text = ""
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(2)
                add_formatted_runs(p, val)
                if r_idx == 0:
                    shade_cell(cell, "E0ECF8")
                    for run in p.runs:
                        run.bold = True
        doc.add_paragraph()
        table_buf = []

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            flush_table()
            if not in_code:
                in_code = True
                code_buf = []
            else:
                in_code = False
                add_code_block(doc, code_buf)
                code_buf = []
            i += 1
            continue

        if in_code:
            code_buf.append(line)
            i += 1
            continue

        if stripped.startswith("|") and "|" in stripped[1:]:
            table_buf.append(line)
            i += 1
            continue
        else:
            flush_table()

        if not stripped or stripped == "---":
            i += 1
            continue

        if stripped.startswith("# "):
            doc.add_heading(stripped[2:].strip(), level=1)
        elif stripped.startswith("## "):
            doc.add_heading(stripped[3:].strip(), level=2)
        elif stripped.startswith("### "):
            doc.add_heading(stripped[4:].strip(), level=3)
        elif stripped.startswith("> "):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.25)
            pPr = p._p.get_or_add_pPr()
            pPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="EFF6FF"/>'))
            add_formatted_runs(p, stripped[2:].strip())
        elif re.match(r"^[-*]\s+", stripped):
            p = doc.add_paragraph(style="List Bullet")
            add_formatted_runs(p, re.sub(r"^[-*]\s+", "", stripped))
        elif re.match(r"^\d+\.\s+", stripped):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.2)
            p.paragraph_format.space_after = Pt(3)
            add_formatted_runs(p, stripped)
        else:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(4)
            add_formatted_runs(p, stripped)
        i += 1
    flush_table()


def add_title_page(doc: Document, title: str, subtitle: str, meta_lines: list[str]):
    p0 = doc.add_paragraph()
    p0.paragraph_format.space_before = Pt(70)
    p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r0 = p0.add_run("FLOWDESK AI SALES ASSISTANT")
    r0.bold = True
    r0.font.size = Pt(14)
    r0.font.color.rgb = RGBColor(0x25, 0x63, 0xEB)

    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_before = Pt(14)
    r1 = p1.add_run(title)
    r1.bold = True
    r1.font.size = Pt(24)
    r1.font.color.rgb = RGBColor(0x0F, 0x3D, 0x6E)

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.paragraph_format.space_before = Pt(10)
    p2.paragraph_format.space_after = Pt(30)
    r2 = p2.add_run(subtitle)
    r2.font.size = Pt(12.5)
    r2.font.color.rgb = RGBColor(0x4B, 0x55, 0x63)

    for ml in meta_lines:
        pm = doc.add_paragraph()
        pm.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rm = pm.add_run(ml)
        rm.font.size = Pt(10.5)
        rm.font.color.rgb = RGBColor(0x37, 0x41, 0x51)

    doc.add_page_break()


def build_handbook_docx():
    doc = Document()
    setup_doc_styles(doc)
    add_title_page(
        doc,
        "Полное учебное руководство по проекту",
        "Мультиагентная система автоматизации B2B-продаж на базе n8n, PostgreSQL 18 (Neon), REST API, RAG, LLM и Redash",
        [
            "Автор портфолио: Егор (GitHub: Kriffi)",
            "Репозиторий: https://github.com/Kriffi/ai-sales-assistant",
            "Облачный сервис: https://kriffi-ai-sales-assistant.onrender.com",
            "Стек: n8n 3.7.6 · Docker · PostgreSQL 18 + pgvector · Neon · Render · Redash · Postman",
            "Бюджет инфраструктуры: 0 рублей (100% синтетические данные FlowDesk)",
        ],
    )

    learning_files = [
        ("Часть 1. Окружение и базовые понятия (Этап 0)", os.path.join(ROOT, "docs", "learning", "stage-00-environment-and-basics.md")),
        ("Часть 2. Архитектура, n8n, JSON/Expressions, БД и CRM API (Этапы 1–12)", os.path.join(ROOT, "docs", "learning", "stage-01-to-12-architecture-db-api.md")),
        ("Часть 3. LLM, 8 агентов, RAG, QC, Redash, облако и глоссарий (Этапы 13–32)", os.path.join(ROOT, "docs", "learning", "stage-13-to-32-agents-rag-cloud-glossary.md")),
    ]
    for idx, (section_title, path) in enumerate(learning_files):
        if os.path.exists(path):
            md = open(path, encoding="utf-8").read()
            render_markdown_to_docx(doc, md)
            if idx < len(learning_files) - 1:
                doc.add_page_break()

    # Visual gallery of real project screenshots
    doc.add_page_break()
    doc.add_heading("Приложение А. Реальные скриншоты работающей системы", level=1)
    p_intro = doc.add_paragraph(
        "Все приведённые ниже скриншоты сняты с реально развёрнутых интерфейсов локального и облачного стека FlowDesk без секретов и персональных данных."
    )
    p_intro.paragraph_format.space_after = Pt(8)

    shots = [
        ("01_main_orchestrator.png", "Рис. 1. Главный оркестратор (01 — Main Orchestrator) в n8n 3.7.6"),
        ("02_router_agent.png", "Рис. 2. Агент-маршрутизатор (02 — Router Agent): Guardrails, Primary/Fallback LLM, JSON-валидация"),
        ("04_sales_agent.png", "Рис. 3. Агент продаж (04 — Sales Agent): подбор и сравнение тарифов из PostgreSQL"),
        ("06_knowledge_agent_rag.png", "Рис. 4. Агент базы знаний (06 — Knowledge Agent / RAG): поиск по 65 чанкам со ссылками"),
        ("08_crm_rest_api.png", "Рис. 5. Учебная CRM REST API (10 — 9 эндпоинтов в n8n с валидацией и 409 lock)"),
        ("09_n8n_successful_execution.png", "Рис. 6. Успешное выполнение сценария в n8n Executions"),
        ("10_error_handler.png", "Рис. 7. Глобальный обработчик ошибок и ночная очистка (11 — Error Handler & Cleanup)"),
        ("11_redash_dashboard.png", "Рис. 8. Аналитический дашборд Redash (17 виджетов по метрикам продаж и SLA)"),
        ("15_redash_tokens_and_prompts.png", "Рис. 9. Реальный расход токенов LLM (qwen3.8-27b, gpt-oss-120b) и сравнение промтов в Redash"),
        ("12_sql_query_results.png", "Рис. 10. Пример выполненного аналитического SQL-запроса в Redash"),
        ("13_render_cloud_live.png", "Рис. 11. Облачный сервис Render Free (Deploy Live, оптимизация RAM до 295 MiB)"),
        ("14_cloud_n8n_protected_auth.png", "Рис. 12. Защищённый экран входа облачного редактора n8n на Render"),
    ]
    shot_dir = os.path.join(ROOT, "docs", "screenshots")
    for fname, caption in shots:
        fpath = os.path.join(shot_dir, fname)
        if os.path.exists(fpath):
            p_cap = doc.add_paragraph()
            p_cap.paragraph_format.space_before = Pt(8)
            p_cap.paragraph_format.space_after = Pt(3)
            rc = p_cap.add_run(caption)
            rc.bold = True
            rc.font.size = Pt(10)
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.add_run().add_picture(fpath, width=Inches(6.4))

    out_repo = os.path.join(ROOT, "docs", "learning", "AI-Sales-Assistant-Полное-руководство.docx")
    out_desk = os.path.join(DESKTOP, "AI-Sales-Assistant-Полное-руководство.docx")
    doc.save(out_repo)
    try:
        shutil.copy2(out_repo, out_desk)
        print(f"[OK] Saved handbook DOCX ({os.path.getsize(out_repo)} bytes) -> repo & Desktop")
    except PermissionError:
        print(f"[OK] Saved handbook DOCX ({os.path.getsize(out_repo)} bytes) -> repo (Desktop file currently open in Word)")


def build_interview_docx(interview_md: str):
    doc = Document()
    setup_doc_styles(doc)
    add_title_page(
        doc,
        "Руководство по подготовке к собеседованию",
        "52 технических и архитектурных вопроса · Питчи 1 / 3 / 10 мин · Сценарий демонстрации работодателю · План самоподготовки",
        [
            "Целевая позиция: Middle Low-code / AI Automation Developer",
            "Базовый проект портфолио: FlowDesk AI Sales Assistant",
            "Репозиторий: https://github.com/Kriffi/ai-sales-assistant",
            "Формат каждого вопроса: короткий ответ, теория, пример из FlowDesk, уточняющий вопрос, типичная ошибка, живое демо",
        ],
    )
    render_markdown_to_docx(doc, interview_md)

    out_repo = os.path.join(ROOT, "docs", "interview", "AI-Sales-Assistant-Interview.docx")
    out_desk = os.path.join(DESKTOP, "AI-Sales-Assistant-Interview.docx")
    doc.save(out_repo)
    try:
        shutil.copy2(out_repo, out_desk)
        print(f"[OK] Saved interview DOCX ({os.path.getsize(out_repo)} bytes) -> repo & Desktop")
    except PermissionError:
        print(f"[OK] Saved interview DOCX ({os.path.getsize(out_repo)} bytes) -> repo (Desktop file currently open in Word)")


def main():
    interview_md = build_interview_md()
    md_path = os.path.join(ROOT, "docs", "interview", "INTERVIEW.md")
    with open(md_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(interview_md)
    print(f"[OK] Wrote {md_path} ({len(interview_md)} chars, {len(ALL_QUESTIONS)} questions)")

    build_handbook_docx()
    build_interview_docx(interview_md)


if __name__ == "__main__":
    main()
