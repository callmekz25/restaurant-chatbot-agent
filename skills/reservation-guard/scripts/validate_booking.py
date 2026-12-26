#!/usr/bin/env python3
"""Read-only validator for table booking actions (booking-tables skill, S05).

Permission scope: read-only (stdlib only; no network, no filesystem/DB writes).
Degree of freedom: low (strict deterministic validation).
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from typing import Any

VALID_AREAS = {"quiet", "garden", "vip"}
PHONE_RE = re.compile(r"^[0-9+\-\s]{8,15}$")


def validate_booking(payload: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []

    date_time = str(payload.get("date_time") or "").strip()
    try:
        dt = datetime.strptime(date_time, "%Y-%m-%d %H:%M")
        minutes = dt.hour * 60 + dt.minute
        if minutes < 10 * 60 or minutes > 22 * 60 + 30:
            errors.append("OUTSIDE_HOURS: giờ đặt phải nằm trong khung 10:00–22:30.")
    except ValueError:
        errors.append("INVALID_DATE_TIME: date_time phải theo định dạng YYYY-MM-DD HH:mm.")

    party_size = payload.get("party_size")
    if isinstance(party_size, bool) or not isinstance(party_size, int) or not (1 <= party_size <= 30):
        errors.append("INVALID_PARTY_SIZE: party_size phải là số nguyên từ 1 đến 30.")

    area = str(payload.get("area") or "").strip().lower()
    if area not in VALID_AREAS:
        errors.append("INVALID_AREA: area phải thuộc quiet, garden hoặc vip.")

    customer_name = str(payload.get("customer_name") or "").strip()
    if not customer_name:
        errors.append("MISSING_CUSTOMER_NAME: thiếu tên khách hàng.")

    phone_number = str(payload.get("phone_number") or "").strip()
    if not phone_number or not PHONE_RE.match(phone_number):
        errors.append("INVALID_PHONE: số điện thoại không hợp lệ.")

    require_confirm = bool(payload.get("require_confirmation", True))
    if require_confirm and payload.get("confirmed") is not True:
        errors.append("CONFIRM_REQUIRED: không được tạo đơn khi khách chưa xác nhận.")

    deposit_required = None
    if isinstance(party_size, int) and not isinstance(party_size, bool) and area in VALID_AREAS:
        deposit_required = party_size >= 8 or area == "vip"

    return {
        "valid": not errors,
        "deposit_required": deposit_required,
        "errors": errors,
    }


def main() -> int:
    raw = sys.stdin.read().strip() if len(sys.argv) < 2 else sys.argv[1]
    data = json.loads(raw) if raw else {}
    if not isinstance(data, dict):
        print(json.dumps({"valid": False, "errors": ["Input phải là JSON object."]}, ensure_ascii=False))
        return 1
    print(json.dumps(validate_booking(data), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
