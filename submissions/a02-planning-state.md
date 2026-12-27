# Planning & State / Checkpoint & Resume (A02)

- **Ngày chạy:** 2026-12-27
- **Code:** [db.py](../apps/backend/app/repositories/db.py) (`agent_plans`), [conversation_repo.py](../apps/backend/app/repositories/conversation_repo.py), [plan_state.py](../apps/backend/app/services/plan_state.py), [turn_artifacts.py](../apps/backend/app/services/turn_artifacts.py), [chat_service.py](../apps/backend/app/services/chat_service.py) (`resume_chat_pipeline`)
- **Eval & log:** [test_a02_checkpoint_resume.py](../evals/test_a02_checkpoint_resume.py) · [a02-plan-paused.json](./a02-plan-paused.json) · [a02-plan-completed.json](./a02-plan-completed.json) · [a02-resume-logs.json](./a02-resume-logs.json)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_a02_checkpoint_resume.py --export
  ```

## 1. Bảng `agent_plans` & file snapshot

| Nguồn | Vai trò |
|---|---|
| `agent_plans` ([db.py](../apps/backend/app/repositories/db.py)) | Lưu `plan_id`, `conversation_id`, `goal`, `status`, `pause_reason`, `steps_json`, `artifacts_json`, `decisions_json`, `created_at`, `updated_at` |
| [plan_state.py](../apps/backend/app/services/plan_state.py) | `PlanStep`, `PlanState`, `save_plan`, `load_resumable_plan`, `supersede_paused`, `export_plan_snapshot` |
| [a02-plan-paused.json](./a02-plan-paused.json) | Snapshot lúc `status=paused` (`s1: done`, `s2: failed`, `s3: pending`) |
| [a02-plan-completed.json](./a02-plan-completed.json) | Snapshot lúc `status=completed` (`s1..s3: done`) |

## 2. Kết quả kiểm thử (4/4 PASS)

Nguồn: [a02-resume-logs.json](./a02-resume-logs.json)

| ID | Kịch bản | Trước | Sau | Xác minh | Kết quả |
|---|---|---|---|---|---|
| `A02-1` | Dừng khi `s2` gặp `HTTP_503` | `running` | `paused` | `s1: done`, `s2: failed`, `s3: pending` | PASS |
| `A02-2` | Resume trên runtime mới | `paused` | `completed` | `skipped_steps: ["s1"]`, `menu-advisor` = `0` calls ở run 2 | PASS |
| `A02-3` | Lượt chat mới khi đang `paused` | `paused` | `superseded` | Không kẹt ở plan cũ | PASS |
| `A02-4` | Lỗi synthesis cuối sau khi xong step | `paused` | `completed` | Chỉ chạy `llm:resume_synthesize`, `subagent_calls_total: 1` | PASS |

## 3. Log thực tế

```json
{
  "plan_id": "plan_ad70ceb34f",
  "run1_paused": {
    "stop_reason": "CHECKPOINT_PAUSED",
    "pause_reason": "HTTP_503",
    "subagent_calls": {"menu-advisor": 1, "restaurant-info-advisor": 1, "reservation-advisor": 0},
    "step_statuses": {"s1": "done", "s2": "failed", "s3": "pending"}
  },
  "run2_resumed": {
    "stop_reason": "NO_TOOL_CALL",
    "subagent_calls": {"menu-advisor": 0, "restaurant-info-advisor": 1, "reservation-advisor": 1},
    "skipped_steps": ["s1"],
    "resuming_steps": ["s2", "s3"],
    "step_statuses": {"s1": "done", "s2": "done", "s3": "done"}
  }
}
```
