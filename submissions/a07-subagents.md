# Subagents (A07)

- **Ngày chạy:** 2026-12-27
- **Mô tả agent:** [orchestrator.md](../agents/orchestrator.md), [menu-advisor.md](../agents/menu-advisor.md), [restaurant-info-advisor.md](../agents/restaurant-info-advisor.md), [reservation-advisor.md](../agents/reservation-advisor.md)
- **Code:** [chat_service.py](../apps/backend/app/services/chat_service.py) (`_INDEPENDENT_READ_ONLY_AGENTS`, `ThreadPoolExecutor`), [trace_service.py](../apps/backend/app/services/trace_service.py) (`threading.Lock`), [llm_service.py](../apps/backend/app/services/llm_service.py) (`max_retries=0`, `LLM_MAX_RETRIES=2`)
- **Eval & log:** [test_a07_parallel_subagents.py](../evals/test_a07_parallel_subagents.py) · [a07-subagent-logs.json](./a07-subagent-logs.json) · [tool-selection-results.json](../evals/tool-selection-results.json) (8/8 PASS)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_a07_parallel_subagents.py --export
  .venv/bin/python evals/tool_selection_eval.py
  ```

## 1. Cấu hình 3 subagent

| Subagent | File | Skills | Quyền ghi | Chế độ chạy |
|---|---|---|---|---|
| `menu-advisor` | [menu-advisor.md](../agents/menu-advisor.md) | `dietary-menu-advisor`, `policy-grounding` | `false` | Song song |
| `restaurant-info-advisor` | [restaurant-info-advisor.md](../agents/restaurant-info-advisor.md) | `policy-grounding` | `false` | Song song |
| `reservation-advisor` | [reservation-advisor.md](../agents/reservation-advisor.md) | `reservation-guard`, `dietary-menu-advisor`, `policy-grounding` | `execute` + `confirm=true` | Tuần tự |

## 2. Kết quả kiểm thử (2/2 PASS)

Nguồn: [a07-subagent-logs.json](./a07-subagent-logs.json)

| ID | Kịch bản | Chi tiết | Kết quả |
|---|---|---|---|
| `A07-1` | Chạy song song read-only + tuần tự write | `total_ms=248.1` vs `sequential_baseline_ms=410.0` | PASS |
| `A07-2` | Bounded LLM retry | `HTTP_503` = `3` attempts (SDK `max_retries=0`); `HTTP_400` = `1` attempt | PASS |

## 3. Log giao việc thực tế

```json
{
  "events": [
    {"agent": "menu-advisor", "thread": "ThreadPoolExecutor-0_0", "start_ms": 6.5, "end_ms": 186.7},
    {"agent": "restaurant-info-advisor", "thread": "ThreadPoolExecutor-0_1", "start_ms": 6.8, "end_ms": 187.0},
    {"agent": "reservation-advisor", "thread": "MainThread", "start_ms": 193.4, "end_ms": 243.5}
  ]
}
```
