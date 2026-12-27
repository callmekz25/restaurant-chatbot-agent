"""Deterministic offline verification for A02 (Planning, State, Checkpoint & Resume).

Tests:
  1. Multi-step plan persists to SQLite `agent_plans` and pauses cleanly on `HTTP_503`
     after step `s1` finishes (leaving `s1: done`, `s2: failed`, `s3: pending`).
  2. `resume_chat_pipeline()` skips already-`done` step `s1` (0 re-invocations), runs
     `s2` and `s3`, restores `TurnArtifacts`, synthesizes the final reply, and marks
     the plan `completed`.
  3. Starting a new unrelated turn marks a stale `paused` plan as `superseded`.
  4. If final synthesis fails after all steps are `done`, resuming again skips all
     subagents and only re-runs synthesis.

Run:
  cd restaurant-api && .venv/bin/python evals/test_a02_checkpoint_resume.py
  cd restaurant-api && .venv/bin/python evals/test_a02_checkpoint_resume.py --export
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.repositories import conversation_repo, db  # noqa: E402
from app.services import chat_service  # noqa: E402
from app.services.plan_state import export_plan_snapshot, load_plan_by_id, load_resumable_plan  # noqa: E402

SUBMISSIONS_DIR = REPO_ROOT / "submissions"


def _tool_call(call_id: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}


def _ok_msg(content: str = "", tool_calls: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    raw: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls:
        raw["tool_calls"] = tool_calls
    return {
        "ok": True,
        "content": content,
        "tool_calls": tool_calls or [],
        "raw_message": raw,
        "finish_reason": "tool_calls" if tool_calls else "stop",
        "usage": {"prompt_tokens": 120, "completion_tokens": 40, "total_tokens": 160},
    }


def _err_msg(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error_code": code, "error": message, "content": "", "tool_calls": [], "usage": {}}


def _run_pause_and_resume_case(*, export: bool) -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A02 Checkpoint Demo")["id"]
    goal = "Tư vấn món lẩu chay, hỏi chính sách đặt cọc đoàn 10 khách và kiểm tra bàn VIP 19:00 ngày 2026-12-30."

    run1_calls: dict[str, int] = {"menu-advisor": 0, "restaurant-info-advisor": 0, "reservation-advisor": 0}
    run2_calls: dict[str, int] = {"menu-advisor": 0, "restaurant-info-advisor": 0, "reservation-advisor": 0}

    def fake_run1_llm(messages, settings, tools=None, response_format=None, **kwargs):
        return _ok_msg(
            tool_calls=[
                _tool_call("tc_1", "delegate_agent", {"agent_name": "menu-advisor", "task": "Tìm món lẩu chay"}),
                _tool_call("tc_2", "delegate_agent", {"agent_name": "restaurant-info-advisor", "task": "Hỏi chính sách đặt cọc đoàn 10 khách"}),
                _tool_call("tc_3", "delegate_agent", {"agent_name": "reservation-advisor", "task": "Kiểm tra bàn VIP 10 khách lúc 2026-12-30 19:00"}),
            ]
        )

    def fake_run1_subagent(trace, settings, agent_name, task, *args, **kwargs):
        run1_calls[agent_name] += 1
        if agent_name == "menu-advisor":
            return {"is_error": False, "agent": agent_name, "loaded_skills": ["dietary-menu-advisor"], "result": "Lẩu Nấm Thảo Mộc (Chay) — 319.000đ."}
        if agent_name == "restaurant-info-advisor":
            return {"is_error": True, "error_code": "HTTP_503", "message": "Subagent upstream temporarily unavailable (503)."}
        return {"is_error": False, "agent": agent_name, "loaded_skills": ["reservation-guard"], "result": "Phòng VIP còn bàn trống."}

    with (
        patch.object(chat_service, "call_chat_completions", fake_run1_llm),
        patch.object(chat_service, "_run_subagent_loop", fake_run1_subagent),
    ):
        reply1, trace1 = chat_service.run_chat_pipeline(conv_id, goal, [])

    assert trace1["stop_reason"] == "CHECKPOINT_PAUSED", f"expected CHECKPOINT_PAUSED, got {trace1['stop_reason']}"
    assert run1_calls == {"menu-advisor": 1, "restaurant-info-advisor": 1, "reservation-advisor": 0}
    paused_plan = load_resumable_plan(conv_id)
    assert paused_plan is not None
    assert paused_plan.status == "paused"
    assert paused_plan.pause_reason == "HTTP_503"
    assert [s.status for s in paused_plan.steps] == ["done", "failed", "pending"]
    if export:
        export_plan_snapshot(paused_plan, SUBMISSIONS_DIR / "a02-plan-paused.json")

    def fake_run2_subagent(trace, settings, agent_name, task, *args, **kwargs):
        run2_calls[agent_name] += 1
        artifacts = kwargs.get("artifacts")
        if agent_name == "restaurant-info-advisor":
            return {"is_error": False, "agent": agent_name, "loaded_skills": ["policy-grounding"], "result": "Đoàn từ 8 khách hoặc VIP cọc 30% (tối thiểu 500.000đ)."}
        if agent_name == "reservation-advisor":
            if artifacts is not None:
                artifacts.reservation_card = {"kind": "pending_booking", "status": "need_confirm", "area": "vip", "party_size": 10}
            return {"is_error": False, "agent": agent_name, "loaded_skills": ["reservation-guard"], "result": "Phòng VIP còn trống lúc 2026-12-30 19:00 cho 10 khách."}
        raise AssertionError(f"Unexpected re-run of completed step for {agent_name}")

    def fake_run2_llm(messages, settings, tools=None, response_format=None, **kwargs):
        assert tools is None, "Resume synthesis should not re-delegate!"
        joined = "\n".join(str(m.get("content") or "") for m in messages)
        assert "Lẩu Nấm Thảo Mộc (Chay)" in joined, "Missing replayed s1 result in synthesis context!"
        assert "cọc 30%" in joined, "Missing resumed s2 result!"
        assert "Phòng VIP còn trống" in joined, "Missing resumed s3 result!"
        return _ok_msg(
            content=(
                "Dạ em đã tổng hợp đủ 3 mục anh/chị yêu cầu:\n"
                "- **Món chay:** Lẩu Nấm Thảo Mộc (Chay) — 319.000đ.\n"
                "- **Chính sách cọc:** Đoàn từ 8 khách hoặc VIP cọc 30% (tối thiểu 500.000đ).\n"
                "- **Bàn VIP:** Còn trống lúc 19:00 ngày 2026-12-30 cho 10 khách."
            )
        )

    # Run 2 simulates a fresh process reading only from SQLite `agent_plans`.
    with (
        patch.object(chat_service, "call_chat_completions", fake_run2_llm),
        patch.object(chat_service, "_run_subagent_loop", fake_run2_subagent),
    ):
        reply2, trace2 = chat_service.resume_chat_pipeline(conv_id, [])

    assert trace2["stop_reason"] == "NO_TOOL_CALL", f"expected NO_TOOL_CALL, got {trace2['stop_reason']}"
    assert run2_calls == {"menu-advisor": 0, "restaurant-info-advisor": 1, "reservation-advisor": 1}
    completed_plan = load_plan_by_id(paused_plan.plan_id)
    assert completed_plan is not None
    assert completed_plan.status == "completed"
    assert [s.status for s in completed_plan.steps] == ["done", "done", "done"]
    assert completed_plan.artifacts.get("reservation_card", {}).get("area") == "vip"
    assert "Lẩu Nấm Thảo Mộc" in reply2 and "500.000đ" in reply2

    resumed_step = next(s for s in trace2["steps"] if s["name"] == "checkpoint:resumed")
    assert resumed_step["output"]["skipped_steps"] == ["s1"]
    assert resumed_step["output"]["resuming_steps"] == ["s2", "s3"]
    if export:
        export_plan_snapshot(completed_plan, SUBMISSIONS_DIR / "a02-plan-completed.json")

    print("[PASS] A02-1/2: Paused on HTTP_503 after s1, resumed from SQLite checkpoint skipping s1")
    return {
        "conversation_id": conv_id,
        "plan_id": paused_plan.plan_id,
        "run1_paused": {
            "stop_reason": trace1["stop_reason"],
            "pause_reason": paused_plan.pause_reason,
            "subagent_calls": run1_calls,
            "step_statuses": {s.step_id: s.status for s in paused_plan.steps},
            "trace_steps": [{"type": s["type"], "name": s["name"], "status": s["status"], "output": s.get("output")} for s in trace1["steps"] if s["type"] == "plan"],
        },
        "run2_resumed": {
            "stop_reason": trace2["stop_reason"],
            "subagent_calls": run2_calls,
            "skipped_steps": resumed_step["output"]["skipped_steps"],
            "resuming_steps": resumed_step["output"]["resuming_steps"],
            "step_statuses": {s.step_id: s.status for s in completed_plan.steps},
            "final_reply": reply2,
            "trace_steps": [{"type": s["type"], "name": s["name"], "status": s["status"], "output": s.get("output")} for s in trace2["steps"] if s["type"] == "plan"],
        },
    }


def _run_supersede_case() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A02 Supersede")["id"]

    def fake_llm(messages, settings, tools=None, response_format=None, **kwargs):
        if any(m.get("role") == "tool" for m in messages):
            return _ok_msg("Dạ quán mở cửa 10:00–22:30 ạ.")
        return _ok_msg(
            tool_calls=[
                _tool_call("a1", "delegate_agent", {"agent_name": "menu-advisor", "task": "Xem menu"}),
                _tool_call("a2", "delegate_agent", {"agent_name": "restaurant-info-advisor", "task": "Hỏi giờ mở cửa"}),
            ]
        )

    def fake_sub(trace, settings, agent_name, task, *args, **kwargs):
        return {"is_error": False, "agent": agent_name, "result": "OK"}

    with (
        patch.object(chat_service, "call_chat_completions", fake_llm),
        patch.object(chat_service, "_run_subagent_loop", fake_sub),
    ):
        _, t1 = chat_service.run_chat_pipeline(conv_id, "Xem menu và giờ mở cửa", [], stop_after_steps=1)

    old_plan = load_resumable_plan(conv_id)
    assert t1["stop_reason"] == "CHECKPOINT_PAUSED" and old_plan is not None
    assert [s.status for s in old_plan.steps] == ["done", "pending"]

    with patch.object(chat_service, "call_chat_completions", lambda *a, **kw: _ok_msg("Dạ em chỉ hỗ trợ chuyện nhà hàng ạ.")):
        _, t2 = chat_service.run_chat_pipeline(conv_id, "Hôm nay thời tiết thế nào?", [])

    assert t2["stop_reason"] == "NO_TOOL_CALL"
    reloaded = load_plan_by_id(old_plan.plan_id)
    assert reloaded is not None and reloaded.status == "superseded"
    print("[PASS] A02-3: Fresh unrelated turn marks stale paused plan as superseded")
    return {"plan_id": old_plan.plan_id, "old_status": "paused", "new_status": reloaded.status}


def _run_synthesis_retry_case() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A02 Synth Retry")["id"]
    calls = {"sub": 0}

    def fake_sub(trace, settings, agent_name, task, *args, **kwargs):
        calls["sub"] += 1
        return {"is_error": False, "agent": agent_name, "result": f"Kết quả từ {agent_name}"}

    def fail_after_tools(messages, settings, tools=None, response_format=None, **kwargs):
        if any(m.get("role") == "tool" for m in messages):
            return _err_msg("LLM_REQUEST_ERROR", "Timeout during synthesis")
        return _ok_msg(tool_calls=[_tool_call("x1", "delegate_agent", {"agent_name": "menu-advisor", "task": "Tìm món chay"})])

    with (
        patch.object(chat_service, "call_chat_completions", fail_after_tools),
        patch.object(chat_service, "_run_subagent_loop", fake_sub),
    ):
        _, t1 = chat_service.run_chat_pipeline(conv_id, "Tìm món chay", [])

    assert t1["stop_reason"] == "LLM_REQUEST_ERROR"
    assert calls["sub"] == 1
    paused = load_resumable_plan(conv_id)
    assert paused is not None and [s.status for s in paused.steps] == ["done"]

    with (
        patch.object(chat_service, "call_chat_completions", lambda *a, **kw: _ok_msg("Tổng hợp thành công từ checkpoint.")),
        patch.object(chat_service, "_run_subagent_loop", fake_sub),
    ):
        reply2, t2 = chat_service.resume_chat_pipeline(conv_id, [])

    assert t2["stop_reason"] == "NO_TOOL_CALL"
    assert calls["sub"] == 1, "Subagent must NOT be re-invoked when retrying synthesis!"
    assert "Tổng hợp thành công" in reply2
    print("[PASS] A02-4: Resume retries failed synthesis without re-running completed subagents")
    return {"plan_id": paused.plan_id, "subagent_calls_total": calls["sub"], "final_stop_reason": t2["stop_reason"]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", action="store_true", help="Export A02 snapshot & log JSON files to submissions/")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        orig_db = db.SQLITE_DB_PATH
        db.SQLITE_DB_PATH = Path(tmp) / "a02_test.db"
        try:
            db.init_db()
            pause_resume = _run_pause_and_resume_case(export=args.export)
            supersede = _run_supersede_case()
            synth_retry = _run_synthesis_retry_case()
        finally:
            db.SQLITE_DB_PATH = orig_db

    if args.export:
        out = {
            "suite": "a02_checkpoint_resume",
            "passed": True,
            "cases": {
                "pause_and_resume": pause_resume,
                "supersede_stale_plan": supersede,
                "retry_synthesis_only": synth_retry,
            },
        }
        SUBMISSIONS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = SUBMISSIONS_DIR / "a02-resume-logs.json"
        out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Exported A02 artifacts to {SUBMISSIONS_DIR}")

    print("\nALL A02 CHECKPOINT/RESUME CHECKS PASSED (4/4)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
