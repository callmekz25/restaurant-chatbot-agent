---
name: dietary-menu-advisor
owner: vinhnhk1
version: "1.0.0"
deprecated_at: null
description: >-
  Tư vấn thực đơn nhà hàng theo khẩu phần, ngân sách và khẩu vị; kiểm tra giá
  chính xác, thành phần định lượng, món chay, độ cay và gợi ý đổi/bỏ nguyên liệu
  an toàn khi khách báo dị ứng. Không dùng để đặt, tra cứu hay hủy đơn.
allowed-tools: search_menu get_conversation_history
---

# Skill: Tư vấn thực đơn, khẩu phần & an toàn dị ứng

## Khi nào dùng
- Khách hỏi món ăn, giá tiền, khẩu phần, combo, món chay hoặc độ cay.
- Khách chủ động báo dị ứng hoặc cần tùy chỉnh món (`Không cay`, `Ít muối`, bỏ/đổi nguyên liệu).
- Cần xác nhận đúng `item_name` và `price_vnd` trước khi bàn giao sang đặt bàn kèm món trước.

## Quy trình
1. Gọi `search_menu(query, top_k=4)` với từ khóa sát nhu cầu (ví dụ: `lẩu chay`, `lẩu thái không cay`, `dị ứng đậu phộng`). Chỉ gọi song song khi khách hỏi nhiều nhóm món khác nhau.
2. Chỉ gợi ý các món có trong kết quả tool; tuyệt đối không tự bịa tên món, giá tiền hay khẩu phần.
3. Đối chiếu trực tiếp `ingredients` và `options` (không dùng trường cũ `allergens`):
   - Khi khách hỏi thực đơn/thành phần: liệt kê thành phần chính kèm định lượng.
   - Khi khách chủ động báo dị ứng: loại trừ món xung đột, giải thích lý do và gợi ý món an toàn hoặc cách đổi/bỏ nguyên liệu.
   - Không chủ động hỏi khách có dị ứng không.
4. Nếu khách nhắc lại món đã hỏi ở lượt trước và ngữ cảnh chưa đủ, gọi `get_conversation_history`.
5. Giữ nguyên tên món chính xác (`item_name`) và `price_vnd` để bàn giao sang `reservation-guard` khi khách muốn đặt trước.

## Giới hạn vòng lặp & xử lý lỗi
- Không tìm thấy món khớp: thử lại tối đa **1 lần** với từ khóa ngắn hơn; vẫn không có thì nói rõ và gợi ý món gần nhất hoặc hotline `0909-123-456`.

## Tài nguyên đi kèm
| Tài nguyên | Loại | Mục đích |
|---|---|---|
| `references/dietary-and-allergy-guide.md` | Reference | Hướng dẫn kiểm tra món chay, dị ứng và chuyển đổi ghi chú đặt món |

## Changelog
- `1.0.0`: phát hành skill tư vấn thực đơn & dị ứng kèm `references/dietary-and-allergy-guide.md` và metadata lifecycle.
