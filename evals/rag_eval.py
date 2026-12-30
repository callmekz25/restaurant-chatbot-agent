"""Deterministic evaluator for policy BM25 & menu Hybrid RRF RAG retrieval.

Measures recall@k, source citation coverage, and out-of-domain abstention (NOT_FOUND).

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


def _extract_retrieved_ids(tool: str, res: dict[str, Any]) -> list[str]:
    if res.get("is_error"):
        return []
    if tool == "search_restaurant_info":
        return [str(d.get("doc_id") or "") for d in (res.get("results") or []) if isinstance(d, dict)]
    if tool == "search_menu":
        return [str(it.get("item_id") or "") for it in (res.get("items") or []) if isinstance(it, dict)]
    return []


def _extract_sources(tool: str, res: dict[str, Any]) -> list[str]:
    if res.get("is_error"):
        return []
    if tool == "search_restaurant_info":
        return [str(d.get("source") or "") for d in (res.get("results") or []) if isinstance(d, dict)]
    if tool == "search_menu":
        return [f"menu.json#{it.get('item_id')}" for it in (res.get("items") or []) if isinstance(it, dict) and it.get("item_id")]
    return []


def _run_case(case: dict[str, Any]) -> dict[str, Any]:
    top_k = int(case.get("top_k", 3))
    res = call_mcp_tool(case["tool"], {"query": case["query"], "top_k": top_k})
    blob = json.dumps(res, ensure_ascii=False).lower()
    is_err = bool(res.get("is_error", False))
    errors: list[str] = []

    if is_err != case["expect_error"]:
        errors.append(f"is_error={is_err} (expected {case['expect_error']})")
    expected_code = case.get("expect_error_code")
    if expected_code and res.get("error_code") != expected_code:
        errors.append(f"error_code={res.get('error_code')} (expected {expected_code})")

    missing_kw = [kw for kw in case.get("expect_keywords", []) if kw.lower() not in blob]
    if missing_kw:
        errors.append(f"missing_keywords={missing_kw}")

    retrieved_ids = _extract_retrieved_ids(case["tool"], res)
    sources = _extract_sources(case["tool"], res)
    expected_ids = [str(x) for x in (case.get("expected_ids") or [])]

    recall_at_k: float | None = None
    if expected_ids:
        hits = sum(1 for eid in expected_ids if eid in retrieved_ids)
        recall_at_k = round(hits / len(expected_ids), 4)
        if recall_at_k < 1.0:
            errors.append(f"recall@{top_k}={recall_at_k} (expected={expected_ids}, got={retrieved_ids})")

    has_sources = True
    has_dates = True
    if not case["expect_error"]:
        has_sources = bool(sources) and all(bool(s.strip()) for s in sources)
        if not has_sources:
            errors.append("missing_source_metadata")
        if case["tool"] == "search_restaurant_info":
            dates = [str(d.get("updated_date") or "") for d in (res.get("results") or []) if isinstance(d, dict)]
            has_dates = bool(dates) and all(len(dt) == 10 for dt in dates)
            if not has_dates:
                errors.append("missing_updated_date")

    return {
        "id": case["id"],
        "tool": case["tool"],
        "query": case["query"],
        "top_k": top_k,
        "backend": res.get("backend") if not is_err else None,
        "error_code": res.get("error_code") if is_err else None,
        "retrieved_ids": retrieved_ids,
        "sources": sources,
        "recall_at_k": recall_at_k,
        "abstain_case": bool(case["expect_error"]),
        "passed": not errors,
        "errors": errors,
    }


def _verify_recency_tie_break() -> bool:
    """Verify BM25 tie-breaks identical relevance scores in favor of newer updated_date."""
    from app.services.rag_service import _BM25Index

    docs = [
        {"doc_id": "old", "title": "Giờ mở cửa", "updated_date": "2025-01-01", "content": "Mở cửa đến 22:00"},
        {"doc_id": "new", "title": "Giờ mở cửa", "updated_date": "2026-12-30", "content": "Mở cửa đến 22:30"},
    ]
    idx = _BM25Index(docs, lambda d: f"{d['title']} {d['content']}")
    hits = idx.search("giờ mở cửa", top_k=2, min_score=0.1)
    return len(hits) == 2 and hits[0]["doc_id"] == "new"


def run_rag_eval() -> dict[str, Any]:
    cases = [json.loads(line) for line in TASKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    results = [_run_case(c) for c in cases]
    recency_tie_break_ok = _verify_recency_tie_break()
    passed = sum(1 for r in results if r["passed"])
    retrieval_cases = [r for r in results if r["recall_at_k"] is not None]
    abstain_cases = [r for r in results if r["abstain_case"]]
    avg_recall = (
        round(sum(float(r["recall_at_k"]) for r in retrieval_cases) / len(retrieval_cases), 4)
        if retrieval_cases
        else 0.0
    )
    abstain_pass_rate = (
        round(sum(1 for r in abstain_cases if r["passed"]) / len(abstain_cases), 4)
        if abstain_cases
        else 0.0
    )
    summary = {
        "suite": "rag_eval",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "pass_rate": round(passed / len(results), 4) if results else 0.0,
        "retrieval_cases": len(retrieval_cases),
        "avg_recall_at_k": avg_recall,
        "abstain_cases": len(abstain_cases),
        "abstain_pass_rate": abstain_pass_rate,
        "recency_tie_break_passed": recency_tie_break_ok,
        "cases": results,
    }
    OUT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    summary = run_rag_eval()
    for r in summary["cases"]:
        status = "PASS" if r["passed"] else "FAIL"
        meta = (
            f"recall@{r['top_k']}={r['recall_at_k']} backend={r['backend']}"
            if r["recall_at_k"] is not None
            else f"abstain error_code={r['error_code']}"
        )
        extra = f" ({', '.join(r['errors'])})" if r["errors"] else ""
        print(f"[{status}] {r['id']} {r['tool']}(\"{r['query']}\") | {meta}{extra}")
    print(
        f"\nRAG EVAL: {summary['passed']}/{summary['total']} passed | "
        f"avg_recall@k={summary['avg_recall_at_k']} | "
        f"abstain={summary['abstain_pass_rate']} | "
        f"recency_tie_break={summary['recency_tie_break_passed']} -> {OUT_PATH.name}"
    )
    return 0 if (summary["failed"] == 0 and summary["recency_tie_break_passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
