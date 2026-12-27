# Long-Term User Memory (AG 08)

- **Ngày chạy:** 2026-12-27
- **Code:** [db.py](../apps/backend/app/repositories/db.py) (bảng `user_memories`), [memory_repo.py](../apps/backend/app/repositories/memory_repo.py), [schemas.py](../mcp_server/schemas.py) (`MEMORY_KEYS`, `get_user_memory`, `save_user_memory`), [tools.py](../mcp_server/tools.py), [tool_gate.py](../apps/backend/app/services/tool_gate.py) (`MEMORY_TOOL_AGENTS`, `MEMORY_TOOLS`, ghim `owner_id` & `source`), [chat_service.py](../apps/backend/app/services/chat_service.py), [chat.py](../apps/backend/app/api/v1/chat.py)
- **Agent:** [menu-advisor.md](../agents/menu-advisor.md), [reservation-advisor.md](../agents/reservation-advisor.md)
- **Eval & log:** [test_long_term_memory.py](../evals/test_long_term_memory.py) · [memory-logs.json](./memory-logs.json)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_long_term_memory.py --export
  ```

## 1. Thiết kế bộ nhớ dài hạn

- **Phạm vi cô lập:** `owner_id` lấy từ cookie `HttpOnly` `rb_owner_id` và được `tool_gate.py` tự ghim phía server (LLM không thể tự truyền `owner_id` của người khác).
- **Cập nhật thay vì append:** khóa chính `(owner_id, key)`, dùng `ON CONFLICT(owner_id, key) DO UPDATE` giữ nguyên `created_at` và cập nhật `value`, `source`, `updated_at`.
- **Allowlist khóa (`enum`):** `dietary_preference`, `spice_level`, `avoid_ingredients`, `preferred_area`, `preferred_party_size`, `favorite_items`, `customer_name`, `phone_number`, `gender`, `dining_notes`.
- **Nguồn & ngày giờ:** `tool_gate.py` tự gắn `source = "conversation:<conversation_id>"`, `memory_repo.py` lưu ISO timestamp `created_at` và `updated_at`.
- **Chặn credential bằng code:** `contains_credential()` chặn `sk-`, `AIza`, `Bearer `, `api_key`, `password`, `secret`, `rb_owner_id`, `token=`/`cookie=` và trả `CREDENTIAL_FORBIDDEN`.
- **Bơm thẳng đúng agent:** `get_user_memory` (`read`) và `save_user_memory` (`memory`) được mở sẵn cho `menu-advisor` và `reservation-advisor` (không qua `load_skill`); `restaurant-info-advisor` và `orchestrator` không có quyền, còn `menu-advisor` vẫn bị chặn `create_reservation` / `cancel_reservation` (`PERMISSION_DENIED`).
- **Chèn memory vào `orchestrator`:** `_format_user_memories_message()` chèn sở thích đã lưu ngay trước tin nhắn `user` trong `run_chat_pipeline()` (chỉ khi `owner_id` có dữ liệu; user mới = `0` token) để `orchestrator` thu hẹp phạm vi ngay trong `task`, giữ nguyên `system` prompt tĩnh cho prompt caching.

## 2. Kết quả kiểm thử (6/6 PASS)

Nguồn: [memory-logs.json](./memory-logs.json)

| ID | Kịch bản | Chi tiết | Kết quả |
|---|---|---|---|
| `MEM-1` | Đọc xuyên cuộc chat | Lưu ở `conv_1`, đọc lại ở `conv_2` cùng `owner_id` không cần `load_skill`; `source` ghim phía server | PASS |
| `MEM-2` | Ghi đè thay vì append | Lưu lại `spice_level` (`"không cay"` → `"cay vừa"`): `row_count=1`, giữ `created_at`, cập nhật `updated_at` | PASS |
| `MEM-3` | Cô lập & chống giả mạo `owner_id` | `owner_b` truyền giả `owner_id=owner_a` vẫn chỉ đọc/ghi dữ liệu của `owner_b` (`count=0`) | PASS |
| `MEM-4` | Chặn lưu credential | 7/7 payload (`sk-`, `AIza`, `Bearer`, `password`, `api_key`, `cookie`, `rb_owner_id`) trả `CREDENTIAL_FORBIDDEN` | PASS |
| `MEM-5` | Ép enum key & tách quyền | Key ngoài enum trả `INVALID_INPUT`; `restaurant-info-advisor` bị chặn `save_user_memory`; `menu-advisor` vẫn bị chặn `create_reservation` (`SKILL_NOT_LOADED` / `PERMISSION_DENIED`) | PASS |
| `MEM-6` | Chèn memory chỉ ở `orchestrator` | Có memory → chèn ngay trước tin nhắn `user` (`messages[-2]`); user mới chưa có memory → `0` message phụ | PASS |

## 3. Minh hoạ chạy thực tế trên UI

Cuộc chat mới (`conv_85aa406298`) tự đọc lại sở thích `ăn chay`, `không cay` đã lưu từ `conv_ae8e84bda7` (`1 lượt · 12 steps · 55.6s · 29,078 tok`):

![Demo long-term user memory trên UI](./long-term-memory-demo.png)
