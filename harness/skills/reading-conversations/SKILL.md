---
name: reading-conversations
description: >-
  Reads recent messages from the current conversation session in the database to
  resolve references to earlier turns.
allowed-tools: get_conversation_history
---

## When to Use
Customer says "like earlier", "that table", or "the dish I picked before" and the current context is not enough to resolve it.

## Workflow
1. Call `get_conversation_history(conversation_id, limit=6)` (max 20 messages).
2. Extract relevant details: date/time, party size, dish names, reservation code.
3. If reservation details are needed, continue with `finding-reservations`.
4. Do not read history for standalone questions; never disclose content from another session.

## Example
Customer: "Thêm món giống lúc nãy vào đơn nhé" → read history, identify the dish, explain that confirmed orders cannot be edited, and suggest next steps.
