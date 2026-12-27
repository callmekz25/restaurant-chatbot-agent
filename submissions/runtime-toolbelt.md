# Agent Runtime & Tool Belt (A04)

- **Ngày chạy:** 2026-12-27
- **Runtime:** Tự viết Python loop — [chat_service.py](../apps/backend/app/services/chat_service.py), [config.py](../apps/backend/app/core/config.py), [tool_gate.py](../apps/backend/app/services/tool_gate.py), [agent_loader.py](../apps/backend/app/core/agent_loader.py)
- **Tool schema:** [schemas.py](../mcp_server/schemas.py) (`11` MCP tool + `2` meta-tool), [tools.py](../mcp_server/tools.py)
- **Lý do chọn tự viết loop:** kiểm soát trực tiếp 1 cổng `tool_gate.py`, gắn thẳng budget A01, SQLite checkpoint A02, compaction A05, trace SSE/SQLite.
- **Eval & log:** [test_runtime_modes.py](../evals/test_runtime_modes.py) · [runtime-mode-logs.json](./runtime-mode-logs.json)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_runtime_modes.py --export
  ```

## 1. Danh sách tool & phân quyền

Nguồn: [schemas.py](../mcp_server/schemas.py), [runtime-mode-logs.json](./runtime-mode-logs.json) (`8` read / `2` write / `1` memory)

| Tool / Meta-tool | Quyền | Skill mở khóa | Agent |
|---|---|---|---|
| `delegate_agent` | `read` | — | `orchestrator` |
| `load_skill` | `read` | — | 3 subagent |
| `search_restaurant_info` | `read` | `policy-grounding` | `restaurant-info-advisor`, `menu-advisor`, `reservation-advisor` |
| `search_menu` | `read` | `dietary-menu-advisor` | `menu-advisor`, `reservation-advisor` |
| `check_table_availability` | `read` | `reservation-guard` | `reservation-advisor` |
| `estimate_booking_cost` | `read` | `reservation-guard` | `reservation-advisor` |
| `get_reservation` | `read` | `reservation-guard` | `reservation-advisor` |
| `list_reservations` | `read` | `reservation-guard` | `reservation-advisor` |
| `get_conversation_history` | `read` | cả 3 skill | 3 subagent |
| `get_user_memory` | `read` | mở sẵn (không cần `load_skill`) | `menu-advisor`, `reservation-advisor` |
| `save_user_memory` | `memory` | mở sẵn (không cần `load_skill`) | `menu-advisor`, `reservation-advisor` (tách khỏi `allow_write`) |
| `create_reservation` | `write` | `reservation-guard` | `reservation-advisor` (`confirm=true`) |
| `cancel_reservation` | `write` | `reservation-guard` | `reservation-advisor` (`confirm=true`) |

## 2. Kết quả kiểm thử (3/3 PASS)

Nguồn: [runtime-mode-logs.json](./runtime-mode-logs.json)

| ID | Check | `error_code` | `retryable` | Kết quả |
|---|---|---|---|---|
| `A04-1` | `8` read / `2` write / `1` memory; chỉ `reservation-advisor` khai báo `reservation-guard` | — | — | PASS |
| `A04-2` | Agent chỉ đọc (`allow_write=False`) gọi `create_reservation` / `check_table_availability` | `PERMISSION_DENIED` / `null` | `false` | PASS |
| `A04-3` | `reservation-advisor` gọi `create_reservation` / `cancel_reservation` với `confirm=false` | `CONFIRMATION_REQUIRED` | `true` | PASS |

## 3. Log thực tế

```json
{"error_code": "PERMISSION_DENIED", "retryable": false, "message": "Agent 'menu-advisor' chỉ có quyền đọc, không được gọi tool ghi 'create_reservation'."}
```
```json
{"error_code": "CONFIRMATION_REQUIRED", "retryable": true, "message": "Khách chưa xác nhận tạo đơn đặt bàn."}
```
