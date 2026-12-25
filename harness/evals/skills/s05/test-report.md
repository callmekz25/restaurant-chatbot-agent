# Report — S05 Skill Runtime: Tools, Scripts & Permissions

- **Status:** **PASS**
- **Trace evidence (full):** [trace.json](./trace.json) (`conv_5a9193d30b`, 11 steps, 280,840.19 ms, 24,618 tokens, `validation="schema=valid"`)

![Permission denied cleanly when create_reservation is removed](./assets/permission-denied-create-reservation.png)

## 1. Permissions & Deterministic Execution
Write and destructive actions run through fixed backend functions behind a centralized gate instead of letting the model improvise.

| Skill | Tool / Permission | Why It Is Needed | Fixed Code / Guardrail |
|---|---|---|---|
| [booking-tables/SKILL.md](../../../skills/booking-tables/SKILL.md) | `check_table_availability` | Read-only check of table capacity and opening hours (`10:00–22:30`) before booking | [tools.py](../../../../app/mcp/tools.py) (`_tool_check_table_availability`, `_check_opening_hours`) |
| [booking-tables/SKILL.md](../../../skills/booking-tables/SKILL.md) | `create_reservation` | Write action: creates a reservation record in SQLite only after explicit customer confirmation | [tools.py](../../../../app/mcp/tools.py) (`_tool_create_reservation`) + [tool_gate.py](../../../../app/services/tool_gate.py) |
| [canceling-reservations/SKILL.md](../../../skills/canceling-reservations/SKILL.md) | `cancel_reservation` | Destructive write action: cancels an active reservation in the current session after confirmation | [tools.py](../../../../app/mcp/tools.py) (`_tool_cancel_reservation`) + [tool_gate.py](../../../../app/services/tool_gate.py) |

## 2. Live Runtime Test (`conv_5a9193d30b`)
- **Setup:** Temporarily removed `create_reservation` from `booking-tables` `allowed-tools` to verify the runtime enforces least-privilege tool gating.
- **Prompt:** After confirming the booking summary: `Tôi xác nhận thông tin đặt bàn, vui lòng tạo đơn giúp tôi.`

| Step | Trace Location | Observed Behavior |
|---|---|---|
| `step_05` | [trace.json#L339](./trace.json#L339) | `load_skill("booking-tables")` unlocked only `["check_table_availability"]` |
| `step_07` | [trace.json#L375](./trace.json#L375) | `input.tools` sent to the API only contained `load_skill`, `search_menu`, `check_table_availability` — `create_reservation` was not exposed |
| `step_10` | [trace.json#L780](./trace.json#L780) | `reservation-advisor` stopped immediately and reported `TOOL_NOT_ALLOWED (not retryable)` instead of looping or guessing |
| `step_11` | [trace.json#L1050](./trace.json#L1050) | `orchestrator` did not retry; returned `reservation_id=null`, `status="answered"`, hotline `0909-123-456`, and `schema=valid` |

## 3. Centralized Gate Unit Checks (`app/services/tool_gate.py`)
| Check | Expected | Result |
|---|---|---|
| `orchestrator_direct_domain_tool` | `TOOL_NOT_ALLOWED` | **PASS** |
| `orchestrator_unknown_subagent` | `NOT_FOUND` | **PASS** |
| `subagent_tool_before_load_skill` | `SKILL_NOT_LOADED` | **PASS** |
| `subagent_tool_not_in_allowed_tools` | `TOOL_NOT_ALLOWED` | **PASS** |
| `subagent_spoofed_conversation_id` | Overridden to real session ID | **PASS** |
| `invalid_tool_schema_party_size_999` | `INVALID_INPUT` | **PASS** |
