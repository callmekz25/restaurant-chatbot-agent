"""Calibrate the 6-point rubric evaluator against reviewed ratings.

Computes agreement, precision, recall, F1, Cohen's kappa, confusion matrix, and
disagreements — comparing the legacy 4-rule baseline vs the calibrated 6-point
rubric (`score_orchestrator_reply`).

Run:
  cd restaurant-api && .venv/bin/python evals/calibrate_evaluator.py --export
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.services.response_evaluator import (  # noqa: E402
    EVALUATOR_ID,
    JUDGE_PROMPT_VERSION,
    RUBRIC_MAX_SCORE,
    RUBRIC_PASS_THRESHOLD,
    score_orchestrator_reply,
)

DATASET_PATH = REPO_ROOT / "evals" / "evaluator-calibration.jsonl"
OUT_PATH = REPO_ROOT / "submissions" / "evaluator-calibration.json"


def _compute_metrics(pairs: list[tuple[bool, bool]]) -> dict[str, Any]:
    tp = sum(1 for h, e in pairs if h and e)
    tn = sum(1 for h, e in pairs if not h and not e)
    fp = sum(1 for h, e in pairs if not h and e)
    fn = sum(1 for h, e in pairs if h and not e)
    n = len(pairs)
    agreement = (tp + tn) / n if n else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    pe = (((tp + fp) * (tp + fn)) + ((fn + tn) * (fp + tn))) / (n * n) if n else 0.0
    kappa = (agreement - pe) / (1 - pe) if abs(1 - pe) > 1e-12 else 0.0
    return {
        "confusion_matrix": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
        "agreement": round(agreement, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "cohen_kappa": round(kappa, 4),
    }


def _baseline_legacy_pass(row: dict[str, Any]) -> bool:
    """Legacy 4-check evaluator (ignores empty/too-long and failed_subtask disclosure)."""
    reply = str(row.get("reply") or "")
    if not reply.strip():
        return True  # Legacy returned [] on empty replies!
    scored = score_orchestrator_reply(
        reply,
        [],
        context_text=str(row.get("context_text") or ""),
        failed_subtasks=[],
        max_reply_chars=10**9,
    )
    return scored["passed"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--threshold", type=int, default=RUBRIC_PASS_THRESHOLD)
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in args.dataset.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    labeled = [r for r in rows if isinstance(r.get("rating_pass"), bool)]
    needs_review = sum(1 for r in labeled if r.get("label_status") == "needs_human_review")

    baseline_pairs: list[tuple[bool, bool]] = []
    rubric_pairs: list[tuple[bool, bool]] = []
    disagreements: list[dict[str, Any]] = []

    for row in labeled:
        expected = bool(row["rating_pass"])
        base_pred = _baseline_legacy_pass(row)
        baseline_pairs.append((expected, base_pred))

        scored = score_orchestrator_reply(
            str(row.get("reply") or ""),
            [],
            context_text=str(row.get("context_text") or ""),
            failed_subtasks=row.get("failed_subtasks") or [],
            threshold=args.threshold,
        )
        pred = bool(scored["passed"])
        rubric_pairs.append((expected, pred))
        if pred != expected:
            disagreements.append(
                {
                    "id": row.get("id"),
                    "source": row.get("source"),
                    "query": row.get("query"),
                    "expected_pass": expected,
                    "note": row.get("note", ""),
                    "evaluator_pass": pred,
                    "evaluator_score": scored["score"],
                    "evaluator_issues": [it["code"] for it in scored["issues"]],
                }
            )

    baseline_metrics = _compute_metrics(baseline_pairs)
    rubric_metrics = _compute_metrics(rubric_pairs)
    report: dict[str, Any] = {
        "evaluator_id": EVALUATOR_ID,
        "judge_prompt_version": JUDGE_PROMPT_VERSION,
        "dataset": str(args.dataset.relative_to(REPO_ROOT)),
        "total_rows": len(rows),
        "labeled_rows": len(labeled),
        "needs_human_review_rows": needs_review,
        "meets_min_30_labels": len(labeled) >= 30,
        "baseline_legacy_4rule": {
            "threshold": "4/4 (legacy)",
            **baseline_metrics,
            "disagreements": sum(1 for h, e in baseline_pairs if h != e),
        },
        "calibrated_rubric": {
            "threshold": f"{args.threshold}/{RUBRIC_MAX_SCORE}",
            **rubric_metrics,
            "disagreements": len(disagreements),
        },
        "disagreements": disagreements,
    }

    print(
        f"Rows: {len(labeled)}/{len(rows)} (needs_human_review={needs_review}) | "
        f"Legacy agreement={baseline_metrics['agreement']*100:.1f}% F1={baseline_metrics['f1']*100:.1f}% κ={baseline_metrics['cohen_kappa']:.4f} | "
        f"Rubric({args.threshold}/{RUBRIC_MAX_SCORE}) agreement={rubric_metrics['agreement']*100:.1f}% "
        f"P={rubric_metrics['precision']*100:.1f}% R={rubric_metrics['recall']*100:.1f}% "
        f"F1={rubric_metrics['f1']*100:.1f}% κ={rubric_metrics['cohen_kappa']:.4f} | "
        f"Disagreements: {len(disagreements)}"
    )

    if args.export:
        OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Exported calibration report to {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
