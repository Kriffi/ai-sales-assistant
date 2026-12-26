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

### Fixed
- Устранён Linux OOM (>512 MB RAM) и Exit 134 на Render Free за счёт `NODES_INCLUDE` (20 нод), `N8N_PYTHON_ENABLED=false`, `N8N_RUNNERS_MAX_OLD_SPACE_SIZE=64`, `NODE_OPTIONS="--max-old-space-size=320"` и `N8N_RUNNERS_GRANT_TOKEN_TTL=120`.
- Устранены ложные срабатывания Cloudflare WAF (HTTP 403) при HTTPS-деплое агентных workflow на Render через безопасную сборку payload (`Object.fromEntries`) и паузы между API-вызовами.
- Исправлено сопоставление динамических webhook-путей (`:id`) в n8n 3.7.6 (`webhookId="api"`), устранено перекрытие маршрутов CRM REST API (16/16 live API-тестов пройдены).
- Исправлена кириллическая граница слов и улучшен полнотекстовый поиск RAG (OR-ranked `to_tsquery` + `pg_trgm`) — точность попадания по БЗ выросла с 25% до 87.5% при 100% безопасных отказов.
- Диагностирована причина OOM на Render Free (`n8nio/n8n:3.7.6` превышал 512 MiB RAM из-за полного набора нод и внутреннего task-runner).
