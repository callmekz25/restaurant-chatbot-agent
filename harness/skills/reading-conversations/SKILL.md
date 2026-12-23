---
name: reading-conversations
description: >-
  Đọc lại các tin nhắn gần nhất của phiên trò chuyện hiện tại từ cơ sở dữ liệu
  để bám sát ngữ cảnh khi khách nhắc lại nội dung đã nói trước đó.
allowed-tools: get_conversation_history
---

## Khi nào dùng
Khách nhắc "như lúc nãy", "bàn hồi nãy", "món mình chọn trước đó" mà ngữ cảnh hiện tại chưa đủ để hiểu.

## Quy trình
1. Gọi `get_conversation_history(conversation_id, limit=6)`, tối đa 20 tin nhắn.
2. Rút thông tin liên quan gồm ngày giờ, số khách, tên món, mã đơn.
3. Cần xem chi tiết đơn thì tiếp tục với `finding-reservations`.
4. Không đọc lại lịch sử cho câu hỏi độc lập; không tiết lộ nội dung phiên khác.

## Ví dụ tình huống
Khách: "Thêm món giống lúc nãy vào đơn nhé" → đọc lịch sử, xác định món đã chọn, giải thích đơn đã tạo chưa sửa được món đặt trước và đề xuất hướng xử lý.
