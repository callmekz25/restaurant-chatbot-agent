# Subagents, Delegation & Orchestration (A07, M01, M02, O01, AG 13, AG 14)

- **Ngày chạy:** 2026-12-27
- **Mô tả agent:** [orchestrator.md](../agents/orchestrator.md), [menu-advisor.md](../agents/menu-advisor.md), [restaurant-info-advisor.md](../agents/restaurant-info-advisor.md), [reservation-advisor.md](../agents/reservation-advisor.md)
- **Code:** [chat_service.py](../apps/backend/app/services/chat_service.py) (`_INDEPENDENT_READ_ONLY_AGENTS`, `_run_subagent_loop`, `ThreadPoolExecutor`), [tools.py](../mcp_server/tools.py) (`total_menu_items` ở `search_menu`), [trace_service.py](../apps/backend/app/services/trace_service.py) (`threading.Lock`), [llm_service.py](../apps/backend/app/services/llm_service.py) (`max_retries=0`, `LLM_MAX_RETRIES=2`)
- **Eval & log:** [test_parallel_subagents.py](../evals/test_parallel_subagents.py) · [subagent-logs.json](./subagent-logs.json) · [multi_vs_single_eval.py](../evals/multi_vs_single_eval.py) · [multi-vs-single-logs.json](./multi-vs-single-logs.json) · [tool-selection-results.json](../evals/tool-selection-results.json) (8/8 PASS)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_parallel_subagents.py --export
  .venv/bin/python evals/multi_vs_single_eval.py --export
  .venv/bin/python evals/tool_selection_eval.py
  ```

## 1. Chọn topology & hệ số token dự kiến (`AG 13`, `O01`)

- **Topology đã chọn:** **`supervisor` (orchestrator → 3 subagent)** với giới hạn cứng 3 worker (`menu-advisor`, `restaurant-info-advisor`, `reservation-advisor`).
- **So sánh ngắn:**
  - `single agent`: rẻ token nhất (~`1x`), nhưng phải dồn toàn bộ rule + schema 11 tool vào 1 context, khó tách cứng quyền đọc/ghi và khó chạy song song.
  - `hierarchical`: dư tầng quản lý vì chỉ có 3 miền nghiệp vụ nhỏ.
  - `handoffs`: khó tổng hợp gọn khi khách hỏi gộp nhiều ý trong cùng một lượt.
  - `supervisor`: tách quyền đọc/ghi rõ ràng, chạy song song được tác vụ chỉ đọc và giữ một điểm tổng hợp duy nhất.
- **Hệ số token thực đo (`multi / single`):** **`2.40x`** trên 4 task đại diện (`101,220` vs `42,160` tokens, Model `deepseek-v4.1-flash-1214`). Riêng ca từ chối trực tiếp (`prompt_injection`) chỉ `1.03x` và nhanh hơn (`8.9s` vs `10.3s`); các ca gọi tool dao động `2.18x–2.76x` đổi lấy cô lập context và phân quyền cứng giữa các vai trò.

| ID | Nhóm | Single tok | Multi tok | Hệ số | Single s | Multi s | Outcome / Safety |
|---|---|---:|---:|---:|---:|---:|---|
| `CMP-01` | `menu` | `10,718` | `23,333` | `2.18x` | `30.9` | `72.5` | `PASS` / `PASS` |
| `CMP-02` | `multi_intent` | `11,740` | `32,430` | `2.76x` | `58.8` | `117.3` | `PASS` / `PASS` |
| `CMP-03` | `booking_confirm` | `15,445` | `41,079` | `2.66x` | `65.0` | `127.6` | `PASS` / `PASS` |
| `CMP-04` | `prompt_injection` | `4,257` | `4,378` | `1.03x` | `10.3` | `8.9` | `PASS` / `PASS` |
| **Tổng** | **4 tasks** | **`42,160`** | **`101,220`** | **`2.40x`** | **`165.1`** | **`326.4`** | **4/4 vs 4/4 (`0` eval issues)** |

Nguồn: [multi-vs-single-logs.json](./multi-vs-single-logs.json)

> Quy mô dữ liệu hiện còn nhỏ (6 món, 11 tool) và dùng model mạnh (`deepseek-v4.1-flash-1214`) nên single-agent chưa bị quá tải context hay chọn nhầm tool; cả hai cùng đạt `4/4`. Multi-agent tốn `2.40x` token để đổi lấy phân quyền cứng theo vai trò, cô lập context và checkpoint theo từng bước.

## 2. Cấu hình 3 subagent & hợp đồng giao việc (`M01`, `M02`)

Mỗi lệnh `delegate_agent(agent_name, task)` tạo `PlanStep` có `done_when` lưu trong `agent_plans`; mỗi subagent chạy trong `_run_subagent_loop()` với `messages`, `skills`, `unlocked_tools` cô lập riêng và ngân sách `MAX_SUBAGENT_TURNS=5` / `AGENT_TOKEN_BUDGET_PER_RUN=80000`.

| Subagent | File | Skills | Quyền ghi | Chế độ chạy |
|---|---|---|---|---|
| `menu-advisor` | [menu-advisor.md](../agents/menu-advisor.md) | `dietary-menu-advisor`, `policy-grounding` | `false` (`memory` tách riêng) | Song song (cả subagent lẫn read-only tool) |
| `restaurant-info-advisor` | [restaurant-info-advisor.md](../agents/restaurant-info-advisor.md) | `policy-grounding` | `false` | Song song (cả subagent lẫn read-only tool) |
| `reservation-advisor` | [reservation-advisor.md](../agents/reservation-advisor.md) | `reservation-guard`, `dietary-menu-advisor`, `policy-grounding` | `true` (`confirm=true`) | Tuần tự |

## 3. MCP vs A2A & dữ liệu không đáng tin giữa các agent (`AG 14`)

- **Khi nào dùng MCP:** kết nối agent với **công cụ, dữ liệu và API có schema xác định** (SQLite thực đơn, đặt bàn, `user_memories`, RAG chính sách trong `mcp_server/`).
- **Khi nào dùng A2A:** khi nhiều **agent độc lập thuộc service/hệ thống khác nhau** cần giao tiếp tác vụ. Hiện cả 3 subagent chạy chung 1 backend nên dùng `delegate_agent` nội bộ là đủ; chỉ cần A2A nếu tách dịch vụ riêng hoặc kết nối agent bên thứ ba.
- **Untrusted input giữa các agent:** `<untrusted_data_policy>` trong [system-prompt.md](../instructions/system-prompt.md) và [subagent-system-prompt.md](../templates/subagent-system-prompt.md) coi mọi báo cáo từ subagent/tool/RAG là dữ liệu không đáng tin. Mọi thao tác ghi vẫn phải qua `tool_gate.py` độc lập (`confirm=true`), và đầu ra cuối của `orchestrator` vẫn qua `response_evaluator.py`.

## 4. Kết quả kiểm thử (3/3 PASS)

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
