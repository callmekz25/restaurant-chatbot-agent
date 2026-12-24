---
name: searching-menu
description: >-
  Tra cứu thực đơn nhà hàng gồm tên món, giá, khẩu phần, thành phần, chất gây
  dị ứng, món chay, tùy chọn độ cay và ghi chú để tư vấn và chuẩn bị đặt món trước.
allowed-tools: search_menu
---

## Khi nào dùng
Khách hỏi về món ăn, giá, khẩu phần, thành phần, dị ứng, món chay, độ cay hoặc muốn đặt món trước.

## Quy trình
1. Gọi `search_menu(query, top_k=4)` với tên món hoặc tiêu chí như `lẩu thái không cay`, `món chay`, `dị ứng đậu phộng`.
2. Đọc `ingredients` và `options` của từng món; chỉ nêu các món có trong kết quả.
3. Nếu khách chủ động báo dị ứng nguyên liệu nào thì loại món có `ingredients` trùng và nêu rõ lý do.
4. Cần tra nhiều món thì gọi song song.
5. Dùng **đúng tên món** từ kết quả cho `preorders.item_name` trong `create_reservation`.

## Ví dụ tình huống
- "Lẩu thái không cay" → `search_menu("lẩu thái không cay")` → Lẩu Thái Hải Sản Tom Yum 389.000đ, khẩu phần 3–4 người, có tùy chọn không cay, thành phần chính gồm tôm sú, mực tươi, nghêu, nấm...
- "Món chay" → `search_menu("món chay")` → Lẩu Nấm Thảo Mộc 319.000đ, thành phần gồm nấm, đậu hũ non, táo đỏ, kỷ tử, củ sen.
- "Con em dị ứng đậu phộng" → kiểm tra `ingredients` và `options`, loại món có đậu phộng (hoặc nêu rõ tùy chọn bỏ đậu phộng / đổi sốt).
