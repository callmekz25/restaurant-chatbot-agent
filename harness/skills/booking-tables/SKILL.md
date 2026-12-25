---
name: booking-tables
description: >-
  Checks table availability and creates new reservations with optional pre-ordered
  dishes, calculating subtotals, flagging deposit requirements, and verifying confirmation.
allowed-tools: check_table_availability create_reservation
---

## When to Use
Customer wants to book a table, hold a spot, or pre-order dishes. Use `finding-reservations` to view existing orders and `canceling-reservations` to cancel.

## Required Information
| Field | Notes |
|---|---|
| `date_time` | `YYYY-MM-DD HH:mm` within 10:00–22:30 |
| `party_size` | 1–30 |
| `area` | `quiet`, `garden`, `vip`; availability check also accepts `any` |
| `customer_name` | Required before calling `create_reservation` |
| `phone_number` | Required before calling `create_reservation` |
| `preorders` | Optional; each item has `item_name`, `quantity`, `note` |

If any required field is missing, **ask the customer** — never guess.

## Workflow
1. Call `check_table_availability(date_time, party_size, area)`. If the customer has pre-orders, first load `searching-menu` to call `search_menu` and get the exact `item_name` and `price_vnd`.
2. If `available=false`: try `area="any"` or suggest the nearest available slot and wait for the customer to choose.
3. If `available=true` and **all required fields are present**, but the **customer has not explicitly confirmed** the summary (and deposit if `deposit_required=true`):
   - **Do not call `create_reservation` yet.**
   - Return `status="need_confirm"`, `needs_confirmation=true`, `reservation_id=null`, full `booking` (including `preorders[].price_vnd`), and `deposit_required`.
   - Keep `reply` to 1–2 short sentences asking the customer to verify the card and confirm (mention the 30% deposit and 4-hour refund rule if `deposit_required=true`).
4. Only after **explicit customer confirmation** (including deposit if required), call `create_reservation` with the current session's `conversation_id`.
5. Read `reservation.reservation_id` and `deposit_policy_note`, return `status="confirmed"`, `needs_confirmation=false`. Keep `reply` to 1–2 short sentences confirming success plus any extra note not on the card (do not repeat card fields or list ingredients).

## Error Handling
- `INVALID_INPUT`: fix fields listed in `invalid_fields` and retry.
- Dish not found in the menu: inform the customer that staff will confirm it manually.

## Examples
**Booking for 4 with non-spicy hotpot**
```
check_table_availability(date_time="2026-12-26 19:00", party_size=4, area="quiet")
create_reservation(conversation_id="conv_00aa27e74c", customer_name="Minh",
  phone_number="0909123456", date_time="2026-12-26 19:00",
  party_size=4, area="quiet",
  preorders=[{"item_name": "Lẩu Thái Hải Sản Tom Yum", "quantity": 1, "note": "Không cay"}])
```

**Group of 10 in VIP room** → `create_reservation(party_size=10, area="vip")` → `deposit_required=true`, remind about the 30% deposit and room surcharge.
