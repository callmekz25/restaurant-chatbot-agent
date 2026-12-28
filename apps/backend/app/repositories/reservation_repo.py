"""SQLite repository for seating areas and reservations."""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime
from typing import Any

from app.repositories.db import connect, now_iso

DEFAULT_SLOT_MINUTES = 120
_WEEKDAYS_VI = ("Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật")


def _parse_dt(value: str) -> datetime | None:
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def _find_booked_tables(
    conn: sqlite3.Connection,
    date_time: str,
    area: str,
    *,
    slot_minutes: int = DEFAULT_SLOT_MINUTES,
) -> tuple[set[str], int]:
    """Return `(booked_table_ids, legacy_unassigned_count)` overlapping `[date_time, date_time + slot_minutes)`.

    Cancelled reservations are ignored (`status = 'confirmed'`), so cancellations release tables immediately.
    """
    rows = conn.execute(
        "SELECT table_id, date_time FROM reservations WHERE area = ? AND status = 'confirmed'",
        (area,),
    ).fetchall()
    target_dt = _parse_dt(date_time)
    window_sec = max(1, int(slot_minutes)) * 60
    booked_ids: set[str] = set()
    legacy_unassigned = 0
    for r in rows:
        row_dt_str = str(r["date_time"] or "")
        if target_dt is not None:
            row_dt = _parse_dt(row_dt_str)
            if row_dt is not None:
                if abs((target_dt - row_dt).total_seconds()) >= window_sec:
                    continue
            elif row_dt_str != date_time:
                continue
        elif row_dt_str != date_time:
            continue

        if r["table_id"]:
            booked_ids.add(str(r["table_id"]))
        else:
            legacy_unassigned += 1
    return booked_ids, legacy_unassigned


def deposit_required_for(party_size: int, area: str) -> bool:
    """Đoàn từ 8 khách hoặc phòng VIP phải đặt cọc."""
    return party_size >= 8 or area == "vip"


def check_availability(date_time: str, party_size: int, area: str) -> dict[str, Any]:
    areas = ["quiet", "garden", "vip"] if area == "any" else [area]
    with connect() as conn:
        options: list[dict[str, Any]] = []
        for a in areas:
            area_row = conn.execute(
                "SELECT display_name, total_tables, max_guests FROM seating_areas WHERE area = ?",
                (a,),
            ).fetchone()
            if area_row is None:
                continue
            max_guests = int(area_row["max_guests"])
            if party_size > max_guests:
                continue
            all_tables = conn.execute(
                "SELECT table_id FROM restaurant_tables WHERE area = ? AND max_guests >= ? ORDER BY table_id",
                (a, party_size),
            ).fetchall()
            booked_ids, legacy_unassigned = _find_booked_tables(conn, date_time, a)
            free_ids = [r["table_id"] for r in all_tables if r["table_id"] not in booked_ids]
            if legacy_unassigned > 0:
                free_ids = free_ids[legacy_unassigned:]
            if free_ids:
                options.append(
                    {
                        "area": a,
                        "display_name": area_row["display_name"],
                        "tables_available": len(free_ids),
                        "table_ids": free_ids,
                        "capacity": len(all_tables),
                        "max_guests": max_guests,
                    }
                )
    parsed_dt = _parse_dt(date_time)
    result: dict[str, Any] = {
        "date_time": date_time,
        "party_size": party_size,
        "requested_area": area,
        "available": len(options) > 0,
        "options": options,
        "deposit_required": deposit_required_for(party_size, area),
    }
    if parsed_dt is not None:
        result["weekday"] = _WEEKDAYS_VI[parsed_dt.weekday()]
    return result


def create_reservation(
    conversation_id: str,
    customer_name: str,
    date_time: str,
    party_size: int,
    area: str,
    preorders: list[dict[str, Any]],
    estimated_total_vnd: int,
    phone_number: str = "",
) -> dict[str, Any] | None:
    """Create a confirmed reservation atomically, assigning a free `table_id` (None when full)."""
    res_id = f"RES-{uuid.uuid4().hex[:6].upper()}"
    deposit_required = int(deposit_required_for(party_size, area))
    now = now_iso()
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        all_tables = conn.execute(
            "SELECT table_id FROM restaurant_tables WHERE area = ? AND max_guests >= ? ORDER BY table_id",
            (area, party_size),
        ).fetchall()
        booked_ids, legacy_unassigned = _find_booked_tables(conn, date_time, area)
        free_ids = [r["table_id"] for r in all_tables if r["table_id"] not in booked_ids]
        if legacy_unassigned > 0:
            free_ids = free_ids[legacy_unassigned:]
        if not free_ids:
            conn.rollback()
            return None
        assigned_table_id = str(free_ids[0])
        conn.execute(
            """
            INSERT INTO reservations (
                reservation_id, conversation_id, customer_name, phone_number, table_id,
                date_time, party_size, area, preorders_json, estimated_total_vnd,
                deposit_required, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
            """,
            (
                res_id,
                conversation_id,
                customer_name,
                phone_number,
                assigned_table_id,
                date_time,
                party_size,
                area,
                json.dumps(preorders, ensure_ascii=False),
                estimated_total_vnd,
                deposit_required,
                now,
            ),
        )
        conn.commit()
    return {
        "reservation_id": res_id,
        "conversation_id": conversation_id,
        "customer_name": customer_name,
        "phone_number": phone_number,
        "table_id": assigned_table_id,
        "date_time": date_time,
        "party_size": party_size,
        "area": area,
        "preorders": preorders,
        "estimated_total_vnd": estimated_total_vnd,
        "deposit_required": bool(deposit_required),
        "status": "confirmed",
        "created_at": now,
    }


def _row_to_reservation(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["preorders"] = json.loads(item.pop("preorders_json", "[]"))
    item["deposit_required"] = bool(item["deposit_required"])
    return item


def _normalize_phone(phone: str | None) -> str:
    return re.sub(r"\D", "", str(phone or ""))


def get_reservation(reservation_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM reservations WHERE reservation_id = ?", (reservation_id,)).fetchone()
    return _row_to_reservation(row) if row else None


def get_reservation_owner(reservation_id: str) -> str | None:
    """Return `conversations.owner_id` for a reservation (or None if missing/anonymous)."""
    with connect() as conn:
        row = conn.execute(
            """
            SELECT c.owner_id
            FROM reservations r
            JOIN conversations c ON c.id = r.conversation_id
            WHERE r.reservation_id = ?
            """,
            (reservation_id,),
        ).fetchone()
    if not row or not row["owner_id"]:
        return None
    return str(row["owner_id"])


def list_reservations(
    conversation_id: str,
    *,
    owner_id: str | None = None,
    phone_number: str | None = None,
) -> list[dict[str, Any]]:
    """Đơn của phiên hiện tại; nếu có `phone_number` thì lọc khớp SĐT trong phạm vi `owner_id` (hoặc `conversation_id`)."""
    raw_phone = (phone_number or "").strip()
    if raw_phone:
        digits = _normalize_phone(raw_phone)
        if len(digits) < 6:
            return []
        resolved_owner = (owner_id or "").strip()
        with connect() as conn:
            if resolved_owner:
                rows = conn.execute(
                    """
                    SELECT r.*
                    FROM reservations r
                    JOIN conversations c ON c.id = r.conversation_id
                    WHERE c.owner_id = ?
                    ORDER BY r.created_at DESC
                    """,
                    (resolved_owner,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM reservations WHERE conversation_id = ? ORDER BY created_at DESC",
                    (conversation_id,),
                ).fetchall()
        return [_row_to_reservation(r) for r in rows if _normalize_phone(r["phone_number"]) == digits]

    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM reservations WHERE conversation_id = ? ORDER BY created_at DESC",
            (conversation_id,),
        ).fetchall()
    return [_row_to_reservation(r) for r in rows]


def cancel_reservation(reservation_id: str, reason: str = "") -> dict[str, Any] | None:
    """Hủy đơn đang `confirmed`; trả `None` nếu đơn không tồn tại hoặc đã hủy."""
    now = now_iso()
    with connect() as conn:
        cur = conn.execute(
            "UPDATE reservations SET status = 'cancelled', cancel_reason = ?, cancelled_at = ?, updated_at = ? "
            "WHERE reservation_id = ? AND status = 'confirmed'",
            (reason[:200], now, now, reservation_id),
        )
        conn.commit()
    return get_reservation(reservation_id) if cur.rowcount else None


def get_idempotent_response(conversation_id: str, tool_name: str, idempotency_key: str) -> dict[str, Any] | None:
    """Return cached successful write-tool output for `(conversation_id, tool_name, idempotency_key)`."""
    with connect() as conn:
        row = conn.execute(
            """
            SELECT response_json FROM idempotency_keys
            WHERE conversation_id = ? AND tool_name = ? AND idempotency_key = ?
            """,
            (conversation_id, tool_name, idempotency_key),
        ).fetchone()
    return json.loads(row["response_json"]) if row else None


def save_idempotent_response(
    conversation_id: str,
    tool_name: str,
    idempotency_key: str,
    response: dict[str, Any],
) -> None:
    """Persist successful write-tool output so retries with the same key replay safely."""
    with connect() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO idempotency_keys (conversation_id, tool_name, idempotency_key, response_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (conversation_id, tool_name, idempotency_key, json.dumps(response, ensure_ascii=False), now_iso()),
        )
        conn.commit()
