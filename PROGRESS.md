# PROGRESS.md — Журнал прогресса по проекту AI Sales Assistant (FlowDesk)

## Текущее состояние

- **Текущий этап:** Этап 0 — Проверка компьютера и инструментов (локальная часть выполнена, ожидается вход в GitHub для создания удалённого репозитория и первого `push`, а также запуск Docker Desktop для проверки существующих контейнеров).
- **Дата обновления:** 2026-12-26.
- **Папка проекта:** `C:\jun-go\ai-sales-assistant`
- **Целевой репозиторий GitHub:** `https://github.com/Kriffi/ai-sales-assistant` (ветка `main`).

---

## Этап 0. Проверка компьютера и инструментов

### Что выполнено
1. Проведена диагностика компьютера:
   - ОС: Windows 11 Pro (`10.0.26300`, 64-bit).
   - Железо: AMD Ryzen 7 7800X3D (8/16), 31.09 ГБ RAM (~18.98 ГБ свободно), NVIDIA GeForce RTX 5060 Ti (8151 MiB VRAM по `nvidia-smi`), 169.63 ГБ свободно на `C:`.
   - Проверены инструменты: Docker Desktop `4.93.0` (`docker 29.8.1`, `docker compose v5.5.1`), Git `2.55.0.windows.5`, Python `3.14.7`, pgAdmin 4 `9.17` (+ `psql.exe`), Postman `12.38.6`, VS Code `1.148.0`, Google Chrome, Playwright MCP.
   - Подтверждено отсутствие Node.js, локального PostgreSQL-сервера, n8n и GitHub CLI (`gh`).
   - Проверен порт `5678` — свободен.
   - Проверена SSH-авторизация на GitHub (`git@github.com`) — успешно авторизован как `Kriffi`.
   - Проверено существование `C:\jun-go\` — чужие проекты (`golang-todoapp`, `copycheck` и др.) не затронуты.
2. Создана папка `C:\jun-go\ai-sales-assistant` и полная структура каталогов проекта.
3. Созданы базовые файлы конфигурации и документации (`.gitignore`, `.env.example`, `AGENTS.md`, `PROGRESS.md`, `README.md`, `docs/learning/stage-00-environment-and-basics.md`, `docs/interview/INTERVIEW.md`).
4. Инициализирован локальный Git-репозиторий с веткой `main`, настроен remote `origin` (`git@github.com:Kriffi/ai-sales-assistant.git`), выполнен первый коммит `chore: initialize project structure` (после проверки отсутствия секретов).
5. Открыта страница входа GitHub (`https://github.com/login?return_to=https%3A%2F%2Fgithub.com%2Fnew`) в браузере для авторизации владельца и последующего создания публичного репозитория `Kriffi/ai-sales-assistant`.

### Что изучено на этапе
- Зачем нужен аудит окружения до старта разработки.
- Базовые понятия: n8n, workflow, нода (Trigger vs Action), связь Telegram ↔ n8n ↔ PostgreSQL ↔ LLM, хранение истории диалогов в PostgreSQL.
- Защита секретов через `.gitignore` и `.env.example`.
- Первые 5 вопросов для собеседования в `docs/interview/INTERVIEW.md`.

### Что сделал пользователь самостоятельно
- Определил требования проекта, бизнес-домен FlowDesk и разрешил создание репозитория, коммитов и push в `main`.
- Ожидается выполнение практического задания Этапа 0, вход в GitHub в открытом окне Chrome и запуск Docker Desktop.

### Что сделал ИИ-наставник
- Провёл полную проверку ОС, железа, ПО, порта `5678` и SSH-доступа к GitHub.
- Создал структуру папок и базовую документацию проекта.
- Инициализировал Git на ветке `main` и создал первый локальный коммит.
- Открыл страницу входа GitHub для создания удалённого репозитория.

### Какие файлы созданы
- `.gitignore`
- `.env.example`
- `AGENTS.md`
- `PROGRESS.md`
- `README.md`
- `docs/learning/stage-00-environment-and-basics.md`
- `docs/interview/INTERVIEW.md`
- Пустые каталоги структуры (`workflows/*`, `database/*`, `prompts`, `knowledge-base`, `api`, `postman`, `analytics`, `tests`, `docs/*`) с файлами `.gitkeep`.

### Какие команды выполнялись (без секретов)
- Диагностика ОС, CPU/RAM/GPU/диска через `Get-CimInstance`, `nvidia-smi`, `Get-PSDrive`.
- Проверка программ в `PATH`, реестре Windows (`HKLM`/`HKCU Uninstall`) и стандартных папках.
- Проверка порта: `Get-NetTCPConnection -LocalPort 5678`.
- Проверка Docker и WSL: `docker --version`, `docker compose version`, `docker version`, `wsl --list --verbose`.
- Проверка SSH к GitHub: `ssh -o BatchMode=yes -T git@github.com`.
- Создание структуры каталогов `C:\jun-go\ai-sales-assistant`.
- Инициализация Git: `git init -b main`, `git remote add origin git@github.com:Kriffi/ai-sales-assistant.git`, `git add .`, `git commit -m "chore: initialize project structure"`.

### Какие ошибки / нюансы возникали и как решены
1. **Docker Desktop остановлен:** `docker version` и `docker ps -a` вернули ошибку подключения к `//./pipe/dockerDesktopLinuxEngine`, WSL2 `docker-desktop` в статусе `Stopped`. Решение: зафиксировано, что перед Этапом 1 нужно запустить Docker Desktop и повторно выполнить `docker ps -a` / `docker volume ls` для проверки существующих контейнеров.
2. **`git` не найден в `PATH` текущей оболочки:** сам Git установлен в `C:\Program Files\Git\cmd\git.exe`. Решение: команды выполнялись по полному пути к `git.exe`; Егору рекомендовано проверить переменную среды `PATH`.
3. **Нет активной сессии GitHub в браузере и не установлен `gh` CLI:** автоматическое создание репозитория через API невозможно без авторизации. Решение: открыта страница входа GitHub в Chrome; после авторизации Егора репозиторий `Kriffi/ai-sales-assistant` будет создан, оформлен (описание + Topics) и синхронизирован командой `git push -u origin main`.

### Что осталось сделать на Этапе 0 (до перехода к Этапу 1)
1. Войти в аккаунт GitHub `Kriffi` в открытом окне браузера → создать публичный репозиторий `Kriffi/ai-sales-assistant`, оформить Description и Topics, выполнить `git push -u origin main` и проверить коммит по ссылке.
2. Запустить Docker Desktop и проверить существующие контейнеры и volumes (`docker ps -a`, `docker volume ls`).
3. Выполнить короткое практическое задание и ответить на контрольные вопросы Этапа 0.

### С какого действия продолжать
1. После входа Егора в GitHub — создать публичный репозиторий `Kriffi/ai-sales-assistant`, задать описание и Topics, запушить локальную ветку `main` и проверить ссылку на коммит.
2. После запуска Docker Desktop — проверить существующие контейнеры/volumes (`docker ps -a`, `docker volume ls`).
3. После команды **«Дальше»** — перейти к **Этапу 1 (Установка и запуск n8n через Docker)**.
