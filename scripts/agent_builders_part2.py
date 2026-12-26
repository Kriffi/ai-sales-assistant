"""
Builders for FlowDesk Multi-Agent n8n 3.7.6 workflows (Part 2: Agents 07-09 + 01 Main Orchestrator):
  - 07 — Meeting Agent (timezone-aware slots, atomic booking, double-booking 409, reschedule, cancel)
  - 08 — Handoff Agent (dialog summary, specialist manager routing, idempotent handoff_requests)
  - 09 — Quality Control (ground-truth price/discount verifier, secret/SQL leak scanner, bounded retry/handoff)
  - 01 — Main Orchestrator (Webhook + Manual entry, dedup, fast slash commands, conversation memory, sub-workflow routing, QC, logging)
"""
from agent_builders_part1 import nid, sticky, log_agent_pg_node


# =============================================================================
# 07 — MEETING AGENT
# =============================================================================
def build_07_meeting_agent(pg_cred: dict, error_wf_id: str) -> dict:
    nodes = [
        sticky(
            "Note_Meeting",
            "## 07 — Meeting Agent (Запись, перенос и отмена встреч)\n1. Загружает свободные слоты с пересчётом в часовой пояс клиента\n2. Определяет действие: list / book / reschedule / cancel\n3. Бронирует через flowdesk.book_meeting_atomic (исключает двойное бронирование — HTTP 409)\n4. Поддерживает перенос и отмену с освобождением старого слота",
            120, 40, 880, 175, color=5
        ),
        {
            "id": nid("mtg.trig"),
            "name": "Execute Workflow Trigger",
            "type": "n8n-nodes-base.executeWorkflowTrigger",
            "typeVersion": 1.1,
            "position": [160, 340],
            "parameters": {"inputSource": "passthrough"},
        },
        {
            "id": nid("mtg.load_slots"),
            "name": "Load Open Slots & Existing Meetings",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [440, 340],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "SELECT\n"
                    "  COALESCE((\n"
                    "    SELECT jsonb_agg(row_to_json(s)) FROM (\n"
                    "      SELECT ms.id AS slot_id, m.full_name AS manager_name,\n"
                    "             to_char(ms.slot_start AT TIME ZONE $1, 'DD.MM.YYYY HH24:MI') AS local_start,\n"
                    "             ms.slot_start, ms.slot_end\n"
                    "      FROM flowdesk.meeting_slots ms\n"
                    "      JOIN flowdesk.managers m ON m.id = ms.manager_id\n"
                    "      WHERE ms.is_booked = FALSE AND ms.slot_start > NOW()\n"
                    "      ORDER BY ms.slot_start ASC LIMIT 5\n"
                    "    ) s\n"
                    "  ), '[]'::jsonb) AS open_slots,\n"
                    "  COALESCE((\n"
                    "    SELECT jsonb_agg(row_to_json(em)) FROM (\n"
                    "      SELECT mt.id AS meeting_id, mt.slot_id, mt.topic, mt.status,\n"
                    "             to_char(mt.scheduled_start AT TIME ZONE $1, 'DD.MM.YYYY HH24:MI') AS local_start,\n"
                    "             m.full_name AS manager_name\n"
                    "      FROM flowdesk.meetings mt\n"
                    "      JOIN flowdesk.managers m ON m.id = mt.manager_id\n"
                    "      WHERE mt.customer_id = $2::int AND mt.status IN ('scheduled', 'rescheduled')\n"
                    "      ORDER BY mt.scheduled_start ASC LIMIT 3\n"
                    "    ) em\n"
                    "  ), '[]'::jsonb) AS existing_meetings;"
                ),
                "options": {
                    "queryReplacement": "={{ [(['Europe/Moscow','Asia/Yekaterinburg','Asia/Novosibirsk','Europe/Samara','Asia/Vladivostok','Europe/Kaliningrad','UTC'].includes($json.collected_slots?.timezone) ? $json.collected_slots.timezone : (/екатеринбург|екб|\\+5/i.test(String($json.collected_slots?.timezone || $json.user_message || '')) ? 'Asia/Yekaterinburg' : /новосибирск|\\+7/i.test(String($json.collected_slots?.timezone || $json.user_message || '')) ? 'Asia/Novosibirsk' : /самар|\\+4/i.test(String($json.collected_slots?.timezone || $json.user_message || '')) ? 'Europe/Samara' : 'Europe/Moscow')), $json.customer_id || 0] }}"
                },
            },
        },
        {
            "id": nid("mtg.decide"),
            "name": "Decide Meeting Action",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [720, 340],
            "parameters": {
                "jsCode": r"""
const inp = $('Execute Workflow Trigger').first().json || {};
const db = $input.first().json || {};
const startedAt = Date.now();
const slots = Array.isArray(db.open_slots) ? db.open_slots : [];
const existing = Array.isArray(db.existing_meetings) ? db.existing_meetings : [];
const msg = String(inp.user_message || '');
const cs = inp.collected_slots || {};
const ALLOWED_TZ = ['Europe/Moscow', 'Asia/Yekaterinburg', 'Asia/Novosibirsk', 'Europe/Samara', 'Asia/Vladivostok', 'Europe/Kaliningrad', 'UTC'];
const tz = ALLOWED_TZ.includes(cs.timezone)
  ? cs.timezone
  : (/екатеринбург|екб|\+5/i.test(String(cs.timezone || msg)) ? 'Asia/Yekaterinburg'
     : /новосибирск|\+7/i.test(String(cs.timezone || msg)) ? 'Asia/Novosibirsk'
     : /самар|\+4/i.test(String(cs.timezone || msg)) ? 'Europe/Samara' : 'Europe/Moscow');

let action = 'list';
if (/отмен(ить|а|яю)/i.test(msg) || cs.meeting_action === 'cancel') {
  action = 'cancel';
} else if (/перенес(ти|ём|ем|ите)|перенос/i.test(msg) || cs.meeting_action === 'reschedule') {
  action = cs.slot_id ? 'reschedule' : 'list_for_reschedule';
} else if (cs.slot_id && (/подтвержд|запиш|бронир|слот\s*#?\d+|да\b/i.test(msg) || cs.meeting_action === 'confirm')) {
  action = 'book';
}

return [{
  json: {
    ...inp,
    started_at_ms: startedAt,
    meeting_action: action,
    client_timezone: tz,
    requested_slot_id: cs.slot_id ? Number(cs.slot_id) : null,
    open_slots: slots,
    existing_meetings: existing,
    target_meeting_id: existing[0]?.meeting_id || null,
    booking_ikey: 'mtg-' + (inp.request_id || inp.conversation_id || Date.now()),
    topic: 'Онлайн-демонстрация ' + (inp.product || cs.product || 'FlowDesk')
  }
}];
"""
            },
        },
        {
            "id": nid("mtg.switch"),
            "name": "Route Meeting Action",
            "type": "n8n-nodes-base.switch",
            "typeVersion": 3.2,
            "position": [980, 340],
            "parameters": {
                "rules": {
                    "values": [
                        {
                            "outputKey": "book",
                            "conditions": {
                                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                                "conditions": [{"id": "m1", "leftValue": "={{ $json.meeting_action }}", "rightValue": "book", "operator": {"type": "string", "operation": "equals"}}],
                                "combinator": "and",
                            },
                        },
                        {
                            "outputKey": "cancel",
                            "conditions": {
                                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                                "conditions": [{"id": "m2", "leftValue": "={{ $json.meeting_action }}", "rightValue": "cancel", "operator": {"type": "string", "operation": "equals"}}],
                                "combinator": "and",
                            },
                        },
                        {
                            "outputKey": "reschedule",
                            "conditions": {
                                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                                "conditions": [{"id": "m3", "leftValue": "={{ $json.meeting_action }}", "rightValue": "reschedule", "operator": {"type": "string", "operation": "equals"}}],
                                "combinator": "and",
                            },
                        },
                    ]
                },
                "options": {"fallbackOutput": "extra"},
            },
        },
        {
            "id": nid("mtg.pg_book"),
            "name": "Atomic Book Meeting (PG Lock)",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [1260, 180],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "parameters": {
                "operation": "executeQuery",
                "query": "SELECT * FROM flowdesk.book_meeting_atomic($1, $2::int, $3::int, $4, $5, NULL, NULLIF($6, '')::uuid);",
                "options": {
                    "queryReplacement": "={{ [$json.booking_ikey, $json.customer_id || 1, $json.requested_slot_id, $json.topic, $json.client_timezone, $json.conversation_id || ''] }}"
                },
            },
        },
        {
            "id": nid("mtg.pg_cancel"),
            "name": "Cancel Meeting & Free Slot",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [1260, 320],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "WITH upd AS (\n"
                    "  UPDATE flowdesk.meetings SET status = 'cancelled', cancel_reason = 'Отменено клиентом в диалоге', updated_at = NOW()\n"
                    "  WHERE id = $1::int AND customer_id = $2::int AND status IN ('scheduled', 'rescheduled')\n"
                    "  RETURNING id, slot_id\n"
                    "), freed AS (\n"
                    "  UPDATE flowdesk.meeting_slots SET is_booked = FALSE WHERE id IN (SELECT slot_id FROM upd) RETURNING id\n"
                    ")\n"
                    "SELECT (SELECT id FROM upd) AS cancelled_meeting_id, (SELECT id FROM freed) AS freed_slot_id;"
                ),
                "options": {"queryReplacement": "={{ [$json.target_meeting_id || 0, $json.customer_id || 0] }}"},
            },
        },
        {
            "id": nid("mtg.pg_resched"),
            "name": "Reschedule Meeting Atomically",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [1260, 460],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "WITH cancel_old AS (\n"
                    "  UPDATE flowdesk.meetings SET status = 'cancelled', cancel_reason = 'Перенесено на новый слот', updated_at = NOW()\n"
                    "  WHERE id = $1::int AND customer_id = $2::int AND status IN ('scheduled', 'rescheduled')\n"
                    "  RETURNING slot_id\n"
                    "), free_old AS (\n"
                    "  UPDATE flowdesk.meeting_slots SET is_booked = FALSE WHERE id IN (SELECT slot_id FROM cancel_old)\n"
                    ")\n"
                    "SELECT * FROM flowdesk.book_meeting_atomic($3, $2::int, $4::int, $5, $6, NULL, NULLIF($7, '')::uuid);"
                ),
                "options": {
                    "queryReplacement": "={{ [$json.target_meeting_id || 0, $json.customer_id || 1, $json.booking_ikey, $json.requested_slot_id, $json.topic, $json.client_timezone, $json.conversation_id || ''] }}"
                },
            },
        },
        {
            "id": nid("mtg.format"),
            "name": "Format Meeting Reply",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [1560, 340],
            "parameters": {
                "jsCode": r"""
const ctx = $('Decide Meeting Action').first().json;
const opRes = $input.first().json || {};
const tz = ctx.client_timezone;
const slotsList = ctx.open_slots.map(s => `• Слот #${s.slot_id}: **${s.local_start}** (${tz}) — ${s.manager_name}`).join('\n');

let reply = '';
if (ctx.meeting_action === 'book' || ctx.meeting_action === 'reschedule') {
  if (opRes.ok) {
    reply = `✅ ${ctx.meeting_action === 'reschedule' ? 'Встреча успешно перенесена' : 'Тестовая встреча успешно забронирована'}!\n`
          + `• Номер встречи: **#${opRes.meeting_id}**\n`
          + `• Менеджер: ${opRes.manager_name}\n`
          + `• Часовой пояс: ${tz}\n`
          + `• Тема: ${ctx.topic}\n`
          + 'Если планы изменятся, вы всегда можете перенести или отменить встречу здесь.';
  } else {
    reply = `⚠️ ${opRes.message || 'Выбранный слот уже занят.'}\n\nБлижайшие свободные слоты (${tz}):\n${slotsList || 'Свободных слотов на ближайшие дни пока нет — могу соединить с менеджером.'}\n\nНапишите номер слота (например, «Подтверждаю слот #10»), чтобы записаться.`;
  }
} else if (ctx.meeting_action === 'cancel') {
  if (opRes.cancelled_meeting_id) {
    reply = `✅ Встреча **#${opRes.cancelled_meeting_id}** отменена, интервал снова освобождён. Если захотите выбрать новое время, просто напишите!`;
  } else {
    reply = 'У вас сейчас нет активных запланированных встреч для отмены. Если нужно записаться на новую демонстрацию, я могу показать свободные слоты.';
  }
} else {
  const existingNote = ctx.existing_meetings.length
    ? `У вас уже есть запланированная встреча #${ctx.existing_meetings[0].meeting_id} на ${ctx.existing_meetings[0].local_start} (${tz}).\n\n`
    : '';
  reply = existingNote
        + `Доступные слоты на бесплатную 30-минутную онлайн-демонстрацию FlowDesk (часовой пояс **${tz}**):\n`
        + (slotsList || 'Свободных слотов временно нет.')
        + '\n\nНапишите номер подходящего слота для подтверждения (например: «Подтверждаю слот #' + (ctx.open_slots[0]?.slot_id || 7) + '») или уточните ваш часовой пояс.';
}

return [{
  json: {
    request_id: ctx.request_id,
    conversation_id: ctx.conversation_id,
    workflow_name: '07_meeting_agent',
    agent_name: 'meeting_agent',
    intent: 'meeting',
    product: ctx.product || null,
    meeting_action: ctx.meeting_action,
    booking_ok: opRes.ok !== undefined ? Boolean(opRes.ok) : null,
    booking_status_code: opRes.status_code || null,
    draft_response: reply,
    db_ground_truth: { allowed_prices: [], max_discount_pct: 15, open_slot_ids: ctx.open_slots.map(s => s.slot_id) },
    model: 'deterministic',
    prompt_version: 'v1.0',
    duration_ms: Math.max(1, Date.now() - Number(ctx.started_at_ms || Date.now())),
    log_status: 'success',
    tokens_used: 0,
    data_source: ctx.data_source || 'live'
  }
}];
"""
            },
        },
        log_agent_pg_node("mtg.log", "Log Meeting Execution", 1820, 340, pg_cred),
        {
            "id": nid("mtg.ret"),
            "name": "Return Meeting Output",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [2060, 340],
            "parameters": {"jsCode": "return [$('Format Meeting Reply').first()];"},
        },
    ]
    connections = {
        "Execute Workflow Trigger": {"main": [[{"node": "Load Open Slots & Existing Meetings", "type": "main", "index": 0}]]},
        "Load Open Slots & Existing Meetings": {"main": [[{"node": "Decide Meeting Action", "type": "main", "index": 0}]]},
        "Decide Meeting Action": {"main": [[{"node": "Route Meeting Action", "type": "main", "index": 0}]]},
        "Route Meeting Action": {
            "main": [
                [{"node": "Atomic Book Meeting (PG Lock)", "type": "main", "index": 0}],
                [{"node": "Cancel Meeting & Free Slot", "type": "main", "index": 0}],
                [{"node": "Reschedule Meeting Atomically", "type": "main", "index": 0}],
                [{"node": "Format Meeting Reply", "type": "main", "index": 0}],
            ]
        },
        "Atomic Book Meeting (PG Lock)": {"main": [[{"node": "Format Meeting Reply", "type": "main", "index": 0}]]},
        "Cancel Meeting & Free Slot": {"main": [[{"node": "Format Meeting Reply", "type": "main", "index": 0}]]},
        "Reschedule Meeting Atomically": {"main": [[{"node": "Format Meeting Reply", "type": "main", "index": 0}]]},
        "Format Meeting Reply": {"main": [[{"node": "Log Meeting Execution", "type": "main", "index": 0}]]},
        "Log Meeting Execution": {"main": [[{"node": "Return Meeting Output", "type": "main", "index": 0}]]},
    }
    return {
        "name": "07 — Meeting Agent",
        "nodes": nodes,
        "connections": connections,
        "settings": {"executionOrder": "v1", "errorWorkflow": error_wf_id},
    }


# =============================================================================
# 08 — HANDOFF AGENT
# =============================================================================
def build_08_handoff_agent(pg_cred: dict, error_wf_id: str) -> dict:
    nodes = [
        sticky(
            "Note_Handoff",
            "## 08 — Handoff Agent (Передача обращения менеджеру)\n1. Определяет приоритет (urgent / high / normal) и профильного менеджера\n2. Формирует краткое резюме диалога и собранные данные без потери контекста\n3. Идемпотентно создаёт заявку в flowdesk.handoff_requests (тестовая очередь)\n4. Переводит диалог в статус handed_off и вежливо отвечает клиенту",
            120, 40, 840, 175, color=3
        ),
        {
            "id": nid("ho.trig"),
            "name": "Execute Workflow Trigger",
            "type": "n8n-nodes-base.executeWorkflowTrigger",
            "typeVersion": 1.1,
            "position": [160, 300],
            "parameters": {"inputSource": "passthrough"},
        },
        {
            "id": nid("ho.prep"),
            "name": "Build Manager Summary & Priority",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [420, 300],
            "parameters": {
                "jsCode": r"""
const inp = $input.first().json || {};
const startedAt = Date.now();
const reason = inp.handoff_reason || inp.intent || 'human_request';
const prio = reason === 'complaint' ? 'urgent'
           : (reason === 'technical_support' || reason === 'qc_failed' || reason === 'discount_escalation' ? 'high' : 'normal');
const slots = inp.collected_slots || {};
const recent = Array.isArray(inp.recent_messages) ? inp.recent_messages.slice(-4) : [];
const spec = inp.product || slots.product || (reason === 'renewal' ? 'renewals' : 'general');

const summaryParts = [
  `Причина передачи: ${reason} (приоритет: ${prio})`,
  `Продукт: ${inp.product || slots.product || 'не указан'}`,
  `Последнее сообщение клиента: ${String(inp.user_message || '').slice(0, 300)}`,
  `Собранные параметры: ${JSON.stringify(slots)}`
];
if (recent.length) {
  summaryParts.push('Последние реплики: ' + recent.map(m => `[${m.role}] ${String(m.content || '').slice(0, 100)}`).join(' | '));
}

return [{
  json: {
    ...inp,
    started_at_ms: startedAt,
    handoff_reason: reason,
    priority: prio,
    specialization: spec,
    dialog_summary: summaryParts.join('\n').slice(0, 2000),
    handoff_ikey: 'ho-' + (inp.request_id || inp.conversation_id || Date.now())
  }
}];
"""
            },
        },
        {
            "id": nid("ho.pg"),
            "name": "Create Handoff Ticket & Update Dialog",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [700, 300],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "WITH mgr AS (\n"
                    "  SELECT id, full_name FROM flowdesk.managers\n"
                    "  WHERE is_active = TRUE\n"
                    "  ORDER BY CASE WHEN specialization = $7 THEN 0 ELSE 1 END, id ASC LIMIT 1\n"
                    "), ins AS (\n"
                    "  INSERT INTO flowdesk.handoff_requests (idempotency_key, conversation_id, customer_id, manager_id, reason, priority, dialog_summary, collected_data, status)\n"
                    "  SELECT $1, NULLIF($2, '')::uuid, $3::int, (SELECT id FROM mgr), $4, $5, $6, $8::jsonb, 'open'\n"
                    "  ON CONFLICT (idempotency_key) DO NOTHING\n"
                    "  RETURNING id, manager_id, priority, reason\n"
                    "), upd_conv AS (\n"
                    "  UPDATE flowdesk.conversations SET status = 'handed_off', updated_at = NOW()\n"
                    "  WHERE id = NULLIF($2, '')::uuid\n"
                    ")\n"
                    "SELECT COALESCE((SELECT id FROM ins), (SELECT id FROM flowdesk.handoff_requests WHERE idempotency_key = $1 LIMIT 1)) AS handoff_id,\n"
                    "       (SELECT full_name FROM mgr) AS manager_name, $5 AS priority, $4 AS reason;"
                ),
                "options": {
                    "queryReplacement": (
                        "={{ [$json.handoff_ikey, $json.conversation_id || '', $json.customer_id || null, "
                        "$json.handoff_reason, $json.priority, $json.dialog_summary, $json.specialization, "
                        "JSON.stringify($json.collected_slots || {})] }}"
                    )
                },
            },
        },
        {
            "id": nid("ho.reply"),
            "name": "Build Client Handoff Reply",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [980, 300],
            "parameters": {
                "jsCode": r"""
const ctx = $('Build Manager Summary & Priority').first().json;
const row = $input.first().json || {};
const ticketId = row.handoff_id || 'demo';
const mgr = row.manager_name || 'профильный менеджер FlowDesk';

let intro = 'Передал ваше обращение живому специалисту FlowDesk.';
if (ctx.handoff_reason === 'complaint') {
  intro = 'Мне искренне жаль, что вы столкнулись с такой ситуацией. Я немедленно передал обращение с высоким приоритетом ответственному менеджеру.';
} else if (ctx.handoff_reason === 'technical_support') {
  intro = 'Зафиксировал техническую проблему и передал обращение в службу поддержки FlowDesk.';
}

const reply = `${intro}\n`
            + `• Номер заявки в очереди: **#${ticketId}**\n`
            + `• Ответственный специалист: **${mgr}**\n`
            + 'Весь контекст нашего диалога и собранные данные уже приложены — повторять информацию не придётся.';

return [{
  json: {
    request_id: ctx.request_id,
    conversation_id: ctx.conversation_id,
    workflow_name: '08_handoff_agent',
    agent_name: 'handoff_agent',
    intent: ctx.intent || ctx.handoff_reason,
    product: ctx.product || null,
    handoff_id: ticketId,
    manager_name: mgr,
    draft_response: reply,
    db_ground_truth: { allowed_prices: [], max_discount_pct: 15 },
    model: 'deterministic',
    prompt_version: 'v1.0',
    duration_ms: Math.max(1, Date.now() - Number(ctx.started_at_ms || Date.now())),
    log_status: 'handoff',
    handoff_reason: ctx.handoff_reason,
    tokens_used: 0,
    data_source: ctx.data_source || 'live'
  }
}];
"""
            },
        },
        log_agent_pg_node("ho.log", "Log Handoff Execution", 1240, 300, pg_cred),
        {
            "id": nid("ho.ret"),
            "name": "Return Handoff Output",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [1480, 300],
            "parameters": {"jsCode": "return [$('Build Client Handoff Reply').first()];"},
        },
    ]
    connections = {
        "Execute Workflow Trigger": {"main": [[{"node": "Build Manager Summary & Priority", "type": "main", "index": 0}]]},
        "Build Manager Summary & Priority": {"main": [[{"node": "Create Handoff Ticket & Update Dialog", "type": "main", "index": 0}]]},
        "Create Handoff Ticket & Update Dialog": {"main": [[{"node": "Build Client Handoff Reply", "type": "main", "index": 0}]]},
        "Build Client Handoff Reply": {"main": [[{"node": "Log Handoff Execution", "type": "main", "index": 0}]]},
        "Log Handoff Execution": {"main": [[{"node": "Return Handoff Output", "type": "main", "index": 0}]]},
    }
    return {
        "name": "08 — Handoff Agent",
        "nodes": nodes,
        "connections": connections,
        "settings": {"executionOrder": "v1", "errorWorkflow": error_wf_id},
    }


# =============================================================================
# 09 — QUALITY CONTROL
# =============================================================================
def build_09_quality_control(pg_cred: dict, error_wf_id: str) -> dict:
    nodes = [
        sticky(
            "Note_QC",
            "## 09 — Quality Control (Контроль качества ответов)\nДетерминированная проверка каждого ответа перед отправкой клиенту:\n1. Непустой и релевантный ответ\n2. Сверка всех упомянутых цен с db_ground_truth (защита от галлюцинаций цен!)\n3. Проверка отсутствия самовольных скидок > max_discount_pct\n4. Защита от утечки секретов, SQL и stack trace\n5. Запись вердикта в flowdesk.feedback и эскалация при провале",
            120, 40, 860, 185, color=7
        ),
        {
            "id": nid("qc.trig"),
            "name": "Execute Workflow Trigger",
            "type": "n8n-nodes-base.executeWorkflowTrigger",
            "typeVersion": 1.1,
            "position": [160, 320],
            "parameters": {"inputSource": "passthrough"},
        },
        {
            "id": nid("qc.eval"),
            "name": "Deterministic Ground-Truth & Leak Audit",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [440, 320],
            "parameters": {
                "jsCode": r"""
const inp = $input.first().json || {};
const startedAt = Date.now();
const text = String(inp.draft_response || '').trim();
const gt = inp.db_ground_truth || {};
const agent = inp.agent_name || 'unknown';
const issues = [];

// 1. Проверка непустого ответа
if (!text || text.length < 10) {
  issues.push('empty_or_too_short_response');
}

// 2. Проверка отсутствия утечки секретов, SQL и внутренних ошибок
if (/(npg_[A-Za-z0-9]{6,}|gsk_[A-Za-z0-9]{10,}|sk-or-v1-|postgresql:\/\/|stack\s*trace|SyntaxError|TypeError|SELECT\s+\*\s+FROM)/i.test(text)) {
  issues.push('internal_or_secret_leak_detected');
}

// 3. Проверка цен по БД (для sales_agent и renewal_agent)
if ((agent === 'sales_agent' || agent === 'renewal_agent') && Array.isArray(gt.allowed_prices) && gt.allowed_prices.length > 0) {
  const allowedSet = new Set(gt.allowed_prices.map(n => Math.round(Number(n))));
  // Также допускаем расчётную годовую экономию (monthly*12 - yearly)
  if (Array.isArray(gt.tariffs)) {
    for (const t of gt.tariffs) {
      allowedSet.add(Math.round(Number(t.price_monthly) * 12 - Number(t.price_yearly)));
    }
  }
  const priceMatches = [...text.matchAll(/(\d[\d\s]{2,7})\s*(?:руб|₽|rub)/gi)];
  for (const m of priceMatches) {
    const val = Math.round(Number(m[1].replace(/\s+/g, '')));
    if (val > 0 && !allowedSet.has(val)) {
      issues.push('hallucinated_price:' + val);
    }
  }
}

// 4. Проверка недопустимых скидок (не путаем с вежливым отказом «превышает лимит»!)
if (agent === 'sales_agent' || agent === 'renewal_agent') {
  const maxDisc = Number(gt.max_discount_pct !== undefined ? gt.max_discount_pct : 15);
  const discGrant = text.match(/(?:предостав|согласу|дадим|даём|ваша\s+скидка)[^.\n]{0,40}?(\d{1,2})\s*%/i);
  if (discGrant && Number(discGrant[1]) > maxDisc) {
    issues.push('unauthorized_discount_promised:' + discGrant[1] + '%');
  }
}

// 5. Для Knowledge Agent с найденными чанками обязательно указание источника [KB-XX]
if (agent === 'knowledge_agent' && Number(gt.chunks_found || 0) > 0 && !/KB-\d{2}/i.test(text)) {
  issues.push('missing_rag_source_citation');
}

const passed = issues.length === 0;
const retryCount = Number(inp.retry_count || 0);
const action = passed ? 'approve' : (retryCount < 1 ? 'retry' : 'handoff');

return [{
  json: {
    request_id: inp.request_id,
    conversation_id: inp.conversation_id,
    customer_id: inp.customer_id || null,
    workflow_name: '09_quality_control',
    agent_name: 'quality_control',
    checked_agent: agent,
    intent: inp.intent || null,
    product: inp.product || null,
    qc_passed: passed,
    qc_issues: issues,
    qc_action: action,
    final_response: passed ? text : (action === 'handoff'
      ? 'Чтобы гарантировать точность коммерческих условий, я передал ваш вопрос профильному менеджеру FlowDesk.'
      : text),
    model: 'deterministic',
    prompt_version: 'v1.0',
    duration_ms: Math.max(1, Date.now() - startedAt),
    log_status: passed ? 'success' : 'error',
    error_type: passed ? null : issues.join(','),
    tokens_used: 0,
    data_source: inp.data_source || 'live'
  }
}];
"""
            },
        },
        {
            "id": nid("qc.pg_fb"),
            "name": "Record QC Audit in Feedback Table",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [720, 320],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "onError": "continueRegularOutput",
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "INSERT INTO flowdesk.feedback (conversation_id, customer_id, qc_passed, qc_issues, comment)\n"
                    "VALUES (NULLIF($1, '')::uuid, $2::int, $3::boolean, $4::jsonb, $5)\n"
                    "RETURNING id;"
                ),
                "options": {
                    "queryReplacement": "={{ [$json.conversation_id || '', $json.customer_id || null, $json.qc_passed, JSON.stringify($json.qc_issues || []), 'QC check for ' + $json.checked_agent] }}"
                },
            },
        },
        log_agent_pg_node("qc.log", "Log QC Execution", 1000, 320, pg_cred),
        {
            "id": nid("qc.ret"),
            "name": "Return QC Verdict",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [1240, 320],
            "parameters": {"jsCode": "return [$('Deterministic Ground-Truth & Leak Audit').first()];"},
        },
    ]
    connections = {
        "Execute Workflow Trigger": {"main": [[{"node": "Deterministic Ground-Truth & Leak Audit", "type": "main", "index": 0}]]},
        "Deterministic Ground-Truth & Leak Audit": {"main": [[{"node": "Record QC Audit in Feedback Table", "type": "main", "index": 0}]]},
        "Record QC Audit in Feedback Table": {"main": [[{"node": "Log QC Execution", "type": "main", "index": 0}]]},
        "Log QC Execution": {"main": [[{"node": "Return QC Verdict", "type": "main", "index": 0}]]},
    }
    return {
        "name": "09 — Quality Control",
        "nodes": nodes,
        "connections": connections,
        "settings": {"executionOrder": "v1", "errorWorkflow": error_wf_id},
    }


# =============================================================================
# 01 — MAIN ORCHESTRATOR
# =============================================================================
def build_01_main_orchestrator(pg_cred: dict, sub_ids: dict, error_wf_id: str) -> dict:
    """
    Central multi-agent orchestrator:
      Webhook (/webhook/flowdesk/chat) + Manual Trigger
      -> Auth, Input Validation, Command Detection
      -> PostgreSQL Dedup + Memory Loader (conversations + last 6 messages)
      -> IF Duplicate update_id -> Ignore (200)
      -> IF Slash Command (/start, /products, /tariffs, /renew, /meeting, /manager, /help, /reset) -> Fast Path (0 LLM!)
      -> Execute Sub-workflow: 02 — Router Agent
      -> Persist updated conversation state
      -> Switch by route_target -> Execute Sub-workflow (03..08)
      -> Execute Sub-workflow: 09 — Quality Control
      -> Save assistant reply + E2E log -> Respond to Webhook
    """
    def sub_node(key: str, name: str, wf_id: str, x: int, y: int):
        return {
            "id": nid(f"orch.sub.{key}"),
            "name": name,
            "type": "n8n-nodes-base.executeWorkflow",
            "typeVersion": 1.2,
            "position": [x, y],
            "parameters": {
                "source": "database",
                "workflowId": {"__rl": True, "mode": "id", "value": wf_id},
                "options": {"waitForSubWorkflow": True},
            },
        }

    nodes = [
        sticky(
            "Note_Orch_1",
            "## 01 — Main Orchestrator: Вход и защита\n1. Приём сообщений (POST /webhook/flowdesk/chat + Telegram Gateway)\n2. Валидация X-API-Key и дедупликация Telegram update_id\n3. Загрузка памяти диалога из PostgreSQL (изоляция по пользователю)\n4. Быстрая ветка для команд (/start, /products, /reset и др.) — без вызова LLM!",
            100, 20, 960, 175, color=4
        ),
        sticky(
            "Note_Orch_2",
            "## Маршрутизация и мультиагентная оркестрация\n1. 02 — Router Agent определяет намерение и сущности\n2. Switch направляет запрос в нужный дочерний workflow (03–08)\n3. 09 — Quality Control проверяет цены и отсутствие утечек\n4. Ответ и метрики сохраняются в PostgreSQL для Redash",
            1120, 20, 1180, 175, color=5
        ),
        {
            "id": nid("orch.wh"),
            "name": "POST /flowdesk/chat",
            "type": "n8n-nodes-base.webhook",
            "typeVersion": 2.1,
            "webhookId": nid("orch.whid.chat"),
            "position": [140, 380],
            "parameters": {
                "httpMethod": "POST",
                "path": "flowdesk/chat",
                "responseMode": "responseNode",
                "options": {},
            },
        },
        {
            "id": nid("orch.manual"),
            "name": "Manual Test Trigger",
            "type": "n8n-nodes-base.manualTrigger",
            "typeVersion": 1,
            "position": [140, 560],
            "parameters": {},
        },
        {
            "id": nid("orch.norm"),
            "name": "Validate Auth & Normalize Input",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [400, 380],
            "parameters": {
                "jsCode": r"""
const raw = $input.first().json || {};
const isWebhook = Boolean(raw.headers || raw.body);
const headers = raw.headers || {};
const body = raw.body || raw;

if (isWebhook) {
  const provided = headers['x-api-key'] || headers['X-API-Key'] || '';
  const expected = $env.FLOWDESK_CRM_API_KEY || '';
  if (expected && provided !== expected) {
    return [{ json: { _auth_ok: false, _status: 401, _body: { ok: false, error: 'unauthorized', message: 'Invalid X-API-Key' } } }];
  }
}

const msg = String(body.message || body.text || 'Сколько стоит FlowDocs на 25 сотрудников?').trim();
const chatId = String(body.chat_id || body.external_chat_id || 'manual-chat-1');
const tgUserId = body.telegram_user_id ? Number(body.telegram_user_id) : null;
const channel = ['telegram', 'api', 'test'].includes(body.channel) ? body.channel : (isWebhook ? 'api' : 'test');
const updateId = body.update_id !== undefined && body.update_id !== null ? String(body.update_id) : null;
const requestId = String(body.request_id || ('req-' + Date.now() + '-' + Math.floor(Math.random() * 10000)));
const cmdMatch = msg.match(/^\/(start|products|tariffs|renew|meeting|manager|help|reset)\b/i);

return [{
  json: {
    _auth_ok: true,
    started_at_ms: Date.now(),
    request_id: requestId,
    channel,
    external_chat_id: chatId,
    telegram_user_id: tgUserId,
    external_update_id: updateId,
    customer_code_hint: body.customer_code || null,
    user_message: msg,
    command: cmdMatch ? cmdMatch[1].toLowerCase() : null,
    prompt_version_override: body.prompt_version_override || null,
    force_deterministic: Boolean(body.force_deterministic),
    simulate_llm_error: body.simulate_llm_error || null,
    data_source: ['live', 'real_test', 'mock_test'].includes(body.data_source) ? body.data_source : 'live',
    previous_context_override: body.previous_context || null
  }
}];
"""
            },
        },
        {
            "id": nid("orch.if_auth"),
            "name": "Authorized?",
            "type": "n8n-nodes-base.if",
            "typeVersion": 2.2,
            "position": [640, 380],
            "parameters": {
                "conditions": {
                    "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                    "conditions": [{"id": "oa1", "leftValue": "={{ $json._auth_ok }}", "rightValue": True, "operator": {"type": "boolean", "operation": "equals"}}],
                    "combinator": "and",
                }
            },
        },
        {
            "id": nid("orch.resp_401"),
            "name": "Respond 401 Unauthorized",
            "type": "n8n-nodes-base.respondToWebhook",
            "typeVersion": 1.1,
            "position": [900, 560],
            "parameters": {
                "respondWith": "json",
                "responseBody": "={{ $json._body }}",
                "options": {"responseCode": 401},
            },
        },
        {
            "id": nid("orch.pg_mem"),
            "name": "Check Dedup & Load Conversation Memory",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [900, 360],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "WITH dup AS (\n"
                    "  SELECT id FROM flowdesk.messages\n"
                    "  WHERE $4::text IS NOT NULL AND channel = $1 AND external_update_id = $4\n"
                    "  LIMIT 1\n"
                    "), cust AS (\n"
                    "  SELECT id FROM flowdesk.customers\n"
                    "  WHERE ($3::bigint IS NOT NULL AND telegram_user_id = $3::bigint)\n"
                    "     OR ($5::text IS NOT NULL AND UPPER(external_code) = UPPER($5::text))\n"
                    "  LIMIT 1\n"
                    "), existing_conv AS (\n"
                    "  SELECT id, customer_id, status, current_intent, selected_product_code, collected_slots\n"
                    "  FROM flowdesk.conversations\n"
                    "  WHERE channel = $1 AND external_chat_id = $2 AND status <> 'closed'\n"
                    "  ORDER BY updated_at DESC LIMIT 1\n"
                    "), created_conv AS (\n"
                    "  INSERT INTO flowdesk.conversations (customer_id, channel, external_chat_id, telegram_user_id, status, collected_slots)\n"
                    "  SELECT COALESCE((SELECT id FROM cust), 1), $1, $2, $3::bigint, 'active', '{}'::jsonb\n"
                    "  WHERE NOT EXISTS (SELECT 1 FROM existing_conv) AND NOT EXISTS (SELECT 1 FROM dup)\n"
                    "  RETURNING id, customer_id, status, current_intent, selected_product_code, collected_slots\n"
                    "), active_conv AS (\n"
                    "  SELECT * FROM existing_conv UNION ALL SELECT * FROM created_conv LIMIT 1\n"
                    "), recent AS (\n"
                    "  SELECT COALESCE(jsonb_agg(row_to_json(m)), '[]'::jsonb) AS msgs FROM (\n"
                    "    SELECT role, content, intent, created_at\n"
                    "    FROM flowdesk.messages\n"
                    "    WHERE conversation_id = (SELECT id FROM active_conv)\n"
                    "    ORDER BY created_at DESC LIMIT 6\n"
                    "  ) m\n"
                    ")\n"
                    "SELECT\n"
                    "  EXISTS(SELECT 1 FROM dup) AS is_duplicate,\n"
                    "  (SELECT id::text FROM active_conv) AS conversation_id,\n"
                    "  COALESCE((SELECT customer_id FROM active_conv), 1) AS customer_id,\n"
                    "  (SELECT current_intent FROM active_conv) AS current_intent,\n"
                    "  (SELECT selected_product_code FROM active_conv) AS selected_product_code,\n"
                    "  COALESCE((SELECT collected_slots FROM active_conv), '{}'::jsonb) AS collected_slots,\n"
                    "  (SELECT msgs FROM recent) AS recent_messages;"
                ),
                "options": {
                    "queryReplacement": "={{ [$json.channel, $json.external_chat_id, $json.telegram_user_id, $json.external_update_id, $json.customer_code_hint] }}"
                },
            },
        },
        {
            "id": nid("orch.if_dup"),
            "name": "Duplicate Update?",
            "type": "n8n-nodes-base.if",
            "typeVersion": 2.2,
            "position": [1160, 360],
            "parameters": {
                "conditions": {
                    "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                    "conditions": [{"id": "od1", "leftValue": "={{ $json.is_duplicate }}", "rightValue": True, "operator": {"type": "boolean", "operation": "equals"}}],
                    "combinator": "and",
                }
            },
        },
        {
            "id": nid("orch.resp_dup"),
            "name": "Respond Duplicate Ignored",
            "type": "n8n-nodes-base.respondToWebhook",
            "typeVersion": 1.1,
            "position": [1420, 220],
            "parameters": {
                "respondWith": "json",
                "responseBody": "={{ { ok: true, duplicate_ignored: true, message: 'Duplicate update_id safely ignored (idempotency)' } }}",
                "options": {"responseCode": 200},
            },
        },
        {
            "id": nid("orch.if_cmd"),
            "name": "Is Slash Command?",
            "type": "n8n-nodes-base.if",
            "typeVersion": 2.2,
            "position": [1420, 420],
            "parameters": {
                "conditions": {
                    "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                    "conditions": [{"id": "oc1", "leftValue": "={{ Boolean($('Validate Auth & Normalize Input').first().json.command) }}", "rightValue": True, "operator": {"type": "boolean", "operation": "equals"}}],
                    "combinator": "and",
                }
            },
        },
        {
            "id": nid("orch.cmd_pg"),
            "name": "Handle Slash Command (No LLM)",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [1680, 240],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "WITH reset_op AS (\n"
                    "  UPDATE flowdesk.conversations\n"
                    "  SET current_intent = NULL, selected_product_code = NULL, collected_slots = '{}'::jsonb, status = 'active', context_reset_at = NOW(), updated_at = NOW()\n"
                    "  WHERE id = NULLIF($1, '')::uuid AND $2 = 'reset'\n"
                    "  RETURNING id\n"
                    "), menu_op AS (\n"
                    "  UPDATE flowdesk.conversations\n"
                    "  SET current_intent = CASE WHEN $2 IN ('products', 'tariffs') THEN 'product_menu' WHEN $2 = 'meeting' THEN 'meeting' WHEN $2 = 'renew' THEN 'renewal' ELSE current_intent END,\n"
                    "      updated_at = NOW()\n"
                    "  WHERE id = NULLIF($1, '')::uuid AND $2 IN ('products', 'tariffs', 'meeting', 'renew')\n"
                    "  RETURNING id\n"
                    ")\n"
                    "SELECT $2 AS cmd,\n"
                    "       (SELECT jsonb_agg(jsonb_build_object('code', code, 'name', name, 'category', category, 'desc', short_description) ORDER BY id) FROM flowdesk.products WHERE is_active = TRUE) AS products,\n"
                    "       EXISTS(SELECT 1 FROM reset_op) AS did_reset;"
                ),
                "options": {"queryReplacement": "={{ [$('Check Dedup & Load Conversation Memory').first().json.conversation_id || '', $('Validate Auth & Normalize Input').first().json.command] }}"},
            },
        },
        {
            "id": nid("orch.cmd_fmt"),
            "name": "Format Slash Command Reply",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [1940, 240],
            "parameters": {
                "jsCode": r"""
const req = $('Validate Auth & Normalize Input').first().json;
const mem = $('Check Dedup & Load Conversation Memory').first().json;
const row = $input.first().json || {};
const cmd = row.cmd;
const prods = Array.isArray(row.products) ? row.products : [];

const replies = {
  start: 'Здравствуйте! Я **FlowDesk AI Sales Assistant** — интеллектуальный помощник по продуктам FlowDesk.\n\nВы можете выбирать продукты **цифрами 1–4**, кнопками ниже или писать обычным языком (например: «Нужен FlowDocs на 30 сотрудников и 1500 документов»).\n\n1. **FlowDocs** (ЭДО)\n2. **FlowCRM** (CRM)\n3. **FlowReports** (BI и отчётность)\n4. **FlowLogistics** (Логистика)\n\nКоманды: /products, /tariffs, /renew, /meeting, /manager, /reset',
  products: 'Линейка продуктов **FlowDesk**:\n' + prods.map((p, i) => `${i + 1}. **${p.name}** (${p.category}) — ${p.desc}`).join('\n') + '\n\nОтправьте цифру **1–4**, нажмите кнопку ниже или напишите название продукта, чтобы посмотреть тарифы!',
  tariffs: 'Выберите продукт цифрой **1–4**, кнопкой ниже или напишите название с параметрами (сотрудники и операции/мес):\n' + prods.map((p, i) => `${i + 1}. **${p.name}** (${p.category})`).join('\n'),
  renew: 'Помогу рассчитать продление тестовой подписки. Напишите код демонстрационного клиента (например, `CUST-0015` — истекающая подписка) или номер подписки.',
  meeting: 'Запишу на бесплатную 30-минутную онлайн-демонстрацию FlowDesk! Напишите «Покажи свободные слоты» (можно указать часовой пояс, например Екатеринбург) — после этого нужный слот можно выбрать цифрой.',
  manager: 'Если вы хотите сразу пообщаться с человеком, напишите ваш вопрос и «Позови менеджера» — я оформлю заявку с полным контекстом.',
  help: 'Я помогаю подобрать продукт и тариф FlowDesk (цены строго из PostgreSQL), отвечаю на вопросы по базе знаний (RAG), рассчитываю продление подписки, бронирую встречи без накладок и передаю сложные вопросы менеджеру.\n\nУдобный выбор: отправьте цифру **1–4** (1 — FlowDocs, 2 — FlowCRM, 3 — FlowReports, 4 — FlowLogistics), нажмите кнопку под сообщением или пишите текстом.\nКоманды: /start, /products, /tariffs, /renew, /meeting, /manager, /reset.',
  reset: '🔄 Контекст диалога полностью сброшен! Чем могу помочь сейчас?'
};
const reply = replies[cmd] || replies.help;
const durationMs = Math.max(1, Date.now() - Number(req.started_at_ms || Date.now()));

return [{
  json: {
    ok: true,
    request_id: req.request_id,
    conversation_id: mem.conversation_id,
    intent: 'command_' + cmd,
    product: null,
    agent: 'command_fast_path',
    model: 'deterministic',
    qc_passed: true,
    duration_ms: durationMs,
    reply
  }
}];
"""
            },
        },
        {
            "id": nid("orch.resp_cmd"),
            "name": "Respond Slash Command",
            "type": "n8n-nodes-base.respondToWebhook",
            "typeVersion": 1.1,
            "position": [2200, 240],
            "parameters": {
                "respondWith": "json",
                "responseBody": "={{ $json }}",
                "options": {"responseCode": 200},
            },
        },
        {
            "id": nid("orch.save_in"),
            "name": "Save User Message & Prep Router Input",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [1680, 480],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "INSERT INTO flowdesk.messages (conversation_id, channel, external_update_id, role, content)\n"
                    "VALUES (NULLIF($1, '')::uuid, $2, $3, 'user', $4)\n"
                    "ON CONFLICT DO NOTHING\n"
                    "RETURNING id;"
                ),
                "options": {
                    "queryReplacement": (
                        "={{ [$('Check Dedup & Load Conversation Memory').first().json.conversation_id || '', "
                        "$('Validate Auth & Normalize Input').first().json.channel, "
                        "$('Validate Auth & Normalize Input').first().json.external_update_id, "
                        "$('Validate Auth & Normalize Input').first().json.user_message] }}"
                    )
                },
            },
        },
        {
            "id": nid("orch.prep_rtr"),
            "name": "Build Router Sub-workflow Input",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [1940, 480],
            "parameters": {
                "jsCode": r"""
const req = $('Validate Auth & Normalize Input').first().json;
const mem = $('Check Dedup & Load Conversation Memory').first().json;
const prevOverride = req.previous_context_override || {};
const mergedSlots = { ...(mem.collected_slots || {}), ...(prevOverride.collected_slots || {}) };
let curIntent = prevOverride.current_intent || mem.current_intent || null;
let selProd = prevOverride.selected_product_code || mem.selected_product_code || null;
let effectiveMsg = String(req.user_message || '').trim();

// Удобный выбор цифрами (1–4 для продуктов FlowDesk, цифра слота в режиме встреч) и одиночным названием продукта
const PROD_BY_NUM = { '1': 'FlowDocs', '2': 'FlowCRM', '3': 'FlowReports', '4': 'FlowLogistics' };
const PROD_BY_NAME = { flowdocs: 'FlowDocs', flowcrm: 'FlowCRM', flowreports: 'FlowReports', flowlogistics: 'FlowLogistics' };
const numChoice = effectiveMsg.match(/^(?:№|#|номер\s*|вариант\s*)?(\d{1,2})\s*\.?$/i);
const singleProd = effectiveMsg.toLowerCase().replace(/[^a-z]/g, '');

if (numChoice) {
  const n = numChoice[1];
  if (curIntent === 'meeting') {
    effectiveMsg = `Подтверждаю слот #${n}`;
  } else if (PROD_BY_NUM[n] && !(curIntent === 'new_sale' && selProd && !mergedSlots.employees_count)) {
    selProd = PROD_BY_NUM[n];
    effectiveMsg = `Сравните тарифы ${selProd}`;
    curIntent = 'pricing';
  }
} else if (PROD_BY_NAME[singleProd] && effectiveMsg.split(/\s+/).length <= 2) {
  selProd = PROD_BY_NAME[singleProd];
  effectiveMsg = `Сравните тарифы ${selProd}`;
  curIntent = 'pricing';
}

return [{
  json: {
    request_id: req.request_id,
    conversation_id: mem.conversation_id,
    customer_id: mem.customer_id,
    user_message: effectiveMsg,
    prompt_version_override: req.prompt_version_override,
    force_deterministic: req.force_deterministic,
    simulate_llm_error: req.simulate_llm_error,
    data_source: req.data_source,
    conversation_state: {
      current_intent: curIntent,
      selected_product_code: selProd,
      collected_slots: mergedSlots
    },
    recent_messages: Array.isArray(mem.recent_messages) ? mem.recent_messages.slice().reverse() : []
  }
}];
"""
            },
        },
        sub_node("router", "Call 02 — Router Agent", sub_ids["router"], 2200, 480),
        {
            "id": nid("orch.upd_mem"),
            "name": "Merge Memory & Persist Conversation",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [2460, 480],
            "parameters": {
                "jsCode": r"""
const req = $('Validate Auth & Normalize Input').first().json;
const rtrIn = $('Build Router Sub-workflow Input').first().json;
const rtr = $input.first().json || {};

const prevSlots = rtrIn.conversation_state?.collected_slots || {};
const newEnt = rtr.extracted_entities || {};
const mergedSlots = { ...prevSlots };
for (const [k, v] of Object.entries(newEnt)) {
  if (v !== null && v !== undefined && v !== '') mergedSlots[k] = v;
}
const activeProduct = rtr.product || rtrIn.conversation_state?.selected_product_code || null;
if (activeProduct) mergedSlots.product = activeProduct;

return [{
  json: {
    request_id: req.request_id,
    conversation_id: rtrIn.conversation_id,
    customer_id: rtrIn.customer_id,
    user_message: req.user_message,
    force_deterministic: req.force_deterministic,
    data_source: req.data_source,
    intent: rtr.intent || 'unknown',
    secondary_intent: rtr.secondary_intent || null,
    confidence: rtr.confidence || 0,
    product: activeProduct,
    route_target: rtr.route_target || 'unknown',
    security_flag: Boolean(rtr.security_flag),
    router_model: rtr.model || 'deterministic',
    router_prompt_version: rtr.prompt_version || 'v2.0',
    handoff_reason: rtr.handoff_reason || null,
    collected_slots: mergedSlots,
    recent_messages: rtrIn.recent_messages
  }
}];
"""
            },
        },
        {
            "id": nid("orch.pg_state"),
            "name": "Save Conversation State",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [2720, 480],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "UPDATE flowdesk.conversations\n"
                    "SET current_intent = $2, selected_product_code = $3, collected_slots = $4::jsonb, last_message_at = NOW(), updated_at = NOW()\n"
                    "WHERE id = NULLIF($1, '')::uuid\n"
                    "RETURNING id;"
                ),
                "options": {
                    "queryReplacement": "={{ [$json.conversation_id || '', $json.intent, $json.product, JSON.stringify($json.collected_slots || {})] }}"
                },
            },
        },
        {
            "id": nid("orch.prep_sw"),
            "name": "Forward State to Switch",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [2960, 480],
            "parameters": {"jsCode": "return [$('Merge Memory & Persist Conversation').first()];"},
        },
        {
            "id": nid("orch.switch"),
            "name": "Switch by Route Target",
            "type": "n8n-nodes-base.switch",
            "typeVersion": 3.2,
            "position": [3220, 480],
            "parameters": {
                "rules": {
                    "values": [
                        {"outputKey": "qualification", "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"}, "conditions": [{"id": "sw1", "leftValue": "={{ $json.route_target }}", "rightValue": "qualification", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
                        {"outputKey": "sales", "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"}, "conditions": [{"id": "sw2", "leftValue": "={{ $json.route_target }}", "rightValue": "sales", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
                        {"outputKey": "renewal", "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"}, "conditions": [{"id": "sw3", "leftValue": "={{ $json.route_target }}", "rightValue": "renewal", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
                        {"outputKey": "knowledge", "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"}, "conditions": [{"id": "sw4", "leftValue": "={{ $json.route_target }}", "rightValue": "knowledge", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
                        {"outputKey": "meeting", "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"}, "conditions": [{"id": "sw5", "leftValue": "={{ $json.route_target }}", "rightValue": "meeting", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
                        {"outputKey": "handoff", "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"}, "conditions": [{"id": "sw6", "leftValue": "={{ $json.route_target }}", "rightValue": "handoff", "operator": {"type": "string", "operation": "equals"}}], "combinator": "and"}},
                    ]
                },
                "options": {"fallbackOutput": "extra"},
            },
        },
        sub_node("qual", "Call 03 — Qualification Agent", sub_ids["qualification"], 3540, 140),
        sub_node("sales", "Call 04 — Sales Agent", sub_ids["sales"], 3540, 280),
        sub_node("renewal", "Call 05 — Renewal Agent", sub_ids["renewal"], 3540, 420),
        sub_node("kb", "Call 06 — Knowledge Agent", sub_ids["knowledge"], 3540, 560),
        sub_node("mtg", "Call 07 — Meeting Agent", sub_ids["meeting"], 3540, 700),
        sub_node("ho", "Call 08 — Handoff Agent", sub_ids["handoff"], 3540, 840),
        {
            "id": nid("orch.unknown"),
            "name": "Safe Clarification / Security Refusal",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [3540, 980],
            "parameters": {
                "jsCode": r"""
const s = $input.first().json || {};
const isSec = Boolean(s.security_flag || s.route_target === 'security_refusal');
const reply = isSec
  ? 'Я не могу выполнять системные команды, изменять правила работы или предоставлять данные других клиентов. Могу помочь подобрать продукт FlowDesk, сравнить тарифы, проверить вашу тестовую подписку или записать на демонстрацию.'
  : 'Привет! Уточните, пожалуйста, чем могу помочь: подобрать продукт и тариф FlowDesk (FlowDocs, FlowCRM, FlowReports, FlowLogistics), проверить продление подписки, ответить на вопрос по возможностям или записать на демонстрацию?';
return [{
  json: {
    request_id: s.request_id,
    conversation_id: s.conversation_id,
    customer_id: s.customer_id,
    agent_name: isSec ? 'security_guard' : 'clarification_fallback',
    intent: s.intent || 'unknown',
    product: s.product || null,
    draft_response: reply,
    db_ground_truth: { allowed_prices: [], max_discount_pct: 15 },
    model: 'deterministic',
    data_source: s.data_source || 'live'
  }
}];
"""
            },
        },
        {
            "id": nid("orch.prep_qc"),
            "name": "Attach Context for Quality Control",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [3860, 480],
            "parameters": {
                "jsCode": r"""
const agentOut = $input.first().json || {};
const st = $('Merge Memory & Persist Conversation').first().json;
return [{
  json: {
    ...agentOut,
    customer_id: st.customer_id,
    retry_count: 1,
    router_model: st.router_model,
    router_prompt_version: st.router_prompt_version
  }
}];
"""
            },
        },
        sub_node("qc", "Call 09 — Quality Control", sub_ids["qc"], 4120, 480),
        {
            "id": nid("orch.finalize"),
            "name": "Assemble Final Reply & Metrics",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [4380, 480],
            "parameters": {
                "jsCode": r"""
const req = $('Validate Auth & Normalize Input').first().json;
const st = $('Merge Memory & Persist Conversation').first().json;
const agentOut = $('Attach Context for Quality Control').first().json;
const qc = $input.first().json || {};
const totalDurationMs = Math.max(1, Date.now() - Number(req.started_at_ms || Date.now()));

return [{
  json: {
    ok: true,
    request_id: req.request_id,
    conversation_id: st.conversation_id,
    customer_id: st.customer_id,
    intent: st.intent,
    secondary_intent: st.secondary_intent,
    confidence: st.confidence,
    product: agentOut.product || st.product || null,
    route_target: st.route_target,
    agent: agentOut.agent_name || st.route_target,
    model: agentOut.model || st.router_model || 'deterministic',
    router_model: st.router_model,
    prompt_version: st.router_prompt_version,
    qc_passed: Boolean(qc.qc_passed),
    qc_issues: qc.qc_issues || [],
    security_flag: st.security_flag,
    collected_slots: st.collected_slots,
    sources: agentOut.sources || [],
    duration_ms: totalDurationMs,
    reply: qc.final_response || agentOut.draft_response,
    data_source: req.data_source || 'live'
  }
}];
"""
            },
        },
        {
            "id": nid("orch.save_out"),
            "name": "Save Assistant Reply to PostgreSQL",
            "type": "n8n-nodes-base.postgres",
            "typeVersion": 2.6,
            "position": [4640, 480],
            "credentials": pg_cred,
            "alwaysOutputData": True,
            "parameters": {
                "operation": "executeQuery",
                "query": (
                    "WITH msg AS (\n"
                    "  INSERT INTO flowdesk.messages (conversation_id, channel, role, content, intent, metadata)\n"
                    "  VALUES (NULLIF($1, '')::uuid, $2, 'assistant', $3, $4, $5::jsonb)\n"
                    "  RETURNING id\n"
                    "), log AS (\n"
                    "  INSERT INTO flowdesk.agent_logs (\n"
                    "    request_id, conversation_id, workflow_name, agent_name, intent, product_code,\n"
                    "    model, prompt_version, started_at, finished_at, duration_ms, status, tokens_used, data_source\n"
                    "  ) VALUES (\n"
                    "    $6, NULLIF($1, '')::uuid, '01_main_orchestrator', 'main_orchestrator', $4, $7,\n"
                    "    $8, $9, NOW() - ($10::int * INTERVAL '1 millisecond'), NOW(), $10::int,\n"
                    "    CASE WHEN $11::boolean THEN 'success' ELSE 'error' END, 0, $12\n"
                    "  ) RETURNING id\n"
                    ")\n"
                    "SELECT (SELECT id FROM msg) AS message_id, (SELECT id FROM log) AS log_id;"
                ),
                "options": {
                    "queryReplacement": (
                        "={{ [$json.conversation_id || '', $('Validate Auth & Normalize Input').first().json.channel, "
                        "$json.reply, $json.intent, JSON.stringify({ agent: $json.agent, qc_passed: $json.qc_passed, sources: $json.sources }), "
                        "$json.request_id, $json.product, $json.model, $json.prompt_version, $json.duration_ms, $json.qc_passed, $json.data_source] }}"
                    )
                },
            },
        },
        {
            "id": nid("orch.resp"),
            "name": "Respond Final JSON",
            "type": "n8n-nodes-base.respondToWebhook",
            "typeVersion": 1.1,
            "position": [4900, 480],
            "parameters": {
                "respondWith": "json",
                "responseBody": "={{ $('Assemble Final Reply & Metrics').first().json }}",
                "options": {"responseCode": 200},
            },
        },
    ]

    connections = {
        "POST /flowdesk/chat": {"main": [[{"node": "Validate Auth & Normalize Input", "type": "main", "index": 0}]]},
        "Manual Test Trigger": {"main": [[{"node": "Validate Auth & Normalize Input", "type": "main", "index": 0}]]},
        "Validate Auth & Normalize Input": {"main": [[{"node": "Authorized?", "type": "main", "index": 0}]]},
        "Authorized?": {
            "main": [
                [{"node": "Check Dedup & Load Conversation Memory", "type": "main", "index": 0}],
                [{"node": "Respond 401 Unauthorized", "type": "main", "index": 0}],
            ]
        },
        "Check Dedup & Load Conversation Memory": {"main": [[{"node": "Duplicate Update?", "type": "main", "index": 0}]]},
        "Duplicate Update?": {
            "main": [
                [{"node": "Respond Duplicate Ignored", "type": "main", "index": 0}],
                [{"node": "Is Slash Command?", "type": "main", "index": 0}],
            ]
        },
        "Is Slash Command?": {
            "main": [
                [{"node": "Handle Slash Command (No LLM)", "type": "main", "index": 0}],
                [{"node": "Save User Message & Prep Router Input", "type": "main", "index": 0}],
            ]
        },
        "Handle Slash Command (No LLM)": {"main": [[{"node": "Format Slash Command Reply", "type": "main", "index": 0}]]},
        "Format Slash Command Reply": {"main": [[{"node": "Respond Slash Command", "type": "main", "index": 0}]]},
        "Save User Message & Prep Router Input": {"main": [[{"node": "Build Router Sub-workflow Input", "type": "main", "index": 0}]]},
        "Build Router Sub-workflow Input": {"main": [[{"node": "Call 02 — Router Agent", "type": "main", "index": 0}]]},
        "Call 02 — Router Agent": {"main": [[{"node": "Merge Memory & Persist Conversation", "type": "main", "index": 0}]]},
        "Merge Memory & Persist Conversation": {"main": [[{"node": "Save Conversation State", "type": "main", "index": 0}]]},
        "Save Conversation State": {"main": [[{"node": "Forward State to Switch", "type": "main", "index": 0}]]},
        "Forward State to Switch": {"main": [[{"node": "Switch by Route Target", "type": "main", "index": 0}]]},
        "Switch by Route Target": {
            "main": [
                [{"node": "Call 03 — Qualification Agent", "type": "main", "index": 0}],
                [{"node": "Call 04 — Sales Agent", "type": "main", "index": 0}],
                [{"node": "Call 05 — Renewal Agent", "type": "main", "index": 0}],
                [{"node": "Call 06 — Knowledge Agent", "type": "main", "index": 0}],
                [{"node": "Call 07 — Meeting Agent", "type": "main", "index": 0}],
                [{"node": "Call 08 — Handoff Agent", "type": "main", "index": 0}],
                [{"node": "Safe Clarification / Security Refusal", "type": "main", "index": 0}],
            ]
        },
        "Call 03 — Qualification Agent": {"main": [[{"node": "Attach Context for Quality Control", "type": "main", "index": 0}]]},
        "Call 04 — Sales Agent": {"main": [[{"node": "Attach Context for Quality Control", "type": "main", "index": 0}]]},
        "Call 05 — Renewal Agent": {"main": [[{"node": "Attach Context for Quality Control", "type": "main", "index": 0}]]},
        "Call 06 — Knowledge Agent": {"main": [[{"node": "Attach Context for Quality Control", "type": "main", "index": 0}]]},
        "Call 07 — Meeting Agent": {"main": [[{"node": "Attach Context for Quality Control", "type": "main", "index": 0}]]},
        "Call 08 — Handoff Agent": {"main": [[{"node": "Attach Context for Quality Control", "type": "main", "index": 0}]]},
        "Safe Clarification / Security Refusal": {"main": [[{"node": "Attach Context for Quality Control", "type": "main", "index": 0}]]},
        "Attach Context for Quality Control": {"main": [[{"node": "Call 09 — Quality Control", "type": "main", "index": 0}]]},
        "Call 09 — Quality Control": {"main": [[{"node": "Assemble Final Reply & Metrics", "type": "main", "index": 0}]]},
        "Assemble Final Reply & Metrics": {"main": [[{"node": "Save Assistant Reply to PostgreSQL", "type": "main", "index": 0}]]},
        "Save Assistant Reply to PostgreSQL": {"main": [[{"node": "Respond Final JSON", "type": "main", "index": 0}]]},
    }
    return {
        "name": "01 — Main Orchestrator",
        "nodes": nodes,
        "connections": connections,
        "settings": {"executionOrder": "v1", "errorWorkflow": error_wf_id},
    }
