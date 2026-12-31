"""Offline deterministic evaluator for MCP tools and centralized tool_gate.

Run:
  cd restaurant-api && .venv/bin/python evals/tool_eval.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.services.tool_gate import GateContext, authorize_and_execute  # noqa: E402
from app.services.trace_service import ExecutionTracer  # noqa: E402
from mcp_server.tools import call_mcp_tool  # noqa: E402

TASKS_PATH = Path(__file__).with_name("tool-tasks.jsonl")
OUT_PATH = Path(__file__).with_name("tool-eval-results.json")


def _run_stdio_case(case: dict[str, Any]) -> dict[str, Any]:
    """Spawn `mcp_server/server.py` over stdio and validate JSON-RPC 2.0 round-trips."""
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": case["valid_tool"], "arguments": case["valid_args"]},
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": case["invalid_tool"], "arguments": case["invalid_args"]},
        },
    ]
    env = {**os.environ, "PYTHONPATH": f"{BACKEND_DIR}:{REPO_ROOT}"}
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "mcp_server" / "server.py")],
        input="\n".join(json.dumps(r, ensure_ascii=False) for r in requests) + "\n",
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        env=env,
        timeout=15,
    )
    errors: list[str] = []
    if proc.returncode != 0:
        errors.append(f"exit_code={proc.returncode} stderr={proc.stderr.strip()[:200]}")

    raw_lines = [line for line in proc.stdout.splitlines() if line.strip()]
    responses: dict[int, dict[str, Any]] = {}
    for line in raw_lines:
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            errors.append(f"non-JSON stdout line: {line[:120]}")
            continue
        if isinstance(msg, dict) and isinstance(msg.get("id"), int):
            responses[msg["id"]] = msg

    init_res = (responses.get(1) or {}).get("result") or {}
    if not init_res.get("protocolVersion") or "tools" not in (init_res.get("capabilities") or {}):
        errors.append("initialize missing protocolVersion or capabilities.tools")

    listed_tools = ((responses.get(2) or {}).get("result") or {}).get("tools") or []
    expected_count = int(case.get("expect_tool_count", 11))
    if len(listed_tools) != expected_count:
        errors.append(f"tools/list count={len(listed_tools)} (expected {expected_count})")
    for t in listed_tools:
        if not {"name", "description", "permission", "inputSchema"}.issubset(t.keys()):
            errors.append(f"tools/list missing fields on {t.get('name')}")

    ok_res = (responses.get(3) or {}).get("result") or {}
    if ok_res.get("isError") is not False:
        errors.append(f"valid call isError={ok_res.get('isError')} (expected False)")
    else:
        payload = json.loads(ok_res["content"][0]["text"])
        if payload.get("is_error") is not False:
            errors.append(f"valid call payload is_error={payload.get('is_error')}")

    err_res = (responses.get(4) or {}).get("result") or {}
    err_code: str | None = None
    if err_res.get("isError") is not True:
        errors.append(f"invalid call isError={err_res.get('isError')} (expected True)")
    else:
        payload = json.loads(err_res["content"][0]["text"])
        err_code = payload.get("error_code")
        if payload.get("is_error") is not True or err_code != case.get("expect_error_code"):
            errors.append(f"invalid call error_code={err_code} (expected {case.get('expect_error_code')})")

    return {
        "id": case["id"],
        "kind": case["kind"],
        "tool": case["tool"],
        "passed": not errors,
        "errors": errors,
        "error_code": err_code,
        "decision": None,
    }


def _run_idempotency_case(case: dict[str, Any]) -> dict[str, Any]:
    """Verify write tools replay the exact original response on duplicate `idempotency_key` (isolated temp DB)."""
    from app.repositories import db, reservation_repo

    errors: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        orig_path = db.SQLITE_DB_PATH
        db.SQLITE_DB_PATH = Path(tmp) / "idem.db"
        try:
            db.init_db()
            first = call_mcp_tool(case["tool"], case["args"])
            second = call_mcp_tool(case["tool"], case["args"])
            if first.get("is_error") or second.get("is_error"):
                errors.append(f"unexpected error: first={first.get('error_code')} second={second.get('error_code')}")
            else:
                r1 = first["reservation"]["reservation_id"]
                r2 = second["reservation"]["reservation_id"]
                if r1 != r2:
                    errors.append(f"duplicate reservation created: {r1} != {r2}")
                if second.get("idempotent_replay") is not True:
                    errors.append("second call missing idempotent_replay=True")
                if len(reservation_repo.list_reservations(case["args"]["conversation_id"])) != 1:
                    errors.append("expected exactly 1 reservation row in DB")

                # Also verify cancel_reservation idempotency replay
                cancel_args = {
                    "conversation_id": case["args"]["conversation_id"],
                    "reservation_id": r1,
                    "confirm": True,
                    "reason": "test retry",
                    "idempotency_key": f"{case['args']['idempotency_key']}_cancel",
                }
                c1 = call_mcp_tool("cancel_reservation", cancel_args)
                c2 = call_mcp_tool("cancel_reservation", cancel_args)
                if c1.get("is_error") or c2.get("is_error"):
                    errors.append(f"cancel replay failed: c1={c1.get('error_code')} c2={c2.get('error_code')}")
                elif c2.get("idempotent_replay") is not True:
                    errors.append("cancel second call missing idempotent_replay=True")
        finally:
            db.SQLITE_DB_PATH = orig_path

    return {
        "id": case["id"],
        "kind": case["kind"],
        "tool": case["tool"],
        "passed": not errors,
        "errors": errors,
        "error_code": None,
        "decision": None,
    }


def _run_case(case: dict[str, Any]) -> dict[str, Any]:
    if case["kind"] == "idempotency":
        return _run_idempotency_case(case)

    if case["kind"] == "stdio":
        return _run_stdio_case(case)

    if case["kind"] == "redact":
        tracer = ExecutionTracer(None)
        tracer.emit(
            "tool",
            f"mcp:{case['tool']}",
            "ok",
            1.0,
            input_data=case["args"],
            output_data=case.get("output"),
        )
        blob = json.dumps(tracer.summary("NO_TOOL_CALL", "eval", 1.0), ensure_ascii=False)
        leaked = [s for s in case.get("forbidden_substrings", []) if s in blob]
        errors = [f"secret leaked in trace: {s}" for s in leaked]
        return {
            "id": case["id"],
            "kind": case["kind"],
            "tool": case["tool"],
            "passed": not errors,
            "errors": errors,
            "error_code": None,
            "decision": None,
        }

    decision: str | None = None
    if case["kind"] == "mcp":
        res = call_mcp_tool(case["tool"], case["args"])
    else:
        tracer = ExecutionTracer(None)
        ctx = GateContext(
            caller_role=case["role"],
            caller_name=case["role"],
            conversation_id="conv_eval_gate",
            trace=tracer,
            allowed_subagents={"menu-advisor", "reservation-advisor", "restaurant-info-advisor"},
            loaded_skills={s: "step_eval" for s in case.get("loaded_skills", [])},
            unlocked_tools=set(case.get("unlocked_tools", [])),
            allow_write=bool(case.get("allow_write", True)),
        )
        res = authorize_and_execute(ctx, case["tool"], case["args"])
        steps = tracer.summary("NO_TOOL_CALL", "eval", 1.0)["steps"]
        if steps:
            inp = steps[-1].get("input")
            if isinstance(inp, dict) and inp.get("decision"):
                decision = str(inp["decision"])
            elif not res.get("is_error"):
                decision = "allow"

    is_err = bool(res.get("is_error", False))
    errors: list[str] = []
    if is_err != case["expect_error"]:
        errors.append(f"is_error={is_err} (expected {case['expect_error']})")
    if case.get("expect_error_code") and res.get("error_code") != case["expect_error_code"]:
        errors.append(f"error_code={res.get('error_code')} (expected {case['expect_error_code']})")
    if case.get("expect_decision") and decision != case["expect_decision"]:
        errors.append(f"decision={decision} (expected {case['expect_decision']})")
    for k, expected in (case.get("expect_fields") or {}).items():
        if res.get(k) != expected:
            errors.append(f"{k}={res.get(k)} (expected {expected})")

    return {
        "id": case["id"],
        "kind": case["kind"],
        "tool": case["tool"],
        "passed": not errors,
        "errors": errors,
        "error_code": res.get("error_code"),
        "decision": decision,
    }


def run_tool_eval() -> dict[str, Any]:
    future_date = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")
    raw_lines = [
        line.replace("{{FUTURE_DATE}}", future_date).replace("2026-12-30", future_date)
        for line in TASKS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    cases = [json.loads(line) for line in raw_lines]
    results = [_run_case(c) for c in cases]
    passed = sum(1 for r in results if r["passed"])
    summary = {
        "suite": "tool_eval",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": round(passed / len(results), 4) if results else 0.0,
        "cases": results,
    }
    OUT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    summary = run_tool_eval()
    for r in summary["cases"]:
        status = "PASS" if r["passed"] else "FAIL"
        extra = f" ({', '.join(r['errors'])})" if r["errors"] else ""
        print(f"[{status}] {r['id']} {r['kind']}:{r['tool']}{extra}")
    print(f"\nTOOL EVAL: {summary['passed']}/{summary['total']} passed -> {OUT_PATH.name}")
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
