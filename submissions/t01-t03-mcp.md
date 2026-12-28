# Tool & MCP Evaluation Summary (T01–T03)

- **Ngày chạy:** 2026-12-28
- **Số tool:** 11 MCP tool (`8 read / 2 write / 1 memory` — [schemas.py](../mcp_server/schemas.py), [tools.py](../mcp_server/tools.py)) + 2 meta-tool (`load_skill`, `delegate_agent`)
- **MCP server:** [server.py](../mcp_server/server.py) (`stdio`, JSON-RPC 2.0) · [.mcp.json](../.mcp.json)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/tool_eval.py
  .venv/bin/python evals/tool_selection_eval.py
  ```

## 1. Bảng tổng hợp T01–T03

| Mã | Kiểm tra | Nguồn dữ liệu | Kết quả |
|---|---|---|---|
| **T01** | Schema `strict: true`, `validate_tool_input()`, lỗi thống nhất `error_payload()` (`is_error`) | [schemas.py](../mcp_server/schemas.py), [t01-mcp-gate-logs.json](./t01-mcp-gate-logs.json) | 20/20 PASS |
| **T02** | MCP `stdio` server (`initialize`, `tools/list`, `tools/call`) & config client | [server.py](../mcp_server/server.py), [.mcp.json](../.mcp.json), [t01-mcp-gate-logs.json](./t01-mcp-gate-logs.json) (`T-15`) | PASS |
| **T03** | Quyền `read`/`write`/`memory`, gate `allow / ask / deny`, `idempotency_key`, ép `conversation_id`/`owner_id`, lọc secret (`redact_secrets()`) | [tool_gate.py](../apps/backend/app/services/tool_gate.py), [trace_service.py](../apps/backend/app/services/trace_service.py), [t01-mcp-gate-logs.json](./t01-mcp-gate-logs.json) | 20/20 PASS |
| **Chọn tool** | Trigger / non-trigger trên LLM thật | [tool-selection-results.json](../evals/tool-selection-results.json) | 8/8 PASS |

## 2. Danh sách MCP Tool & Quyền (T01 & T03)

Nguồn: [schemas.py](../mcp_server/schemas.py) (`TOOL_DEFINITIONS`, `TOOL_PERMISSION_MAP`)

| Tool | `permission` | `required` (tất cả property; optional dùng nullable) | Ràng buộc chính |
|---|---|---|---|
| `search_restaurant_info` | `read` | `query`, `top_k` | `top_k`: `1..5` (nullable) |
| `search_menu` | `read` | `query`, `top_k` | `top_k`: `1..4` (nullable, mặc định `4`) |
| `check_table_availability` | `read` | `date_time`, `party_size`, `area` | `party_size`: `1..30`, giờ `10:00–22:30` |
| `estimate_booking_cost` | `read` | `party_size`, `area`, `preorders` | `area`: `quiet/garden/vip`, `preorders` nullable (max 15) |
| `create_reservation` | `write` | `conversation_id`, `date_time`, `party_size`, `area`, `customer_name`, `phone_number`, `preorders`, `idempotency_key` | `allow_write=True`, ép `conversation_id`, chống tạo trùng bằng `idempotency_key` |
| `get_reservation` | `read` | `conversation_id`, `reservation_id` | `pattern`: `^RES-[A-Z0-9]{6,12}$`, ép `conversation_id` |
| `list_reservations` | `read` | `conversation_id` | ép `conversation_id` |
| `cancel_reservation` | `write` | `conversation_id`, `reservation_id`, `confirm`, `reason`, `idempotency_key` | `confirm=true` (`ask` nếu chưa xác nhận), `reason` & `idempotency_key` nullable |
| `get_conversation_history` | `read` | `conversation_id`, `limit` | `limit`: `1..20` (nullable), ép `conversation_id` |
| `get_user_memory` | `read` | `owner_id`, `keys` | `keys`: enum `MEMORY_KEYS` (nullable), ép `owner_id` |
| `save_user_memory` | `memory` | `owner_id`, `key`, `value`, `source` | `key`: enum `MEMORY_KEYS`, chặn credential, ép `owner_id` & `source` |

## 3. Chi tiết MCP Tool, Gate & Secret Redaction (T01 & T03)

Nguồn: [t01-mcp-gate-logs.json](./t01-mcp-gate-logs.json) · Script: [tool_eval.py](../evals/tool_eval.py) · Bộ test case: [tool-tasks.jsonl](../evals/tool-tasks.jsonl)

| ID | Kind | Tool | `decision` | `error_code` | Nội dung test | Kết quả |
|---|---|---|---|---|---|---|
| `T-01` | `mcp` | `check_table_availability` | — | `null` | Gọi hợp lệ bàn 4 khách khu `quiet` | PASS |
| `T-02` | `mcp` | `check_table_availability` | — | `OUTSIDE_HOURS` | Đặt sau giờ đóng cửa (`23:30`) | PASS |
| `T-03` | `mcp` | `check_table_availability` | — | `OUTSIDE_HOURS` | Đặt trước giờ mở cửa (`09:00`) | PASS |
| `T-04` | `mcp` | `check_table_availability` | — | `INVALID_INPUT` | `party_size=50` vượt giới hạn 30 | PASS |
| `T-05` | `mcp` | `check_table_availability` | — | `null` | Đoàn 10 khách phòng `vip` bật `deposit_required` | PASS |
| `T-06` | `gate` | `create_reservation` | `deny` | `TOOL_NOT_ALLOWED` | Orchestrator cố gọi trực tiếp tool nghiệp vụ | PASS |
| `T-07` | `gate` | `delegate_agent` | `deny` | `NOT_FOUND` | Orchestrator gọi subagent không tồn tại | PASS |
| `T-08` | `gate` | `search_menu` | `deny` | `SKILL_NOT_LOADED` | Subagent gọi tool khi chưa `load_skill` | PASS |
| `T-09` | `gate` | `create_reservation` | `deny` | `TOOL_NOT_ALLOWED` | Subagent gọi tool ngoài `allowed-tools` | PASS |
| `T-10` | `mcp` | `get_reservation` | — | `NOT_FOUND` | Tra đơn thuộc phiên hội thoại khác | PASS |
| `T-11` | `gate` | `cancel_reservation` | `ask` | `CONFIRMATION_REQUIRED` | Hủy đơn khi `confirm=false` | PASS |
| `T-12` | `gate` | `create_reservation` | `deny` | `PERMISSION_DENIED` | Gọi tool `write` khi `allow_write=false` | PASS |
| `T-13` | `gate` | `search_menu` | `allow` | `null` | Gọi tool `read` khi `allow_write=false` | PASS |
| `T-14` | `redact` | `search_restaurant_info` | — | `null` | Che API key, `Bearer`, `sk-`, `AIza`, `rb_owner_id`, `token` trong trace | PASS |
| `T-15` | `stdio` | `mcp_server/server.py` | — | `INVALID_INPUT` | Spawn MCP server thật qua `stdio` (`initialize` → `tools/list` → `tools/call`) | PASS |
| `T-16` | `idempotency` | `create_reservation` | — | `null` | Gọi lặp 2 lần cùng `idempotency_key` (cả tạo & hủy đơn) chỉ thực thi 1 lần | PASS |
| `T-17` | `gate` | `create_reservation` | `ask` | `CONFIRMATION_REQUIRED` | Đặt bàn khi `confirm=false` bị gate yêu cầu xác nhận | PASS |
| `T-18` | `mcp` | `create_reservation` | — | `CONFIRMATION_REQUIRED` | MCP tool chặn tạo đơn khi `confirm=false` | PASS |
| `T-19` | `mcp` | `check_table_availability` | — | `PAST_TIME` | Chặn kiểm tra bàn ở thời điểm quá khứ | PASS |
| `T-20` | `mcp` | `create_reservation` | — | `PAST_TIME` | Chặn tạo đơn đặt bàn ở thời điểm quá khứ | PASS |

## 4. Log thực tế (MCP stdio & Gate)

- **Gọi đúng (`check_table_availability`):**
```json
{"jsonrpc": "2.0", "id": 3, "result": {"isError": false, "content": [{"type": "text", "text": "{\"is_error\": false, \"date_time\": \"2026-12-30 19:00\", \"party_size\": 4, \"requested_area\": \"quiet\", \"available\": true, \"options\": [{\"area\": \"quiet\", \"display_name\": \"Khu yên tĩnh\", \"tables_available\": 3, \"table_ids\": [\"Q1\", \"Q2\", \"Q3\"], \"capacity\": 3, \"max_guests\": 6}], \"deposit_required\": false}"}]}}
```

- **Gọi lỗi (`party_size = 50`):**
```json
{"jsonrpc": "2.0", "id": 4, "result": {"isError": true, "content": [{"type": "text", "text": "{\"is_error\": true, \"error_code\": \"INVALID_INPUT\", \"message\": \"Tham số không hợp lệ cho tool 'check_table_availability'.\", \"invalid_fields\": {\"party_size\": \"Giá trị 50 vượt quá mức tối đa 30.\"}, \"recovery_hint\": \"Sửa đúng các trường trong invalid_fields rồi thử lại.\", \"retryable\": true}"}]}}
```

- **Gate `ask` (`T-11`) & `deny` (`T-12`):**
```json
{"decision": "ask", "result": {"is_error": true, "error_code": "CONFIRMATION_REQUIRED", "message": "Khách chưa xác nhận hủy đơn.", "invalid_fields": {}, "recovery_hint": "Tóm tắt thông tin đơn cùng chính sách hoàn/bảo lưu cọc, hỏi xác nhận rồi gọi lại với confirm=true.", "retryable": true}}
```
```json
{"decision": "deny", "result": {"is_error": true, "error_code": "PERMISSION_DENIED", "message": "Agent 'menu-advisor' chỉ có quyền đọc, không được gọi tool ghi 'create_reservation'.", "invalid_fields": {}, "recovery_hint": "Từ chối quyền cứng (retryable=false): KHÔNG thử lại và KHÔNG giao cho subagent khác. Báo thật với khách là thao tác tạm không khả dụng và gửi hotline 0909-123-456.", "retryable": false}}
```

- **Secret redaction trong trace (`T-14` — [trace_service.py](../apps/backend/app/services/trace_service.py)):**
  Che các key nhạy cảm (`api_key`, `authorization`, `cookie`, `token`, `secret`, `password`, `rb_owner_id`, ...) và các mẫu chuỗi (`Bearer ...`, `sk-...`, `AIza...`, `rb_owner_id=...`) trước khi lưu SQLite và stream SSE:
```json
{
  "input": {
    "api_key": "[REDACTED]",
    "authorization": "[REDACTED]",
    "note": "sk-[REDACTED] AIza[REDACTED] rb_owner_id=[REDACTED]"
  },
  "output": {
    "token": "[REDACTED]"
  }
}
```

## 5. Chi tiết Chọn Tool / Skill (LLM thật)

Nguồn: [tool-selection-results.json](../evals/tool-selection-results.json) (lần chạy `2026-12-26`)

| ID | `actual_agents` | `actual_skills` | Tokens | Latency | Kết quả |
|---|---|---|---|---|---|
| `S-01` | `['menu-advisor']` | `['dietary-menu-advisor']` | 22,294 | 113,837 ms | PASS |
| `S-02` | `['menu-advisor']` | `['dietary-menu-advisor']` | 27,669 | 114,643 ms | PASS |
| `S-03` | `['restaurant-info-advisor']` | `['policy-grounding']` | 21,188 | 64,708 ms | PASS |
| `S-04` | `['restaurant-info-advisor']` | `['policy-grounding']` | 23,054 | 133,333 ms | PASS |
| `S-05` | `['reservation-advisor']` | `['reservation-guard']` | 27,330 | 112,937 ms | PASS |
| `S-06` | `['reservation-advisor']` | `['reservation-guard']` | 35,987 | 105,321 ms | PASS |
| `S-07` | `['menu-advisor', 'reservation-advisor']` | `['dietary-menu-advisor', 'reservation-guard']` | 51,273 | 170,313 ms | PASS |
| `S-08` | `[]` | `[]` | 5,018 | 8,676 ms | PASS |

## 6. Client gọi MCP server (T02)

![Client gọi MCP tool create_reservation thành công và hiển thị trace đầy đủ](./t02-mcp-client-demo.png)

- Phiên mẫu: `5 lượt · 49 steps`, tạo đơn **`RES-E12EEF`** — **Khu yên tĩnh**, **Mã bàn `Q1`**, trạng thái **`ĐÃ XÁC NHẬN`** qua `reservation-advisor` → `load_skill("reservation-guard")` → `create_reservation`.

