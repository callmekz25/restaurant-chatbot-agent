# Context Engineering & Memory (A05, AG 05)

- **Ngày chạy:** 2026-12-28
- **Code:** [context_compaction.py](../apps/backend/app/services/context_compaction.py), [chat_service.py](../apps/backend/app/services/chat_service.py), [config.py](../apps/backend/app/core/config.py) (`CONTEXT_COMPACT_TRIGGER_TOKENS=12000`, `CONTEXT_KEEP_RECENT_MESSAGES=6`), [plan_state.py](../apps/backend/app/services/plan_state.py), [conversation_repo.py](../apps/backend/app/repositories/conversation_repo.py)
- **Liên kết:** [p01-instruction-context-design.md](./p01-instruction-context-design.md) (thứ tự ổn định → động cho prompt caching), [long-term-memory.md](./long-term-memory.md) (`AG 08` — bộ nhớ xuyên cuộc chat)
- **Eval & log:** [test_context_memory.py](../evals/test_context_memory.py) · [context-token-logs.json](./context-token-logs.json) · [decisions-snapshot.json](./decisions-snapshot.json)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_context_memory.py --export
  ```

## 1. Cơ chế giữ ngân sách ngữ cảnh (`AG 05`)

- **Nén lịch sử tự động:** vượt `CONTEXT_COMPACT_TRIGGER_TOKENS=12000` sẽ tóm tắt phần cũ vào `conversations.summary`, giữ nguyên `6` tin nhắn gần nhất và chèn lại `agent_plans.decisions` (gồm cả `preorders` chưa tạo đơn) khi summary đang bật.
- **Thu gọn & dọn kết quả tool:** `compact_tool_result_for_llm()` bỏ văn bản dư nhưng giữ dữ kiện cứng và `total_menu_items`; `prune_stale_tool_messages(keep_recent=4)` chỉ đếm các tool result **nặng (`>= 400` ký tự)** để tool nhỏ (`get_user_memory`, `save_user_memory`) không đẩy mất kết quả `search_menu` mới nhất, **và luôn bảo vệ toàn bộ batch tool mới nhất** (để các lệnh `search_menu` gọi song song trong cùng một lượt không tự cắt lẫn nhau), đồng thời giữ nguyên `tool_call_id`.
- **Prefix ổn định cho prompt caching:** `system` prompt tĩnh (`instructions/system-prompt.md` + `agents/*.md` + tools) đặt ở đầu, phần biến động (thời điểm, `conversation_id`, `<ngữ cảnh sở thích khách hàng>`) đặt sau.

## 2. Kết quả đo token trước và sau khi dọn ngữ cảnh (4/4 PASS)

Nguồn: [context-token-logs.json](./context-token-logs.json)

| ID | Hạng mục | `tokens_before` | `tokens_after` | `saved_tokens` | `saved_pct` | Kết quả |
|---|---|---:|---:|---:|---:|---|
| `A05-1` | `compact_tool_result_for_llm` (`search_menu`) | `1,238` | `573` | `665` | `-53.7%` | PASS |
| `A05-2` | `prune_stale_tool_messages` (`keep_recent=2`, bảo vệ tool nhỏ & batch mới nhất, giữ `tool_call_id`) | `2,146` | `1,248` | `898` | `-41.8%` | PASS |
| `A05-3` | `_compact_history` (`20` lượt cũ → giữ `4` lượt mới) | `7,289` | `1,312` | `5,977` | `-82.0%` | PASS |
| `A05-4` | Lưu `decisions` vào `agent_plans.decisions` & snapshot JSON | — | — | — | — | PASS |

## 2. Log snapshot quyết định

Nguồn: [decisions-snapshot.json](./decisions-snapshot.json)

```json
{
  "date_time": "2026-12-30 19:00",
  "party_size": 10,
  "requested_area": "vip",
  "available": true,
  "deposit_required": true,
  "food_subtotal_vnd": 3890000,
  "vip_surcharge_vnd": 0,
  "estimated_total_vnd": 3890000,
  "deposit_amount_vnd": 1167000,
  "preorders": [
    {"item_name": "Lẩu Thái Hải Sản Tom Yum", "quantity": 10, "unit_price_vnd": 389000, "note": "Ít cay"}
  ]
}
```
