"""Offline skill spec & quality evaluator (no LLM calls).

Checks all skills in skills/:
- name matches folder and regex ^[a-z0-9]+(?:-[a-z0-9]+)*$
- description present and <= 1024 chars
- SKILL.md <= 500 lines
- allowed-tools are all registered in mcp_server.schemas.TOOL_MAP
- bounded loop / retry limit documented
- every case in skill-tasks.jsonl maps to valid agents and skills

Run:
  cd restaurant-api && .venv/bin/python evals/skill_eval.py
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.core.agent_loader import load_agents, load_skills  # noqa: E402
from mcp_server.schemas import TOOL_MAP  # noqa: E402

TASKS_PATH = Path(__file__).with_name("skill-tasks.jsonl")
OUT_PATH = Path(__file__).with_name("skill-eval-results.json")
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def check_skills() -> list[dict[str, Any]]:
    skills = load_skills()
    rows: list[dict[str, Any]] = []
    for name, doc in skills.items():
        skill_path = REPO_ROOT / doc["path"]
        raw = skill_path.read_text(encoding="utf-8")
        lines = len(raw.splitlines())
        folder = skill_path.parent.name
        desc = str(doc.get("meta", {}).get("description") or "")
        meta = doc.get("meta", {})
        owner = str(meta.get("owner") or "").strip()
        version = str(meta.get("version") or "").strip()
        has_changelog = "## changelog" in raw.lower()
        has_lifecycle = bool(owner and version and has_changelog and "deprecated_at" in meta)
        allowed = doc.get("allowed_tools") or []
        bad_tools = [t for t in allowed if t not in TOOL_MAP]
        has_loop = ("giới hạn" in raw.lower()) or ("bounded" in raw.lower()) or ("tối đa" in raw.lower())

        errors: list[str] = []
        if not (NAME_RE.match(name) and len(name) <= 64 and name == folder):
            errors.append(f"invalid_name_or_folder={name}/{folder}")
        if not (0 < len(desc) <= 1024):
            errors.append(f"invalid_description_len={len(desc)}")
        if lines > 500:
            errors.append(f"too_many_lines={lines}")
        if bad_tools:
            errors.append(f"unregistered_tools={bad_tools}")
        if not has_loop:
            errors.append("missing_bounded_loop_doc")
        if not has_lifecycle:
            errors.append("missing_lifecycle_metadata")

        rows.append(
            {
                "skill": name,
                "owner": owner,
                "version": version,
                "deprecated_at": meta.get("deprecated_at"),
                "lines": lines,
                "description_len": len(desc),
                "allowed_tools": allowed,
                "has_bounded_loop": has_loop,
                "has_lifecycle": has_lifecycle,
                "passed": not errors,
                "errors": errors,
            }
        )
    return rows


def check_task_bindings() -> list[dict[str, Any]]:
    skills = load_skills()
    agents = load_agents()
    cases = [json.loads(line) for line in TASKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    results: list[dict[str, Any]] = []
    for c in cases:
        errors: list[str] = []
        ea = c.get("expected_agent")
        if ea is not None and ea not in agents:
            errors.append(f"unknown_agent={ea}")
        for s in c.get("expected_skills", []):
            if s not in skills:
                errors.append(f"unknown_skill={s}")
            elif ea is not None and s not in (agents[ea]["meta"].get("skills") or []):
                errors.append(f"skill '{s}' not allowed for agent '{ea}'")
        results.append({"id": c["id"], "passed": not errors, "errors": errors})
    return results


def main() -> int:
    skill_rows = check_skills()
    binding_rows = check_task_bindings()
    all_passed = all(r["passed"] for r in skill_rows) and all(r["passed"] for r in binding_rows)
    summary = {
        "suite": "skill_eval",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "skills_passed": sum(1 for r in skill_rows if r["passed"]),
        "skills_total": len(skill_rows),
        "bindings_passed": sum(1 for r in binding_rows if r["passed"]),
        "bindings_total": len(binding_rows),
        "passed": all_passed,
        "skills": skill_rows,
        "task_bindings": binding_rows,
    }
    OUT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for r in skill_rows:
        status = "PASS" if r["passed"] else "FAIL"
        extra = f" ({', '.join(r['errors'])})" if r["errors"] else ""
        print(f"[{status}] skill:{r['skill']} ({r['lines']} lines, {len(r['allowed_tools'])} tools){extra}")
    for r in binding_rows:
        if not r["passed"]:
            print(f"[FAIL] task:{r['id']} ({', '.join(r['errors'])})")
    print(
        f"\nSKILL EVAL (offline): skills {summary['skills_passed']}/{summary['skills_total']}, "
        f"bindings {summary['bindings_passed']}/{summary['bindings_total']} -> {OUT_PATH.name}"
    )
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
