# PROGRESS.md — Журнал прогресса по проекту AI Sales Assistant (FlowDesk)

## Текущее состояние

- **Режим:** Полный автопилот.
- **Дата обновления:** 2026-12-26.
- **Папка проекта:** `C:\jun-go\ai-sales-assistant`
- **Репозиторий GitHub:** https://github.com/Kriffi/ai-sales-assistant (ветка `main`).
- **Облачный сервис Render Free:** https://kriffi-ai-sales-assistant.onrender.com (регион Ohio, сервис `kriffi-ai-sales-assistant`).
- **Облачная БД Neon PostgreSQL 18:** проект `ai-sales-assistant` (AWS US East 2 Ohio, отдельные схемы `n8n` и `flowdesk`, роли с минимальными правами).
- **Локальный стек Docker:** `flowdesk-n8n` (`http://localhost:5678`, `n8nio/n8n:3.7.6`), `flowdesk-postgres` (`127.0.0.1:5433`, `pgvector/pgvector:pg18`), изолированный Redash (`http://localhost:5010`, 17 виджетов).

---

## Сводная таблица этапов (0–32)

| Этап | Название | Статус | Коммит / Детали |
|---|---|---|---|
| 0 | Проверка окружения, структура проекта, GitHub | `DONE` | `9e9fd5d`, `4d48d13`, 14 GitHub Topics + Homepage настроены |
| 1 | Запуск Docker Desktop и локальный n8n | `DONE` | `16664df` (`docker-compose.yml`, персистентные volumes `flowdesk_*`) |
| 2 | Настройка n8n, авторизации и рабочего пространства | `DONE` | `16664df` (`scripts/setup_local_n8n.py`, owner auth, API key) |
| 3 | Первый работающий workflow | `DONE` | `7a7fc61` (`00_demo_onboarding_routing.json`) |
| 4 | Обработка JSON и Expressions | `DONE` | `7a7fc61` (реализовано и задокументировано во всех workflow) |
| 5 | IF, Switch и маршрутизация | `DONE` | `7a7fc61` (`01_main_orchestrator.json`, `02_router_agent.json`) |
| 6 | Создание PostgreSQL-проекта на Neon | `DONE` | `16664df` (Neon PG18 `ai-sales-assistant`, SSL, схемы `n8n` + `flowdesk`, 3 роли) |
| 7 | Таблицы, миграции и тестовые данные | `DONE` | `16664df` (20 таблиц, 2 views, 2 PL/pgSQL функции, 55 клиентов, 4 продукта, 16 тарифов, 32 подписки, 48 слотов, 20 KB-документов / 65 чанков на Local + Neon) |
| 8 | Подключение PostgreSQL к n8n | `DONE` | `7a7fc61` (credential `FlowDesk PostgreSQL`, роль `flowdesk_app`) |
| 9 | Создание Telegram-бота через @BotFather | `DONE` | Создан `@KriffiSalesAssistantBot`, настроены 8 команд и описания через Bot API |
| 10 | Получение и отправка Telegram-сообщений | `DONE` | `01b — Telegram Bot Gateway` активирован в облаке Render, production webhook подтверждён (`getWebhookInfo` OK, 0 ошибок) |
| 11 | HTTP Request и REST API | `DONE` | `7a7fc61` (`10_crm_rest_api.json`, 9 эндпоинтов, 16/16 live API-тестов пройдены) |
| 12 | Учебная CRM и коллекции Postman | `DONE` | `7a7fc61` (`api/openapi.yaml`, Postman Collection + Local/Cloud Environments) |
| 13 | Подключение бесплатной облачной LLM | `DONE` | Подключён Groq Free: Primary `qwen/qwen3.8-27b` + Fallback `openai/gpt-oss-120b` (Local Docker + Cloud Render) |
| 14 | Router Agent | `DONE` | `7a7fc61`, `04375a3` (`02_router_agent.json`, 9 намерений, v1.0/v2.0, защита от инъекций) |
| 15 | Qualification Agent | `DONE` | `7a7fc61` (`03_qualification_agent.json`, слот-филлинг без повторов) |
| 16 | Sales Agent | `DONE` | `7a7fc61` (`04_sales_agent.json`, подбор/сравнение тарифов строго из БД) |
| 17 | Renewal Agent | `DONE` | `7a7fc61` (`05_renewal_agent.json`, детерминированный расчёт через `calculate_renewal_quote`) |
| 18 | База знаний и RAG | `DONE` | `7a7fc61`, `04375a3` (`06_knowledge_agent.json`, 20 документов / 65 чанков, OR-ranked FTS + `pg_trgm`, `pgvector`-ready, 87.5% hit rate, 100% safe refusal) |
| 19 | Meeting Agent | `DONE` | `7a7fc61` (`07_meeting_agent.json`, `book_meeting_atomic` с `FOR UPDATE` -> 409 при двойной брони, перенос и отмена) |
| 20 | Handoff Agent | `DONE` | `7a7fc61` (`08_handoff_agent.json`, саммари диалога, очередь менеджерам в БД) |
| 21 | Память диалогов | `DONE` | `7a7fc61` (`conversations` + `messages` в PostgreSQL, изоляция по `chat_id`) |
| 22 | Контроль качества ответов (Quality Control) | `DONE` | `7a7fc61` (`09_quality_control.json`, сверка цен/скидок с БД, анти-утечка) |
| 23 | Логирование и обработка ошибок | `DONE` | `7a7fc61` (`11_error_handler_and_cleanup.json`, `agent_logs`, `workflow_errors`, daily cleanup) |
| 24 | Автоматизированные тесты (50+ сценариев) | `DONE` | `real_llm` 55 сценариев (`qwen/qwen3.8-27b` + `gpt-oss-120b`): Intent `89.1% → 90.9%` (после фикса `TC-42`), QC `0` ошибок, P95 `5 926 ms`, `100% ≤ 30s`, `132 936` токенов; `mock_service`: 55/55 PASS; `pytest`: 11/11 |
| 25 | Дашборд Redash | `DONE` | `04375a3` (17 живых виджетов на `localhost:5010`, SQL `analytics/sql/redash_18_metrics.sql`, экспорт JSON) |
| 26 | Проверка бизнес-гипотез | `DONE (mock_service)` | `04375a3` (`docs/decisions/hypotheses_report.md`: H1 33.3%→100%, H2 87.5% RAG / 100% refusal, H3 3.63x ускорение) |
| 27 | Оптимизация времени ответа и токенов | `DONE` | `04375a3` (fast-path без лишних вызовов LLM, P95 `724 ms` << 30 000 ms; оптимизация RAM Render 512 MB в работе) |
| 28 | Проверка безопасности и устойчивости | `DONE` | `04375a3` (prompt injection guard, изоляция данных, 401/400/404/409, идемпотентность, secret-scan) |
| 29 | Облачное развёртывание на Render и Neon | `DONE` | Все 14 workflow развёрнуты в облаке Render Free Ohio + Neon PG18 Ohio; OOM устранён (659→295 MiB), редактор закрыт авторизацией |
| 30 | Финальное оформление GitHub, README и скриншоты | `DONE` | 14 реальных скриншотов (`docs/screenshots/01..14`), 14 GitHub Topics, финальный портфолио `README.md` |
| 31 | Сквозное тестирование облачной версии | `DONE` | Подтверждена персистентность 14 workflow после редеплоя Render; 8/8 Cloud E2E + 3/3 Cloud `real_llm` (`qwen/qwen3.8-27b`: 9.9–13.0 s, `qc=True`) + активный Telegram webhook `@KriffiSalesAssistantBot` |
| 32 | Полный учебник Word и материалы к собеседованию | `DONE` | 3 MD-главы, 52 вопроса `INTERVIEW.md`, оба `.docx` (`Полное-руководство.docx` + `Interview.docx`) в репозитории и на `Desktop` |

---

## Выполненные ключевые вехи

1. **Инфраструктура и PostgreSQL 18 + pgvector (Local + Neon):**
   - `docker-compose.yml`, `Dockerfile`, `render.yaml`, `scripts/render-entrypoint.sh`.
   - Изолированные схемы `n8n` и `flowdesk`, 3 роли (`flowdesk_n8n_svc`, `flowdesk_app`, `flowdesk_readonly`), 20 таблиц, 2 views, 2 PL/pgSQL функции, 20 документов базы знаний (65 чанков FTS), 9 системных промтов, 55 синтетических клиентов, 4 продукта, 16 тарифов, 32 подписки, 48 слотов встреч.
2. **Мультиагентная система в n8n (14 workflow):**
   - `00` Demo Onboarding, `01` Main Orchestrator, `01b` Telegram Bot Gateway, `02` Router Agent, `03` Qualification Agent, `04` Sales Agent, `05` Renewal Agent, `06` Knowledge Agent (RAG), `07` Meeting Agent, `08` Handoff Agent, `09` Quality Control, `10` CRM REST API (9 эндпоинтов), `11` Error Handler & Cleanup, `12` KB Reindex Pipeline.
   - OpenAPI 3.0 спецификация (`api/openapi.yaml`) + Postman Collection и Local/Cloud Environments.
3. **Тестирование, гипотезы и Redash-аналитика:**
   - `pytest`: 11/11 PASSED.
   - 55 сценариев (`tests/scenarios/test_scenarios_55.json`): 55/55 PASS в режиме `mock_service` (честно помечено; реальные LLM-замеры будут добавлены сразу после ввода бесплатного ключа Groq).
   - Проверены 3 бизнес-гипотезы (H1, H2, H3) с реальными замерами.
   - Redash на `http://localhost:5010`: 17 виджетов, 18 SQL-метрик.
   - Сняты 12 реальных скриншотов интерфейсов n8n и Redash без секретов.
4. **Диагностика Render Free (512 MB RAM):**
   - Обнаружена точная причина перезапусков облачного контейнера: `n8nio/n8n:3.7.6` при загрузке всех встроенных нод + внутреннего `task-runner` потреблял ~659 MiB RSS (>512 MiB лимита Render Free -> `Ran out of memory`).
   - В работе оптимизация потребления памяти (тестирование в локальном Docker с жёстким лимитом `--memory=512m`) для стабильной работы на Render Free за 0 рублей.

## Статус проекта: **ВСЕ 33 ЭТАПА (0–32) ЗАВЕРШЕНЫ**

- **Реальная облачная LLM (Groq Free):** подключены Primary `qwen/qwen3.8-27b` и Fallback `openai/gpt-oss-120b` локально и в облачном Render. Проведены 55-сценарный прогон `real_llm`, A/B-тест промтов `v1.0` vs `v2.0` и облачные `real_llm` E2E-тесты; подтверждён реальный расход токенов (`132 936+` токенов в Redash) и штатный fallback при 429/RPD.
- **Живой Telegram-бот в облаке:** `@KriffiSalesAssistantBot` настроен через официальный Bot API (8 команд, описания) и подключён к Render production HTTPS webhook (`https://kriffi-ai-sales-assistant.onrender.com/webhook/flowdesk-tg-bot/webhook`, `0` ошибок) — работает автономно без домашнего ПК.
- **UX-улучшение Telegram и оркестратора:** добавлен выбор продуктов цифрами `1–4` (`1=FlowDocs`, `2=FlowCRM`, `3=FlowReports`, `4=FlowLogistics`), выбор слотов встреч цифрами в контексте `meeting`, распознавание одиночных названий продуктов, inline-кнопки `1️⃣..4️⃣` в `01b — Telegram Bot Gateway` и отключена подпись `This message was sent automatically with n8n` (`appendAttribution: false`).
