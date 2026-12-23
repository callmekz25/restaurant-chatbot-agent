---
name: finding-reservations
description: >-
  Tra cứu đơn đặt bàn đã lưu theo mã RES-XXXXXX hoặc liệt kê các đơn của phiên
  trò chuyện hiện tại kèm trạng thái đã xác nhận hoặc đã hủy.
allowed-tools: get_reservation list_reservations
---

## Khi nào dùng
- Khách hỏi lại thông tin đơn hoặc kiểm tra trạng thái.
- Bước đầu tiên bắt buộc trước khi hủy hoặc đổi đơn.
- Khách quên mã đặt bàn.

## Phạm vi truy cập
- Hệ thống **chỉ trả đơn do chính phiên trò chuyện này tạo ra**. Harness tự ghi đè `conversation_id` thật ở phía server.
- Mã đúng nhưng thuộc phiên khác trả `NOT_FOUND` giống mã không tồn tại, tránh lộ dữ liệu và dò mã.
- Tuyệt đối không tiết lộ, suy đoán hay gợi ý có đơn nào ngoài kết quả tool.

## Quy trình
1. Có mã `RES-XXXXXX`: gọi `get_reservation(reservation_id)`.
2. Không có mã: gọi `list_reservations(conversation_id)` và liệt kê ngắn mã, thời gian, số khách, khu vực, trạng thái.
3. Có nhiều đơn `confirmed`: nhờ khách chọn đơn, không tự chọn.
4. Gặp `NOT_FOUND` hoặc danh sách rỗng: không thử mã khác thay khách. Giải thích đơn có thể được đặt ở phiên hoặc kênh khác và hướng dẫn gọi hotline `0909-123-456` để nhân viên xác minh danh tính.

## Ví dụ tình huống
- "Đơn của mình đặt gì ấy nhỉ?" → `list_reservations` → trình bày đơn gần nhất của phiên này.
- "Tra giúp RES-AAAAAA" của người khác → `NOT_FOUND` → trả lời không tìm thấy đơn này trong phiên hiện tại và đưa hotline.
- "Kiểm tra giúp RES-D95FD4" → `get_reservation` → báo thời gian, món đặt trước, trạng thái cọc và trạng thái đơn.
