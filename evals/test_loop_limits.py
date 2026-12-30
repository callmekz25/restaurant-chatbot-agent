"""Deterministic offline verification for A01 (Agent Loop Limits & Explicit Stop Reasons).

Tests:
  1. MAX_INVOCATIONS when orchestrator exceeds MAX_AGENT_TURNS.
  2. MAX_SUBAGENT_TURNS when a subagent exceeds MAX_SUBAGENT_TURNS.
  3. TOKEN_BUDGET_EXCEEDED when cumulative tokens exceed `agent_token_budget_per_run`.
  4. TIME_LIMIT_EXCEEDED when wall-clock runtime exceeds `agent_wall_clock_sec`.
  5. NO_PROGRESS_DETECTED when the same `(tool_name, args)` fails consecutively.
  6. HTTP_500, TOKEN_LIMIT, and EMPTY_RESPONSE never fail silently.

Run:
  cd restaurant-api && .venv/bin/python evals/test_loop_limits.py --export
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.core.config import get_settings  # noqa: E402
from app.repositories import conversation_repo, db  # noqa: E402
from app.services import chat_service  # noqa: E402
from app.services.plan_state import load_resumable_plan  # noqa: E402

SUBMISSIONS_DIR = REPO_ROOT / "submissions"


def _tool_call(call_id: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}


def _ok_msg(
    content: str = "",
    tool_calls: list[dict[str, Any]] | None = None,
    *,
    tokens: int = 100,
    finish_reason: str | None = None,
) -> dict[str, Any]:
    raw: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls:
        raw["tool_calls"] = tool_calls
    return {
        "ok": True,
        "content": content,
        "tool_calls": tool_calls or [],
        "raw_message": raw,
        "finish_reason": finish_reason or ("tool_calls" if tool_calls else "stop"),
        "usage": {"prompt_tokens": tokens // 2, "completion_tokens": tokens - tokens // 2, "total_tokens": tokens},
    }


def _test_max_invocations() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A01 Max Invocations")["id"]
    calls = {"llm": 0}

    def loop_llm(messages, settings, tools=None, **kwargs):
        calls["llm"] += 1
        return _ok_msg(
            tool_calls=[_tool_call(f"tc_{calls['llm']}", "delegate_agent", {"agent_name": "menu-advisor", "task": f"Lặp {calls['llm']}"})],
            tokens=120,
        )

    def ok_sub(*args, **kwargs):
        return {"is_error": False, "agent": "menu-advisor", "result": "OK"}

    with (
        patch.object(chat_service, "call_chat_completions", loop_llm),
        patch.object(chat_service, "_run_subagent_loop", ok_sub),
    ):
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Tư vấn menu", [])

    assert calls["llm"] == get_settings().max_agent_turns
    assert trace["stop_reason"] == "MAX_INVOCATIONS"
    assert trace["error_code"] == "MAX_INVOCATIONS"
    assert reply == chat_service.STOP_REASON_MESSAGES["MAX_INVOCATIONS"]
    paused = load_resumable_plan(conv_id)
    assert paused is not None and paused.pause_reason == "MAX_INVOCATIONS"
    print("[PASS] A01-1: MAX_INVOCATIONS stopped after 5 turns and paused checkpoint")
    return {
        "stop_reason": trace["stop_reason"],
        "error_code": trace["error_code"],
        "llm_calls": calls["llm"],
        "total_tokens": trace["total_tokens"],
        "reply": reply,
    }


def _test_max_subagent_turns() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A01 Max Subagent Turns")["id"]
    sub_turns = {"n": 0}

    def fake_llm(messages, settings, tools=None, **kwargs):
        if tools and any(t["function"]["name"] == "delegate_agent" for t in tools):
            return _ok_msg(
                tool_calls=[_tool_call("d1", "delegate_agent", {"agent_name": "menu-advisor", "task": "Tìm món"})],
                tokens=80,
            )
        sub_turns["n"] += 1
        # Alternate arguments so NO_PROGRESS_DETECTED doesn't fire before MAX_SUBAGENT_TURNS.
        return _ok_msg(
            tool_calls=[_tool_call(f"s_{sub_turns['n']}", "load_skill", {"skill_name": f"missing_skill_{sub_turns['n']}"})],
            tokens=80,
        )

    with patch.object(chat_service, "call_chat_completions", fake_llm):
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Tìm món", [])

    assert sub_turns["n"] == get_settings().max_subagent_turns
    assert trace["stop_reason"] == "CHECKPOINT_PAUSED"
    assert "vượt giới hạn số lượt" in reply
    paused = load_resumable_plan(conv_id)
    assert paused is not None and paused.pause_reason == "MAX_SUBAGENT_TURNS"
    print("[PASS] A01-2: MAX_SUBAGENT_TURNS stopped after 5 subagent turns and paused checkpoint")
    return {
        "stop_reason": trace["stop_reason"],
        "pause_reason": paused.pause_reason,
        "subagent_llm_calls": sub_turns["n"],
        "total_tokens": trace["total_tokens"],
        "reply": reply,
    }


def _test_token_budget_exceeded() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A01 Token Budget")["id"]
    base = get_settings()
    tight = replace(base, agent_token_budget_per_run=1000, agent_wall_clock_sec=60.0)
    calls = {"llm": 0}

    def heavy_llm(messages, settings, tools=None, **kwargs):
        calls["llm"] += 1
        return _ok_msg(
            tool_calls=[_tool_call(f"t_{calls['llm']}", "delegate_agent", {"agent_name": "menu-advisor", "task": "Tra cứu"})],
            tokens=650,
        )

    def ok_sub(*args, **kwargs):
        return {"is_error": False, "agent": "menu-advisor", "result": "OK"}

    with (
        patch.object(chat_service, "get_settings", lambda: tight),
        patch.object(chat_service, "call_chat_completions", heavy_llm),
        patch.object(chat_service, "_run_subagent_loop", ok_sub),
    ):
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Tra cứu dài", [])

    assert trace["stop_reason"] == "TOKEN_BUDGET_EXCEEDED"
    assert trace["error_code"] == "TOKEN_BUDGET_EXCEEDED"
    assert trace["total_tokens"] == 1300
    assert calls["llm"] == 2
    assert reply == chat_service.STOP_REASON_MESSAGES["TOKEN_BUDGET_EXCEEDED"]
    paused = load_resumable_plan(conv_id)
    assert paused is not None and paused.pause_reason == "TOKEN_BUDGET_EXCEEDED"
    print("[PASS] A01-3: TOKEN_BUDGET_EXCEEDED stopped at 1300/1000 tokens and paused checkpoint")
    return {
        "stop_reason": trace["stop_reason"],
        "error_code": trace["error_code"],
        "token_budget": tight.agent_token_budget_per_run,
        "total_tokens": trace["total_tokens"],
        "llm_calls": calls["llm"],
        "reply": reply,
    }


def _test_time_limit_exceeded() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A01 Time Limit")["id"]
    base = get_settings()
    tight = replace(base, agent_token_budget_per_run=50000, agent_wall_clock_sec=0.15)
    calls = {"llm": 0}

    def slow_llm(messages, settings, tools=None, **kwargs):
        calls["llm"] += 1
        time.sleep(0.2)
        return _ok_msg(
            tool_calls=[_tool_call(f"d_{calls['llm']}", "delegate_agent", {"agent_name": "menu-advisor", "task": "Chậm"})],
            tokens=100,
        )

    def ok_sub(*args, **kwargs):
        return {"is_error": False, "agent": "menu-advisor", "result": "OK"}

    with (
        patch.object(chat_service, "get_settings", lambda: tight),
        patch.object(chat_service, "call_chat_completions", slow_llm),
        patch.object(chat_service, "_run_subagent_loop", ok_sub),
    ):
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Tra cứu chậm", [])

    assert trace["stop_reason"] == "TIME_LIMIT_EXCEEDED"
    assert trace["error_code"] == "TIME_LIMIT_EXCEEDED"
    assert calls["llm"] == 1
    assert reply == chat_service.STOP_REASON_MESSAGES["TIME_LIMIT_EXCEEDED"]
    paused = load_resumable_plan(conv_id)
    assert paused is not None and paused.pause_reason == "TIME_LIMIT_EXCEEDED"
    print("[PASS] A01-4: TIME_LIMIT_EXCEEDED stopped after exceeding 0.15s deadline and paused checkpoint")
    return {
        "stop_reason": trace["stop_reason"],
        "error_code": trace["error_code"],
        "wall_clock_limit_sec": tight.agent_wall_clock_sec,
        "duration_ms": trace["total_duration_ms"],
        "llm_calls": calls["llm"],
        "reply": reply,
    }


def _test_no_progress_detected() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A01 No Progress")["id"]
    sub_turns = {"n": 0}

    def repeating_llm(messages, settings, tools=None, **kwargs):
        if tools and any(t["function"]["name"] == "delegate_agent" for t in tools):
            return _ok_msg(
                tool_calls=[_tool_call("d1", "delegate_agent", {"agent_name": "menu-advisor", "task": "Tìm"})],
                tokens=80,
            )
        sub_turns["n"] += 1
        return _ok_msg(
            tool_calls=[_tool_call(f"r_{sub_turns['n']}", "load_skill", {"skill_name": "does_not_exist"})],
            tokens=80,
        )

    with patch.object(chat_service, "call_chat_completions", repeating_llm):
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Tìm món lặp lỗi", [])

    expected_repeats = get_settings().agent_max_same_error_retries
    assert sub_turns["n"] == expected_repeats
    assert trace["stop_reason"] == "CHECKPOINT_PAUSED"
    assert reply == chat_service.STOP_REASON_MESSAGES["NO_PROGRESS_DETECTED"]
    paused = load_resumable_plan(conv_id)
    assert paused is not None and paused.pause_reason == "NO_PROGRESS_DETECTED"
    print(f"[PASS] A01-5: NO_PROGRESS_DETECTED stopped after {expected_repeats} identical failing tool calls")
    return {
        "stop_reason": trace["stop_reason"],
        "pause_reason": paused.pause_reason,
        "subagent_llm_calls": sub_turns["n"],
        "reply": reply,
    }


def _test_explicit_error_stop_reasons() -> dict[str, Any]:
    cases: dict[str, Any] = {}
    scenarios = [
        ("HTTP_500", lambda *a, **kw: {"ok": False, "error_code": "HTTP_500", "error": "Upstream error", "content": "", "tool_calls": [], "usage": {}}),
        ("TOKEN_LIMIT", lambda *a, **kw: _ok_msg(content="Dạ...", finish_reason="length", tokens=100)),
        ("EMPTY_RESPONSE", lambda *a, **kw: _ok_msg(content="   ", finish_reason="stop", tokens=50)),
    ]
    for expected, fn in scenarios:
        conv_id = conversation_repo.create_conversation(f"A01 {expected}")["id"]
        with patch.object(chat_service, "call_chat_completions", fn):
            reply, trace = chat_service.run_chat_pipeline(conv_id, "Xin chào", [])
        assert trace["stop_reason"] == expected, f"expected {expected}, got {trace['stop_reason']}"
        assert trace["error_code"] == expected
        assert bool(reply.strip())
        cases[expected] = {"stop_reason": trace["stop_reason"], "error_code": trace["error_code"]}
    print("[PASS] A01-6: HTTP_500, TOKEN_LIMIT, EMPTY_RESPONSE reported explicitly (no silent errors)")
    return cases


def _test_cost_tracking_inline() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("Cost Tracking")["id"]
    base = get_settings()
    priced = replace(
        base,
        llm_price_per_1m_input_usd=0.27,
        llm_price_per_1m_output_usd=1.10,
    )

    def ok_llm(*args, **kwargs):
        return {
            "ok": True,
            "content": "Dạ nhà hàng mở cửa từ 10:00 đến 22:30 hằng ngày ạ.",
            "tool_calls": [],
            "raw_message": {"role": "assistant", "content": "Dạ nhà hàng mở cửa từ 10:00 đến 22:30 hằng ngày ạ."},
            "finish_reason": "stop",
            "usage": {"prompt_tokens": 50000, "completion_tokens": 2000, "total_tokens": 52000},
        }

    with (
        patch.object(chat_service, "get_settings", lambda: priced),
        patch.object(chat_service, "call_chat_completions", ok_llm),
    ):
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Hỏi giờ mở cửa", [])

    assert trace["stop_reason"] == "NO_TOOL_CALL"
    assert "10:00" in reply
    cost = trace.get("cost") or {}
    assert cost["estimated_cost_usd"] == 0.0157
    root_steps = [s for s in trace["steps"] if s["type"] == "agent" and not s.get("parent_id")]
    assert root_steps and root_steps[0]["output"]["cost"]["estimated_cost_usd"] == 0.0157
    print(f"[PASS] A01-7: Estimated cost recorded inline (${cost['estimated_cost_usd']:.4f}) with no extra step")
    return cost


def _test_kill_switch() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A01 Kill Switch")["id"]
    paused_settings = replace(get_settings(), agent_kill_switch=True)
    calls = {"llm": 0}

    def fail_if_called(*args, **kwargs):
        calls["llm"] += 1
        raise AssertionError("LLM must not be called when AGENT_KILL_SWITCH=true")

    with (
        patch.object(chat_service, "get_settings", lambda: paused_settings),
        patch.object(chat_service, "call_chat_completions", fail_if_called),
    ):
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Đặt bàn 4 người tối nay", [])

    assert calls["llm"] == 0
    assert trace["stop_reason"] == "SERVICE_PAUSED"
    assert trace["error_code"] == "SERVICE_PAUSED"
    assert "0909-123-456" in reply
    assert any(s["name"] == "kill_switch:active" and s["status"] == "blocked" for s in trace["steps"])
    print("[PASS] A01-8: AGENT_KILL_SWITCH=true returned SERVICE_PAUSED with 0 LLM calls")
    return {"stop_reason": trace["stop_reason"], "llm_calls": calls["llm"], "reply": reply}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", action="store_true", help="Export A01 limit logs to submissions/")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        orig_db = db.SQLITE_DB_PATH
        db.SQLITE_DB_PATH = Path(tmp) / "a01_test.db"
        try:
            db.init_db()
            results = {
                "max_invocations": _test_max_invocations(),
                "max_subagent_turns": _test_max_subagent_turns(),
                "token_budget_exceeded": _test_token_budget_exceeded(),
                "time_limit_exceeded": _test_time_limit_exceeded(),
                "no_progress_detected": _test_no_progress_detected(),
                "explicit_error_stop_reasons": _test_explicit_error_stop_reasons(),
                "cost_tracking_inline": _test_cost_tracking_inline(),
                "kill_switch": _test_kill_switch(),
            }
        finally:
            db.SQLITE_DB_PATH = orig_db

    if args.export:
        SUBMISSIONS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = SUBMISSIONS_DIR / "loop-limit-logs.json"
        out_path.write_text(
            json.dumps({"suite": "a01_loop_limits", "passed": True, "cases": results}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Exported A01 logs to {out_path}")

    print("\nALL A01 LOOP LIMIT CHECKS PASSED (8/8)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
