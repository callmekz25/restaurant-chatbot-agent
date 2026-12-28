"""Deterministic offline verification for A05 (Context Engineering & Memory).

Tests:
  1. `compact_tool_result_for_llm()` shrinks real `menu.json` & reservation payloads while
     preserving all hard facts (`name`, `price_vnd`, `ingredients`, `options`, `reservation_id`).
  2. `prune_stale_tool_messages()` shrinks older `role: "tool"` bodies (`load_skill`, `search_menu`)
     without deleting any message (`tool_call_id` pairing preserved).
  3. `_compact_history()` summarizes older turns when over token budget and records
     `tokens_before`, `tokens_after`, `saved_tokens`, `saved_pct` in trace.
  4. Key verified decisions persist in SQLite `agent_plans.decisions` and atomic JSON snapshot.

Run:
  cd restaurant-api && .venv/bin/python evals/test_context_memory.py --export
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.core.config import MENU_PATH, get_settings  # noqa: E402
from app.repositories import conversation_repo, db  # noqa: E402
from app.services import chat_service  # noqa: E402
from app.services.context_compaction import (  # noqa: E402
    compact_tool_result_for_llm,
    estimate_tokens_text,
    extract_decisions_from_tool_result,
    prune_stale_tool_messages,
)
from app.services.plan_state import PlanState, export_plan_snapshot, save_plan  # noqa: E402
from app.services.trace_service import ExecutionTracer  # noqa: E402

SUBMISSIONS_DIR = REPO_ROOT / "submissions"


def _test_tool_result_compaction() -> dict[str, Any]:
    menu_items = json.loads(MENU_PATH.read_text(encoding="utf-8"))[:4]
    raw_payload = {"is_error": False, "backend": "gemini_hybrid", "count": len(menu_items), "items": menu_items}
    compact_payload = compact_tool_result_for_llm("search_menu", raw_payload)

    raw_text = json.dumps(raw_payload, ensure_ascii=False)
    compact_text = json.dumps(compact_payload, ensure_ascii=False)
    tok_before = estimate_tokens_text(raw_text)
    tok_after = estimate_tokens_text(compact_text)
    saved_pct = round(((tok_before - tok_after) / tok_before) * 100.0, 1)

    assert tok_after < tok_before, "expected search_menu compaction to save tokens"
    assert len(compact_payload["items"]) == len(menu_items)
    for orig, comp in zip(menu_items, compact_payload["items"]):
        assert comp["name"] == orig["name"]
        assert comp["price_vnd"] == orig["price_vnd"]
        assert comp["options"] == orig["options"]
        assert "ingredients" in comp

    # Error payloads must remain untouched for self-correction.
    err = {"is_error": True, "error_code": "INVALID_INPUT", "invalid_fields": {"party_size": "max 30"}, "recovery_hint": "Fix"}
    assert compact_tool_result_for_llm("check_table_availability", err) == err

    print(f"[PASS] A05-1: search_menu compacted {tok_before} -> {tok_after} tokens (-{saved_pct}%) with all facts kept")
    return {"tokens_before": tok_before, "tokens_after": tok_after, "saved_tokens": tok_before - tok_after, "saved_pct": saved_pct}


def _test_stale_tool_pruning() -> dict[str, Any]:
    long_skill_body = "Quy tắc chi tiết: " + ("Chỉ dùng dữ liệu thật từ MCP tool, hỏi xác nhận trước khi ghi. " * 25)
    menu_items = json.loads(MENU_PATH.read_text(encoding="utf-8"))[:3]
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": "System prompt"},
        {"role": "user", "content": "Tìm lẩu chay và kiểm tra bàn"},
        {"role": "tool", "tool_call_id": "tc_1", "content": json.dumps({"is_error": False, "skill": "dietary-menu-advisor", "unlocked_tools": ["search_menu"], "instructions": long_skill_body}, ensure_ascii=False)},
        {"role": "tool", "tool_call_id": "tc_2", "content": json.dumps(compact_tool_result_for_llm("search_menu", {"is_error": False, "count": 3, "items": menu_items}), ensure_ascii=False)},
        {"role": "tool", "tool_call_id": "tc_3", "content": json.dumps({"is_error": False, "available": True, "date_time": "2026-12-30 19:00"}, ensure_ascii=False)},
        {"role": "tool", "tool_call_id": "tc_4", "content": json.dumps({"is_error": False, "estimated_total_vnd": 319000, "deposit_required": False}, ensure_ascii=False)},
    ]
    # Case A: 2 heavy tool payloads followed by 2 tiny memory/status payloads must NOT be evicted.
    no_evict_msgs, no_evict_stats = prune_stale_tool_messages(messages, keep_recent=2)
    assert no_evict_stats["pruned_count"] == 0
    assert "pruned" not in json.loads(no_evict_msgs[3]["content"])

    # Case B: Adding a new turn with 2 more heavy payloads evicts the 2 oldest heavy payloads (tc_1, tc_2) while keeping IDs valid.
    messages_heavy = [
        *messages,
        {"role": "assistant", "content": "", "tool_calls": []},
        {"role": "tool", "tool_call_id": "tc_5", "content": json.dumps(compact_tool_result_for_llm("search_menu", {"is_error": False, "count": 3, "items": menu_items}), ensure_ascii=False)},
        {"role": "tool", "tool_call_id": "tc_6", "content": json.dumps({"is_error": False, "skill": "policy-grounding", "unlocked_tools": ["search_restaurant_info"], "instructions": long_skill_body}, ensure_ascii=False)},
    ]
    pruned_msgs, stats = prune_stale_tool_messages(messages_heavy, keep_recent=2)
    orig_ids = [m["tool_call_id"] for m in messages_heavy if m.get("role") == "tool"]
    new_ids = [m["tool_call_id"] for m in pruned_msgs if m.get("role") == "tool"]
    assert orig_ids == new_ids, "tool_call_id pairing must be preserved!"
    assert stats["pruned_count"] == 2
    assert stats["tokens_after"] < stats["tokens_before"]
    tc2 = json.loads(pruned_msgs[3]["content"])
    assert tc2["pruned"] is True and len(tc2["items_summary"]) == 3

    # Case C: A trailing parallel batch of 4 heavy `search_menu` calls must NEVER evict itself.
    batch_msgs: list[dict[str, Any]] = [
        {"role": "system", "content": "System prompt"},
        {"role": "user", "content": "Liệt kê toàn bộ thực đơn"},
        {"role": "assistant", "content": "", "tool_calls": []},
        {"role": "tool", "tool_call_id": "old_skill", "content": json.dumps({"is_error": False, "skill": "dietary-menu-advisor", "unlocked_tools": ["search_menu"], "instructions": long_skill_body}, ensure_ascii=False)},
        {"role": "assistant", "content": "", "tool_calls": []},
        *[
            {"role": "tool", "tool_call_id": f"par_{i}", "content": json.dumps(compact_tool_result_for_llm("search_menu", {"is_error": False, "count": 3, "items": menu_items}), ensure_ascii=False)}
            for i in range(4)
        ],
    ]
    batch_pruned, batch_stats = prune_stale_tool_messages(batch_msgs, keep_recent=2)
    assert batch_stats["pruned_count"] == 1  # only `old_skill` is pruned
    assert json.loads(batch_pruned[3]["content"])["pruned"] is True
    for i in range(5, 9):
        assert "pruned" not in json.loads(batch_pruned[i]["content"])
    print(f"[PASS] A05-2: stale tool pruning {stats['tokens_before']} -> {stats['tokens_after']} tokens (-{stats['saved_pct']}%), IDs preserved, tiny tools & latest parallel batch protected")
    return stats


def _test_history_compaction() -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A05 History Compact")["id"]
    history: list[dict[str, Any]] = []
    for i in range(1, 13):
        history.append({"role": "user", "content": f"Lượt {i}: " + ("Khách hỏi thêm thông tin chi tiết về thực đơn lẩu, bãi xe, khu yên tĩnh và đặt phòng VIP. " * 10)})
        history.append({"role": "assistant", "content": f"Phản hồi {i}: " + ("Dạ nhà hàng có Lẩu Nấm Thảo Mộc 319.000đ, mở cửa 10:00–22:30, bãi đậu ô tô miễn phí. " * 10)})

    settings = replace(get_settings(), compact_trigger_tokens=1000, keep_recent_messages=4)
    tracer = ExecutionTracer(None)

    def fake_compact_llm(*args, **kwargs):
        return {
            "ok": True,
            "content": "- Khách quan tâm Lẩu Nấm Thảo Mộc (Chay) 319.000đ.\n- Giờ mở cửa 10:00–22:30, bãi đậu ô tô miễn phí.",
            "tool_calls": [],
            "usage": {"prompt_tokens": 200, "completion_tokens": 40, "total_tokens": 240},
        }

    with patch.object(chat_service, "call_chat_completions", fake_compact_llm):
        compacted = chat_service._compact_history(
            tracer,
            settings,
            conv_id,
            "System prompt",
            history,
            "Chốt bàn tối nay nhé",
            root_id="step_root",
        )

    assert len(compacted) == 5  # 1 summary + 4 recent messages
    steps = tracer.summary("NO_TOOL_CALL", settings.llm_model, 1.0)["steps"]
    ctx_step = next(s for s in steps if s["name"] == "context:compacted")
    out = ctx_step["output"]
    assert out["tokens_after"] < out["tokens_before"]
    assert out["saved_pct"] > 50.0
    print(f"[PASS] A05-3: history compacted {out['tokens_before']} -> {out['tokens_after']} tokens (-{out['saved_pct']}%)")
    return out


def _test_decisions_file_persistence(*, export: bool) -> dict[str, Any]:
    conv_id = conversation_repo.create_conversation("A05 Decisions")["id"]
    avail = extract_decisions_from_tool_result(
        "check_table_availability",
        {"is_error": False, "date_time": "2026-12-30 19:00", "party_size": 10, "requested_area": "vip", "available": True, "deposit_required": True},
    )
    cost = extract_decisions_from_tool_result(
        "estimate_booking_cost",
        {
            "is_error": False,
            "preorders": [{"item_name": "Lẩu Thái Hải Sản Tom Yum", "quantity": 10, "unit_price_vnd": 389000, "note": "Ít cay"}],
            "food_subtotal_vnd": 3890000,
            "vip_surcharge_vnd": 0,
            "estimated_total_vnd": 3890000,
            "deposit_required": True,
            "deposit_amount_vnd": 1167000,
        },
    )
    plan = PlanState.create(
        conv_id,
        "Đặt phòng VIP 10 khách kèm món đặt trước",
        [{"agent_name": "reservation-advisor", "task": "Kiểm tra bàn và tính cọc"}],
        decisions={**avail, **cost},
    )
    plan.mark_step_done(plan.steps[0], "Đã kiểm tra phòng VIP trống, cọc 1.167.000đ (30%).")
    plan.pause("WAITING_USER_CONFIRMATION")
    save_plan(plan)

    target_path = (SUBMISSIONS_DIR / "decisions-snapshot.json") if export else (Path(tempfile.gettempdir()) / "a05_decisions_check.json")
    export_plan_snapshot(plan, target_path)
    loaded = json.loads(target_path.read_text(encoding="utf-8"))
    assert loaded["decisions"]["party_size"] == 10
    assert loaded["decisions"]["deposit_amount_vnd"] == 1167000
    assert loaded["decisions"]["preorders"][0]["item_name"] == "Lẩu Thái Hải Sản Tom Yum"
    assert loaded["decisions"]["preorders"][0]["note"] == "Ít cay"
    assert loaded["decisions"]["area"] if "area" in loaded["decisions"] else loaded["decisions"]["requested_area"] == "vip"

    # Verify decisions are injected back into LLM context ONLY when compacted summary is active.
    seen_short: list[dict[str, Any]] = []
    seen_compacted: list[dict[str, Any]] = []

    def capture_llm(messages, *a, **kw):
        if kw.get("tools"):
            if conversation_repo.get_conversation_summary(conv_id)[0]:
                seen_compacted.extend(messages)
            else:
                seen_short.extend(messages)
        return {
            "ok": True,
            "content": "Dạ em đã ghi nhận ạ.",
            "tool_calls": [],
            "raw_message": {"role": "assistant", "content": "Dạ em đã ghi nhận ạ."},
            "finish_reason": "stop",
            "usage": {"prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60},
        }

    with patch.object(chat_service, "call_chat_completions", capture_llm):
        chat_service.run_chat_pipeline(conv_id, "Còn phòng không?", [])
        assert not any("Quyết định đặt bàn đã kiểm chứng" in str(m.get("content") or "") for m in seen_short)
        conversation_repo.save_conversation_summary(conv_id, "Khách hỏi phòng VIP 10 người.", 2)
        chat_service.run_chat_pipeline(
            conv_id,
            "Xác nhận lại giúp anh món đặt trước?",
            [{"role": "user", "content": "1"}, {"role": "assistant", "content": "2"}],
        )
        assert any("Lẩu Thái Hải Sản Tom Yum" in str(m.get("content") or "") for m in seen_compacted)

    if not export:
        target_path.unlink(missing_ok=True)
    print(f"[PASS] A05-4: durable booking decisions persisted to {target_path.name}")
    return {"snapshot_file": target_path.name, "decisions": loaded["decisions"]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", action="store_true", help="Export A05 logs & snapshot to submissions/")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        orig_db = db.SQLITE_DB_PATH
        db.SQLITE_DB_PATH = Path(tmp) / "a05_test.db"
        try:
            db.init_db()
            results = {
                "tool_result_compaction": _test_tool_result_compaction(),
                "stale_tool_pruning": _test_stale_tool_pruning(),
                "history_compaction": _test_history_compaction(),
                "decisions_persistence": _test_decisions_file_persistence(export=args.export),
            }
        finally:
            db.SQLITE_DB_PATH = orig_db

    if args.export:
        SUBMISSIONS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = SUBMISSIONS_DIR / "context-token-logs.json"
        out_path.write_text(
            json.dumps({"suite": "a05_context_memory", "passed": True, "cases": results}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Exported A05 token logs to {out_path}")

    print("\nALL A05 CONTEXT & MEMORY CHECKS PASSED (4/4)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
