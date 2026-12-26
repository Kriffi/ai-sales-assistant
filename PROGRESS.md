# PROGRESS.md — Журнал прогресса по проекту AI Sales Assistant (FlowDesk)

## Текущее состояние

- **Режим:** Полный автопилот.
- **Дата обновления:** 2026-12-26.
- **Папка проекта:** `C:\jun-go\ai-sales-assistant`
- **Репозиторий GitHub:** `https://github.com/Kriffi/ai-sales-assistant` (ветка `main`).

---

## Сводная таблица этапов (0–32)

| Этап | Название | Статус | Коммит |
|---|---|---|---|
| 0 | Проверка окружения, структура проекта, GitHub | `IN_PROGRESS` | `9e9fd5d` |
| 1 | Запуск Docker Desktop и локальный n8n | `TODO` | — |
| 2 | Настройка n8n, авторизации и рабочего пространства | `TODO` | — |
| 3 | Первый работающий workflow | `TODO` | — |
| 4 | Обработка JSON и Expressions | `TODO` | — |
| 5 | IF, Switch и маршрутизация | `TODO` | — |
| 6 | Создание PostgreSQL-проекта на Neon | `TODO` | — |
| 7 | Таблицы, миграции и тестовые данные | `TODO` | — |
| 8 | Подключение PostgreSQL к n8n | `TODO` | — |
| 9 | Создание Telegram-бота через @BotFather | `TODO` | — |
| 10 | Получение и отправка Telegram-сообщений | `TODO` | — |
| 11 | HTTP Request и REST API | `TODO` | — |
| 12 | Учебная CRM и коллекции Postman | `TODO` | — |
| 13 | Подключение бесплатной облачной LLM | `TODO` | — |
| 14 | Router Agent | `TODO` | — |
| 15 | Qualification Agent | `TODO` | — |
| 16 | Sales Agent | `TODO` | — |
| 17 | Renewal Agent | `TODO` | — |
| 18 | База знаний и RAG | `TODO` | — |
| 19 | Meeting Agent | `TODO` | — |
| 20 | Handoff Agent | `TODO` | — |
| 21 | Память диалогов | `TODO` | — |
| 22 | Контроль качества ответов (Quality Control) | `TODO` | — |
| 23 | Логирование и обработка ошибок | `TODO` | — |
| 24 | Автоматизированные тесты (50+ сценариев) | `TODO` | — |
| 25 | Дашборд Redash | `TODO` | — |
| 26 | Проверка бизнес-гипотез | `TODO` | — |
| 27 | Оптимизация времени ответа и токенов | `TODO` | — |
| 28 | Проверка безопасности и устойчивости | `TODO` | — |
| 29 | Облачное развёртывание на Render и Neon | `TODO` | — |
| 30 | Финальное оформление GitHub, README и скриншоты | `TODO` | — |
| 31 | Сквозное тестирование облачной версии | `TODO` | — |
| 32 | Полный учебник Word и материалы к собеседованию | `TODO` | — |

---

## Этап 0. Проверка существующего окружения и состояния проекта (`IN_PROGRESS`)

- **Выполнено:**
  - Проверен ПК: Windows 11 Pro (`10.0.26300`), AMD Ryzen 7 7800X3D, 31.09 ГБ RAM, NVIDIA RTX 5060 Ti 8 ГБ VRAM, 169.63 ГБ свободно на `C:`.
  - Проверены инструменты: Docker Desktop `4.93.0` (`docker 29.8.1`, `docker compose v5.5.1`), Git `2.55.0.windows.5` (SSH к `Kriffi` работает), Python `3.14.7`, pgAdmin 4 `9.17`, Postman `12.38.6`, VS Code `1.148.0`, Telegram Desktop (запущен), Chrome + Playwright MCP.
  - Запущен Docker Desktop, проверены существующие контейнеры и volumes (`todoapp`, `todoapp-env-postgres`, `todoapp-redash-*`, `todoapp-redash_postgres`) — **не затронуты**. Порт `5678` свободен.
  - Создана структура проекта, обновлены `AGENTS.md`, `PROGRESS.md`, `CHANGELOG.md`.
  - Создан локальный коммит `9e9fd5d` (`chore: initialize project structure`).
  - Авторизация в GitHub подтверждена; выполняется создание репозитория `Kriffi/ai-sales-assistant` и публикация в `main`.
- **Ошибки и исправления:**
  - `git` не находился в PATH подпроцесса оболочки → используется явный путь `C:\Program Files\Git\cmd\git.exe`.
  - Docker Desktop изначально был остановлен → запущен через `explorer.exe`, подтверждён `Server=29.8.1`.
- **Следующий шаг:** завершить создание GitHub-репозитория + Topics + `git push -u origin main`, затем перейти к Этапу 1 (Docker Compose + n8n) и Этапу 6 (Neon PostgreSQL).
