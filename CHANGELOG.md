# CHANGELOG.md

Все значимые изменения проекта **FlowDesk AI Sales Assistant** фиксируются в этом файле.
Формат основан на Keep a Changelog и Conventional Commits.

## [Unreleased]

### Added
- **Этапы 0–2:** Создана структура проекта `C:\jun-go\ai-sales-assistant`, настроены `.gitignore`, `.env.example`, `AGENTS.md`, `PROGRESS.md`, `README.md`, `CHANGELOG.md`, `docker-compose.yml` (`n8nio/n8n:3.7.6`, `pgvector/pgvector:pg18`, профиль `analytics` с Redash), `Dockerfile`, `render.yaml`, `scripts/render-entrypoint.sh`.
- **Этапы 6–8:** Подняты локальный PostgreSQL 18 и облачный Neon PostgreSQL 18 (`ai-sales-assistant`) со схемами `n8n` и `flowdesk`, 3 ролями с минимальными правами, 20 таблицами, 2 представлениями, 2 PL/pgSQL-функциями (`calculate_renewal_quote`, `book_meeting_atomic`), 55 синтетическими клиентами, 4 продуктами, 16 тарифами, 32 подписками, 48 слотами встреч, 20 документами БЗ (65 чанков) и 9 промтами.
- **Этапы 3–5, 11–12, 14–23:** Разработаны, развёрнуты локально, проверены и экспортированы 14 workflow n8n (Main Orchestrator, Telegram Bot Gateway, 8 агентных sub-workflow, CRM REST API на 9 эндпоинтов, Error Handler & Cleanup, KB Reindex Pipeline, Demo Onboarding), спецификация OpenAPI (`api/openapi.yaml`) и Postman Collection + Environments.
- **Этапы 24–28:** Созданы 55 тестовых сценариев (`tests/scenarios/test_scenarios_55.json`), автотесты `pytest` (11/11), скрипт оценки `tests/run_evaluation.py` (55/55 PASS в `mock_service`), проверка 3 бизнес-гипотез (`docs/decisions/hypotheses_report.md`) и дашборд Redash на 17 виджетов (`analytics/sql/redash_18_metrics.sql`).
- **Этапы 29–32:** Завершено облачное развёртывание всех 14 workflow на Render Free Ohio + Neon PG18 Ohio (8/8 живых облачных E2E проверок, Warm avg `4 219.8 ms`, Cold start `40.4 s`), настроены 14 GitHub Topics, сняты 14 реальных скриншотов (`docs/screenshots/01..14`), создан скрипт активации ключей `scripts/activate_llm_and_telegram.py`, написаны полные учебные конспекты, 52 вопроса к собеседованию (`INTERVIEW.md`), оба Word-документа (`.docx`) и финальный портфолио `README.md`.

- **UX-улучшение Telegram и оркестратора:** Добавлен быстрый выбор продуктов цифрами (`1–4` → `FlowDocs` / `FlowCRM` / `FlowReports` / `FlowLogistics`), выбор слотов встреч цифрами в режиме `meeting`, распознавание одиночного названия продукта (`FlowCRM` и др.), inline-кнопки `1️⃣ FlowDocs`..`4️⃣ FlowLogistics` в `01b — Telegram Bot Gateway`, обновлены системный промт `router_agent v2.0` (Local + Neon) и отключена подпись `This message was sent automatically with n8n` (`appendAttribution: false`).
- **Финальный этап (Real LLM + Telegram Production):** Подключена реальная бесплатная облачная LLM Groq (`qwen/qwen3.8-27b` + резерв `openai/gpt-oss-120b`) локально и на Render; настроен Telegram-бот `@KriffiSalesAssistantBot` (8 команд, описания, production HTTPS webhook на Render); подтверждена персистентность 14 workflow после редеплоя Render; проведён полный 55-сценарный прогон `real_llm` (`132 936` токенов, QC `0` ошибок, P95 `5 926 ms`, `100% <= 30s`), A/B-тест `v1.0` vs `v2.0` и живой облачный `real_llm` E2E.

### Fixed
- Исправлен разбор ответа `httpRequest` v4.2 (`options.response.response.fullResponse`) и `det.extracted_entities` в `agent_builders_part1.py` для живых LLM-ответов.
- Добавлена санитизация `subscription_id` (`CUST-XXXX` -> `customer_code` в `05 — Renewal Agent`) и строгий IANA whitelist часовых поясов (`Asia/Yekaterinburg` и др. в `02 — Router` и `07 — Meeting Agent`, закрыт `TC-42`).
- В `tests/run_evaluation.py` добавлена нормализация пробелов-разделителей тысяч (`7 900` == `7900`) и управление паузой `--delay-sec` под лимит `8 000 TPM`.
- Устранён Linux OOM (>512 MB RAM) и Exit 134 на Render Free за счёт `NODES_INCLUDE` (20 нод), `N8N_PYTHON_ENABLED=false`, `N8N_RUNNERS_MAX_OLD_SPACE_SIZE=64`, `NODE_OPTIONS="--max-old-space-size=320"` и `N8N_RUNNERS_GRANT_TOKEN_TTL=120`.
- Устранены ложные срабатывания Cloudflare WAF (HTTP 403) при HTTPS-деплое агентных workflow на Render через безопасную сборку payload (`Object.fromEntries`) и паузы между API-вызовами.
- Исправлено сопоставление динамических webhook-путей (`:id`) в n8n 3.7.6 (`webhookId="api"`), устранено перекрытие маршрутов CRM REST API (16/16 live API-тестов пройдены).
- Исправлена кириллическая граница слов и улучшен полнотекстовый поиск RAG (OR-ranked `to_tsquery` + `pg_trgm`) — точность попадания по БЗ выросла с 25% до 87.5% при 100% безопасных отказов.
- Диагностирована причина OOM на Render Free (`n8nio/n8n:3.7.6` превышал 512 MiB RAM из-за полного набора нод и внутреннего task-runner).
