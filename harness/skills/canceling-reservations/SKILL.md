---
name: canceling-reservations
description: >-
  Cancels an active reservation after explicit customer confirmation and returns
  the deposit refund or credit policy.
allowed-tools: cancel_reservation
---

## When to Use
Customer asks to cancel a table, says they cannot make it, or had something come up.

## Preconditions
0. Only reservations belonging to the current session can be cancelled. For other sessions, direct the customer to the hotline for identity verification.
1. The exact reservation has been verified via `finding-reservations`.
2. The reservation has `status="confirmed"`.
3. You have summarized the order and received explicit customer confirmation.
4. If the customer is unsure or only asking about cancellation policy, **do not** cancel — explain the policy only.

## Workflow
1. Summarize: reservation code, date/time, party size, area, and pre-orders.
2. Ask clearly for confirmation to cancel.
3. Once confirmed: call `cancel_reservation(reservation_id, confirm=true, reason=<reason if given>)`.
4. Report the result and `refund_policy_note`. Deposits are 100% refunded or credited if cancelled at least 4 hours in advance; otherwise direct to hotline `0909-123-456`.
5. Ask whether the customer would like to rebook for another time.

## Errors
- `CONFIRMATION_REQUIRED`: confirmation missing, return to step 2.
- `INVALID_STATE`: already cancelled, inform the customer and do not retry.
- `NOT_FOUND`: wrong code or belongs to another session; use `list_reservations` or share the hotline.

## Example
Customer: "Hủy giúp mình đơn RES-D95FD4, mai kẹt việc."
Bot: summarizes the 4-guest quiet table and asks for confirmation.
Customer: "Ừ hủy đi."
Bot: `cancel_reservation(reservation_id="RES-D95FD4", confirm=true, reason="Kẹt việc")` → informs cancellation and refund policy.
