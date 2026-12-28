"""Post-tool hook collecting verified booking/cancellation UI cards directly from MCP tool results.

Models stay 100% text-first; cards are built exclusively from real backend tool outputs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

_BOOKABLE_AREAS = ("quiet", "garden", "vip")


def _cost_key(area: Any, party_size: Any) -> str | None:
    area_s = str(area or "")
    if area_s not in _BOOKABLE_AREAS:
        return None
    try:
        guests = int(party_size)
    except (TypeError, ValueError):
        return None
    return f"{area_s}:{guests}" if guests > 0 else None


def _clean_str(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


@dataclass
class TurnArtifacts:
    reservation_card: dict[str, Any] | None = None
    _availability: dict[str, Any] = field(default_factory=dict)
    _costs: dict[str, dict[str, Any]] = field(default_factory=dict)
    _customer: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any] | None:
        if not self.reservation_card:
            return None
        return {"reservation_card": self.reservation_card}

    def snapshot(self) -> dict[str, Any]:
        """Serialize full internal state so paused plans can resume with verified artifacts."""
        return {
            "reservation_card": self.reservation_card,
            "_availability": dict(self._availability),
            "_costs": {k: dict(v) for k, v in self._costs.items()},
            "_customer": dict(self._customer),
        }

    @classmethod
    def from_snapshot(cls, data: dict[str, Any] | None) -> "TurnArtifacts":
        if not isinstance(data, dict):
            return cls()
        raw_costs = data.get("_costs")
        costs: dict[str, dict[str, Any]] = {}
        if isinstance(raw_costs, dict):
            costs = {str(k): dict(v) for k, v in raw_costs.items() if isinstance(v, dict)}
        return cls(
            reservation_card=data.get("reservation_card") if isinstance(data.get("reservation_card"), dict) else None,
            _availability=dict(data.get("_availability") or {}),
            _costs=costs,
            _customer=dict(data.get("_customer") or {}),
        )


def _sync_pending_card(artifacts: TurnArtifacts) -> None:
    """Build `pending_booking` card ONLY when all 5 required booking fields are verified."""
    if artifacts.reservation_card is not None and artifacts.reservation_card.get("kind") != "pending_booking":
        return

    avail = artifacts._availability
    area = str(avail.get("area") or "")
    date_time = _clean_str(avail.get("date_time"))
    party_size = avail.get("party_size")
    customer_name = _clean_str(artifacts._customer.get("customer_name"))
    phone_number = _clean_str(artifacts._customer.get("phone_number"))

    if (
        area not in _BOOKABLE_AREAS
        or not date_time
        or not isinstance(party_size, int)
        or party_size <= 0
        or not customer_name
        or not phone_number
    ):
        # Never show an incomplete confirmation card (e.g. when user hasn't picked area/name/phone yet)
        if artifacts.reservation_card and artifacts.reservation_card.get("kind") == "pending_booking":
            artifacts.reservation_card = None
        return

    card: dict[str, Any] = {
        "kind": "pending_booking",
        "status": "need_confirm",
        "needs_confirmation": True,
        "customer_name": customer_name,
        "phone_number": phone_number,
        "date_time": date_time,
        "party_size": party_size,
        "area": area,
        "deposit_required": bool(avail.get("deposit_required", False)),
    }
    key = _cost_key(area, party_size)
    if key and key in artifacts._costs:
        card.update(artifacts._costs[key])
    artifacts.reservation_card = card


def collect_post_tool(tool_name: str, result: Any, artifacts: TurnArtifacts) -> None:
    """Inspect a completed MCP tool result and update verified `artifacts`."""
    if not isinstance(result, dict) or result.get("is_error"):
        return

    if tool_name == "check_table_availability":
        if not result.get("available"):
            return
        req_area = str(result.get("requested_area") or "")
        # Never coerce "any" into options[0]; only treat explicit bookable area as selected
        if req_area not in _BOOKABLE_AREAS:
            return
        artifacts._availability = {
            "date_time": result.get("date_time"),
            "party_size": result.get("party_size"),
            "area": req_area,
            "deposit_required": bool(result.get("deposit_required", False)),
        }
        _sync_pending_card(artifacts)

    elif tool_name == "estimate_booking_cost":
        name = _clean_str(result.get("customer_name"))
        phone = _clean_str(result.get("phone_number"))
        if name:
            artifacts._customer["customer_name"] = name
        if phone:
            artifacts._customer["phone_number"] = phone

        cost_entry = {
            "preorders": result.get("preorders") or [],
            "food_subtotal_vnd": result.get("food_subtotal_vnd", 0),
            "vip_surcharge_vnd": result.get("vip_surcharge_vnd", 0),
            "estimated_total_vnd": result.get("estimated_total_vnd", 0),
            "deposit_required": bool(result.get("deposit_required", False)),
            "deposit_amount_vnd": result.get("deposit_amount_vnd", 0),
        }
        key = _cost_key(result.get("area"), result.get("party_size"))
        if key:
            artifacts._costs[key] = cost_entry
        _sync_pending_card(artifacts)

    elif tool_name == "get_user_memory":
        for item in result.get("items") or []:
            if not isinstance(item, dict):
                continue
            k = item.get("key")
            v = _clean_str(item.get("value"))
            if k in ("customer_name", "phone_number") and v:
                artifacts._customer[k] = v
        _sync_pending_card(artifacts)

    elif tool_name == "save_user_memory":
        mem = result.get("memory") or {}
        if isinstance(mem, dict):
            k = mem.get("key")
            v = _clean_str(mem.get("value"))
            if k in ("customer_name", "phone_number") and v:
                artifacts._customer[k] = v
        _sync_pending_card(artifacts)

    elif tool_name == "create_reservation":
        saved = result.get("reservation") or {}
        if not saved:
            return
        card: dict[str, Any] = {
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
        key = _cost_key(saved.get("area"), saved.get("party_size"))
        if key and key in artifacts._costs:
            card["vip_surcharge_vnd"] = artifacts._costs[key].get("vip_surcharge_vnd", 0)
            card["deposit_amount_vnd"] = artifacts._costs[key].get("deposit_amount_vnd", 0)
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
