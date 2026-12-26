# -*- coding: utf-8 -*-
"""52 Interview Questions for FlowDesk AI Sales Assistant — Part 1 (Q1–Q26)."""

INTERVIEW_Q_PART1 = [
    # === РАЗДЕЛ 1. ОСНОВЫ N8N И EXPRESSIONS (1-12) ===
    {
        "num": 1, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Что такое n8n и почему он выбран для проекта?",
        "short": "n8n — self-hosted low-code платформа автоматизации и оркестрации ИИ-агентов (fair-code), объединяющая визуальные workflow, API, БД, LLM и кастомный JS/Python-код.",
        "detail": "В отличие от Zapier/Make, n8n Community Edition разворачивается бесплатно в Docker, хранит данные и зашифрованные credentials в собственном PostgreSQL, поддерживает сложные ветвления, sub-workflows, Code Node и нативные интеграции.",
        "example": "В FlowDesk n8n 3.7.6 выступает оркестратором: 14 workflow (главный оркестратор, 8 агентных sub-workflow, CRM REST API на 9 эндпоинтов, Telegram Gateway, Error Handler).",
        "followup": "Почему не чистый Python-бэкенд? — В n8n визуальная прозрачность бизнес-логики и скорость итераций выше, а детерминированные расчёты и валидацию мы вынесли в SQL-функции и Code Node.",
        "mistake": "Называть n8n «конструктором простых ботов без кода» — на позиции Middle 60% работы это JSON, SQL, HTTP, JS и обработка ошибок.",
        "demo": "Открыть в n8n главный workflow `01 — Main Orchestrator` и показать путь сообщения от Webhook до Respond to Webhook."
    },
    {
        "num": 2, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Что такое workflow и зачем делить проект на главный и дочерние sub-workflows?",
        "short": "Workflow — граф шагов (нод) от триггера до результата. Разделение на оркестратор и sub-workflows обеспечивает модульность, изоляцию сбоев и независимое тестирование.",
        "detail": "Один гигантский сценарий на 100 нод невозможно поддерживать и тестировать. В модульной архитектуре главный оркестратор управляет состоянием, памятью и маршрутизацией, а каждый агент решает одну узкую задачу.",
        "example": "`01 — Main Orchestrator` вызывает через `Execute Sub-workflow` восемь дочерних сценариев: `02 — Router`, `03 — Qualification`, `04 — Sales`, `05 — Renewal`, `06 — Knowledge`, `07 — Meeting`, `08 — Handoff`, `09 — Quality Control`.",
        "followup": "Есть ли ограничения у Execute Sub-workflow в n8n 3.7.6? — Да, дочерний workflow обязательно должен быть активирован (published) до активации родителя.",
        "mistake": "Сваливать все 8 агентов и CRM API на один холст без разделения ответственности.",
        "demo": "Показать список из 14 workflow в n8n и вызов `Execute Sub-workflow` внутри `01 — Main Orchestrator`."
    },
    {
        "num": 3, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Что такое Node (нода) и какие классы нод есть в n8n?",
        "short": "Нода — элементарный блок workflow с одной ответственностью. Классы: Triggers (запуск), Actions (интеграции/БД/HTTP), Flow Control (IF/Switch/Merge/Loop), Transform (Set/Code) и AI-ноды.",
        "detail": "Каждая нода принимает массив JSON-элементов, выполняет операцию и передаёт массив дальше. Выбор правильного типа ноды определяет скорость и надёжность сценария.",
        "example": "В FlowDesk используется ровно 20 типов нод (зафиксированы в `NODES_INCLUDE` в `Dockerfile`, что снизило RAM на Render Free с 659 до 295 MiB).",
        "followup": "Когда выбрать Code Node вместо стандартных Set/IF? — Когда нужна сложная валидация схемы JSON, regex-фильтр инъекций или агрегация нескольких строк SQL в один ответ.",
        "mistake": "Писать весь сценарий в одной огромной Code-ноде или, наоборот, вызывать LLM там, где достаточно IF.",
        "demo": "Открыть `Dockerfile` и показать список `NODES_INCLUDE` и соответствующие ноды в `02 — Router Agent`."
    },
    {
        "num": 4, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Чем Trigger отличается от Action?",
        "short": "Trigger — стартовая нода без входа, запускающая execution по событию (HTTP, Telegram, Cron, Error). Action — последующая нода, обрабатывающая данные уже внутри запуска.",
        "detail": "Триггер регистрирует подписку (например, webhook в Telegram или маршрут Express в n8n), а Action выполняется только после получения данных от предыдущей ноды.",
        "example": "`Telegram Trigger` и `Webhook` запускают диалог; `Error Trigger` перехватывает падения в `11 — Error Handler`; `Schedule Trigger` в 03:00 МСК чистит старые тестовые логи.",
        "followup": "Может ли в одном workflow быть несколько триггеров? — Да (как `Error Trigger` + `Schedule Trigger` в `11 — Error Handler`), но в конкретном запуске срабатывает только один из них.",
        "mistake": "Путать `Telegram Trigger` (приём входящего сообщения) с нодой `Telegram` (отправка ответа).",
        "demo": "Показать `11 — Error Handler & DB Maintenance` с двумя независимыми триггерами."
    },
    {
        "num": 5, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Как передаются данные между нодами в n8n?",
        "short": "В виде массива объектов items: `[{ \"json\": { ... }, \"binary\": { ... } }]`. Следующая нода по умолчанию выполняется один раз для каждого item в массиве.",
        "detail": "Если SQL-запрос вернул 4 строки тарифов, то на выходе 4 item'а. Подключение ноды отправки сообщения напрямую отправит клиенту 4 сообщения подряд; поэтому строки сначала агрегируются в 1 item.",
        "example": "В `04 — Sales Agent` PostgreSQL возвращает 4 тарифа выбранного продукта, а следующая `Code`-нода (`Format Sales Offer`) через `$input.all()` собирает их в единое структурированное сравнение.",
        "followup": "Что произойдёт, если SQL вернул 0 строк? — По умолчанию поток остановится! Чтобы этого не случилось, включаем опцию `alwaysOutputData: true`.",
        "mistake": "Забыть `alwaysOutputData: true` на поисковых SQL-нодах (например, при поиске несуществующего клиента или пустом RAG).",
        "demo": "Показать настройки PostgreSQL-ноды `Search KB Chunks` в `06 — Knowledge Agent` (`alwaysOutputData: true`)."
    },
    {
        "num": 6, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Что такое Expression в n8n и как обращаться к данным предыдущих нод?",
        "short": "Expression — вычисляемое JavaScript-выражение в `{{ ... }}`, позволяющее динамически подставлять поля текущего item (`$json`), системные переменные (`$now`, `$env`) и данные ранних нод (`$('Имя').first().json`).",
        "detail": "Выражения работают почти в любом текстовом поле ноды (URL, SQL-параметры, заголовки, тело ответа) и избавляют от создания лишних промежуточных шагов.",
        "example": "В `01b — Telegram Gateway` используются `{{ $json.message.text }}`, `{{ $json.message.chat.id }}`, `{{ $now.toISO() }}`; в агентах — `{{ $('Prepare Request').first().json.chat_id }}`.",
        "followup": "Чем отличается `$('Node').item.json` от `$('Node').first().json`? — `.item` опирается на item linking (`pairedItem`) и может упасть после агрегации; `.first()` надёжно берёт первый элемент при 1-item потоке.",
        "mistake": "Писать `{{ $json.message.text }}` без проверки, если в Telegram пришёл стикер без текста — лучше `{{ $json.message?.text ?? '' }}`.",
        "demo": "Открыть ноду `Load Router Prompt Version` и показать параметризованный `queryReplacement` с Expression."
    },
    {
        "num": 7, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Что такое Item Linking и почему иногда данные ранней ноды не передаются дальше?",
        "short": "Item Linking (`pairedItem`) — механизм сопоставления каждого выходного элемента текущей ноды с исходным элементом более ранней ноды.",
        "detail": "Когда `Code`-нода или `Merge` сворачивает N элементов в 1 или создаёт новые объекты без указания `pairedItem`, автоматическая цепочка связей обрывается и выражение `$('EarlyNode').item.json` выдаёт ошибку.",
        "example": "В наших агентах после SQL-запросов (возвращающих N строк тарифов или чанков БЗ) мы явно читаем контекст через `$('Execute Workflow Trigger').first().json` и пробрасываем `request_id`/`conversation_id` в итоговый объект.",
        "followup": "Как сохранить `pairedItem` вручную в Code Node? — Возвращать `{ json: {...}, pairedItem: { item: index } }`.",
        "mistake": "Использовать `.item.json` после агрегирующих нод и удивляться ошибке `Can't determine which item to use`.",
        "demo": "Показать начало `Code`-ноды в `06 — Knowledge Agent`, где объединяются `$input.all()` и контекст триггера."
    },
    {
        "num": 8, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Чем IF отличается от Switch и когда что применять?",
        "short": "IF делит поток строго на 2 ветки (true/false), а Switch маршрутизирует поток на N именованных веток по значению поля или правилам + обязательная ветка Fallback.",
        "detail": "Цепочка из 8 вложенных нод IF превращает холст в «лестницу», которую тяжело читать. Switch визуально и логически заменяет её одним узлом.",
        "example": "В `01 — Main Orchestrator` нода `IF` проверяет бинарные условия (дубликат `update_id`? команда fast-path?), а нода `Switch` маршрутизирует 9 значений `intent` в нужного из 7 рабочих агентов с веткой Fallback.",
        "followup": "Что произойдёт в Switch, если модель вернёт неожиданное значение intent? — Без Fallback-выхода выполнение тихо завершится без ответа клиенту; с Fallback-выходом запрос пойдёт в безопасный сценарий.",
        "mistake": "Забывать включить Fallback Output в Switch.",
        "demo": "Открыть `01 — Main Orchestrator` и показать `Route By Intent (Switch)`."
    },
    {
        "num": 9, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Как работают Merge, Loop Over Items и Wait?",
        "short": "Merge объединяет параллельные ветки; Loop Over Items (Split in Batches) обрабатывает массив порциями; Wait делает управляемую паузу между запросами.",
        "detail": "Пакетная обработка с паузой защищает внешние API и бесплатные LLM-квоты от ошибок 429 Too Many Requests и перегрузки памяти.",
        "example": "В `12 — KB Audit & Reindex Pipeline` ноды `Loop Over Items` + `Wait` порционно обходят 20 документов базы знаний FlowDesk для переиндексации и проверки чанков.",
        "followup": "Какая типичная ловушка у Merge в режиме Combine? — Если одна из веток вернула 0 items, Merge выдаст 0 items и дальнейший поток не запустится.",
        "mistake": "Отправлять 1000 запросов к внешнему API одновременно без батчинга и пауз.",
        "demo": "Открыть `12 — KB Audit & Reindex Pipeline` и показать цикл `Loop Over Items -> Wait`."
    },
    {
        "num": 10, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Как в n8n устроены Credentials и зачем нужен N8N_ENCRYPTION_KEY?",
        "short": "Credentials — зашифрованные профили подключений к БД/API/Telegram, хранящиеся отдельно от JSON workflow. `N8N_ENCRYPTION_KEY` — постоянный ключ их шифрования.",
        "detail": "При экспорте workflow в Git в JSON попадает только имя и ID credential, но не пароли. В базе `n8n.credentials_entity` секреты шифруются ключом `N8N_ENCRYPTION_KEY`.",
        "example": "В `docker-compose.yml` и на Render мы задали фиксированный `N8N_ENCRYPTION_KEY` из `.env` и подключили PostgreSQL-схему `n8n`, поэтому пересоздание контейнера не ломает ни workflow, ни credentials.",
        "followup": "Что случится, если потерять `N8N_ENCRYPTION_KEY`? — Все сохранённые credentials станут нечитаемыми, их придётся пересоздавать вручную.",
        "mistake": "Оставлять случайную генерацию ключа внутри эфемерного контейнера Render или коммитить ключ в Git.",
        "demo": "Показать `.env.example` и JSON-экспорт workflow, убедившись, что секретов внутри нет."
    },
    {
        "num": 11, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Как работает Webhook в n8n и чем Test URL отличается от Production URL?",
        "short": "Webhook открывает HTTP-эндпоинт в n8n. Test URL (`/webhook-test/...`) работает только для 1 ручного запуска в редакторе, а Production URL (`/webhook/...`) работает постоянно при активном workflow.",
        "detail": "Для возврата собственного HTTP-статуса и JSON-ответа Webhook переводится в режим `Using Respond to Webhook Node`, а в конце каждой ветки ставится `Respond to Webhook`.",
        "example": "Главный чат принимает запросы на `/webhook/flowdesk/chat`, а CRM API — на 9 эндпоинтах `/webhook/api/...`. В n8n 3.7.6 для динамических маршрутов `:id` (`customers/:id`, `subscriptions/:id`, `leads/:id`) мы задали `webhookId='api'`, чтобы маршруты не перезаписывали друг друга.",
        "followup": "Зачем нужен `N8N_WEBHOOK_URL` на Render? — Чтобы n8n знал свой публичный HTTPS-адрес и регистрировал правильный webhook в Telegram вместо `localhost:5678`.",
        "mistake": "Отдавать клиенту или в Telegram `/webhook-test/` URL — он перестаёт работать сразу после первого запроса.",
        "demo": "Показать `10 — FlowDesk Internal CRM REST API` с 9 Webhook-триггерами и `Respond to Webhook`."
    },
    {
        "num": 12, "section": "1. Основы n8n и архитектуры автоматизации",
        "q": "Как вы отлаживаете ошибки в n8n через Executions?",
        "short": "В разделе Executions открываем конкретный запуск, видим красную проблемную ноду, анализируем её Input и текст ошибки, фиксируем данные (Pin Data) и точечно перетестируем шаг.",
        "detail": "В отличие от слепого поиска по текстовым логам, Executions сохраняет полный снимок JSON на входе и выходе каждого шага, а наш `11 — Error Handler` дополнительно пишет сводку сбоя в `flowdesk.workflow_errors`.",
        "example": "При разработке CRM API через Executions за минуту выявили перекрытие динамических webhook-путей и исправили `webhookPath`/`webhookId`, после чего прошли 16/16 API-тестов.",
        "followup": "Почему важно настроить `EXECUTIONS_DATA_PRUNE=true`? — Чтобы таблица `n8n.execution_entity` не съела всю бесплатную квоту хранилища Neon (512 MB).",
        "mistake": "Отключать сохранение ошибок выполнений или не ограничивать глубину хранения истории в облачной БД.",
        "demo": "Показать скриншот `docs/screenshots/09_n8n_successful_execution.png` и `10_error_handler.png`."
    },

    # === РАЗДЕЛ 2. REST API, HTTP, WEBHOOKS И ИНТЕГРАЦИИ (13-20) ===
    {
        "num": 13, "section": "2. REST API, HTTP, Webhooks и интеграции",
        "q": "Что такое REST API и Endpoint?",
        "short": "REST API — стандарт взаимодействия сервисов по HTTP с ресурсо-ориентированными URL и JSON-обменом. Endpoint — конкретная пара «HTTP-метод + URL-путь».",
        "detail": "В REST каждый ресурс (клиенты, тарифы, лиды, встречи) имеет предсказуемый адрес, а операция определяется HTTP-методом и возвращается со стандартным статус-кодом.",
        "example": "Наша учебная CRM (`10 — FlowDesk Internal CRM REST API`) реализует 9 эндпоинтов: `GET /products`, `GET /tariffs`, `GET /customers/:id`, `GET /subscriptions/:id`, `GET /meetings/available`, `POST /leads`, `PATCH /leads/:id`, `POST /meetings`, `POST /handoff`, описанных в `api/openapi.yaml`.",
        "followup": "Зачем отделять CRM API от логики агентов? — Чтобы агенты и внешние системы (Postman, тесты, будущий фронт) работали через единый контракт с авторизацией, валидацией и идемпотентностью.",
        "mistake": "Делать все операции через `POST /doAction` и возвращать `200 OK` даже при ошибке авторизации или отсутствии записи.",
        "demo": "Показать `api/openapi.yaml` и коллекцию Postman."
    },
    {
        "num": 14, "section": "2. REST API, HTTP, Webhooks и интеграции",
        "q": "Чем отличаются HTTP-методы GET, POST, PUT, PATCH и DELETE?",
        "short": "GET — безопасное чтение; POST — создание ресурса; PUT — полная замена ресурса; PATCH — частичное обновление полей; DELETE — удаление.",
        "detail": "GET идемпотентен и не меняет состояние БД. POST по умолчанию не идемпотентен (повтор создаст дубль), поэтому для `POST /leads` и `POST /meetings` мы добавили `idempotency_key`.",
        "example": "`GET /tariffs?product=FlowDocs` читает тарифы; `POST /leads` создаёт лид; `PATCH /leads/:id` обновляет статус квалификации лида, не затирая остальные поля.",
        "followup": "Почему для обновления статуса лида выбран PATCH, а не PUT? — Потому что мы передаём только изменившиеся поля (`status`, `notes`), не требуя пересылать всю карточку клиента целиком.",
        "mistake": "Менять данные в БД через GET-запрос.",
        "demo": "Показать запросы `POST /leads` и `PATCH /leads/:id` в Postman-коллекции."
    },
    {
        "num": 15, "section": "2. REST API, HTTP, Webhooks и интеграции",
        "q": "Что такое Headers, Query Parameters, Path Parameters и Body в HTTP-запросе?",
        "short": "Headers — служебные метаданные (авторизация, формат); Path params — ID ресурса в пути; Query params — фильтры после `?`; Body — полезная нагрузка JSON в POST/PATCH.",
        "detail": "Разделение гарантирует безопасность и читаемость: секретные ключи передаются в заголовках (`X-API-Key`, `Authorization: Bearer ...`), а не в URL-параметрах, которые попадают в логи прокси.",
        "example": "В `GET /webhook/api/subscriptions/15?period=year` с заголовком `X-API-Key`: `15` — path param, `period=year` — query param, ключ — header.",
        "followup": "Почему нельзя передавать API-ключ в query string? — URL логируется веб-серверами, балансировщиками и историей браузера, что ведёт к утечке секрета.",
        "mistake": "Забывать заголовок `Content-Type: application/json` при отправке JSON-тела.",
        "demo": "Показать вызов `GET /subscriptions/15?period=year` в Postman или pytest-интеграционном тесте."
    },
    {
        "num": 16, "section": "2. REST API, HTTP, Webhooks и интеграции",
        "q": "Какие HTTP-коды ответов важны в продакшене и как они используются в проекте?",
        "short": "200 OK, 201 Created, 400 Bad Request (валидация), 401 Unauthorized (нет ключа), 404 Not Found, 409 Conflict (двойная бронь), 429 Too Many Requests (лимит LLM), 500/502 (ошибка сервера).",
        "detail": "Корректные статусы позволяют клиенту и n8n автоматически принимать решения: при 400/401 повторять запрос бессмысленно, а при 429/502/503 нужен Retry с паузой и переключение на Fallback.",
        "example": "Наш CRM API возвращает `401` при неверном `X-API-Key`, `400` при невалидном теле, `404` при несуществующей подписке и `409 Conflict` при попытке забронировать занятый слот №1.",
        "followup": "Чем 401 отличается от 403? — 401: пользователь не аутентифицирован (нет/неверный ключ); 403: аутентифицирован, но нет прав на действие (или блокировка WAF).",
        "mistake": "Возвращать 200 OK с текстом `{\"error\": \"not found\"}`, ломая автоматическую обработку ошибок в HTTP-клиентах.",
        "demo": "Показать 16 интеграционных тестов в `tests/integration/test_crm_api.py`."
    },
    {
        "num": 17, "section": "2. REST API, HTTP, Webhooks и интеграции",
        "q": "Что такое JSON и почему это главный формат обмена в n8n и LLM?",
        "short": "JSON (JavaScript Object Notation) — лёгкий текстовый формат структурированных данных (объекты `{key: value}`, массивы `[]`, строки, числа, булевы, `null`).",
        "detail": "JSON однозначно парсится в JavaScript, Python, PostgreSQL (`JSONB`) и поддерживается языковыми моделями в режиме Structured Output.",
        "example": "В FlowDesk JSON используется везде: в `conversations.collected_slots` (JSONB), в ответе `02 — Router Agent`, в телах REST API и при экспорте workflow n8n.",
        "followup": "В чём разница между JSON и JSONB в PostgreSQL? — `JSONB` хранится в бинарном разобранном виде, поддерживает GIN-индексы и быстрый поиск по ключам.",
        "mistake": "Парсить ответ LLM через `JSON.parse()` без `try/catch` и очистки markdown-обёртки ```` ```json ... ``` ````.",
        "demo": "Показать парсер JSON с защитным `try/catch` в `02 — Router Agent`."
    },
    {
        "num": 18, "section": "2. REST API, HTTP, Webhooks и интеграции",
        "q": "Как работает нода HTTP Request и какие опции критичны для продакшена?",
        "short": "HTTP Request отправляет запросы к внешним API/LLM. Критичные настройки: `Timeout`, `Retry on Fail` (с лимитом попыток и паузой), `neverError`/`Continue On Fail` и `fullResponse`.",
        "detail": "Без `Timeout` зависший API заблокирует worker; без `Continue On Fail` 429 от Groq уронит весь сценарий вместо плавного переключения на резервный OpenRouter.",
        "example": "В `02 — Router Agent` нода `Primary Cloud LLM (Router)` настроена с `timeout: 15000 ms`, `maxTries: 2`, `waitBetweenTries: 800 ms`, `neverError: true`, `fullResponse: true`.",
        "followup": "Зачем нужно `fullResponse: true`? — Чтобы следующая IF-нода могла проверить `$json.statusCode === 200` и при 429/500 направить запрос в Fallback-модель.",
        "mistake": "Оставлять бесконечный таймаут и дефолтное падение при 429 от бесплатных LLM API.",
        "demo": "Показать функцию `llm_http_node` в `scripts/agent_builders_part1.py`."
    },
    {
        "num": 19, "section": "2. REST API, HTTP, Webhooks и интеграции",
        "q": "Как не допустить конфликта между локальным и облачным Telegram Webhook?",
        "short": "У одного Telegram Bot Token может быть активен только один webhook URL (или один getUpdates polling). Нельзя одновременно держать активным Telegram Trigger локально и на Render.",
        "detail": "Если активировать Telegram Trigger на локальном компьютере, он перезапишет webhook или перехватит обновления у продакшен-бота на Render.",
        "example": "В нашем проекте `01b — Telegram Bot Gateway` локально держится в статусе `inactive`, а production webhook Telegram (`@KriffiSalesAssistantBot`) привязан строго к HTTPS URL Render. Для удобного UX поддержаны inline-кнопки `1️⃣ FlowDocs`..`4️⃣ FlowLogistics` (`callback_query`), быстрый ввод цифрами `1–4` и отключена служебная подпись n8n (`appendAttribution: false`).",
        "followup": "Как защититься от повторной доставки одного и того же сообщения Telegram? — Проверять `update_id` в БД (`messages.external_update_id`) и игнорировать уже обработанные события.",
        "mistake": "Включить Telegram Trigger одновременно на тестовом и боевом сервере с одним токеном.",
        "demo": "Показать защиту по `update_id` в `01 — Main Orchestrator` и сценарий `TC-044`."
    },
    {
        "num": 20, "section": "2. REST API, HTTP, Webhooks и интеграции",
        "q": "Зачем нужны OpenAPI-спецификация и Postman Collection в low-code проекте?",
        "short": "OpenAPI (`api/openapi.yaml`) формализует контракт API для разработчиков, а Postman Collection + Environments (`Local` и `Cloud`) позволяют в 1 клик тестировать все эндпоинты без правки URL.",
        "detail": "Переменные окружения Postman (`base_url`, `api_key`) отделяют секреты от самой коллекции и позволяют прогонять одинаковые проверки против `localhost:5678` и `kriffi-ai-sales-assistant.onrender.com`.",
        "example": "В папке `postman/` лежат `FlowDesk_AI_Sales_Assistant.postman_collection.json` и два environment-файла (`Local` и `Cloud`) со всеми успешными и ошибочными кейсами (401/404/409).",
        "followup": "Можно ли хранить реальный `api_key` в файле Postman Environment в Git? — Нет! В Git кладутся только плейсхолдеры (`<SET_YOUR_API_KEY>`).",
        "mistake": "Коммитить экспортированный Postman Environment с боевыми токенами.",
        "demo": "Показать `api/openapi.yaml` и `postman/FlowDesk_Cloud.postman_environment.json`."
    },

    # === РАЗДЕЛ 3. POSTGRESQL, SQL, ТРАНЗАКЦИИ И ИНДЕКСЫ (21-29) ===
    {
        "num": 21, "section": "3. PostgreSQL, SQL, транзакции и индексы",
        "q": "Как работает PostgreSQL в нашем проекте и почему именно он выбран единым источником правды?",
        "short": "PostgreSQL 18 — реляционная СУБД с ACID-транзакциями, JSONB, русским полнотекстовым поиском и расширением `pgvector`. Все цены, подписки, слоты и логи живут только в БД, а не в промтах LLM.",
        "detail": "Объединение реляционных данных, FTS и векторов в одной БД избавляет от лишнего зоопарка сервисов на бесплатном тарифе и гарантирует, что бот никогда не назовёт устаревшую цену.",
        "example": "Схема `flowdesk` (20 таблиц) развёрнута идентично на локальном Docker PG18 и облачном Neon PG18 (Ohio), отделена от служебной схемы `n8n` (212 таблиц).",
        "followup": "Зачем разделять роли `flowdesk_n8n_svc`, `flowdesk_app` и `flowdesk_readonly`? — Принцип наименьших привилегий: Redash физически не может изменить данные, а workflow не может сделать `DROP TABLE`.",
        "mistake": "Зашивать цены тарифов текстом прямо в системный промт LLM или подключать всё под суперпользователем `postgres`.",
        "demo": "Показать `docs/architecture/er-diagram.md` и `scripts/bootstrap_db.py`."
    },
    {
        "num": 22, "section": "3. PostgreSQL, SQL, транзакции и индексы",
        "q": "Что такое Primary Key, Foreign Key и ограничения целостности (CHECK, UNIQUE, NOT NULL)?",
        "short": "PK уникально идентифицирует строку; FK гарантирует существование связанной записи в родительской таблице; CHECK/UNIQUE/NOT NULL проверяют бизнес-правила прямо на уровне БД.",
        "detail": "Даже если в workflow или LLM произойдёт баг, ограничения БД не позволят записать отрицательную цену, невалидный статус подписки или дубль `idempotency_key`.",
        "example": "В `tariffs` стоит `CHECK (price_monthly >= 0)` и `FK product_id -> products(id)`; в `leads` стоит `UNIQUE (idempotency_key)` для защиты от повторного создания лида.",
        "followup": "Что произойдёт при попытке вставить дубль `idempotency_key`? — PostgreSQL поймает конфликт, а наш запрос `ON CONFLICT (idempotency_key) DO UPDATE ... RETURNING` идемпотентно вернёт существующий лид.",
        "mistake": "Проверять целостность только в промте или JS, оставляя таблицу БД без ключей и ограничений.",
        "demo": "Открыть `database/migrations/001_init_schema.sql`."
    },
    {
        "num": 23, "section": "3. PostgreSQL, SQL, транзакции и индексы",
        "q": "Что такое JOIN и чем INNER JOIN отличается от LEFT JOIN?",
        "short": "JOIN объединяет строки из двух и более таблиц по ключу. INNER JOIN возвращает только совпадающие пары; LEFT JOIN возвращает все строки левой таблицы, подставляя NULL, если справа пары нет.",
        "detail": "Выбор неправильного типа JOIN — частая причина потерянных данных в аналитике (например, клиенты без подписок исчезнут при INNER JOIN).",
        "example": "При построении воронки в Redash мы делаем `LEFT JOIN meetings ON meetings.customer_id = customers.id`, чтобы видеть всех обратившихся клиентов, а не только тех, кто уже записался на демо.",
        "followup": "Как избежать NULL в отчёте после LEFT JOIN? — Использовать `COALESCE(field, 0)` или `COALESCE(field, 'не указано')`.",
        "mistake": "Поставить условие фильтрации по правой таблице в `WHERE` после `LEFT JOIN`, случайно превратив его в `INNER JOIN`.",
        "demo": "Показать примеры `INNER JOIN` и `LEFT JOIN` в `database/queries/sql_examples_and_explanations.sql`."
    },
    {
        "num": 24, "section": "3. PostgreSQL, SQL, транзакции и индексы",
        "q": "Что такое индекс в PostgreSQL и какие типы индексов применены в проекте?",
        "short": "Индекс — вспомогательная структура («оглавление»), ускоряющая поиск и сортировку без полного перебора таблицы (Seq Scan). У нас применены B-Tree и GIN-индексы.",
        "detail": "B-Tree ускоряет точные поиски и диапазоны (`=`, `>`, `ORDER BY`), а GIN-индекс ускоряет полнотекстовый поиск (`tsvector`) и триграммы (`pg_trgm`) по базе знаний.",
        "example": "Индекс `idx_kb_chunks_tsv` (GIN по `search_tsv`) ускоряет поиск `06 — Knowledge Agent` по 65 чанкам БЗ; B-Tree индексы стоят на `agent_logs(created_at, data_source)` и `conversations(channel_chat_id)`.",
        "followup": "Почему нельзя навесить индексы на каждую колонку? — Каждый индекс занимает место и замедляет операции `INSERT`/`UPDATE`, потому что БД обязана обновлять индекс при каждой записи.",
        "mistake": "Искать по `ILIKE '%текст%'` без триграммного индекса на большой таблице.",
        "demo": "Показать блок `CREATE INDEX` в `database/migrations/001_init_schema.sql`."
    },
    {
        "num": 25, "section": "3. PostgreSQL, SQL, транзакции и индексы",
        "q": "Что такое транзакция и как вы исключили двойное бронирование встреч?",
        "short": "Транзакция — атомарная группа SQL-операций (принцип «всё или ничего», ACID). Двойное бронирование исключено функцией `book_meeting_atomic` с пессимистичной блокировкой `SELECT ... FOR UPDATE`.",
        "detail": "Если два клиента одновременно выбирают один слот, проверка в JS (`SELECT` -> `IF free` -> `INSERT`) уязвима к состоянию гонки (race condition). Внутри транзакции `FOR UPDATE` вторая транзакция ждёт завершения первой и получает отказ `409 Conflict`.",
        "example": "Функция `flowdesk.book_meeting_atomic` в `002_views_and_functions.sql` блокирует строку в `meeting_slots`, проверяет `is_booked = false`, помечает слот занятым и создаёт запись в `meetings` в одной транзакции.",
        "followup": "Что проверено в тестах? — Повторное бронирование слота №1 возвращает HTTP `409 Conflict` и локально, и в облаке (Render + Neon).",
        "mistake": "Надеяться, что LLM «запомнит», что слот уже занят, или проверять свободный слот и бронировать его двумя разными нодами без блокировки.",
        "demo": "Показать `book_meeting_atomic` в `database/migrations/002_views_and_functions.sql`."
    },
    {
        "num": 26, "section": "3. PostgreSQL, SQL, транзакции и индексы",
        "q": "Чем WHERE отличается от HAVING и зачем нужны CTE и оконные функции?",
        "short": "`WHERE` фильтрует строки ДО группировки `GROUP BY`, а `HAVING` — уже агрегированные группы ПОСЛЕ. CTE (`WITH`) делает сложный SQL читаемым, а оконные функции (`OVER (...)`) считают ранги/накопления без схлопывания строк.",
        "detail": "Эти конструкции — основа аналитических запросов в Redash и детерминированных отчётов без выгрузки миллионов строк в память n8n.",
        "example": "В `analytics/sql/redash_18_metrics.sql` мы используем `WHERE data_source != 'synthetic_seed'`, `GROUP BY intent`, `PERCENTILE_CONT(0.95)`, CTE для воронки продаж и `ROW_NUMBER() OVER (PARTITION BY ...)` для выбора последнего сообщения диалога.",
        "followup": "Зачем в Redash фильтровать `data_source`? — Чтобы синтетические стартовые записи (`synthetic_seed`) не искажали реальные метрики тестов (`mock_test`, `real_test`) и боевых диалогов (`live`).",
        "mistake": "Пытаться написать `WHERE COUNT(*) > 5` (ошибка SQL — агрегаты допускаются только в `HAVING`).",
        "demo": "Показать `analytics/sql/redash_18_metrics.sql` и скриншот `12_sql_query_results.png`."
    },
    {
        "num": 27, "section": "3. PostgreSQL, SQL, транзакции и индексы",
        "q": "Что такое параметризованные SQL-запросы и как они защищают от SQL-инъекций?",
        "short": "Параметризованный запрос передаёт шаблон SQL отдельно от данных (`$1, $2`), поэтому база данных трактует ввод пользователя строго как текст, а не как исполняемую команду SQL.",
        "detail": "Если подставлять ввод клиента конкатенацией (`WHERE code = '` + text + `'`), злоумышленник сможет передать `' OR '1'='1` и выгрузить чужую базу. С `$1` это невозможно.",
        "example": "Во всех PostgreSQL-нодах n8n FlowDesk используется `queryReplacement` с `$1, $2, ...`, а прямого выполнения произвольного SQL от LLM в системе не существует в принципе.",
        "followup": "Достаточно ли параметризации для изоляции данных между клиентами? — Нет, дополнительно в каждом запросе подписок/диалогов фильтруем по `chat_id` текущего пользователя.",
        "mistake": "Вставлять `{{ $json.message }}` напрямую внутрь текста SQL-запроса в PostgreSQL-ноде n8n.",
        "demo": "Показать `queryReplacement` в любой PostgreSQL-ноде `05 — Renewal Agent`."
    },
    {
        "num": 28, "section": "3. PostgreSQL, SQL, транзакции и индексы",
        "q": "Как организованы SQL-миграции и защита данных при повторных запусках?",
        "short": "Все изменения схемы оформлены как нумерованные идемпотентные SQL-файлы (`001_...`, `002_...`), учёт применённых версий ведётся в таблице `flowdesk.schema_migrations`.",
        "detail": "Скрипт `scripts/apply_migrations.py` проверяет, какие файлы уже применены, и накатывает только новые. Seed-скрипт использует `ON CONFLICT DO NOTHING/UPDATE`, поэтому повторный запуск не удаляет и не дублирует данные.",
        "example": "Одинаковые миграции и сиды успешно применены на локальном PostgreSQL 18 и облачном Neon PostgreSQL 18 (включая fallback через Neon Serverless HTTPS SQL, когда локальный провайдер блокирует исходящий TCP 5432).",
        "followup": "Почему нельзя просто удалять и пересоздавать таблицы при каждом обновлении? — В продакшене это уничтожит переписки, лиды и встречи клиентов.",
        "mistake": "Менять структуру таблиц руками в pgAdmin без фиксации миграции в Git.",
        "demo": "Показать `database/migrations/` и `scripts/apply_migrations.py`."
    },
    {
        "num": 29, "section": "3. PostgreSQL, SQL, транзакции и индексы",
        "q": "Какие особенности облачного Neon PostgreSQL важно учитывать при работе с n8n?",
        "short": "Обязательный SSL (`ssl=require`), ограниченный пул соединений (`DB_POSTGRESDB_POOL_SIZE=3`), автозасыпание compute-узла при простое и лимит бесплатного хранилища/CU-часов.",
        "detail": "Если не ограничить `DB_POSTGRESDB_POOL_SIZE` и не включить автоочистку старых выполнений n8n (`EXECUTIONS_DATA_PRUNE=true`), n8n может исчерпать лимит подключений или квоту Neon.",
        "example": "На Render мы настроили `DB_POSTGRESDB_POOL_SIZE=3`, `EXECUTIONS_DATA_MAX_AGE=168`, `EXECUTIONS_DATA_PRUNE_MAX_COUNT=2500`, а также дали роли `flowdesk_n8n_svc` право `CREATE ON DATABASE`, т.к. n8n при каждом старте выполняет `CREATE SCHEMA IF NOT EXISTS n8n`.",
        "followup": "Почему локально подключение к Neon шло через HTTPS `/sql`, а с Render — напрямую по TCP 5432? — Локальный интернет-провайдер резал исходящий TCP 5432 к AWS `us-east-2`, тогда как Render Ohio и Neon Ohio находятся в одном регионе AWS и работают по нативному TCP 5432 + SSL.",
        "mistake": "Забывать про `SSL=require` и лимит соединений пула при переносе из локального Docker в облако.",
        "demo": "Показать `render.yaml` и `Dockerfile`."
    },
]
