# Agent Loop, Limits, Retries & Budgets (A01, AG 02, O02)

- **Ngày chạy:** 2026-12-27
- **Code:** [chat_service.py](../apps/backend/app/services/chat_service.py), [config.py](../apps/backend/app/core/config.py), [llm_service.py](../apps/backend/app/services/llm_service.py), [tool_gate.py](../apps/backend/app/services/tool_gate.py), [trace_service.py](../apps/backend/app/services/trace_service.py), [.env.example](../.env.example)
- **Eval & log:** [test_loop_limits.py](../evals/test_loop_limits.py) · [loop-limit-logs.json](./loop-limit-logs.json) · [subagent-logs.json](./subagent-logs.json) (`HTTP_503` / `HTTP_400`) · [tool-eval-results.json](../evals/tool-eval-results.json) (`T-16` idempotency)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_loop_limits.py --export
  .venv/bin/python evals/test_parallel_subagents.py --export
  ```

## 1. Tất cả điểm dừng trong code (`A01`, `AG 02`)

Nguồn: [config.py](../apps/backend/app/core/config.py), [chat_service.py](../apps/backend/app/services/chat_service.py), [llm_service.py](../apps/backend/app/services/llm_service.py)

| Điểm dừng / Tham số env | Giá trị mặc định | `stop_reason` / `pause_reason` |
|---|---|---|
| Dừng tự nhiên | không còn `tool_calls` | `NO_TOOL_CALL` |
| `MAX_AGENT_TURNS` | `5` | `MAX_INVOCATIONS` |
| `MAX_SUBAGENT_TURNS` | `5` | `CHECKPOINT_PAUSED` (`MAX_SUBAGENT_TURNS`) |
| `AGENT_TOKEN_BUDGET_PER_RUN` | `80000` | `TOKEN_BUDGET_EXCEEDED` |
| `LLM_PRICE_PER_1M_INPUT_USD` / `OUTPUT_USD` | `0.27` / `1.10` | ước tính `$USD` hiển thị inline cạnh tok/time trên Trace UI (không chặn) |
| `AGENT_WALL_CLOCK_SEC` | `240.0` | `TIME_LIMIT_EXCEEDED` |
| `AGENT_MAX_SAME_ERROR_RETRIES` | `3` | `CHECKPOINT_PAUSED` (`NO_PROGRESS_DETECTED`) |
| Escalate người dùng (HITL) | `confirm=false` ở tool ghi | `CONFIRMATION_REQUIRED` (`ask`) |
| `LLM_MAX_RETRIES` (SDK `max_retries=0`) | `2` | `HTTP_*` / `LLM_REQUEST_ERROR` |
| `AGENT_KILL_SWITCH` | `false` | `SERVICE_PAUSED` (ngắt khẩn cấp, 0 gọi LLM) |

## 2. Phân loại lỗi & chống lặp tác dụng phụ (`O02`)

- **Lỗi tạm thời (retry có backoff):** HTTP `429`, `500`, `502`, `503`, `504`, `APITimeoutError`, `APIConnectionError` — retry tường minh trong `llm_service.py` (tối đa `LLM_MAX_RETRIES=2`, kiểm tra deadline còn lại; OpenAI SDK đặt `max_retries=0` để tránh retry ngầm vượt wall-clock).
- **Lỗi vĩnh viễn (fail-fast):** HTTP `4xx` khác `429` và lỗi quyền `TOOL_NOT_ALLOWED` / `PERMISSION_DENIED` (`retryable=false`).
- **Chống lặp tác dụng phụ:** `create_reservation` và `cancel_reservation` hỗ trợ `idempotency_key` lưu trong bảng SQLite `idempotency_keys` (`T-16`).
- **Khi hết ngân sách:** trả thông điệp `STOP_REASON_MESSAGES` rõ ràng kèm `stop_reason` và lưu checkpoint `CHECKPOINT_PAUSED` (nếu đã tạo plan).

## 2. Kết quả kiểm thử (6/6 PASS)

Nguồn: [loop-limit-logs.json](./loop-limit-logs.json)

| ID | `stop_reason` | `error_code` / `pause_reason` | Số lượt / token / thời gian | Kết quả |
|---|---|---|---|---|
| `A01-1` | `MAX_INVOCATIONS` | `MAX_INVOCATIONS` | `5` calls, `600` tok | PASS |
| `A01-2` | `CHECKPOINT_PAUSED` | `MAX_SUBAGENT_TURNS` | `5` calls, `480` tok | PASS |
| `A01-3` | `TOKEN_BUDGET_EXCEEDED` | `TOKEN_BUDGET_EXCEEDED` | `1300 / 1000` tok (`2` calls) | PASS |
| `A01-4` | `TIME_LIMIT_EXCEEDED` | `TIME_LIMIT_EXCEEDED` | `210.15 ms / 0.15 s` (`1` call) | PASS |
| `A01-5` | `CHECKPOINT_PAUSED` | `NO_PROGRESS_DETECTED` | `3` calls | PASS |
| `A01-6` | `HTTP_500`, `TOKEN_LIMIT`, `EMPTY_RESPONSE` | tương ứng | — | PASS |

## 3. Log thực tế

```json
{"stop_reason": "TOKEN_BUDGET_EXCEEDED", "error_code": "TOKEN_BUDGET_EXCEEDED", "token_budget": 1000, "total_tokens": 1300, "llm_calls": 2}
```
```json
{"stop_reason": "TIME_LIMIT_EXCEEDED", "error_code": "TIME_LIMIT_EXCEEDED", "wall_clock_limit_sec": 0.15, "duration_ms": 210.15, "llm_calls": 1}
```
```json
{"stop_reason": "CHECKPOINT_PAUSED", "pause_reason": "NO_PROGRESS_DETECTED", "subagent_llm_calls": 3}
```
