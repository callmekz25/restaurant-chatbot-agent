"""Offline deterministic evaluator for MCP tools and centralized tool_gate.

Run:
  cd restaurant-api && .venv/bin/python evals/tool_eval.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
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


def _run_case(case: dict[str, Any]) -> dict[str, Any]:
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
        )
        res = authorize_and_execute(ctx, case["tool"], case["args"])

    is_err = bool(res.get("is_error", False))
    errors: list[str] = []
    if is_err != case["expect_error"]:
        errors.append(f"is_error={is_err} (expected {case['expect_error']})")
    if case.get("expect_error_code") and res.get("error_code") != case["expect_error_code"]:
        errors.append(f"error_code={res.get('error_code')} (expected {case['expect_error_code']})")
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
    }


def run_tool_eval() -> dict[str, Any]:
    cases = [json.loads(line) for line in TASKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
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
