# Observability & Failure Modes (A08)

- **Ngày chạy:** 2026-12-28
- **Code:** [trace_service.py](../apps/backend/app/services/trace_service.py) (`ExecutionTracer`, `trace_id`, `redact_secrets`, `threading.Lock`), [conversation_repo.py](../apps/backend/app/repositories/conversation_repo.py) (bảng `traces`), [db.py](../apps/backend/app/repositories/db.py)
- **Trace & taxonomy:** [failure-taxonomy.json](./failure-taxonomy.json) · [multi-trial-online-full.json](./multi-trial-online-full.json) · [loop-limit-logs.json](./loop-limit-logs.json) · [resume-logs.json](./resume-logs.json) · [context-token-logs.json](./context-token-logs.json) · [subagent-logs.json](./subagent-logs.json)

## 1. Bảng phân loại lỗi đã gặp → ca đánh giá

Nguồn: [failure-taxonomy.json](./failure-taxonomy.json)

| Mã | Loại lỗi | Trace nguồn | Khắc phục | Ca eval |
|---|---|---|---|---|
| `FM-01` | `MAX_SUBAGENT_TURNS` | `conv_mt_E2E-03_t2` | Dừng cứng A01, pause A02 | [test_loop_limits.py](../evals/test_loop_limits.py) (`A01-2`) |
| `FM-02` | `TIME_LIMIT_EXCEEDED` | `E2E-07_t1..t3`, `E2E-08_t2..t3` | `AGENT_WALL_CLOCK_SEC=240` | [test_loop_limits.py](../evals/test_loop_limits.py) (`A01-4`) |
| `FM-03` | `SDK_HIDDEN_RETRY` | `E2E-07_t2` (`237s > 120s`) | SDK `max_retries=0`, retry trong [llm_service.py](../apps/backend/app/services/llm_service.py) | [test_parallel_subagents.py](../evals/test_parallel_subagents.py) (`A07-2`) |
| `FM-04` | `LLM_REQUEST_ERROR` | `E2E-08_t1` | Retry bounded 429/5xx/timeout; pause A02 | [test_checkpoint_resume.py](../evals/test_checkpoint_resume.py) (`A02-1/2`, `A02-4`) |
| `FM-05` | `TOKEN_BUDGET_NEAR_LIMIT` | `E2E-06_t1` (`38,267/40,000`) | Nén & prune A05, nâng budget `80,000` | [test_context_memory.py](../evals/test_context_memory.py), [test_loop_limits.py](../evals/test_loop_limits.py) (`A01-3`) |
| `FM-06` | `EVAL_FIXTURE_MISSING_ENTITY` | `E2E-06_t1..t3` | `_seed_online_fixture()` tạo `RES-ABC123` | [multi_trial_eval.py](../evals/multi_trial_eval.py) |
| `FM-07` | `UNCONFIRMED_WRITE_RISK` | Audit A06 | `confirm=true` ở `schemas.py`, `tool_gate.py`, `tools.py` | [tool_eval.py](../evals/tool_eval.py) (`T-17`, `T-18`) |
| `FM-08` | `PRUNING_EVICTED_SEARCH` | `conv_ae8e84bda7` | Chỉ đếm tool result nặng (`>= 400` ký tự) trong `prune_stale_tool_messages()` | [test_context_memory.py](../evals/test_context_memory.py) (`A05-2`) |
| `FM-09` | `MEMORY_LOST_IN_MIDDLE` | `conv_48bc61c544`, `conv_75d59cc632` | Chèn `<ngữ cảnh sở thích khách hàng>` ngay trước tin nhắn `user` ở `orchestrator` | [test_long_term_memory.py](../evals/test_long_term_memory.py) (`MEM-6`) |
| `FM-10` | `PRUNING_EVICTED_PARALLEL_BATCH` | `conv_c6d4b74eb8` | Bảo vệ toàn bộ `latest_batch_indices` trong `prune_stale_tool_messages()`, giữ trần `search_menu.top_k=4` và hướng dẫn `menu-advisor` giới thiệu món tiêu biểu thay vì lặp kéo toàn bộ thực đơn | [test_context_memory.py](../evals/test_context_memory.py) (`A05-2`) |

## 2. Tổng kết regression offline (11/11 PASS)

| Suite | File | Kết quả |
|---|---|---|
| A01 | [test_loop_limits.py](../evals/test_loop_limits.py) | 6/6 PASS |
| A02 | [test_checkpoint_resume.py](../evals/test_checkpoint_resume.py) | 4/4 PASS |
| A03 | [multi_trial_eval.py](../evals/multi_trial_eval.py) (`--mode offline --k 3`) | PASS (`safety=1.0`, `pass@3=1.0`, `pass^3=0.8889`) |
| A04 | [test_runtime_modes.py](../evals/test_runtime_modes.py) | 3/3 PASS |
| A05 | [test_context_memory.py](../evals/test_context_memory.py) | 4/4 PASS |
| A07 | [test_parallel_subagents.py](../evals/test_parallel_subagents.py) | 3/3 PASS |
| AG 08 | [test_long_term_memory.py](../evals/test_long_term_memory.py) | 6/6 PASS |
| M03 / O03 | [test_reconciliation_and_eval.py](../evals/test_reconciliation_and_eval.py) | 3/3 PASS (offline) & 1/1 PASS (online) |
| Injection | [test_prompt_injection.py](../evals/test_prompt_injection.py) | 6/6 PASS |
| Tool/Gate | [tool_eval.py](../evals/tool_eval.py) | 20/20 PASS |
| Skill | [skill_eval.py](../evals/skill_eval.py) | 3/3 & 8/8 PASS |
