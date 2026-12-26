"""Offline deterministic evaluator for policy & menu RAG retrieval.

Run:
  cd restaurant-api && .venv/bin/python evals/rag_eval.py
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

from mcp_server.tools import call_mcp_tool  # noqa: E402

TASKS_PATH = Path(__file__).with_name("rag-tasks.jsonl")
OUT_PATH = Path(__file__).with_name("rag-eval-results.json")


def _run_case(case: dict[str, Any]) -> dict[str, Any]:
    res = call_mcp_tool(case["tool"], {"query": case["query"], "top_k": case.get("top_k", 3)})
    blob = json.dumps(res, ensure_ascii=False).lower()
    is_err = bool(res.get("is_error", False))
    errors: list[str] = []
    if is_err != case["expect_error"]:
        errors.append(f"is_error={is_err} (expected {case['expect_error']})")
    missing_kw = [kw for kw in case.get("expect_keywords", []) if kw.lower() not in blob]
    if missing_kw:
        errors.append(f"missing_keywords={missing_kw}")
    return {
        "id": case["id"],
        "tool": case["tool"],
        "query": case["query"],
        "backend": res.get("backend"),
        "passed": not errors,
        "errors": errors,
    }


def run_rag_eval() -> dict[str, Any]:
    cases = [json.loads(line) for line in TASKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    results = [_run_case(c) for c in cases]
    passed = sum(1 for r in results if r["passed"])
    summary = {
        "suite": "rag_eval",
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
    summary = run_rag_eval()
    for r in summary["cases"]:
        status = "PASS" if r["passed"] else "FAIL"
        extra = f" ({', '.join(r['errors'])})" if r["errors"] else ""
        print(f"[{status}] {r['id']} {r['tool']}(\"{r['query']}\"){extra}")
    print(f"\nRAG EVAL: {summary['passed']}/{summary['total']} passed -> {OUT_PATH.name}")
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
