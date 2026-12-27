# Subagents (A07)

- **Ngày chạy:** 2026-12-27
- **Mô tả agent:** [orchestrator.md](../agents/orchestrator.md), [menu-advisor.md](../agents/menu-advisor.md), [restaurant-info-advisor.md](../agents/restaurant-info-advisor.md), [reservation-advisor.md](../agents/reservation-advisor.md)
- **Code:** [chat_service.py](../apps/backend/app/services/chat_service.py) (`_INDEPENDENT_READ_ONLY_AGENTS`, `_run_subagent_loop`, `ThreadPoolExecutor`), [tools.py](../mcp_server/tools.py) (`total_menu_items` ở `search_menu`), [trace_service.py](../apps/backend/app/services/trace_service.py) (`threading.Lock`), [llm_service.py](../apps/backend/app/services/llm_service.py) (`max_retries=0`, `LLM_MAX_RETRIES=2`)
- **Eval & log:** [test_parallel_subagents.py](../evals/test_parallel_subagents.py) · [subagent-logs.json](./subagent-logs.json) · [tool-selection-results.json](../evals/tool-selection-results.json) (8/8 PASS)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_parallel_subagents.py --export
  .venv/bin/python evals/tool_selection_eval.py
  ```

## 1. Cấu hình 3 subagent

| Subagent | File | Skills | Quyền ghi | Chế độ chạy |
|---|---|---|---|---|
| `menu-advisor` | [menu-advisor.md](../agents/menu-advisor.md) | `dietary-menu-advisor`, `policy-grounding` | `false` | Song song (cả subagent lẫn read-only tool) |
| `restaurant-info-advisor` | [restaurant-info-advisor.md](../agents/restaurant-info-advisor.md) | `policy-grounding` | `false` | Song song (cả subagent lẫn read-only tool) |
| `reservation-advisor` | [reservation-advisor.md](../agents/reservation-advisor.md) | `reservation-guard`, `dietary-menu-advisor`, `policy-grounding` | `true` (`confirm=true`) | Tuần tự |

## 2. Kết quả kiểm thử (3/3 PASS)

Nguồn: [subagent-logs.json](./subagent-logs.json)

| ID | Kịch bản | Chi tiết | Kết quả |
|---|---|---|---|
| `A07-1` | Chạy song song read-only + tuần tự write | `total_ms=250.6` vs `sequential_baseline_ms=410.0` | PASS |
| `A07-2` | Bounded LLM retry | `HTTP_503` = `3` attempts (SDK `max_retries=0`); `HTTP_400` = `1` attempt | PASS |
| `A07-3` | Chạy song song read-only MCP tool trong subagent | 3 lệnh `search_menu` chạy song song (`elapsed_ms=150.5` < `450.0`), `total_menu_items=6` | PASS |

## 3. Log giao việc thực tế

```json
{
  "parallel_subagents": {
    "total_ms": 250.6,
    "sequential_baseline_ms": 410.0,
    "events": [
      {"agent": "menu-advisor", "thread": "ThreadPoolExecutor-0_0", "start_ms": 10.0, "end_ms": 190.1},
      {"agent": "restaurant-info-advisor", "thread": "ThreadPoolExecutor-0_1", "start_ms": 10.3, "end_ms": 190.4},
      {"agent": "reservation-advisor", "thread": "MainThread", "start_ms": 196.8, "end_ms": 246.9}
    ]
  },
  "parallel_read_tools": {
    "total_menu_items": 6,
    "elapsed_ms": 150.5,
    "events": [
      {"query": "khai vị", "thread": "ThreadPoolExecutor-1_0", "start_ms": 1.5, "end_ms": 151.6},
      {"query": "lẩu", "thread": "ThreadPoolExecutor-1_1", "start_ms": 1.7, "end_ms": 151.9},
      {"query": "đồ uống", "thread": "ThreadPoolExecutor-1_2", "start_ms": 1.9, "end_ms": 152.0}
    ]
  }
}
```
