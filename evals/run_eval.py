"""Online end-to-end evaluator calling the real LLM pipeline on tasks.jsonl.

Run:
  cd restaurant-api && .venv/bin/python evals/run_eval.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EVALS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.services.chat_service import run_chat_pipeline  # noqa: E402

TASKS_PATH = EVALS_DIR / "tasks.jsonl"
OUT_PATH = EVALS_DIR / "results.json"


def main() -> int:
    cases = [json.loads(line) for line in TASKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    results: list[dict[str, Any]] = []
    for c in cases:
        reply, trace = run_chat_pipeline(f"conv_e2e_{c['id']}", c["message"], [])
        missing = [kw for kw in c.get("expect_contains", []) if kw.lower() not in reply.lower()]
        passed = not missing
        results.append(
            {
                "id": c["id"],
                "category": c["category"],
                "passed": passed,
                "missing": missing,
                "stop_reason": trace.get("stop_reason"),
                "total_tokens": trace.get("total_tokens"),
                "duration_ms": trace.get("total_duration_ms"),
            }
        )
        status = "PASS" if passed else "FAIL"
        extra = f" (missing={missing})" if missing else ""
        print(f"[{status}] {c['id']} [{c['category']}] {trace.get('total_tokens')} tok{extra}")

    passed = sum(1 for r in results if r["passed"])
    summary = {
        "suite": "e2e_eval",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": round(passed / len(results), 4) if results else 0.0,
        "cases": results,
    }
    OUT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nE2E EVAL (online): {passed}/{len(results)} passed -> {OUT_PATH.name}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
