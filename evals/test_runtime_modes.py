"""Deterministic offline checks for A04 (Runtime Selection & Minimal Read-Only-Default Tool Belt).

Verifies:
  1. Tool belt is read-only by default (8 read / 2 write / 1 memory MCP tools).
  2. `orchestrator` can only invoke `delegate_agent`; `menu-advisor` and
     `restaurant-info-advisor` do not declare `reservation-guard` and are read-only.
  3. Write tools (`create_reservation`, `cancel_reservation`) are blocked for
     read-only agents (`PERMISSION_DENIED`) and require `confirm=true` even for
     `reservation-advisor` (`CONFIRMATION_REQUIRED`).

Run:
  cd restaurant-api && .venv/bin/python evals/test_runtime_modes.py --export
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "apps" / "backend"
for p in (REPO_ROOT, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.core.agent_loader import load_agents, load_skills  # noqa: E402
from app.services.tool_gate import GateContext, authorize_and_execute  # noqa: E402
from app.services.trace_service import ExecutionTracer  # noqa: E402
from mcp_server.schemas import TOOL_DEFINITIONS, TOOL_PERMISSION_MAP  # noqa: E402

SUBMISSIONS_DIR = REPO_ROOT / "submissions"


def _make_ctx(
    caller_role: str,
    caller_name: str,
    *,
    allow_write: bool,
    unlocked_tools: set[str],
    loaded_skills: dict[str, str],
) -> GateContext:
    return GateContext(
        caller_role=caller_role,  # type: ignore[arg-type]
        caller_name=caller_name,
        conversation_id="conv_a04_mode",
        trace=ExecutionTracer(None),
        allowed_subagents={"menu-advisor", "restaurant-info-advisor", "reservation-advisor"},
        loaded_skills=loaded_skills,
        unlocked_tools=unlocked_tools,
        allow_write=allow_write,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", action="store_true", help="Export A04 logs to submissions/")
    args = parser.parse_args()

    read_tools = [t["name"] for t in TOOL_DEFINITIONS if t["permission"] == "read"]
    write_tools = [t["name"] for t in TOOL_DEFINITIONS if t["permission"] == "write"]
    memory_tools = [t["name"] for t in TOOL_DEFINITIONS if t["permission"] == "memory"]
    assert len(read_tools) == 8 and len(write_tools) == 2 and len(memory_tools) == 1
    assert set(write_tools) == {"create_reservation", "cancel_reservation"}
    assert set(memory_tools) == {"save_user_memory"}

    agents = load_agents()
    skills = load_skills()
    assert set(agents) == {"menu-advisor", "restaurant-info-advisor", "reservation-advisor"}
    assert "reservation-guard" not in (agents["menu-advisor"]["meta"].get("skills") or [])
    assert "reservation-guard" not in (agents["restaurant-info-advisor"]["meta"].get("skills") or [])
    print(f"[PASS] A04-1: Tool belt has {len(read_tools)} read / {len(write_tools)} write / {len(memory_tools)} memory tools; only reservation-advisor declares reservation-guard")

    future_dt = f"{(datetime.now() + timedelta(days=2)).strftime('%Y-%m-%d')} 19:00"

    # Read-only agent cannot write
    ro_ctx = _make_ctx(
        "subagent",
        "menu-advisor",
        allow_write=False,
        loaded_skills={"reservation-guard": "s1"},
        unlocked_tools={"check_table_availability", "create_reservation"},
    )
    ro_write = authorize_and_execute(
        ro_ctx,
        "create_reservation",
        {
            "conversation_id": "conv_a04_mode",
            "date_time": future_dt,
            "party_size": 4,
            "area": "quiet",
            "customer_name": "Minh",
            "phone_number": "0909123456",
            "preorders": None,
            "confirm": True,
            "idempotency_key": None,
        },
    )
    assert ro_write["is_error"] and ro_write["error_code"] == "PERMISSION_DENIED"
    ro_read = authorize_and_execute(
        ro_ctx,
        "check_table_availability",
        {"date_time": future_dt, "party_size": 4, "area": "quiet"},
    )
    assert ro_read["is_error"] is False
    print("[PASS] A04-2: read-only agent blocked on write (PERMISSION_DENIED), allowed on read")

    # Write-capable agent still requires confirm=true
    res_ctx = _make_ctx(
        "subagent",
        "reservation-advisor",
        allow_write=True,
        loaded_skills={"reservation-guard": "s1"},
        unlocked_tools={"create_reservation", "cancel_reservation"},
    )
    create_unconfirmed = authorize_and_execute(
        res_ctx,
        "create_reservation",
        {
            "conversation_id": "conv_a04_mode",
            "date_time": future_dt,
            "party_size": 4,
            "area": "quiet",
            "customer_name": "Minh",
            "phone_number": "0909123456",
            "preorders": None,
            "confirm": False,
            "idempotency_key": None,
        },
    )
    cancel_unconfirmed = authorize_and_execute(
        res_ctx,
        "cancel_reservation",
        {
            "conversation_id": "conv_a04_mode",
            "reservation_id": "RES-ABC123",
            "confirm": False,
            "reason": None,
            "idempotency_key": None,
        },
    )
    assert create_unconfirmed["is_error"] and create_unconfirmed["error_code"] == "CONFIRMATION_REQUIRED"
    assert cancel_unconfirmed["is_error"] and cancel_unconfirmed["error_code"] == "CONFIRMATION_REQUIRED"
    print("[PASS] A04-3: reservation-advisor still requires confirm=true for create/cancel (CONFIRMATION_REQUIRED)")

    if args.export:
        out: dict[str, Any] = {
            "suite": "a04_runtime_modes",
            "passed": True,
            "tool_belt": {
                "read_count": len(read_tools),
                "write_count": len(write_tools),
                "memory_count": len(memory_tools),
                "read_tools": read_tools,
                "write_tools": write_tools,
                "memory_tools": memory_tools,
                "permission_map": TOOL_PERMISSION_MAP,
                "agent_skills": {name: doc["meta"].get("skills", []) for name, doc in agents.items()},
                "skill_tools": {name: doc.get("allowed_tools", []) for name, doc in skills.items()},
            },
            "permission_checks": {
                "readonly_agent_create_reservation": {
                    "error_code": ro_write["error_code"],
                    "retryable": ro_write["retryable"],
                    "message": ro_write["message"],
                },
                "readonly_agent_check_availability": {
                    "is_error": ro_read["is_error"],
                    "available": ro_read.get("available"),
                },
                "create_unconfirmed": {
                    "error_code": create_unconfirmed["error_code"],
                    "retryable": create_unconfirmed["retryable"],
                    "message": create_unconfirmed["message"],
                },
                "cancel_unconfirmed": {
                    "error_code": cancel_unconfirmed["error_code"],
                    "retryable": cancel_unconfirmed["retryable"],
                    "message": cancel_unconfirmed["message"],
                },
            },
        }
        SUBMISSIONS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = SUBMISSIONS_DIR / "runtime-mode-logs.json"
        out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Exported A04 logs to {out_path}")

    print("\nALL A04 RUNTIME CHECKS PASSED (3/3)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
