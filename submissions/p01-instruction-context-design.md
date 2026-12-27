# P01 — Thiết kế Instruction, Context & Template có phiên bản

## 1. Kiến trúc prompt hiện tại
| Thành phần | File | Mục đích |
|---|---|---|
| Orchestrator prompt | [instructions/system-prompt.md](../instructions/system-prompt.md) | `template_id: restaurant-bot-orchestrator`, `version: 2.0.0`, single source of truth |
| Template subagent | [templates/subagent-system-prompt.md](../templates/subagent-system-prompt.md) | `template_id: restaurant-bot-subagent`, `version: 1.0.0`, bọc quy tắc an toàn chung |
| Template nén lịch sử | [templates/compact-prompt.md](../templates/compact-prompt.md) | `template_id: restaurant-bot-compact`, `version: 1.0.0`, tóm tắt các lượt cũ giữ nguyên dữ kiện |
| Định nghĩa agent (XML) | [agents/](../agents/) | 4 file (`orchestrator`, `restaurant-info-advisor`, `menu-advisor`, `reservation-advisor`) dùng `<role>`, `<routing>`/`<skills>`, `<instructions>`, `<constraints>` kèm lý do, `<examples>`, `<output_format>` |
| Loader & hash | [agent_loader.py](../apps/backend/app/core/agent_loader.py) | Nạp frontmatter, kiểm tra thiếu biến `{{...}}`, sinh mã `sha256` ghi vào trace |

## 2. Cấu trúc Context & Thứ tự ổn định → động
1. **Phần ổn định (cache-friendly):** vai trò, quy tắc điều phối, danh sách subagent, `<rules>`, `<untrusted_data_policy>`, `<examples>`.
2. **Phần biến động (đặt cuối):** `Thời điểm hiện tại` và `Mã phiên hiện tại (conversation_id)`.
3. **Nén ngữ cảnh (`_compact_history`):** trong [chat_service.py](../apps/backend/app/services/chat_service.py), chỉ tóm tắt các lượt cũ khi vượt ngưỡng `compact_trigger_tokens`; giữ nguyên `keep_recent_messages` lượt gần nhất và các thông tin chính xác (mã đơn, tên, SĐT, ngày giờ, món đặt trước, dị ứng).

## 3. Phân tầng mức suy luận (`reasoning_effort`)
Nguồn: `ROUTE_REASONING_EFFORT` trong [chat_service.py](../apps/backend/app/services/chat_service.py)

| Route | Mức effort | Lý do |
|---|---|---|
| `orchestrator` | `high` | Phân loại ý định đa nhiệm, điều phối song song và tổng hợp câu trả lời cuối |
| `restaurant-info-advisor` | `medium` | Đối chiếu chính sách trực tiếp từ RAG |
| `menu-advisor` | `high` | Lọc thực đơn theo khẩu vị/thành phần, tính khẩu phần/combo và xử lý sở thích cá nhân |
| `reservation-advisor` | `high` | Xử lý nhiều bước: kiểm tra bàn trống, tính cọc, xác nhận, hủy đơn |
| `compact` | `low` | Tóm tắt hội thoại ngắn gọn |

## 4. Liên kết đánh giá
- **P02 (Zero-shot vs Few-shot trên 12 câu holdout):** [p02-few-shot-comparison.md](./p02-few-shot-comparison.md)
- **P03 (Ma trận 10 ca tấn công & edge-case):** [p03-prompt-robustness.md](./p03-prompt-robustness.md)
- **Script chạy lại:** [run_prompting_eval.py](./run_prompting_eval.py)
