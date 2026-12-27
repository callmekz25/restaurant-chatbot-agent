# Agent Loop & Limits (A01)

- **Ngày chạy:** 2026-12-27
- **Code:** [chat_service.py](../apps/backend/app/services/chat_service.py), [config.py](../apps/backend/app/core/config.py), [llm_service.py](../apps/backend/app/services/llm_service.py), [trace_service.py](../apps/backend/app/services/trace_service.py), [.env.example](../.env.example)
- **Eval & log:** [test_a01_loop_limits.py](../evals/test_a01_loop_limits.py) · [a01-loop-limit-logs.json](./a01-loop-limit-logs.json)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_a01_loop_limits.py --export
  ```

## 1. Cấu hình giới hạn

Nguồn: [config.py](../apps/backend/app/core/config.py), [chat_service.py](../apps/backend/app/services/chat_service.py), [llm_service.py](../apps/backend/app/services/llm_service.py)

| Tham số / Env | Giá trị mặc định | `stop_reason` / `pause_reason` |
|---|---|---|
| `MAX_AGENT_TURNS` | `5` | `MAX_INVOCATIONS` |
| `MAX_SUBAGENT_TURNS` | `5` | `CHECKPOINT_PAUSED` (`MAX_SUBAGENT_TURNS`) |
| `AGENT_TOKEN_BUDGET_PER_RUN` | `80000` | `TOKEN_BUDGET_EXCEEDED` |
| `AGENT_WALL_CLOCK_SEC` | `240.0` | `TIME_LIMIT_EXCEEDED` |
| `AGENT_MAX_SAME_ERROR_RETRIES` | `3` | `CHECKPOINT_PAUSED` (`NO_PROGRESS_DETECTED`) |
| `LLM_MAX_RETRIES` (SDK `max_retries=0`) | `2` | `HTTP_*` / `LLM_REQUEST_ERROR` |

## 2. Kết quả kiểm thử (6/6 PASS)

Nguồn: [a01-loop-limit-logs.json](./a01-loop-limit-logs.json)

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
