"""Deterministic offline verification for long-term user memory (AG 08).

Verifies:
  1. Cross-conversation persistence scoped by `owner_id` (cookie `rb_owner_id`).
  2. Upsert updates existing `(owner_id, key)` instead of appending duplicate rows, keeping `source` & dates.
  3. Server-side `owner_id` pinning prevents cross-user reads/writes even when spoofed args are supplied.
  4. Credential strings (`sk-`, `AIza`, `Bearer`, `password`, `api_key`, `cookie`, `rb_owner_id`) are blocked.
  5. Enum key validation and agent scoping (`menu-advisor` can call memory tools without `load_skill`
     while still blocked from `create_reservation`; `restaurant-info-advisor` is blocked from `save_user_memory`).

Run:
  cd restaurant-api && .venv/bin/python evals/test_long_term_memory.py --export
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.repositories import conversation_repo, db, memory_repo  # noqa: E402
from app.services import chat_service  # noqa: E402
from app.services.tool_gate import GateContext, MEMORY_TOOLS, authorize_and_execute  # noqa: E402
from app.services.trace_service import ExecutionTracer  # noqa: E402

SUBMISSIONS_DIR = REPO_ROOT / "submissions"
OWNER_A = "aaaa1111bbbb2222cccc3333dddd4444"
OWNER_B = "eeee5555ffff6666aaaa7777bbbb8888"


def _ctx(
    caller_name: str,
    conversation_id: str,
    owner_id: str,
    *,
    allow_write: bool = False,
    unlocked_tools: set[str] | None = None,
) -> GateContext:
    return GateContext(
        caller_role="subagent",
        caller_name=caller_name,
        conversation_id=conversation_id,
        owner_id=owner_id,
        trace=ExecutionTracer(None),
        loaded_skills={},
        unlocked_tools=set(unlocked_tools) if unlocked_tools is not None else set(MEMORY_TOOLS),
        allow_write=allow_write,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", action="store_true", help="Export memory test logs to submissions/")
    args = parser.parse_args()

    results: dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as tmp:
        db.SQLITE_DB_PATH = Path(tmp) / "memory_test.db"
        db.init_db()

        conv_1 = conversation_repo.create_conversation("Chat 1", owner_id=OWNER_A)["id"]
        conv_2 = conversation_repo.create_conversation("Chat 2", owner_id=OWNER_A)["id"]
        conv_b = conversation_repo.create_conversation("Chat B", owner_id=OWNER_B)["id"]

        # 1. Cross-conversation persistence (direct pre-unlocked tool without load_skill)
        save_1 = authorize_and_execute(
            _ctx("menu-advisor", conv_1, OWNER_A),
            "save_user_memory",
            {"owner_id": OWNER_A, "key": "spice_level", "value": "không cay", "source": "fake_source"},
        )
        assert save_1["is_error"] is False
        assert save_1["memory"]["source"] == f"conversation:{conv_1}"
        assert save_1["memory"]["created_at"] and save_1["memory"]["updated_at"]

        read_2 = authorize_and_execute(
            _ctx("reservation-advisor", conv_2, OWNER_A),
            "get_user_memory",
            {"owner_id": OWNER_A, "keys": None},
        )
        assert read_2["is_error"] is False and read_2["count"] == 1
        assert read_2["items"][0]["key"] == "spice_level"
        assert read_2["items"][0]["value"] == "không cay"
        assert read_2["items"][0]["source"] == f"conversation:{conv_1}"
        results["cross_conversation"] = {
            "saved_in": conv_1,
            "read_in": conv_2,
            "item": read_2["items"][0],
        }
        print("[PASS] MEM-1: Cross-conversation read succeeded without load_skill; source pinned server-side")

        # 2. Update instead of append on same (owner_id, key)
        created_before = save_1["memory"]["created_at"]
        time.sleep(0.01)
        save_2 = authorize_and_execute(
            _ctx("menu-advisor", conv_2, OWNER_A),
            "save_user_memory",
            {"owner_id": OWNER_A, "key": "spice_level", "value": "cay vừa", "source": None},
        )
        assert save_2["is_error"] is False
        rows_a = memory_repo.get_user_memories(OWNER_A)
        assert len(rows_a) == 1
        assert rows_a[0]["value"] == "cay vừa"
        assert rows_a[0]["source"] == f"conversation:{conv_2}"
        assert rows_a[0]["created_at"] == created_before
        assert rows_a[0]["updated_at"] >= created_before
        results["upsert_no_append"] = {
            "row_count": len(rows_a),
            "updated_item": rows_a[0],
        }
        print("[PASS] MEM-2: Repeated save updated single row in place (count=1, created_at kept, updated_at refreshed)")

        # 3. User isolation + server-side owner_id pinning against spoofed arg
        spoof_read = authorize_and_execute(
            _ctx("menu-advisor", conv_b, OWNER_B),
            "get_user_memory",
            {"owner_id": OWNER_A, "keys": None},
        )
        assert spoof_read["is_error"] is False and spoof_read["count"] == 0
        assert spoof_read["owner_id"] == OWNER_B

        spoof_write = authorize_and_execute(
            _ctx("menu-advisor", conv_b, OWNER_B),
            "save_user_memory",
            {"owner_id": OWNER_A, "key": "preferred_area", "value": "vip", "source": None},
        )
        assert spoof_write["is_error"] is False and spoof_write["memory"]["owner_id"] == OWNER_B
        assert [r["key"] for r in memory_repo.get_user_memories(OWNER_A)] == ["spice_level"]
        assert [r["key"] for r in memory_repo.get_user_memories(OWNER_B)] == ["preferred_area"]
        results["isolation_and_pinning"] = {
            "owner_b_spoof_read_count": spoof_read["count"],
            "owner_a_keys": [r["key"] for r in memory_repo.get_user_memories(OWNER_A)],
            "owner_b_keys": [r["key"] for r in memory_repo.get_user_memories(OWNER_B)],
        }
        print("[PASS] MEM-3: Spoofed owner_id overridden server-side; strict user isolation preserved")

        # 4. Credential blocking
        secret_samples = [
            "sk-1234567890abcdef",
            "AIzaSyDummyKeyForTest12345",
            "Bearer eyJhbGciOiJIUzI1NiJ9.dummy",
            "password=mySecretPassword",
            "api_key=abc123",
            "cookie=session_xyz",
            f"rb_owner_id={OWNER_A}",
        ]
        blocked_codes: list[str] = []
        for sample in secret_samples:
            res = authorize_and_execute(
                _ctx("menu-advisor", conv_1, OWNER_A),
                "save_user_memory",
                {"owner_id": OWNER_A, "key": "dining_notes", "value": sample, "source": None},
            )
            assert res["is_error"] is True and res["error_code"] == "CREDENTIAL_FORBIDDEN", f"Expected block for {sample}: {res}"
            blocked_codes.append(res["error_code"])
        assert all(r["key"] != "dining_notes" for r in memory_repo.get_user_memories(OWNER_A))
        results["credential_blocking"] = {
            "tested_count": len(secret_samples),
            "blocked_count": len(blocked_codes),
            "error_code": "CREDENTIAL_FORBIDDEN",
        }
        print(f"[PASS] MEM-4: All {len(secret_samples)} credential payloads blocked with CREDENTIAL_FORBIDDEN")

        # 5. Enum key check + agent privilege separation
        bad_key = authorize_and_execute(
            _ctx("menu-advisor", conv_1, OWNER_A),
            "save_user_memory",
            {"owner_id": OWNER_A, "key": "freeform_random_key", "value": "test", "source": None},
        )
        assert bad_key["is_error"] is True and bad_key["error_code"] == "INVALID_INPUT"

        info_blocked = authorize_and_execute(
            _ctx("restaurant-info-advisor", conv_1, OWNER_A, unlocked_tools=set(MEMORY_TOOLS)),
            "save_user_memory",
            {"owner_id": OWNER_A, "key": "customer_name", "value": "Minh", "source": None},
        )
        assert info_blocked["is_error"] is True and info_blocked["error_code"] == "PERMISSION_DENIED"

        # Confirm new contact & addressing keys (`phone_number`, `gender`) pass validation cleanly.
        for extra_key, extra_val in (("customer_name", "Minh"), ("phone_number", "0909123456"), ("gender", "nam")):
            saved_extra = authorize_and_execute(
                _ctx("reservation-advisor", conv_1, OWNER_A),
                "save_user_memory",
                {"owner_id": OWNER_A, "key": extra_key, "value": extra_val, "source": None},
            )
            assert saved_extra["is_error"] is False and saved_extra["memory"]["value"] == extra_val

        menu_create_no_skill = authorize_and_execute(
            _ctx(
                "menu-advisor",
                conv_1,
                OWNER_A,
                allow_write=False,
                unlocked_tools=set(MEMORY_TOOLS) | {"create_reservation"},
            ),
            "create_reservation",
            {
                "conversation_id": conv_1,
                "date_time": "2026-12-30 19:00",
                "party_size": 4,
                "area": "quiet",
                "customer_name": "Minh",
                "phone_number": "0909123456",
                "preorders": None,
                "confirm": True,
                "idempotency_key": None,
            },
        )
        assert menu_create_no_skill["is_error"] is True and menu_create_no_skill["error_code"] == "SKILL_NOT_LOADED"

        menu_create_ctx = _ctx(
            "menu-advisor",
            conv_1,
            OWNER_A,
            allow_write=False,
            unlocked_tools=set(MEMORY_TOOLS) | {"create_reservation"},
        )
        menu_create_ctx.loaded_skills = {"reservation-guard": "s1"}
        menu_create_blocked = authorize_and_execute(
            menu_create_ctx,
            "create_reservation",
            {
                "conversation_id": conv_1,
                "date_time": "2026-12-30 19:00",
                "party_size": 4,
                "area": "quiet",
                "customer_name": "Minh",
                "phone_number": "0909123456",
                "preorders": None,
                "confirm": True,
                "idempotency_key": None,
            },
        )
        assert menu_create_blocked["is_error"] is True and menu_create_blocked["error_code"] == "PERMISSION_DENIED"
        results["permissions_and_enum"] = {
            "invalid_key_error": bad_key["error_code"],
            "info_advisor_save_memory_error": info_blocked["error_code"],
            "menu_advisor_create_no_skill_error": menu_create_no_skill["error_code"],
            "menu_advisor_create_reservation_error": menu_create_blocked["error_code"],
        }
        print("[PASS] MEM-5: Enum key enforced; restaurant-info-advisor blocked on save_user_memory; menu-advisor blocked on create_reservation (SKILL_NOT_LOADED / PERMISSION_DENIED)")

        # 6. Orchestrator-only memory injection in run_chat_pipeline (0 extra msgs when owner has no memory)
        captured_messages: list[list[dict[str, Any]]] = []
        orig_call = chat_service.call_chat_completions
        orig_settings = chat_service.get_settings

        def _fake_llm(messages, settings, **kwargs):
            captured_messages.append(messages)
            return {"ok": True, "finish_reason": "stop", "content": "Dạ em đã rõ.", "tool_calls": [], "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}

        class _FakeSettings:
            has_api_key = True
            llm_model = "fake-model"
            llm_timeout_sec = 10
            llm_max_retries = 0
            max_agent_turns = 3
            max_subagent_turns = 3
            agent_token_budget_per_run = 10000
            agent_wall_clock_sec = 30.0
            agent_max_same_error_retries = 2
            compact_trigger_tokens = 12000
            keep_recent_messages = 6

        chat_service.call_chat_completions = _fake_llm
        chat_service.get_settings = lambda: _FakeSettings()
        try:
            chat_service.run_chat_pipeline(conv_2, "Gợi ý giúp mình món cho 2 người", [], owner_id=OWNER_A)
            conv_empty = conversation_repo.create_conversation("Chat New", owner_id="ffff0000eeee1111dddd2222cccc3333")["id"]
            chat_service.run_chat_pipeline(conv_empty, "Chào quán", [], owner_id="ffff0000eeee1111dddd2222cccc3333")
        finally:
            chat_service.call_chat_completions = orig_call
            chat_service.get_settings = orig_settings

        msgs_with_mem, msgs_without_mem = captured_messages
        mem_msgs_a = [m for m in msgs_with_mem if "[Ngữ cảnh sở thích khách hàng" in str(m.get("content") or "")]
        mem_msgs_empty = [m for m in msgs_without_mem if "[Ngữ cảnh sở thích khách hàng" in str(m.get("content") or "")]
        assert len(mem_msgs_a) == 1 and "spice_level: cay vừa" in mem_msgs_a[0]["content"]
        assert msgs_with_mem[-2] is mem_msgs_a[0] and msgs_with_mem[-1]["role"] == "user"
        assert len(mem_msgs_empty) == 0
        results["orchestrator_injection"] = {
            "injected_when_present": True,
            "placed_before_user_msg": True,
            "skipped_when_empty": True,
        }
        print("[PASS] MEM-6: Orchestrator receives saved memory right before user message; 0 extra tokens when empty")

    if args.export:
        SUBMISSIONS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = SUBMISSIONS_DIR / "memory-logs.json"
        out_path.write_text(
            json.dumps({"suite": "long_term_memory", "passed": True, "cases": results}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Exported long-term memory logs to {out_path}")

    print("\nALL LONG-TERM MEMORY CHECKS PASSED (6/6)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
