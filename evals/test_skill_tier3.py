"""Deterministic offline tests for 3-tier progressive disclosure skill loading (S02 / H02).

Verifies:
  1. Tier-1 metadata discovery exposes resource paths (`references/`, `assets/`) without embedding bodies.
  2. Tier-2 `load_skill` returns `instructions`, `unlocked_tools`, and `resources`, unlocking `read_skill_resource`.
  3. Tier-3 `read_skill_resource` is blocked before `load_skill` (`SKILL_NOT_LOADED`) and allowed after `load_skill`.
  4. Security boundaries block path traversal (`..`, leading `/`), disallowed dirs (`scripts/`, `SKILL.md`),
     and cross-skill access (`TOOL_NOT_ALLOWED`).
  5. End-to-end `_run_subagent_loop` runs Tier-1 -> Tier-2 -> Tier-3 cleanly, records trace, prunes stale
     resource payloads, and `response_evaluator` catches `read_skill_resource` leaks.

Run:
  cd restaurant-api && .venv/bin/python evals/test_skill_tier3.py
"""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.core.agent_loader import load_agents, load_skills, read_skill_resource  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.services import chat_service  # noqa: E402
from app.services.context_compaction import prune_stale_tool_messages  # noqa: E402
from app.services.response_evaluator import score_orchestrator_reply  # noqa: E402
from app.services.tool_gate import GateContext, authorize_and_execute  # noqa: E402
from app.services.trace_service import ExecutionTracer  # noqa: E402
from mcp_server.schemas import to_openai_tools_for_skills  # noqa: E402


def _tool_call(call_id: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)},
    }


def _ok_msg(*, content: str = "", tool_calls: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    raw: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls:
        raw["tool_calls"] = tool_calls
    return {
        "ok": True,
        "content": content,
        "tool_calls": tool_calls or [],
        "raw_message": raw,
        "finish_reason": "tool_calls" if tool_calls else "stop",
        "usage": {"prompt_tokens": 100, "completion_tokens": 40, "total_tokens": 140},
    }


def main() -> int:
    agents = load_agents()
    skills = load_skills()

    # 1. Tier-1 discovery metadata
    res_guard = skills["reservation-guard"]
    assert "references/deposit-and-safety.md" in res_guard["references"]
    assert "assets/booking-summary-template.txt" in res_guard["assets"]
    assert "scripts/validate_booking.py" in res_guard["scripts"]
    assert "scripts/validate_booking.py" not in res_guard["resources"]

    allowed_res = chat_service._agent_allowed_skills(agents["reservation-advisor"], skills)
    sub_prompt = chat_service._build_subagent_system_prompt(
        agents["reservation-advisor"], allowed_res, "2026-12-31 12:00", "conv_t3"
    )
    assert "references/deposit-and-safety.md" in sub_prompt
    assert "assets/booking-summary-template.txt" in sub_prompt
    assert "TÓM TẮT XÁC NHẬN ĐẶT BÀN" not in sub_prompt  # Tier-3 content must NOT be in Tier-1 prompt
    print("[PASS] T3-1: Tier-1 metadata lists resource filenames without loading file contents")

    # 2. Schema progressive disclosure (locked before load_skill, unlocked after)
    avail_res = {k: list(v.get("resources") or []) for k, v in allowed_res.items() if v.get("resources")}
    tools_before = to_openai_tools_for_skills(list(allowed_res), set(), set(), available_resources=avail_res)
    names_before = [t["function"]["name"] for t in tools_before]
    assert names_before == ["load_skill"]

    tools_after = to_openai_tools_for_skills(
        list(allowed_res), {"reservation-guard"}, set(), available_resources=avail_res
    )
    names_after = [t["function"]["name"] for t in tools_after]
    assert "read_skill_resource" in names_after
    res_tool = next(t for t in tools_after if t["function"]["name"] == "read_skill_resource")
    assert res_tool["function"]["strict"] is True
    assert "references/deposit-and-safety.md" in res_tool["function"]["parameters"]["properties"]["path"]["enum"]
    print("[PASS] T3-2: read_skill_resource schema unlocked only after load_skill with strict enum")

    # 3. Direct loader & security boundaries (path traversal, scripts/, missing file)
    norm, content = read_skill_resource("reservation-guard", "references/deposit-and-safety.md", skills=skills)
    assert norm == "references/deposit-and-safety.md" and len(content) > 20
    for bad_path in (
        "../reservation-guard/SKILL.md",
        "../../.env",
        "/etc/passwd",
        "scripts/validate_booking.py",
        "SKILL.md",
    ):
        try:
            read_skill_resource("reservation-guard", bad_path, skills=skills)
            raise AssertionError(f"Expected PermissionError for {bad_path}")
        except PermissionError:
            pass
    try:
        read_skill_resource("reservation-guard", "references/nonexistent.md", skills=skills)
        raise AssertionError("Expected FileNotFoundError")
    except FileNotFoundError:
        pass
    print("[PASS] T3-3: read_skill_resource reads references/assets and blocks traversal & scripts/")

    # 4. Gate enforcement: before load_skill, cross-skill scope, after load_skill
    trace = ExecutionTracer(None)
    menu_allowed = chat_service._agent_allowed_skills(agents["menu-advisor"], skills)
    gate_before = GateContext(
        caller_role="subagent",
        caller_name="menu-advisor",
        conversation_id="conv_t3",
        trace=trace,
        allowed_skills=menu_allowed,
        loaded_skills={},
        unlocked_tools=set(),
        allow_write=False,
    )
    blocked_unloaded = authorize_and_execute(
        gate_before,
        "read_skill_resource",
        {"skill_name": "dietary-menu-advisor", "path": "references/dietary-and-allergy-guide.md"},
        read_skill_resource_handler=lambda a: chat_service._handle_read_skill_resource(trace, a, menu_allowed),
    )
    assert blocked_unloaded["is_error"] and blocked_unloaded["error_code"] == "SKILL_NOT_LOADED"

    blocked_cross = authorize_and_execute(
        gate_before,
        "read_skill_resource",
        {"skill_name": "reservation-guard", "path": "references/deposit-and-safety.md"},
        read_skill_resource_handler=lambda a: chat_service._handle_read_skill_resource(trace, a, menu_allowed),
    )
    assert blocked_cross["is_error"] and blocked_cross["error_code"] == "TOOL_NOT_ALLOWED"
    assert blocked_cross["retryable"] is False

    gate_after = GateContext(
        caller_role="subagent",
        caller_name="menu-advisor",
        conversation_id="conv_t3",
        trace=trace,
        allowed_skills=menu_allowed,
        loaded_skills={"dietary-menu-advisor": "step_sk1"},
        unlocked_tools={"search_menu"},
        allow_write=False,
    )
    ok_res = authorize_and_execute(
        gate_after,
        "read_skill_resource",
        {"skill_name": "dietary-menu-advisor", "path": "references/dietary-and-allergy-guide.md"},
        read_skill_resource_handler=lambda a: chat_service._handle_read_skill_resource(trace, a, menu_allowed),
    )
    assert ok_res["is_error"] is False
    assert ok_res["path"] == "references/dietary-and-allergy-guide.md"
    assert len(ok_res["content"]) > 20
    print("[PASS] T3-4: tool_gate enforces SKILL_NOT_LOADED, cross-skill TOOL_NOT_ALLOWED, and post-load allow")

    # 5. End-to-end _run_subagent_loop: Tier-1 -> Tier-2 (load_skill) -> Tier-3 (read_skill_resource)
    loop_trace = ExecutionTracer(None)
    turn_idx = {"n": 0}
    seen_tool_names: list[list[str]] = []

    def _fake_llm(messages, settings, tools=None, **kwargs):
        turn_idx["n"] += 1
        seen_tool_names.append([t["function"]["name"] for t in (tools or [])])
        if turn_idx["n"] == 1:
            return _ok_msg(tool_calls=[_tool_call("c1", "load_skill", {"skill_name": "reservation-guard"})])
        if turn_idx["n"] == 2:
            return _ok_msg(
                tool_calls=[
                    _tool_call(
                        "c2",
                        "read_skill_resource",
                        {"skill_name": "reservation-guard", "path": "assets/booking-summary-template.txt"},
                    )
                ]
            )
        return _ok_msg(content="Đã nạp mẫu tóm tắt xác nhận đặt bàn thành công.")

    settings = replace(get_settings(), llm_api_key="test-key", max_subagent_turns=5)
    with patch.object(chat_service, "call_chat_completions", side_effect=_fake_llm):
        loop_out = chat_service._run_subagent_loop(
            loop_trace,
            settings,
            "reservation-advisor",
            "Kiểm tra mẫu tóm tắt đặt bàn",
            [],
            "conv_t3_loop",
            "2026-12-31 12:00",
            agents,
            skills,
        )
    assert loop_out["is_error"] is False
    assert "read_skill_resource" not in seen_tool_names[0]
    assert "read_skill_resource" in seen_tool_names[1]
    all_steps = list(loop_trace._steps.values())
    res_steps = [s for s in all_steps if s["type"] == "tool" and s["name"] == "read_skill_resource"]
    assert len(res_steps) == 1 and res_steps[0]["status"] == "ok"
    skill_steps = [s for s in all_steps if s["type"] == "skill" and s["status"] == "ok"]
    assert [s["name"] for s in skill_steps] == ["reservation-guard"]  # doesn't pollute actual_skills
    print("[PASS] T3-5: _run_subagent_loop executes Tier-1 -> Tier-2 -> Tier-3 and records clean trace")

    # 6. Stale tool pruning + evaluator internal-name leak check
    long_content = "Nội dung chi tiết " * 60
    msgs = [
        {"role": "tool", "tool_call_id": "t1", "content": json.dumps({"is_error": False, "skill": "reservation-guard", "path": "references/deposit-and-safety.md", "content": long_content}, ensure_ascii=False)},
        {"role": "assistant", "content": "ok"},
        {"role": "tool", "tool_call_id": "t2", "content": json.dumps({"is_error": False, "skill": "reservation-guard", "path": "assets/booking-summary-template.txt", "content": long_content}, ensure_ascii=False)},
    ]
    pruned_msgs, stats = prune_stale_tool_messages(msgs, keep_recent=1)
    assert stats["pruned_count"] == 1
    first_stub = json.loads(pruned_msgs[0]["content"])
    assert first_stub["pruned"] is True and first_stub["path"] == "references/deposit-and-safety.md"

    eval_res = score_orchestrator_reply("Em đã gọi read_skill_resource để kiểm tra chính sách ạ.")
    assert any(i["code"] == "INTERNAL_LEAK" for i in eval_res["issues"])
    print("[PASS] T3-6: context compaction prunes stale Tier-3 payloads and evaluator catches internal leak")

    print("\nALL 6 TIER-3 SKILL LOADING TESTS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
