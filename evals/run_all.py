"""Unified runner for restaurant-api evals (offline deterministic suite or online live checks)."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "apps" / "backend"

OFFLINE_TESTS = (
    "evals/test_checkpoint_resume.py",
    "evals/test_context_memory.py",
    "evals/test_long_term_memory.py",
    "evals/test_loop_limits.py",
    "evals/test_parallel_subagents.py",
    "evals/test_prompt_injection.py",
    "evals/test_runtime_modes.py",
    "evals/test_skill_tier3.py",
)


def _run_step(cmd: list[str], env: dict[str, str], label: str) -> tuple[bool, float]:
    print(f"\n>>> {label}", flush=True)
    start = time.monotonic()
    result = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, check=False)
    elapsed = time.monotonic() - start
    ok = result.returncode == 0
    print(f"[{'PASS' if ok else 'FAIL'}] {label} ({elapsed:.1f}s)", flush=True)
    return ok, elapsed


def main() -> int:
    parser = argparse.ArgumentParser(description="Run restaurant-api eval suite.")
    parser.add_argument("--mode", choices=("offline", "online"), default="offline")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="ai-l3-evals-") as tmpdir:
        tmp = Path(tmpdir)
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join([str(BACKEND_DIR), str(REPO_ROOT)])
        env.setdefault("SQLITE_DB_PATH", str(tmp / "eval.db"))

        if args.mode == "offline":
            env["LLM_API_KEY"] = "dummy-offline-key"
            env["GEMINI_API_KEY"] = ""
        elif not env.get("LLM_API_KEY", "").strip():
            print("ERROR: Missing LLM_API_KEY for --mode online.", file=sys.stderr)
            return 1

        # Ensure schema + seed data exist on the isolated DB before running tests
        ok, _ = _run_step(
            [sys.executable, "-c", "from app.repositories.db import init_db; init_db()"],
            env,
            "init_db()",
        )
        if not ok:
            return 1

        results: list[tuple[str, bool, float]] = []

        if args.mode == "offline":
            for script in OFFLINE_TESTS:
                passed, elapsed = _run_step([sys.executable, script], env, script)
                results.append((script, passed, elapsed))

        for label, cmd in (
            (
                f"evals/test_reconciliation_and_eval.py --mode {args.mode}",
                [sys.executable, "evals/test_reconciliation_and_eval.py", "--mode", args.mode],
            ),
            (
                f"evals/multi_trial_eval.py --mode {args.mode}",
                [
                    sys.executable,
                    "evals/multi_trial_eval.py",
                    "--mode",
                    args.mode,
                    "--out",
                    str(tmp / "multi-trial-results.json"),
                ],
            ),
        ):
            passed, elapsed = _run_step(cmd, env, label)
            results.append((label, passed, elapsed))

    passed_count = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\nSUMMARY ({args.mode}): {passed_count}/{total} passed")
    if passed_count != total:
        for label, ok, _ in results:
            if not ok:
                print(f"  FAILED: {label}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
