# Учебное руководство (Этапы 1–12): Инфраструктура, n8n, JSON/Expressions, PostgreSQL 18 + Neon и CRM REST API

> Этот конспект — часть полного руководства по проекту **FlowDesk AI Sales Assistant**. Он написан специально для начинающего пользователя n8n и инженера-аналитика 1С: без «магии», с разбором каждой ноды, каждой значимой строки JavaScript и SQL и с реальными примерами из нашего репозитория.

---

## 1. Архитектура проекта и роль каждого компонента

Наша система состоит из 5 чётко разделённых слоёв:

1. **Клиентский канал (`Telegram Bot API` + `REST Webhook`)** — принимает сообщения пользователей.
2. **Оркестратор (`n8n Community Edition 3.7.6`)** — визуально управляет 14 сценариями (workflow): маршрутизацией, вызовом агентов, валидацией и обработкой ошибок.
3. **База данных (`PostgreSQL 18 + pgvector`, локально + облако `Neon`)** — единый источник правды о продуктах, 16 тарифах, 55 клиентах, 32 подписках, 48 слотах встреч, 20 документах БЗ и логах.
4. **LLM-провайдер (`Groq` / `OpenRouter` + честный `deterministic_fallback`)** — отвечает за понимание естественного языка (NLU) и генерацию связных ответов, но **не имеет права придумывать цены и условия**.
5. **Аналитика и тестирование (`Redash`, `Postman`, `pytest`, 55 тестовых сценариев)** — измеряют время ответа (цель ≤ 30 с), точность классификации (цель ≥ 90%), конверсию и проверяют бизнес-гипотезы.

### Почему n8n, а не «всё на Python» или Zapier?
- В **Zapier / Make** нельзя бесплатно развернуть систему на своём сервере, сложно делать сложные ветвления, транзакционный SQL и контроль данных.
- Писать всё с нуля на Python/Go дольше на этапе прототипирования, а бизнес-логику хуже видно визуально.
- **n8n Community Edition** бесплатен, разворачивается в Docker, визуально показывает каждый шаг бизнес-процесса, а там, где нужна точная математика или сложный парсинг, позволяет писать JavaScript (`Code Node`) и параметризованный SQL (`PostgreSQL Node`).

---

## 2. Docker Compose и постоянство данных (Этапы 1–2)

В [docker-compose.yml](../../docker-compose.yml) мы подняли изолированный стек FlowDesk (не затрагивающий существующие проекты `todoapp`):
- `flowdesk-postgres` (`pgvector/pgvector:pg18`, порт `127.0.0.1:5433`) — локальная БД с расширениями `vector`, `pg_trgm`, `unaccent`, `pgcrypto`.
- `flowdesk-n8n` (`n8nio/n8n:3.7.6`, порт `127.0.0.1:5678`) — локальный n8n, хранящий свои workflow и зашифрованные credentials в схеме `n8n` PostgreSQL.
- Профиль `analytics`: изолированный **Redash** (`http://localhost:5010`) со своей отдельной служебной БД и Redis.

### Зачем нужен `N8N_ENCRYPTION_KEY` и Docker Volumes?
- **Docker Volume (`flowdesk_pg_data`, `flowdesk_n8n_data`)** хранит файлы за пределами контейнера. Если удалить и пересоздать контейнер `docker compose up -d --force-recreate`, данные не пропадут.
- **`N8N_ENCRYPTION_KEY`** — это постоянный ключ шифрования учётных данных (паролей БД, Telegram-токена, API-ключей) в таблице `n8n.credentials_entity`. Если при перезапуске сгенерируется новый случайный ключ, n8n не сможет расшифровать старые credentials и все подключения сломаются.
- **Важный нюанс n8n 3.7.6:** в локальном HTTP-окружении нужно `N8N_SECURE_COOKIE=false` (иначе браузер и REST API не передают session cookie без HTTPS), а на облачном Render HTTPS обязательно `N8N_SECURE_COOKIE=true` и `N8N_PROXY_HOPS=1`.

---

## 3. Как устроены ноды n8n, JSON и Expressions (Этапы 3–5)

### Как данные движутся между нодами
Каждая нода n8n принимает и отдаёт **массив элементов (items)**. Каждый элемент — объект с ключом `json`:
```json
[
  {
    "json": {
      "chat_id": "tg-1001",
      "message": "Сколько стоит FlowDocs на 30 человек?",
      "channel": "telegram"
    }
  }
]
```
Если SQL-запрос вернул 4 тарифа, значит на выходе PostgreSQL-ноды 4 item'а. **Типичная ошибка новичка:** подключить к выходу из 4 строк ноду «Отправить сообщение в Telegram» — тогда бот отправит 4 отдельных сообщения вместо одного! Поэтому перед ответом строки агрегируют в один item (например, в `Code`-ноде через `$input.all()`).

### Разбор ключевых Expressions (выражений)
Выражения в n8n пишутся в двойных фигурных скобках `{{ ... }}` (внутри работает JavaScript):
- `{{ $json.message.text }}` — берёт поле `text` внутри объекта `message` у **текущего** входного item.
- `{{ $json.message.chat.id }}` — достаёт числовой идентификатор Telegram-чата клиента.
- `{{ $now }}` — текущая дата и время (объект Luxon `DateTime`, например `{{ $now.toISO() }}`).
- `{{ $('Normalize Input').item.json.chat_id }}` — обращение к данным более ранней ноды по имени.

### Что такое Item Linking и почему иногда данные «теряются»?
Когда нода №5 обращается к ноде №1 через `$('Normalize Input').item.json`, n8n использует внутреннюю ссылку **`pairedItem`** (какой входной элемент породил какой выходной). Если на шаге №3 `Code`-нода вернула новый массив без привязки или изменила количество элементов (например, 4 тарифа свернула в 1 ответ), автоматическая связь `pairedItem` рвётся.
**Решение:** либо обращаться к первому элементу явно `$('Normalize Input').first().json.chat_id`, либо прокидывать нужные поля (`chat_id`, `conversation_id`, `request_id`) внутри объекта результата.

### Построчный разбор реального JavaScript из наших Code-нод
Возьмём строку:
```javascript
const message = $json.message?.text ?? '';
```
Разбираем каждый элемент:
- `const` — объявляет переменную, ссылку на которую нельзя перезаписать (защита от случайных ошибок).
- `message` — имя переменной, в которой мы храним текст сообщения клиента.
- `=` — оператор присваивания: результат справа записывается в переменную слева.
- `$json` — служебный объект n8n, содержащий JSON-данные текущего входного элемента.
- `.` (точка) — доступ к свойству (полю) внутри объекта.
- `?.` (optional chaining) — безопасный доступ: если поля `message` вообще нет (`undefined` или `null`), код **не упадёт с `TypeError: Cannot read properties of undefined`**, а спокойно вернёт `undefined`.
- `?? ''` (nullish coalescing) — если слева `null` или `undefined`, подставить пустую строку `''`.
- **Что было на входе:** `{ "message": { "text": "Хочу продлить подписку" } }`.
- **Что на выходе:** строка `"Хочу продлить подписку"`.
- **Что случится, если поля `text` нет (например, клиент прислал стикер или фото):** без `?.` и `?? ''` workflow упал бы с ошибкой. С ними мы получаем `""`, безопасно перехватываем пустое сообщение и вежливо просим клиента написать текстом.

---

## 4. Карточки основных нод n8n, использованных в проекте

| Нода | Назначение | Вход | Ключевые настройки | Выход | Частая ошибка |
|---|---|---|---|---|---|
| **Manual Trigger** | Ручной запуск сценария при отладке | Нет (старт) | Кнопка *Test workflow* | 1 пустой item `[{}]` | Забыть переключиться с Manual на Webhook в проде |
| **Webhook** | Приём входящего HTTP-запроса (чат и CRM API) | HTTP-запрос | HTTP Method (`GET`/`POST`/`PATCH`), `Path`, `Response Mode: Using Respond to Webhook` | `headers`, `query`, `params`, `body` | Тестовый URL `/webhook-test/` работает 1 раз; в проде нужен `/webhook/` при активном workflow |
| **Respond to Webhook** | Отправка HTTP-ответа клиенту | JSON от последней ноды | `Respond With: JSON`, `Response Code` (`200`, `400`, `401`, `404`, `409`) | HTTP-ответ клиенту | Забыть вернуть ответ в одной из веток IF/Switch -> клиент получает таймаут |
| **Telegram Trigger** | Приём обновлений от Telegram Bot API | Событие Telegram | Credential бота, Updates: `message`, `callback_query` | `update_id`, `message.chat.id`, `message.text` | Конфликт тестового и production webhook у одного токена бота |
| **Telegram** | Отправка ответа и кнопок пользователю | `chat_id`, `reply` | Resource: Message, Operation: Send, `parse_mode` | Метаданные отправленного сообщения | Неэкранированные спецсимволы Markdown вызывают 400 Bad Request |
| **Edit Fields (Set)** | Формирование/очистка JSON-полей | Любой JSON | Режим Manual Mapping / JSON | Стандартизованный объект | Перезаписать исходные поля, забыв включить *Include Other Input Fields* |
| **IF** | Бинарное ветвление (Да / Нет) | JSON | Условие (`equals`, `isEmpty`, `gt`) | 2 ветки: `true` и `false` | Сравнивать строку `"true"` с булевым `true` при строгой типизации |
| **Switch** | Маршрутизация на N веток | `intent` (9 значений) | Rules по значению поля + Fallback output | Поток в одного из агентов | Отсутствие ветки `fallback` -> неизвестное значение тихо обрывает процесс |
| **Merge** | Объединение двух веток данных | Вход 1 + Вход 2 | Mode: Combine / Append | Объединённый поток | Одна из веток пустая -> Merge в режиме Combine ждёт или выдаёт 0 items |
| **Code** | Выполнение JavaScript (валидация, расчёт, парсинг) | `$input.all()` или `$json` | Mode: *Run Once for All Items* / *Each Item* | Массив `[{ json: ... }]` | Вернуть обычный объект вместо `[{ json: ... }]` |
| **PostgreSQL** | Безопасные SQL-запросы к БД | Параметры из JSON | Credential `FlowDesk PostgreSQL`, `Execute Query`, `Query Replacement` (`$1, $2`) | Строки из БД | Подставлять ввод клиента прямо в строку SQL вместо `$1` (риск SQL-инъекции!) |
| **HTTP Request** | Вызов внешних REST API и LLM | Промт / URL | Method, URL, Headers (`Authorization`), Timeout, Retry on Fail | JSON-ответ внешнего API | Не настроить `Timeout` и `Continue On Fail` -> падение API рушит весь диалог |
| **Execute Sub-workflow** | Вызов дочернего агентского сценария | Контекст диалога | Target Workflow ID, Input Mapping | Ответ дочернего агента | В n8n 3.7.6 дочерний workflow обязан быть активирован до активации родителя |
| **Error Trigger** | Перехват необработанных сбоев любого workflow | Объект ошибки n8n | Привязывается в *Settings -> Error Workflow* каждого сценария | `execution.id`, `workflow.name`, `execution.error.message` | Забыть привязать Error Workflow в настройках дочерних сценариев |
| **Schedule Trigger** | Запуск по расписанию (очистка старых логов) | Таймер (03:00 МСК) | Cron / Interval | Timestamp запуска | Неверный часовой пояс (`GENERIC_TIMEZONE`) |
| **Loop Over Items + Wait** | Пакетная индексация БЗ без перегрузки лимитов | Массив документов | Batch Size, пауза `Wait` | Обработанные чанки | Бесконечный цикл без условия выхода |

---

## 5. База данных PostgreSQL 18 + Neon (Этапы 6–8)

### Зачем разделять схемы и роли?
В облачном проекте Neon (`ai-sales-assistant`, AWS US East 2 Ohio) и в локальном PostgreSQL 18 созданы:
- **Схема `n8n`** + роль **`flowdesk_n8n_svc`**: хранит 212 служебных таблиц n8n. Не имеет доступа к бизнес-таблицам FlowDesk.
- **Схема `flowdesk`** + роль **`flowdesk_app`**: минимальные права (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `USAGE` на последовательности и функции) для работы workflow. Не может делать `DROP TABLE` или менять схему.
- **Роль `flowdesk_readonly`**: только `SELECT` — используется дашбордом **Redash** для безопасной аналитики.

### Что такое ключи, ограничения и индексы?
- **Primary Key (PK)** — уникальный идентификатор строки (`id BIGSERIAL PRIMARY KEY`), гарантирует отсутствие дублей и ускоряет поиск.
- **Foreign Key (FK)** — ссылка на PK другой таблицы (например, `tariffs.product_id -> products.id`), не даёт создать тариф для несуществующего продукта.
- **UNIQUE / CHECK / NOT NULL** — правила целостности на уровне самой БД (например, цена `>= 0`, `status IN ('active','expiring_soon','expired')`, уникальность `idempotency_key` для защиты от двойного создания лидов и встреч).
- **Индексы (B-Tree, GIN)** — «оглавление книги»: B-Tree ускоряет поиск по `chat_id` и `status`, а GIN-индекс по столбцу `search_tsv` (`tsvector`) делает мгновенным русский полнотекстовый поиск по базе знаний (RAG).

### 20 таблиц схемы `flowdesk`
1. `customers` (55 тестовых клиентов, изоляция по `telegram_chat_id` / `external_code`)
2. `products` (4 продукта: FlowDocs, FlowCRM, FlowReports, FlowLogistics)
3. `tariffs` (16 учебных тарифов с ценами, лимитами сотрудников/документов и скидками)
4. `subscriptions` (32 подписки: активные, истекающие и просроченные)
5. `leads` (воронка лидов + `idempotency_key` против дублей)
6. `conversations` (состояние диалога, собранные слоты квалификации, текущий intent)
7. `messages` (вся история входящих и исходящих сообщений + `update_id` против повторов Telegram)
8. `managers` (6 тестовых менеджеров по специализациям)
9. `meeting_slots` (48 слотов встреч: свободные и занятые)
10. `meetings` (назначенные встречи; бронирование через `book_meeting_atomic` с `SELECT ... FOR UPDATE`)
11. `handoff_requests` (очередь передач менеджеру с кратким саммари)
12. `knowledge_documents` (20 документов БЗ)
13. `knowledge_chunks` (65 фрагментов с `search_tsv` и векторным полем `embedding vector(384)`)
14. `agent_logs` (телеметрия: `request_id`, `agent_name`, `intent`, `model`, `prompt_version`, `duration_ms`, `tokens_used`, `data_source`)
15. `workflow_errors` (реестр сбоев от `11 — Error Handler`)
16. `feedback` (оценки качества ответов)
17. `prompt_versions` (9 версионированных системных промтов)
18. `test_cases` (55 уникальных автотестов)
19. `test_results` (история прогонов `real_llm` и `mock_service`)
20. `schema_migrations` (журнал применённых SQL-миграций)

### Разбор главных SQL-конструкций на наших данных
Подробные готовые запросы с пояснениями лежат в [database/queries/sql_examples_and_explanations.sql](../../database/queries/sql_examples_and_explanations.sql). Вот ключевой пример, который часто спрашивают на собеседованиях — **расчёт процентилей времени ответа по намерениям**:
```sql
SELECT
    COALESCE(intent, 'unknown') AS intent_name,      -- заменяем NULL на 'unknown'
    COUNT(*) AS total_requests,                      -- сколько запросов пришло
    ROUND(AVG(duration_ms)) AS avg_ms,               -- среднее время ответа
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY duration_ms) AS median_ms, -- медиана
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY duration_ms) AS p95_ms    -- 95-й перцентиль
FROM flowdesk.agent_logs
WHERE data_source IN ('real_test', 'mock_test', 'live') -- отсекаем synthetic_seed
GROUP BY COALESCE(intent, 'unknown')
HAVING COUNT(*) >= 1
ORDER BY total_requests DESC;
```
- **Почему `FOR UPDATE` в `book_meeting_atomic`?** Если два клиента в одну миллисекунду выберут слот №12, PostgreSQL заблокирует строку слота первой транзакцией, пометит её `is_booked = true`, а вторая транзакция после снятия блокировки увидит `is_booked = true` и вернёт код **`409 Conflict`**. Двойное бронирование физически невозможно.

---

## 6. Учебная CRM и REST API (Этапы 11–12)

### Что такое REST API простыми словами
Представьте ресторан:
- **Клиент (n8n / Postman / бот)** — гость.
- **Сервер (CRM API)** — кухня.
- **REST API** — меню и официант, работающие по понятным правилам HTTP.
- **Endpoint** — конкретный адрес ресурса, например `/webhook/api/tariffs`.
- **HTTP-методы:**
  - `GET` — только чтение данных (`GET /products`, `GET /tariffs?product=FlowDocs`).
  - `POST` — создание новой сущности (`POST /leads`, `POST /meetings`).
  - `PATCH` — частичное обновление (`PATCH /leads/1` — меняем только статус или комментарий).
  - `PUT` — полная замена сущности.
  - `DELETE` — удаление.
- **Headers** — служебные заголовки (например, `X-API-Key` для авторизации и `Content-Type: application/json`).
- **Query parameters** — фильтры в URL после `?` (`?product=FlowDocs&period=year`).
- **Body** — JSON-данные, отправляемые в `POST`/`PATCH`.
- **HTTP-коды в нашем API:** `200 OK`, `201 Created`, `400 Bad Request` (ошибка валидации), `401 Unauthorized` (неверный `X-API-Key`), `404 Not Found` (клиент/подписка не найдены), `409 Conflict` (слот встречи уже занят).

Все 9 эндпоинтов реализованы в [10_crm_rest_api.json](../../workflows/integrations/10_crm_rest_api.json), описаны в [api/openapi.yaml](../../api/openapi.yaml) и собраны в коллекцию Postman ([postman/FlowDesk_AI_Sales_Assistant.postman_collection.json](../../postman/FlowDesk_AI_Sales_Assistant.postman_collection.json)). Пройдено **16/16 живых интеграционных API-тестов** (включая проверку идемпотентности `POST /leads` по `idempotency_key` и `409 Conflict` при повторной броне слота).
