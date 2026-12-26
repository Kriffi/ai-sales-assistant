FROM n8nio/n8n:3.7.6

USER root
COPY scripts/render-entrypoint.sh /usr/local/bin/render-entrypoint.sh
RUN chmod +x /usr/local/bin/render-entrypoint.sh
USER node

# Оптимизация RAM под Render Free (512 MB):
# 1) NODES_INCLUDE загружает только 20 реально используемых нод вместо 450+ интеграций (~360 MiB экономии RAM)
# 2) N8N_PYTHON_ENABLED=false отключает неиспользуемый Python task-runner
# 3) Ограничение V8 heap основного процесса (256 MB) и JS task-runner (64 MB) -> итого ~295 MiB из 512 MiB
ENV N8N_LISTEN_ADDRESS=0.0.0.0 \
    N8N_PROTOCOL=https \
    N8N_PROXY_HOPS=1 \
    DB_TYPE=postgresdb \
    DB_POSTGRESDB_SCHEMA=n8n \
    DB_POSTGRESDB_SSL_ENABLED=true \
    DB_POSTGRESDB_SSL_REJECT_UNAUTHORIZED=false \
    DB_POSTGRESDB_POOL_SIZE=3 \
    EXECUTIONS_DATA_PRUNE=true \
    EXECUTIONS_DATA_MAX_AGE=168 \
    EXECUTIONS_DATA_PRUNE_MAX_COUNT=2500 \
    N8N_DEFAULT_BINARY_DATA_MODE=filesystem \
    N8N_DIAGNOSTICS_ENABLED=false \
    N8N_PERSONALIZATION_ENABLED=false \
    N8N_TEMPLATES_ENABLED=false \
    N8N_VERSION_NOTIFICATIONS_ENABLED=false \
    N8N_PUBLIC_API_SWAGGERUI_DISABLED=true \
    N8N_METRICS=false \
    N8N_PYTHON_ENABLED=false \
    N8N_RUNNERS_MAX_OLD_SPACE_SIZE=64 \
    N8N_RUNNERS_MAX_CONCURRENCY=2 \
    N8N_RUNNERS_GRANT_TOKEN_TTL=120 \
    NODE_OPTIONS="--max-old-space-size=320" \
    NODES_INCLUDE='["n8n-nodes-base.code","n8n-nodes-base.errorTrigger","n8n-nodes-base.executeWorkflow","n8n-nodes-base.executeWorkflowTrigger","n8n-nodes-base.httpRequest","n8n-nodes-base.if","n8n-nodes-base.manualTrigger","n8n-nodes-base.merge","n8n-nodes-base.noOp","n8n-nodes-base.postgres","n8n-nodes-base.respondToWebhook","n8n-nodes-base.scheduleTrigger","n8n-nodes-base.set","n8n-nodes-base.splitInBatches","n8n-nodes-base.stickyNote","n8n-nodes-base.switch","n8n-nodes-base.telegram","n8n-nodes-base.telegramTrigger","n8n-nodes-base.wait","n8n-nodes-base.webhook"]'

EXPOSE 5678

ENTRYPOINT ["/usr/local/bin/render-entrypoint.sh"]
