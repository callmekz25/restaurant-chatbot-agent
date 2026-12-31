"""Context engineering helpers: tool payload compaction, stale tool pruning, and decision extraction (A05).

Design principles:
  1. Never delete `role: "tool"` messages (preserves OpenAI `tool_call_id` pairing).
  2. Never touch error payloads (model needs `invalid_fields` and `recovery_hint` to self-correct).
  3. Preserve all hard facts (item names, prices, ingredients, options, reservation IDs, dates, deposits)
     while stripping verbose duplicate descriptions, internal IDs, and retrieval metadata.
  4. Full uncompacted payloads always remain in `ExecutionTracer` and `TurnArtifacts`.
"""
from __future__ import annotations

import json
import re
from typing import Any


def estimate_tokens_text(text: str) -> int:
    """Conservative token estimate for Vietnamese + JSON text."""
    return len(text) // 3 + (1 if text else 0)


def estimate_tokens_messages(messages: list[dict[str, Any]]) -> int:
    return sum(len(str(m.get("content") or "")) // 3 + 8 for m in messages)


def _compact_menu_item(item: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "name": item.get("name"),
        "price_vnd": item.get("price_vnd"),
        "servings": item.get("servings"),
    }
    if item.get("category"):
        out["category"] = item["category"]
    ingredients = item.get("ingredients")
    if isinstance(ingredients, list) and ingredients:
        out["ingredients"] = "; ".join(str(x) for x in ingredients)
    options = item.get("options")
    if isinstance(options, list) and options:
        out["options"] = options
    if item.get("preorder_recommended"):
        out["preorder_recommended"] = True
        desc = str(item.get("description") or "").strip()
        if desc:
            lead = re.search(r"[^.;]*đặt trước[^.;]*", desc, re.IGNORECASE)
            if lead:
                out["preorder_note"] = lead.group(0).strip()
    return out


def _compact_reservation_obj(res: dict[str, Any]) -> dict[str, Any]:
    preorders = res.get("preorders") or []
    compact_preorders = [
        f"{p.get('item_name')} x{p.get('quantity')} ({p.get('unit_price_vnd', 0)}đ)"
        + (f" [{p['note']}]" if p.get("note") else "")
        for p in preorders
        if isinstance(p, dict)
    ]
    out: dict[str, Any] = {
        "reservation_id": res.get("reservation_id"),
        "table_id": res.get("table_id"),
        "status": res.get("status"),
        "customer_name": res.get("customer_name"),
        "phone_number": res.get("phone_number"),
        "date_time": res.get("date_time"),
        "party_size": res.get("party_size"),
        "area": res.get("area"),
        "estimated_total_vnd": res.get("estimated_total_vnd"),
        "deposit_required": res.get("deposit_required"),
    }
    if compact_preorders:
        out["preorders"] = compact_preorders
    if res.get("cancel_reason"):
        out["cancel_reason"] = res["cancel_reason"]
    return out


def compact_tool_result_for_llm(tool_name: str, result: Any) -> Any:
    """Shrink bulky MCP tool outputs before sending them to the LLM while preserving factual fields."""
    if not isinstance(result, dict) or result.get("is_error"):
        return result

    if tool_name == "search_menu" and isinstance(result.get("items"), list):
        compact_menu: dict[str, Any] = {
            "is_error": False,
            "count": result.get("count", len(result["items"])),
            "items": [_compact_menu_item(i) for i in result["items"] if isinstance(i, dict)],
        }
        if "total_menu_items" in result:
            compact_menu["total_menu_items"] = result["total_menu_items"]
        return compact_menu

    if tool_name == "search_restaurant_info" and isinstance(result.get("results"), list):
        docs: list[dict[str, Any]] = []
        for d in result["results"]:
            if not isinstance(d, dict):
                continue
            text = str(d.get("content") or d.get("text") or "").strip()
            entry: dict[str, Any] = {
                "doc_id": d.get("doc_id") or "",
                "title": d.get("title") or d.get("section") or "",
                "updated_date": d.get("updated_date") or "",
                "source": d.get("source") or "",
                "content": text[:650] + ("..." if len(text) > 650 else ""),
            }
            docs.append(entry)
        return {"is_error": False, "count": result.get("count", len(docs)), "results": docs}

    if tool_name == "check_table_availability":
        opts = [
            f"{o.get('area')}: {o.get('tables_available')}/{o.get('capacity', o.get('tables_available'))} bàn (max {o.get('max_guests')} khách)"
            for o in (result.get("options") or [])
            if isinstance(o, dict)
        ]
        return {
            "is_error": False,
            "date_time": result.get("date_time"),
            "party_size": result.get("party_size"),
            "requested_area": result.get("requested_area"),
            "available": result.get("available"),
            "deposit_required": result.get("deposit_required"),
            "options": opts,
        }

    if tool_name in ("create_reservation", "get_reservation", "cancel_reservation") and isinstance(result.get("reservation"), dict):
        compact: dict[str, Any] = {
            "is_error": False,
            "reservation": _compact_reservation_obj(result["reservation"]),
        }
        if result.get("deposit_policy_note"):
            compact["deposit_policy_note"] = result["deposit_policy_note"]
        if result.get("refund_policy_note"):
            compact["refund_policy_note"] = result["refund_policy_note"]
        if result.get("idempotent_replay"):
            compact["idempotent_replay"] = True
        return compact

    if tool_name == "list_reservations" and isinstance(result.get("reservations"), list):
        return {
            "is_error": False,
            "count": result.get("count", len(result["reservations"])),
            "reservations": [
                {
                    "reservation_id": r.get("reservation_id"),
                    "status": r.get("status"),
                    "date_time": r.get("date_time"),
                    "party_size": r.get("party_size"),
                    "area": r.get("area"),
                }
                for r in result["reservations"]
                if isinstance(r, dict)
            ],
        }

    return result


def prune_stale_tool_messages(
    messages: list[dict[str, Any]],
    *,
    keep_recent: int = 4,
    min_chars_to_prune: int = 400,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Replace oversized bodies of older `role: "tool"` messages with compact stubs.

    Never deletes messages so `tool_call_id` pairing stays valid.
    Returns `(new_messages, stats)`.
    """
    # Always protect every tool message in the latest trailing tool-call batch
    # so parallel calls (e.g. 6x `search_menu`) never evict their own results.
    latest_batch_indices: set[int] = set()
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") == "tool":
            latest_batch_indices.add(i)
        else:
            break

    # Only count oversized tool results toward `keep_recent` so tiny results like
    # `get_user_memory` / `save_user_memory` never evict the latest `search_menu` payload.
    heavy_tool_indices = [
        i
        for i, m in enumerate(messages)
        if m.get("role") == "tool" and len(str(m.get("content") or "")) >= min_chars_to_prune
    ]
    if len(heavy_tool_indices) <= keep_recent:
        tok = estimate_tokens_messages(messages)
        return messages, {"pruned_count": 0, "tokens_before": tok, "tokens_after": tok, "saved_tokens": 0, "saved_pct": 0.0}

    tokens_before = estimate_tokens_messages(messages)
    keep_indices = set(heavy_tool_indices[-keep_recent:]) | latest_batch_indices
    stale_indices = {i for i in heavy_tool_indices if i not in keep_indices}
    if not stale_indices:
        return messages, {"pruned_count": 0, "tokens_before": tokens_before, "tokens_after": tokens_before, "saved_tokens": 0, "saved_pct": 0.0}
    new_messages: list[dict[str, Any]] = []
    pruned_count = 0

    for idx, msg in enumerate(messages):
        if idx not in stale_indices:
            new_messages.append(msg)
            continue
        raw = str(msg.get("content") or "")
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            new_messages.append(msg)
            continue
        if not isinstance(parsed, dict) or parsed.get("pruned") or parsed.get("is_error"):
            new_messages.append(msg)
            continue

        # Preserve core metadata depending on payload shape.
        if "skill" in parsed and "instructions" in parsed:
            stub = {
                "is_error": False,
                "pruned": True,
                "skill": parsed.get("skill"),
                "unlocked_tools": parsed.get("unlocked_tools") or [],
                "note": "Đã nạp hướng dẫn skill ở lượt trước.",
            }
        elif "skill" in parsed and "path" in parsed and "content" in parsed:
            stub = {
                "is_error": False,
                "pruned": True,
                "skill": parsed.get("skill"),
                "path": parsed.get("path"),
                "note": "Đã đọc tài nguyên skill ở lượt trước.",
            }
        elif "items" in parsed and isinstance(parsed["items"], list):
            stub = {
                "is_error": False,
                "pruned": True,
                "count": parsed.get("count", len(parsed["items"])),
                "items_summary": [
                    f"{i.get('name')} ({i.get('price_vnd')}đ)"
                    for i in parsed["items"]
                    if isinstance(i, dict)
                ],
            }
        elif "results" in parsed and isinstance(parsed["results"], list):
            stub = {
                "is_error": False,
                "pruned": True,
                "count": parsed.get("count", len(parsed["results"])),
                "titles": [str(r.get("title") or "") for r in parsed["results"] if isinstance(r, dict)],
            }
        else:
            compact_raw = json.dumps(parsed, ensure_ascii=False)
            if len(compact_raw) <= min_chars_to_prune:
                new_messages.append(msg)
                continue
            stub = {
                "is_error": False,
                "pruned": True,
                "summary": compact_raw[:220] + "...",
            }
        pruned_count += 1
        new_messages.append({**msg, "content": json.dumps(stub, ensure_ascii=False)})

    tokens_after = estimate_tokens_messages(new_messages)
    saved = max(0, tokens_before - tokens_after)
    saved_pct = round((saved / tokens_before) * 100.0, 1) if tokens_before > 0 else 0.0
    return new_messages, {
        "pruned_count": pruned_count,
        "tokens_before": tokens_before,
        "tokens_after": tokens_after,
        "saved_tokens": saved,
        "saved_pct": saved_pct,
    }


def _compact_decision_preorders(preorders: Any) -> list[dict[str, Any]]:
    if not isinstance(preorders, list):
        return []
    items: list[dict[str, Any]] = []
    for p in preorders:
        if not isinstance(p, dict) or not p.get("item_name"):
            continue
        entry: dict[str, Any] = {
            "item_name": p.get("item_name"),
            "quantity": int(p.get("quantity") or 1),
            "unit_price_vnd": int(p.get("unit_price_vnd") or 0),
        }
        if p.get("note"):
            entry["note"] = str(p["note"])
        items.append(entry)
    return items


def extract_decisions_from_tool_result(tool_name: str, result: Any) -> dict[str, Any]:
    """Extract durable verified booking/policy facts so they persist in `plan.decisions`."""
    if not isinstance(result, dict) or result.get("is_error"):
        return {}
    if tool_name == "check_table_availability":
        return {
            "date_time": result.get("date_time"),
            "party_size": result.get("party_size"),
            "requested_area": result.get("requested_area"),
            "available": result.get("available"),
            "deposit_required": bool(result.get("deposit_required", False)),
        }
    if tool_name == "estimate_booking_cost":
        decisions: dict[str, Any] = {
            "food_subtotal_vnd": result.get("food_subtotal_vnd", 0),
            "vip_surcharge_vnd": result.get("vip_surcharge_vnd", 0),
            "estimated_total_vnd": result.get("estimated_total_vnd", 0),
            "deposit_required": bool(result.get("deposit_required", False)),
            "deposit_amount_vnd": result.get("deposit_amount_vnd", 0),
        }
        preorders = _compact_decision_preorders(result.get("preorders"))
        if preorders:
            decisions["preorders"] = preorders
        return decisions
    if tool_name in ("create_reservation", "get_reservation", "cancel_reservation"):
        res = result.get("reservation") or {}
        if not isinstance(res, dict) or not res.get("reservation_id"):
            return {}
        decisions = {
            "reservation_id": res.get("reservation_id"),
            "table_id": res.get("table_id"),
            "status": res.get("status"),
            "date_time": res.get("date_time"),
            "party_size": res.get("party_size"),
            "area": res.get("area"),
            "estimated_total_vnd": res.get("estimated_total_vnd", 0),
            "deposit_required": bool(res.get("deposit_required", False)),
        }
        preorders = _compact_decision_preorders(res.get("preorders"))
        if preorders:
            decisions["preorders"] = preorders
        return decisions
    return {}
