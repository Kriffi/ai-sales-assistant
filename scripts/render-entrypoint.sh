#!/bin/sh
set -eu

# Render задаёт переменную PORT (обычно 10000); синхронизируем N8N_PORT с PORT.
export N8N_PORT="${PORT:-5678}"

# В облаке Render пробрасываем публичный URL для webhook и редактора, если задан RENDER_EXTERNAL_URL.
if [ -n "${RENDER_EXTERNAL_URL:-}" ]; then
  BASE_URL="${RENDER_EXTERNAL_URL%/}/"
  export N8N_WEBHOOK_URL="${N8N_WEBHOOK_URL:-$BASE_URL}"
  export N8N_EDITOR_BASE_URL="${N8N_EDITOR_BASE_URL:-$BASE_URL}"
  export N8N_HOST="${N8N_HOST:-${RENDER_EXTERNAL_HOSTNAME:-localhost}}"
fi

exec tini -- /docker-entrypoint.sh
