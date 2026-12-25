---
name: finding-reservations
description: >-
  Looks up saved reservations by RES-XXXXXX code or lists reservations from the
  current conversation session with their confirmed or cancelled status.
allowed-tools: get_reservation list_reservations
---

## When to Use
- Customer asks to check reservation details or status.
- Mandatory first step before canceling or handling a change request.
- Customer forgot their reservation code.

## Access Scope
- Only reservations created in the **current session** are returned. The harness overrides `conversation_id` server-side.
- A valid code from another session returns `NOT_FOUND` just like a nonexistent code to prevent data leakage and enumeration.
- Never disclose, guess, or imply the existence of any reservation outside tool results.

## Workflow
1. Code `RES-XXXXXX` provided: call `get_reservation(reservation_id)`.
2. No code provided: call `list_reservations(conversation_id)` and briefly list code, time, party size, area, and status.
3. Multiple `confirmed` reservations found: ask the customer to pick one — never pick automatically.
4. `NOT_FOUND` or empty list: do not guess other codes. Explain the order may belong to another session/channel and share hotline `0909-123-456`.

## Examples
- "Đơn của mình đặt gì ấy nhỉ?" → `list_reservations` → show the latest order in this session.
- "Tra giúp RES-AAAAAA" (another user's order) → `NOT_FOUND` → report not found in this session and provide the hotline.
- "Kiểm tra giúp RES-D95FD4" → `get_reservation` → report time, pre-orders, deposit status, and order status.
