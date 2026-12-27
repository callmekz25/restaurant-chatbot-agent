"""Deterministic offline verification for A07 (Parallel Read-Only Subagents) & LLM retry policy.

Verifies:
  1. Independent read-only delegations (`menu-advisor`, `restaurant-info-advisor`)
     run concurrently in `ThreadPoolExecutor` (elapsed time < sum of individual sleeps).
  2. Write-capable `reservation-advisor` runs sequentially AFTER the parallel stage.
  3. No extra `parallel:dispatch` synthetic step is emitted in the trace.
  4. `llm_service.call_chat_completions` retries transient `HTTP_503` up to `llm_max_retries`
     and fails fast on permanent `HTTP_400`.

Run:
  cd restaurant-api && .venv/bin/python evals/test_parallel_subagents.py --export
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

from openai import APIStatusError

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.core.config import get_settings  # noqa: E402
from app.repositories import conversation_repo, db  # noqa: E402
from app.services import chat_service, llm_service  # noqa: E402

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
        "usage": {"prompt_tokens": 100, "completion_tokens": 30, "total_tokens": 130},
    }


def _test_parallel_and_sequential_ordering() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A07 Parallel")["id"]
    lock = threading.Lock()
    events: list[dict[str, Any]] = []
    t_start = time.perf_counter()

    def fake_llm(messages, settings, tools=None, **kwargs):
        if any(m.get("role") == "tool" for m in messages):
            return _ok_msg("Đã tổng hợp đủ món ăn, chính sách và tình trạng bàn trống.")
        return _ok_msg(
            tool_calls=[
                _tool_call("c1", "delegate_agent", {"agent_name": "menu-advisor", "task": "Tìm lẩu chay"}),
                _tool_call("c2", "delegate_agent", {"agent_name": "restaurant-info-advisor", "task": "Hỏi bãi đậu xe"}),
                _tool_call("c3", "delegate_agent", {"agent_name": "reservation-advisor", "task": "Kiểm tra bàn 4 khách"}),
            ]
        )

    def fake_sub(trace, settings, agent_name, task, *args, **kwargs):
        s_at = round((time.perf_counter() - t_start) * 1000, 1)
        time.sleep(0.18 if agent_name in ("menu-advisor", "restaurant-info-advisor") else 0.05)
        e_at = round((time.perf_counter() - t_start) * 1000, 1)
        with lock:
            events.append({"agent": agent_name, "thread": threading.current_thread().name, "start_ms": s_at, "end_ms": e_at})
        return {"is_error": False, "agent": agent_name, "result": f"OK:{agent_name}"}

    with (
        patch.object(chat_service, "call_chat_completions", fake_llm),
        patch.object(chat_service, "_run_subagent_loop", fake_sub),
    ):
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Hỏi lẩu chay, bãi xe và kiểm tra bàn", [])

    total_ms = round((time.perf_counter() - t_start) * 1000, 1)
    assert trace["stop_reason"] == "NO_TOOL_CALL"
    assert not any(s["name"] == "parallel:dispatch" for s in trace["steps"]), "parallel:dispatch step should be omitted"

    by_agent = {e["agent"]: e for e in events}
    # Confirm distinct worker threads and real overlap between read-only subagents
    assert by_agent["menu-advisor"]["thread"] != by_agent["restaurant-info-advisor"]["thread"]
    assert by_agent["menu-advisor"]["start_ms"] < by_agent["restaurant-info-advisor"]["end_ms"]
    assert by_agent["restaurant-info-advisor"]["start_ms"] < by_agent["menu-advisor"]["end_ms"]
    # Confirm reservation-advisor ran strictly after both read-only subagents finished
    assert by_agent["reservation-advisor"]["start_ms"] >= max(by_agent["menu-advisor"]["end_ms"], by_agent["restaurant-info-advisor"]["end_ms"]) - 5.0
    # Confirm wall-clock time is substantially faster than sequential sum (180 + 180 + 50 = 410ms)
    assert total_ms < 360.0, f"expected parallel speedup (<360ms), got {total_ms}ms"

    print(f"[PASS] A07-1: menu-advisor || restaurant-info-advisor overlapped, reservation-advisor sequential (total={total_ms}ms < 410ms)")
    return {
        "total_ms": total_ms,
        "sequential_baseline_ms": 410.0,
        "events": events,
        "reply": reply,
    }


def _make_status_error(status: int) -> APIStatusError:
    err = APIStatusError.__new__(APIStatusError)
    Exception.__init__(err, f"HTTP {status}")
    err.status_code = status
    err.message = f"HTTP {status}"
    err.body = {"error": {"message": f"err {status}"}}
    return err


def _test_llm_retry_policy() -> dict[str, Any]:
    settings = replace(get_settings(), llm_api_key="test-key", llm_max_retries=2, llm_timeout_sec=30)

    # 1. Transient 503 fails twice then succeeds on attempt 3
    attempts_503 = {"n": 0}
    fake_ok = MagicMock()
    fake_ok.model_dump.return_value = {
        "model": "test-model",
        "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "OK"}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }

    def fake_create_503(**kwargs):
        attempts_503["n"] += 1
        if attempts_503["n"] < 3:
            raise _make_status_error(503)
        return fake_ok

    mock_client_503 = MagicMock()
    mock_client_503.chat.completions.create.side_effect = fake_create_503
    with (
        patch.object(llm_service, "OpenAI", return_value=mock_client_503) as mock_ctor,
        patch.object(llm_service.time, "sleep", lambda *_: None),
    ):
        res_503 = llm_service.call_chat_completions([{"role": "user", "content": "hi"}], settings)
    assert res_503["ok"] is True and res_503["attempts"] == 3 and attempts_503["n"] == 3
    assert mock_ctor.call_args.kwargs["max_retries"] == 0

    # 2. Permanent 400 fails fast on attempt 1 (no retry)
    attempts_400 = {"n": 0}

    def fake_create_400(**kwargs):
        attempts_400["n"] += 1
        raise _make_status_error(400)

    mock_client_400 = MagicMock()
    mock_client_400.chat.completions.create.side_effect = fake_create_400
    with patch.object(llm_service, "OpenAI", return_value=mock_client_400):
        res_400 = llm_service.call_chat_completions([{"role": "user", "content": "hi"}], settings)
    assert res_400["ok"] is False and res_400["error_code"] == "HTTP_400" and attempts_400["n"] == 1

    print("[PASS] A07-2 / LLM-Retry: HTTP 503 retried to success (3 attempts, SDK max_retries=0); HTTP 400 failed fast (1 attempt)")
    return {"http_503_attempts": attempts_503["n"], "http_400_attempts": attempts_400["n"], "sdk_max_retries": 0}


def _test_parallel_read_tools_and_menu_total() -> dict[str, Any]:
    from app.core.agent_loader import load_agents, load_skills
    from app.services import tool_gate
    from app.services.context_compaction import compact_tool_result_for_llm
    from app.services.trace_service import ExecutionTracer
    from mcp_server.tools import call_mcp_tool

    # 1. Verify search_menu returns total_menu_items and compaction preserves it
    menu_res = call_mcp_tool("search_menu", {"query": "lẩu", "top_k": 2})
    assert menu_res["is_error"] is False
    assert isinstance(menu_res.get("total_menu_items"), int) and menu_res["total_menu_items"] >= menu_res["count"]
    compact = compact_tool_result_for_llm("search_menu", menu_res)
    assert compact["total_menu_items"] == menu_res["total_menu_items"]

    # 2. Verify multiple read-only MCP tool calls inside _run_subagent_loop overlap on threads
    turn = {"n": 0}
    lock = threading.Lock()
    events: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    def fake_sub_llm(messages, settings, tools=None, **kwargs):
        turn["n"] += 1
        if turn["n"] == 1:
            return _ok_msg(tool_calls=[_tool_call("ls", "load_skill", {"skill_name": "dietary-menu-advisor"})])
        if turn["n"] == 2:
            return _ok_msg(
                tool_calls=[
                    _tool_call("m1", "search_menu", {"query": "khai vị", "top_k": 2}),
                    _tool_call("m2", "search_menu", {"query": "lẩu", "top_k": 2}),
                    _tool_call("m3", "search_menu", {"query": "đồ uống", "top_k": 2}),
                ]
            )
        return _ok_msg("Đã tìm đủ món.")

    def fake_gate(ctx, tool_name, args, **kwargs):
        if tool_name == "load_skill":
            return kwargs["load_skill_handler"](args)
        s = round((time.perf_counter() - t0) * 1000, 1)
        time.sleep(0.15)
        e = round((time.perf_counter() - t0) * 1000, 1)
        with lock:
            events.append({"query": args.get("query"), "thread": threading.current_thread().name, "start_ms": s, "end_ms": e})
        return {"is_error": False, "count": 2, "total_menu_items": 6, "items": []}

    with (
        patch.object(chat_service, "call_chat_completions", fake_sub_llm),
        patch.object(chat_service, "authorize_and_execute", fake_gate),
    ):
        out = chat_service._run_subagent_loop(
            ExecutionTracer(None),
            get_settings(),
            "menu-advisor",
            "Liệt kê món",
            [],
            "conv_a07_tools",
            "2026-12-27 12:00",
            load_agents(),
            load_skills(),
        )

    assert out["is_error"] is False
    threads = {e["thread"] for e in events}
    elapsed = max(e["end_ms"] for e in events) - min(e["start_ms"] for e in events)
    assert len(threads) >= 2 and elapsed < 350.0, f"expected parallel tools, threads={threads}, elapsed={elapsed}ms"
    print(f"[PASS] A07-3: 3 read-only search_menu calls ran in parallel ({elapsed:.1f}ms < 450ms); total_menu_items={menu_res['total_menu_items']}")
    return {"total_menu_items": menu_res["total_menu_items"], "elapsed_ms": round(elapsed, 1), "events": events}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", action="store_true", help="Export A07 logs to submissions/")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        orig_db = db.SQLITE_DB_PATH
        db.SQLITE_DB_PATH = Path(tmp) / "a07_test.db"
        try:
            db.init_db()
            results = {
                "parallel_subagents": _test_parallel_and_sequential_ordering(),
                "parallel_read_tools": _test_parallel_read_tools_and_menu_total(),
                "llm_retry_policy": _test_llm_retry_policy(),
            }
        finally:
            db.SQLITE_DB_PATH = orig_db

    if args.export:
        SUBMISSIONS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = SUBMISSIONS_DIR / "subagent-logs.json"
        out_path.write_text(
            json.dumps({"suite": "a07_subagents", "passed": True, "cases": results}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Exported A07 logs to {out_path}")

    print("\nALL A07 SUBAGENT & TOOL PARALLEL CHECKS PASSED (3/3)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
