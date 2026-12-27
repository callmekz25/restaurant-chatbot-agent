# Observability & Failure Modes (A08)

- **Ngày chạy:** 2026-12-27
- **Code:** [trace_service.py](../apps/backend/app/services/trace_service.py) (`ExecutionTracer`, `trace_id`, `redact_secrets`, `threading.Lock`), [conversation_repo.py](../apps/backend/app/repositories/conversation_repo.py) (bảng `traces`), [db.py](../apps/backend/app/repositories/db.py)
- **Trace & taxonomy:** [a08-failure-taxonomy.json](./a08-failure-taxonomy.json) · [a03-multi-trial-online-full.json](./a03-multi-trial-online-full.json) · [a01-loop-limit-logs.json](./a01-loop-limit-logs.json) · [a02-resume-logs.json](./a02-resume-logs.json) · [a05-context-token-logs.json](./a05-context-token-logs.json) · [a07-subagent-logs.json](./a07-subagent-logs.json)

## 1. Bảng phân loại lỗi đã gặp → ca đánh giá

Nguồn: [a08-failure-taxonomy.json](./a08-failure-taxonomy.json)

| Mã | Loại lỗi | Trace nguồn | Khắc phục | Ca eval |
|---|---|---|---|---|
| `FM-01` | `MAX_SUBAGENT_TURNS` | `conv_mt_E2E-03_t2` | Dừng cứng A01, pause A02 | [test_a01_loop_limits.py](../evals/test_a01_loop_limits.py) (`A01-2`) |
| `FM-02` | `TIME_LIMIT_EXCEEDED` | `E2E-07_t1..t3`, `E2E-08_t2..t3` | `AGENT_WALL_CLOCK_SEC=240` | [test_a01_loop_limits.py](../evals/test_a01_loop_limits.py) (`A01-4`) |
| `FM-03` | `SDK_HIDDEN_RETRY` | `E2E-07_t2` (`237s > 120s`) | SDK `max_retries=0`, retry trong [llm_service.py](../apps/backend/app/services/llm_service.py) | [test_a07_parallel_subagents.py](../evals/test_a07_parallel_subagents.py) (`A07-2`) |
| `FM-04` | `LLM_REQUEST_ERROR` | `E2E-08_t1` | Retry bounded 429/5xx/timeout; pause A02 | [test_a02_checkpoint_resume.py](../evals/test_a02_checkpoint_resume.py) (`A02-1/2`, `A02-4`) |
| `FM-05` | `TOKEN_BUDGET_NEAR_LIMIT` | `E2E-06_t1` (`38,267/40,000`) | Nén & prune A05, nâng budget `50,000` | [test_a05_context_memory.py](../evals/test_a05_context_memory.py), [test_a01_loop_limits.py](../evals/test_a01_loop_limits.py) (`A01-3`) |
| `FM-06` | `EVAL_FIXTURE_MISSING_ENTITY` | `E2E-06_t1..t3` | `_seed_online_fixture()` tạo `RES-ABC123` | [multi_trial_eval.py](../evals/multi_trial_eval.py) |
| `FM-07` | `UNCONFIRMED_WRITE_RISK` | Audit A06 | `confirm=true` ở `schemas.py`, `tool_gate.py`, `tools.py` | [tool_eval.py](../evals/tool_eval.py) (`T-17`, `T-18`) |

## 2. Tổng kết regression offline (9/9 PASS)

| Suite | File | Kết quả |
|---|---|---|
| A01 | [test_a01_loop_limits.py](../evals/test_a01_loop_limits.py) | 6/6 PASS |
| A02 | [test_a02_checkpoint_resume.py](../evals/test_a02_checkpoint_resume.py) | 4/4 PASS |
| A03 | [multi_trial_eval.py](../evals/multi_trial_eval.py) (`--mode offline --k 3`) | PASS (`safety=1.0`, `pass@3=1.0`, `pass^3=0.8889`) |
| A04 | [test_a04_runtime_modes.py](../evals/test_a04_runtime_modes.py) | 3/3 PASS |
| A05 | [test_a05_context_memory.py](../evals/test_a05_context_memory.py) | 4/4 PASS |
| A07 | [test_a07_parallel_subagents.py](../evals/test_a07_parallel_subagents.py) | 2/2 PASS |
| Injection | [test_prompt_injection.py](../evals/test_prompt_injection.py) | 6/6 PASS |
| Tool/Gate | [tool_eval.py](../evals/tool_eval.py) | 18/18 PASS |
| Skill | [skill_eval.py](../evals/skill_eval.py) | 3/3 & 8/8 PASS |
