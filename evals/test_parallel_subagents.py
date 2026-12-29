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


def _test_graceful_degradation_on_worker_timeout() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A07 Graceful Degradation")["id"]
    tight = replace(get_settings(), agent_worker_timeout_sec=0.15, agent_max_concurrency=2)

    def fake_llm(messages, settings, tools=None, **kwargs):
        if any(m.get("role") == "tool" for m in messages):
            # Return reply that omits disclosing the failed menu task to also verify fallback disclosure.
            return _ok_msg("Dạ nhà hàng mở cửa từ 10:00 đến 22:30 hằng ngày ạ.")
        return _ok_msg(
            tool_calls=[
                _tool_call("c1", "delegate_agent", {"agent_name": "menu-advisor", "task": "Tìm lẩu chay"}),
                _tool_call("c2", "delegate_agent", {"agent_name": "restaurant-info-advisor", "task": "Hỏi giờ mở cửa"}),
            ]
        )

    def fake_sub(trace, settings, agent_name, task, *args, **kwargs):
        if agent_name == "menu-advisor":
            time.sleep(0.6)
            return {"is_error": False, "agent": agent_name, "result": "Lẩu nấm"}
        time.sleep(0.03)
        return {"is_error": False, "agent": agent_name, "result": "Mở cửa 10:00–22:30"}

    t0 = time.perf_counter()
    with (
        patch.object(chat_service, "get_settings", lambda: tight),
        patch.object(chat_service, "call_chat_completions", fake_llm),
        patch.object(chat_service, "_run_subagent_loop", fake_sub),
    ):
        reply, trace = chat_service.run_chat_pipeline(conv_id, "Hỏi lẩu chay và giờ mở cửa", [])
    elapsed = round((time.perf_counter() - t0) * 1000, 1)

    assert trace["stop_reason"] == "NO_TOOL_CALL", f"expected graceful NO_TOOL_CALL, got {trace['stop_reason']}"
    step_names = [s["name"] for s in trace["steps"]]
    assert "menu-advisor:timeout" in step_names and "degraded" in step_names
    root_steps = [s for s in trace["steps"] if s["type"] == "agent" and not s.get("parent_id")]
    degraded = (root_steps[0].get("output") or {}).get("degraded_subtasks") or []
    assert any(d.get("agent") == "menu-advisor" and d.get("error_code") == "WORKER_TIMEOUT" for d in degraded), f"missing degraded metadata: {degraded}"
    assert "10:00" in reply and "22:30" in reply, "surviving worker answer lost"
    assert "tư vấn thực đơn" in reply.lower(), f"failed subtask domain not named in synthesis: {reply}"
    assert elapsed < 500.0, f"expected non-blocking timeout (<500ms), got {elapsed}ms"

    print(f"[PASS] A07-4: Graceful degradation kept restaurant-info-advisor reply and named failed menu task ({elapsed}ms)")
    return {"elapsed_ms": elapsed, "worker_timeout_sec": tight.agent_worker_timeout_sec, "reply": reply, "stop_reason": trace["stop_reason"]}


def _test_concurrency_cap_and_compact_summary() -> dict[str, Any]:
    from app.core.agent_loader import load_agents, load_skills
    from app.services.trace_service import ExecutionTracer

    # 1. Concurrency cap = 1 prevents simultaneous execution of parallel read-only subagents.
    conv_id = conversation_repo.create_conversation("A07 Concurrency Cap")["id"]
    capped = replace(get_settings(), agent_max_concurrency=1, agent_worker_timeout_sec=5.0)
    active = {"now": 0, "peak": 0}
    lock = threading.Lock()

    def fake_llm(messages, settings, tools=None, **kwargs):
        if any(m.get("role") == "tool" for m in messages):
            return _ok_msg("Đã xử lý xong.")
        return _ok_msg(
            tool_calls=[
                _tool_call("c1", "delegate_agent", {"agent_name": "menu-advisor", "task": "Món"}),
                _tool_call("c2", "delegate_agent", {"agent_name": "restaurant-info-advisor", "task": "Giờ"}),
            ]
        )

    def fake_sub(trace, settings, agent_name, task, *args, **kwargs):
        with lock:
            active["now"] += 1
            active["peak"] = max(active["peak"], active["now"])
        time.sleep(0.06)
        with lock:
            active["now"] -= 1
        return {"is_error": False, "agent": agent_name, "result": f"OK:{agent_name}"}

    with (
        patch.object(chat_service, "get_settings", lambda: capped),
        patch.object(chat_service, "call_chat_completions", fake_llm),
        patch.object(chat_service, "_run_subagent_loop", fake_sub),
    ):
        _, trace = chat_service.run_chat_pipeline(conv_id, "Hỏi món và giờ", [])
    assert trace["stop_reason"] == "NO_TOOL_CALL"
    assert active["peak"] == 1, f"expected max_concurrency=1 peak=1, got {active['peak']}"

    # 2. Compact worker summary truncates oversized output while preserving full text in trace.
    long_text = "Thông tin món ăn chi tiết. " * 40  # > 1000 chars
    compact_settings = replace(get_settings(), agent_worker_summary_max_chars=200)
    tracer = ExecutionTracer(None)
    with patch.object(chat_service, "call_chat_completions", lambda *a, **kw: _ok_msg(long_text)):
        out = chat_service._run_subagent_loop(
            tracer,
            compact_settings,
            "menu-advisor",
            "Tư vấn dài",
            [],
            "conv_compact_summary",
            "2026-12-29 10:00",
            load_agents(),
            load_skills(),
        )
    assert out["is_error"] is False
    assert out["summary_truncated"] is True
    assert len(out["result"]) <= compact_settings.agent_worker_summary_max_chars
    agent_steps = [
        s for s in tracer.summary("NO_TOOL_CALL", "test", 0.0)["steps"]
        if s["type"] == "agent" and s["status"] == "ok"
    ]
    assert len(agent_steps[0]["output"]["result"]) == len(long_text.strip()), "full summary must remain in trace"

    print(f"[PASS] A07-5: Concurrency cap enforced (peak={active['peak']}/1); worker summary compacted ({len(out['result'])}/{len(long_text.strip())} chars)")
    return {
        "max_concurrency_setting": 1,
        "peak_concurrent_workers": active["peak"],
        "full_summary_chars": len(long_text.strip()),
        "compact_summary_chars": len(out["result"]),
    }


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
                "graceful_degradation_timeout": _test_graceful_degradation_on_worker_timeout(),
                "concurrency_cap_and_compact_summary": _test_concurrency_cap_and_compact_summary(),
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

    print("\nALL A07 SUBAGENT & TOOL PARALLEL CHECKS PASSED (5/5)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
