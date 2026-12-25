---
name: searching-policies
description: >-
  Searches restaurant info and policies including overview, menu summary,
  parking, seating areas, opening hours, address, hotline, group deposits,
  cancellations/changes, table holding, and pre-order policy.
allowed-tools: search_restaurant_info
---

## When to Use
Customer asks what the restaurant serves, services, parking, quiet/garden/VIP areas, opening hours, address, deposits, cancellation/change rules, table hold duration, or pre-order policy.

## Workflow
1. Call `search_restaurant_info(query, top_k=3)` with a concise query per topic (e.g., `bãi đậu ô tô`, `đặt cọc đoàn đông`, `giờ mở cửa`).
2. Call in parallel when the customer asks about multiple distinct topics.
3. Report exact figures from tool output (capacity, hours, deposit percentage, cancellation window). Never guess.
4. On `NOT_FOUND`, retry once with keywords from `recovery_hint`; if still missing, direct the customer to the hotline.

## Examples
- "Quán có chỗ đậu ô tô không?" → free parking behind the restaurant for 15 cars (4–7 seats), 24/7 security, 16-seat vans require 2 hours' notice.
- "Đoàn 10 người có phải cọc không?" → 30% deposit, minimum 500,000đ.
- "Hủy bàn có mất cọc không?" → 100% refund or credit if cancelled at least 4 hours in advance.
