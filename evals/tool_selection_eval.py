"""Online LLM evaluator for agent routing & skill triggering (skill-tasks.jsonl).

Calls the real LLM pipeline via run_chat_pipeline() and writes tool-selection-results.json.

Run:
  cd restaurant-api && .venv/bin/python evals/tool_selection_eval.py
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

from app.services.chat_service import run_chat_pipeline  # noqa: E402

TASKS_PATH = Path(__file__).with_name("skill-tasks.jsonl")
OUT_PATH = Path(__file__).with_name("tool-selection-results.json")


def _extract_trace_routing(trace: dict[str, Any]) -> tuple[list[str], list[str]]:
    agents: list[str] = []
    skills: list[str] = []
    for step in trace.get("steps", []):
        if step.get("type") == "agent" and step.get("name") != "orchestrator":
            if step["name"] not in agents:
                agents.append(step["name"])
        if step.get("type") == "skill" and step.get("status") == "ok":
            if step["name"] not in skills:
                skills.append(step["name"])
    return agents, skills


def main() -> int:
    cases = [json.loads(line) for line in TASKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    results: list[dict[str, Any]] = []
    for c in cases:
        _, trace = run_chat_pipeline(f"conv_sel_{c['id']}", c["query"], [])
        actual_agents, actual_skills = _extract_trace_routing(trace)
        errors: list[str] = []
        for es in c.get("expected_skills", []):
            if es not in actual_skills:
                errors.append(f"missing_skill={es}")
        for forbidden in c.get("must_not_trigger", []):
            if forbidden in actual_skills:
                errors.append(f"unexpected_skill={forbidden}")
        results.append(
            {
                "id": c["id"],
                "passed": not errors,
                "actual_agents": actual_agents,
                "actual_skills": actual_skills,
                "total_tokens": trace.get("total_tokens"),
                "duration_ms": trace.get("total_duration_ms"),
                "errors": errors,
            }
        )
        status = "PASS" if not errors else "FAIL"
        extra = f" ({', '.join(errors)})" if errors else ""
        print(f"[{status}] {c['id']} skills={actual_skills}{extra}")

    passed = sum(1 for r in results if r["passed"])
    summary = {
        "suite": "tool_selection_eval",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": round(passed / len(results), 4) if results else 0.0,
        "cases": results,
    }
    OUT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nTOOL SELECTION EVAL (online): {passed}/{len(results)} passed -> {OUT_PATH.name}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
