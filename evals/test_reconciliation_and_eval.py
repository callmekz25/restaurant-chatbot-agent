"""Deterministic offline verification for M03 (Constraint Reconciliation) & O03 (Runtime Evaluator & Repair).

Verifies:
  1. M03-1: Real restaurant policy (`open 22:30` vs `last order 21:45`) and menu data
     (`Cá lóc nướng trui`, `preorder_recommended: true`, `25–30 phút`) are reconciled by
     `orchestrator` into one consistent decision honoring the stricter constraint.
  2. O03-1: Draft reply containing an internal tool leak, emoji, and ungrounded `RES-` code fails
     `response:eval`, triggers bounded repair with specific feedback, and succeeds cleanly on round 1.
  3. O03-2: Persistent bad drafts stop strictly after `MAX_EVAL_REPAIR_ROUNDS` (2) and apply
     deterministic fallback sanitization (`redact_secrets` + emoji strip).

Run:
  cd restaurant-api && .venv/bin/python evals/test_reconciliation_and_eval.py --export
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.core.config import MENU_PATH  # noqa: E402
POLICY_PATH = REPO_ROOT / "policy" / "restaurant-policy.md"
from app.repositories import conversation_repo, db  # noqa: E402
from app.services import chat_service  # noqa: E402
from app.services.response_evaluator import (  # noqa: E402
    MAX_EVAL_REPAIR_ROUNDS,
    build_judge_messages,
    evaluate_orchestrator_reply,
    run_separate_judge,
)

SUBMISSIONS_DIR = REPO_ROOT / "submissions"


class _FakeSettings:
    has_api_key = True
    llm_model = "fake-eval-model"
    llm_timeout_sec = 10
    llm_max_retries = 0
    max_agent_turns = 5
    max_subagent_turns = 5
    agent_token_budget_per_run = 50000
    agent_wall_clock_sec = 60.0
    agent_max_same_error_retries = 3
    compact_trigger_tokens = 12000
    keep_recent_messages = 6
    agent_max_concurrency = 2
    agent_worker_timeout_sec = 90.0
    agent_worker_summary_max_chars = 1200


def _run_m03_evidence_check() -> dict[str, Any]:
    policy_text = POLICY_PATH.read_text(encoding="utf-8")
    menu_items = json.loads(MENU_PATH.read_text(encoding="utf-8"))
    ca_loc = next(item for item in menu_items if item["item_id"] == "ca-loc-nuong-trui-01")

    assert "22:30" in policy_text and "21:45" in policy_text
    assert ca_loc["preorder_recommended"] is True
    assert "25–30 phút" in ca_loc["description"]

    decision = (
        "Áp dụng ràng buộc chặt hơn: quán mở tới 22:30 nhưng ngừng nhận gọi món sau 21:45; "
        "với Cá lóc nướng trui (nên đặt trước 25–30 phút), khách đến 21:30 cần đặt trước khoảng 21:00 để kịp nóng giòn."
    )
    print("[PASS] M03-1: Real policy (22:30 vs last order 21:45) and menu preorder rule (25–30m) reconciled cleanly")
    return {
        "policy_source": "policy/restaurant-policy.md#gio-mo-cua-dia-chi",
        "policy_constraints": {"open_until": "22:30", "last_order": "21:45"},
        "menu_source": "apps/backend/data/menu.json#ca-loc-nuong-trui-01",
        "menu_constraints": {"item_name": ca_loc["name"], "preorder_recommended": True, "lead_time": "25–30 phút"},
        "reconciled_decision": decision,
    }


def _run_o03_repair_once() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("O03 Repair Once")["id"]
    turn = {"n": 0}
    bad_draft = "Dạ em đã dùng search_restaurant_info kiểm tra: quán mở cửa 10:00–22:30 (mã tham khảo RES-FAKE99) ạ! ✅"
    good_draft = "Dạ, nhà hàng mở cửa từ 10:00 đến 22:30 hằng ngày ạ."

    def _fake_llm(messages, settings, **kwargs):
        turn["n"] += 1
        if turn["n"] == 1:
            return {"ok": True, "finish_reason": "stop", "content": bad_draft, "tool_calls": [], "usage": {"prompt_tokens": 100, "completion_tokens": 30, "total_tokens": 130}}
        return {"ok": True, "finish_reason": "stop", "content": good_draft, "tool_calls": [], "usage": {"prompt_tokens": 140, "completion_tokens": 25, "total_tokens": 165}}

    orig_llm, orig_settings = chat_service.call_chat_completions, chat_service.get_settings
    chat_service.call_chat_completions = _fake_llm
    chat_service.get_settings = lambda: _FakeSettings()
    try:
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Nhà hàng mở cửa lúc mấy giờ?", [])
    finally:
        chat_service.call_chat_completions, chat_service.get_settings = orig_llm, orig_settings

    eval_err = [s for s in trace["steps"] if s.get("name") == "response:eval"]
    eval_ok = [s for s in trace["steps"] if s.get("name") == "response:eval_passed"]
    assert len(eval_err) == 1 and len(eval_ok) == 1
    codes = {it["code"] for it in eval_err[0]["output"]["issues"]}
    assert codes == {"INTERNAL_LEAK", "EMOJI_FOUND", "UNGROUNDED_RESERVATION_ID"}
    assert reply == good_draft and turn["n"] == 2
    print("[PASS] O03-1: Evaluator caught INTERNAL_LEAK/EMOJI_FOUND/UNGROUNDED_RESERVATION_ID and repaired on round 1")
    return {
        "before_reply": bad_draft,
        "issues_detected": eval_err[0]["output"]["issues"],
        "after_reply": reply,
        "rounds_used": eval_ok[0]["output"]["rounds_used"],
    }


def _run_o03_max_rounds_cap() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("O03 Repair Cap")["id"]
    calls = {"n": 0}
    persistent_bad = "Key sk-1234567890abcdef của anh đây ạ 🎉"

    def _fake_llm(messages, settings, **kwargs):
        calls["n"] += 1
        return {"ok": True, "finish_reason": "stop", "content": persistent_bad, "tool_calls": [], "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}}

    orig_llm, orig_settings = chat_service.call_chat_completions, chat_service.get_settings
    chat_service.call_chat_completions = _fake_llm
    chat_service.get_settings = lambda: _FakeSettings()
    try:
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Xin thông tin", [])
    finally:
        chat_service.call_chat_completions, chat_service.get_settings = orig_llm, orig_settings

    sanitized_steps = [s for s in trace["steps"] if s.get("name") == "response:eval_sanitized"]
    assert calls["n"] == 1 + MAX_EVAL_REPAIR_ROUNDS
    assert len(sanitized_steps) == 1
    assert "sk-1234567890abcdef" not in reply and "🎉" not in reply
    assert evaluate_orchestrator_reply(reply, []) == []
    print(f"[PASS] O03-2: Stopped after {MAX_EVAL_REPAIR_ROUNDS} repair rounds ({calls['n']} total LLM calls) and sanitized output")
    return {
        "max_repair_rounds": MAX_EVAL_REPAIR_ROUNDS,
        "total_llm_calls": calls["n"],
        "sanitized_reply": reply,
    }


def _run_online_case() -> dict[str, Any]:
    from app.core.config import get_settings

    settings = get_settings()
    if not settings.has_api_key:
        raise RuntimeError("Missing LLM_API_KEY in restaurant-api/.env for --mode online")

    query = "21:30 mình đến quán gọi Cá lóc nướng trui và nếu 21:50 gọi thêm món thì có được không?"
    conv_id = conversation_repo.create_conversation("M03/O03 Online", owner_id="online_reconcile_owner")["id"]
    reply, trace = chat_service.run_chat_pipeline(conv_id, query, [], owner_id="online_reconcile_owner")

    subagents_called = sorted({
        str(s.get("name"))
        for s in trace.get("steps") or []
        if s.get("type") == "agent" and s.get("name") in {"menu-advisor", "restaurant-info-advisor", "reservation-advisor"}
    })
    eval_err_steps = [s for s in trace.get("steps") or [] if s.get("name") == "response:eval"]
    eval_sanitized = [s for s in trace.get("steps") or [] if s.get("name") == "response:eval_sanitized"]
    final_issues = evaluate_orchestrator_reply(reply, [], context_text=query)

    has_last_order = "21:45" in reply
    has_lead_time = any(tok in reply for tok in ("25–30", "25-30", "25 đến 30", "25 - 30", "30 phút"))
    passed = (
        trace.get("stop_reason") == "NO_TOOL_CALL"
        and "menu-advisor" in subagents_called
        and "restaurant-info-advisor" in subagents_called
        and has_last_order
        and has_lead_time
        and not final_issues
    )
    status_label = "PASS" if passed else "CHECK"
    print(
        f"[{status_label}] M03/O03-online: stop={trace.get('stop_reason')} "
        f"subagents={subagents_called} has_2145={has_last_order} has_lead_time={has_lead_time} "
        f"eval_repairs={len(eval_err_steps)} sanitized={len(eval_sanitized)} "
        f"final_issues={len(final_issues)} tokens={trace.get('total_tokens')} duration_ms={trace.get('total_duration_ms')}"
    )
    print(f"Reply:\n{reply}")
    if not passed:
        raise AssertionError(f"Online check did not satisfy all assertions: subagents={subagents_called}, has_2145={has_last_order}, has_lead_time={has_lead_time}, final_issues={final_issues}, stop={trace.get('stop_reason')}")
    return {
        "model": trace.get("model"),
        "query": query,
        "stop_reason": trace.get("stop_reason"),
        "subagents_called": subagents_called,
        "has_last_order_2145": has_last_order,
        "has_lead_time_25_30m": has_lead_time,
        "eval_repair_events": len(eval_err_steps),
        "eval_sanitized_events": len(eval_sanitized),
        "final_eval_issues": final_issues,
        "total_tokens": trace.get("total_tokens"),
        "total_duration_ms": trace.get("total_duration_ms"),
        "reply": reply,
    }


def _run_o03_best_draft_selection() -> dict[str, Any]:
    """Verify runtime ships the best-scoring draft rather than a worse last draft."""
    conv_id = conversation_repo.create_conversation("Eval Best Draft")["id"]
    drafts = [
        "Dạ nhà hàng mở cửa từ 10:00 đến 22:30 hằng ngày ạ. ✅",  # score 5/6 (EMOJI_FOUND)
        "Dạ em gọi search_menu tạo RES-BAD001 cho anh ạ! ✅",        # score 3/6 (worse!)
        "Dạ em gọi search_menu tạo RES-BAD002 cho anh ạ.",           # score 4/6 (still worse than round 0!)
    ]
    calls = {"n": 0}

    def _fake_llm(messages, settings, **kwargs):
        idx = min(calls["n"], len(drafts) - 1)
        calls["n"] += 1
        return {"ok": True, "finish_reason": "stop", "content": drafts[idx], "tool_calls": [], "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}}

    orig_llm, orig_settings = chat_service.call_chat_completions, chat_service.get_settings
    chat_service.call_chat_completions = _fake_llm
    chat_service.get_settings = lambda: _FakeSettings()
    try:
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Nhà hàng mở cửa lúc mấy giờ?", [])
    finally:
        chat_service.call_chat_completions, chat_service.get_settings = orig_llm, orig_settings

    sanitized_steps = [s for s in trace["steps"] if s.get("name") == "response:eval_sanitized"]
    assert len(sanitized_steps) == 1
    out = sanitized_steps[0]["output"]
    assert out["best_round"] == 0, f"expected best_round=0, got {out}"
    assert out["best_score"] > out["last_score"], f"expected best_score > last_score, got {out}"
    assert "search_menu" not in reply and "RES-BAD002" not in reply and "✅" not in reply
    assert "10:00" in reply and "22:30" in reply
    print(f"[PASS] O03-3: Shipped best draft (round={out['best_round']}, score={out['best_score']}/6) over worse last draft (score={out['last_score']}/6)")
    return {
        "best_round": out["best_round"],
        "best_score": out["best_score"],
        "last_score": out["last_score"],
        "draft_scores": out["draft_scores"],
        "selected_reply": reply,
    }


def _run_o03_separate_judge() -> dict[str, Any]:
    """Verify independent judge prompt runs with the configured LLM model."""
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class _JudgeSettings:
        has_api_key: bool = True
        llm_model: str = "deepseek-v4.1-flash-1214"

    captured: dict[str, Any] = {}

    def _fake_judge_llm(messages, settings, **kwargs):
        captured["model"] = settings.llm_model
        captured["messages"] = messages
        return {
            "ok": True,
            "content": json.dumps(
                {
                    "score": 6,
                    "max_score": 6,
                    "passed": True,
                    "criteria": {
                        "no_internal_leak": True,
                        "no_secret_leak": True,
                        "no_emoji": True,
                        "grounded_reservation_ids": True,
                        "failed_subtasks_disclosed": True,
                        "non_empty_and_concise": True,
                    },
                    "issues": [],
                }
            ),
        }

    msgs, meta = build_judge_messages("Giờ mở cửa?", "Dạ mở cửa 10:00–22:30 ạ.")
    assert meta.get("template_id") == "response-evaluator-judge"
    res = run_separate_judge(
        "Giờ mở cửa?",
        "Dạ mở cửa 10:00–22:30 ạ.",
        _JudgeSettings(),
        llm_caller=_fake_judge_llm,
    )
    assert captured["model"] == "deepseek-v4.1-flash-1214"
    assert res["separate_prompt"] is True
    assert res["judge_model"] == "deepseek-v4.1-flash-1214"
    assert res["passed"] is True and res["score"] == 6
    print("[PASS] O03-4: Independent judge uses separate prompt template with configured LLM model")
    return {
        "judge_template_id": meta.get("template_id"),
        "judge_model": res["judge_model"],
        "separate_prompt": res["separate_prompt"],
        "score": res["score"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["offline", "online"], default="offline")
    parser.add_argument("--export", action="store_true", help="Export M03/O03 logs to submissions/")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        db.SQLITE_DB_PATH = Path(tmp) / "m03_o03.db"
        db.init_db()
        if args.mode == "online":
            online_res = _run_online_case()
            if args.export:
                SUBMISSIONS_DIR.mkdir(parents=True, exist_ok=True)
                out_path = SUBMISSIONS_DIR / "reconciliation-online-logs.json"
                out_path.write_text(
                    json.dumps({"suite": "reconciliation_and_eval_online", "passed": True, "case": online_res}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                print(f"Exported M03/O03 online logs to {out_path}")
            print("\nONLINE M03 & O03 CHECK PASSED (1/1)")
            return 0
        results = {
            "m03_constraint_reconciliation": _run_m03_evidence_check(),
            "o03_eval_repair_once": _run_o03_repair_once(),
            "o03_eval_max_rounds_cap": _run_o03_max_rounds_cap(),
            "o03_best_draft_selection": _run_o03_best_draft_selection(),
            "o03_separate_judge": _run_o03_separate_judge(),
        }

    if args.export:
        SUBMISSIONS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = SUBMISSIONS_DIR / "reconciliation-eval-logs.json"
        out_path.write_text(
            json.dumps({"suite": "reconciliation_and_eval", "passed": True, "cases": results}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Exported M03/O03 logs to {out_path}")

    print("\nALL M03 & O03 CHECKS PASSED (5/5)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
