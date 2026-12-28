"""Post-tool hook collecting verified booking/cancellation UI cards directly from MCP tool results.

Models stay 100% text-first; cards are built exclusively from real backend tool outputs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TurnArtifacts:
    reservation_card: dict[str, Any] | None = None
    _availability: dict[str, Any] = field(default_factory=dict)
    _cost: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any] | None:
        if not self.reservation_card:
            return None
        return {"reservation_card": self.reservation_card}

    def snapshot(self) -> dict[str, Any]:
        """Serialize full internal state so paused plans can resume with verified artifacts."""
        return {
            "reservation_card": self.reservation_card,
            "_availability": dict(self._availability),
            "_cost": dict(self._cost),
        }

    @classmethod
    def from_snapshot(cls, data: dict[str, Any] | None) -> "TurnArtifacts":
        if not isinstance(data, dict):
            return cls()
        return cls(
            reservation_card=data.get("reservation_card") if isinstance(data.get("reservation_card"), dict) else None,
            _availability=dict(data.get("_availability") or {}),
            _cost=dict(data.get("_cost") or {}),
        )


def collect_post_tool(tool_name: str, result: Any, artifacts: TurnArtifacts) -> None:
    """Inspect a completed MCP tool result and update verified `artifacts`."""
    if not isinstance(result, dict) or result.get("is_error"):
        return

    if tool_name == "check_table_availability":
        if not result.get("available"):
            return
        options = result.get("options") or []
        req_area = str(result.get("requested_area") or "")
        area = req_area if req_area in ("quiet", "garden", "vip") else (options[0].get("area") if options else req_area)
        artifacts._availability = {
            "date_time": result.get("date_time"),
            "party_size": result.get("party_size"),
            "area": area,
            "deposit_required": bool(result.get("deposit_required", False)),
        }
        # Only build a pending booking card if no confirmed/cancelled order was already recorded this turn
        if artifacts.reservation_card is None or artifacts.reservation_card.get("kind") == "pending_booking":
            card = {
                "kind": "pending_booking",
                "status": "need_confirm",
                "needs_confirmation": True,
                **artifacts._availability,
            }
            if artifacts._cost:
                card.update(artifacts._cost)
            artifacts.reservation_card = card

    elif tool_name == "estimate_booking_cost":
        artifacts._cost = {
            "preorders": result.get("preorders") or [],
            "food_subtotal_vnd": result.get("food_subtotal_vnd", 0),
            "vip_surcharge_vnd": result.get("vip_surcharge_vnd", 0),
            "estimated_total_vnd": result.get("estimated_total_vnd", 0),
            "deposit_required": bool(result.get("deposit_required", False)),
            "deposit_amount_vnd": result.get("deposit_amount_vnd", 0),
        }
        if artifacts.reservation_card and artifacts.reservation_card.get("kind") == "pending_booking":
            artifacts.reservation_card.update(artifacts._cost)

    elif tool_name == "create_reservation":
        saved = result.get("reservation") or {}
        if not saved:
            return
        card = {
            "kind": "booking",
            "status": "confirmed",
            "needs_confirmation": False,
            "reservation_id": saved.get("reservation_id"),
            "table_id": saved.get("table_id"),
            "customer_name": saved.get("customer_name"),
            "phone_number": saved.get("phone_number"),
            "date_time": saved.get("date_time"),
            "party_size": saved.get("party_size"),
            "area": saved.get("area"),
            "preorders": saved.get("preorders") or [],
            "estimated_total_vnd": saved.get("estimated_total_vnd", 0),
            "deposit_required": bool(saved.get("deposit_required", False)),
        }
        if artifacts._cost:
            card["vip_surcharge_vnd"] = artifacts._cost.get("vip_surcharge_vnd", 0)
            card["deposit_amount_vnd"] = artifacts._cost.get("deposit_amount_vnd", 0)
        artifacts.reservation_card = card

    elif tool_name == "get_reservation":
        res = result.get("reservation") or {}
        if not res:
            return
        status = str(res.get("status") or "confirmed")
        artifacts.reservation_card = {
            "kind": "reservation",
            "status": status,
            "needs_confirmation": status == "confirmed",
            "reservation_id": res.get("reservation_id"),
            "table_id": res.get("table_id"),
            "customer_name": res.get("customer_name"),
            "phone_number": res.get("phone_number"),
            "date_time": res.get("date_time"),
            "party_size": res.get("party_size"),
            "area": res.get("area"),
            "preorders": res.get("preorders") or [],
            "estimated_total_vnd": res.get("estimated_total_vnd", 0),
            "deposit_required": bool(res.get("deposit_required", False)),
        }

    elif tool_name == "cancel_reservation":
        res = result.get("reservation") or {}
        if not res:
            return
        artifacts.reservation_card = {
            "kind": "cancel",
            "status": "cancelled",
            "needs_confirmation": False,
            "reservation_id": res.get("reservation_id"),
            "table_id": res.get("table_id"),
            "customer_name": res.get("customer_name"),
            "phone_number": res.get("phone_number"),
            "date_time": res.get("date_time"),
            "party_size": res.get("party_size"),
            "area": res.get("area"),
            "preorders": res.get("preorders") or [],
            "estimated_total_vnd": res.get("estimated_total_vnd", 0),
            "deposit_required": bool(res.get("deposit_required", False)),
        }
