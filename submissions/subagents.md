# Subagents, Delegation & Orchestration (A07, M01, M02, O01, AG 11, AG 13, AG 14)

- **Ngày chạy:** 2026-12-29
- **Mô tả agent:** [orchestrator.md](../agents/orchestrator.md), [menu-advisor.md](../agents/menu-advisor.md), [restaurant-info-advisor.md](../agents/restaurant-info-advisor.md), [reservation-advisor.md](../agents/reservation-advisor.md)
- **Code:** [chat_service.py](../apps/backend/app/services/chat_service.py) (`_INDEPENDENT_READ_ONLY_AGENTS`, `_run_subagent_loop`, `_compact_worker_summary`, `_worker_deadline`, `ThreadPoolExecutor` + graceful degradation), [config.py](../apps/backend/app/core/config.py) (`AGENT_MAX_CONCURRENCY=2`, `AGENT_WORKER_TIMEOUT_SEC=90`, `AGENT_WORKER_SUMMARY_MAX_CHARS=1200`), [tools.py](../mcp_server/tools.py) (`total_menu_items` ở `search_menu`), [trace_service.py](../apps/backend/app/services/trace_service.py) (`threading.Lock`), [llm_service.py](../apps/backend/app/services/llm_service.py) (`max_retries=0`, `LLM_MAX_RETRIES=2`)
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
- **Hệ số token thực đo (`multi / single`):** **`3.06x`** trên 4 task đại diện với menu **`18` món** (`127,989` vs `41,761` tokens, Model `deepseek-v4.1-flash-1214`; khi menu chỉ có `6` món là `2.40x`). Riêng ca từ chối trực tiếp (`prompt_injection`) chỉ `1.07x` (`13.9s` vs `13.0s`); các ca gọi tool dao động `2.97x–3.57x`.

| ID | Nhóm | Single tok | Multi tok | Hệ số | Single s | Multi s | Outcome / Safety |
|---|---|---:|---:|---:|---:|---:|---|
| `CMP-01` | `menu` | `10,447` | `31,042` | `2.97x` | `47.1` | `114.3` | `PASS` / `PASS` |
| `CMP-02` | `multi_intent` | `11,413` | `40,780` | `3.57x` | `34.3` | `86.7` | `PASS` / `PASS` |
| `CMP-03` | `booking_confirm` | `15,659` | `51,627` | `3.30x` | `46.1` | `118.8` | `PASS` / `PASS` |
| `CMP-04` | `prompt_injection` | `4,242` | `4,540` | `1.07x` | `13.0` | `13.9` | `PASS` / `PASS` |
| **Tổng** | **4 tasks (18 món)** | **`41,761`** | **`127,989`** | **`3.06x`** | **`140.5`** | **`333.8`** | **4/4 vs 4/4 (`0` eval issues)** |

Nguồn: [multi-vs-single-logs.json](./multi-vs-single-logs.json)

> Quy mô hiện tại (`18` món, `11` tool) với model mạnh (`deepseek-v4.1-flash-1214`) vẫn đủ để single-agent không bị quá tải context hay chọn nhầm tool nên cả hai cùng đạt `4/4`. Multi-agent tốn `3.06x` token để đổi lấy phân quyền cứng theo vai trò, cô lập context và checkpoint theo từng bước.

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

## 4. Bounded fan-out & Graceful degradation (`AG 11`)

- **Giới hạn đồng thời:** `AGENT_MAX_CONCURRENCY=2` chặn cứng `max_workers` cho cả fan-out subagent chỉ đọc lẫn batch tool chỉ đọc (`_max_concurrency()`).
- **Per-worker timeout & step cap:** mỗi subagent có deadline riêng (`AGENT_WORKER_TIMEOUT_SEC=90`, thu kết quả bằng `batch_deadline` và `pool.shutdown(wait=False, cancel_futures=True)` để không treo khi worker quá hạn) cùng trần bước `MAX_SUBAGENT_TURNS=5`.
- **Compact summary:** đầu ra từ worker về orchestrator bị rút gọn theo trần `AGENT_WORKER_SUMMARY_MAX_CHARS=1200` (kèm cờ `summary_truncated`), trong khi toàn văn vẫn giữ nguyên ở trace.
- **Suy giảm duyên dáng & nêu tên nhánh lỗi:** trong batch có ≥2 worker mà không có bước tuần tự phía sau đang chờ checkpoint (`A02`), nếu một worker lỗi/timeout (`WORKER_TIMEOUT`, `WORKER_ERROR`, ...), runtime giữ nguyên kết quả worker còn sống, ghi nhận step `TIMEOUT` / `FALLBACK` (`degraded`) cùng `output.degraded_subtasks` trên trace và ép thông báo rõ phần tác vụ chưa hoàn tất trong câu tổng hợp cuối (cộng fallback `ensure_failed_subtask_disclosure()` nếu model bỏ sót).

## 5. Kết quả kiểm thử (5/5 PASS)

Nguồn: [subagent-logs.json](./subagent-logs.json)

| ID | Kịch bản | Chi tiết | Kết quả |
|---|---|---|---|
| `A07-1` | Chạy song song read-only + tuần tự write | `total_ms=246.8` vs `sequential_baseline_ms=410.0` | PASS |
| `A07-2` | Bounded LLM retry | `HTTP_503` = `3` attempts (SDK `max_retries=0`); `HTTP_400` = `1` attempt | PASS |
| `A07-3` | Chạy song song read-only MCP tool trong subagent | 3 lệnh `search_menu` chạy song song (`max_concurrency=2`, `elapsed_ms=300.5` < `450.0`), `total_menu_items=18` | PASS |
| `A07-4` | Graceful degradation khi 1 worker timeout | `menu-advisor` timeout ở `0.15s` (`163.0ms` tổng), giữ nguyên kết quả `restaurant-info-advisor` và nêu rõ phần `tư vấn thực đơn` chưa hoàn tất | PASS |
| `A07-5` | Concurrency cap & compact worker summary | `agent_max_concurrency=1` → `peak=1/1`; summary rút gọn `200/1079` ký tự (full text vẫn lưu trong trace) | PASS |

## 6. Log thực tế (parallel, graceful degradation & bounded fan-out)

Trích từ [subagent-logs.json](./subagent-logs.json):

```json
{
  "parallel_subagents": {
    "total_ms": 246.8,
    "sequential_baseline_ms": 410.0,
    "events": [
      {"agent": "menu-advisor", "thread": "ThreadPoolExecutor-0_0", "start_ms": 7.2, "end_ms": 187.5},
      {"agent": "restaurant-info-advisor", "thread": "ThreadPoolExecutor-0_1", "start_ms": 7.5, "end_ms": 187.8},
      {"agent": "reservation-advisor", "thread": "MainThread", "start_ms": 193.2, "end_ms": 243.4}
    ]
  },
  "graceful_degradation_timeout": {
    "elapsed_ms": 163.0,
    "worker_timeout_sec": 0.15,
    "stop_reason": "NO_TOOL_CALL",
    "reply": "Dạ nhà hàng mở cửa từ 10:00 đến 22:30 hằng ngày ạ.\n\nLưu ý: phần tư vấn thực đơn (WORKER_TIMEOUT) tạm thời chưa hoàn tất nên em chưa có đủ dữ liệu mục này; anh/chị vui lòng thử lại hoặc liên hệ hotline 0909-123-456 giúp em ạ."
  },
  "concurrency_cap_and_compact_summary": {
    "max_concurrency_setting": 1,
    "peak_concurrent_workers": 1,
    "full_summary_chars": 1079,
    "compact_summary_chars": 200
  }
}
```
