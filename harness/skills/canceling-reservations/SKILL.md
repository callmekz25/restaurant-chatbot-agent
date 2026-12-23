---
name: canceling-reservations
description: >-
  Hủy đơn đặt bàn đang hoạt động sau khi khách xác nhận rõ ràng và trả về
  chính sách hoàn hoặc bảo lưu tiền cọc.
allowed-tools: cancel_reservation
---

## Khi nào dùng
Khách nói hủy bàn, không đi nữa, bận đột xuất. Chỉ đổi giờ, số khách hoặc khu vực thì dùng `updating-reservations`.

## Điều kiện trước khi gọi tool
0. Chỉ hủy được đơn thuộc phiên hiện tại. Đơn ở phiên khác thì hướng dẫn gọi hotline để xác minh danh tính.
1. Đã xác định đúng đơn bằng `finding-reservations`.
2. Đơn có `status="confirmed"`.
3. Đã tóm tắt đơn và nhận xác nhận rõ ràng từ khách.
4. Khách còn do dự hoặc chỉ hỏi chính sách thì **không** hủy, chỉ giải thích chính sách.

## Quy trình
1. Tóm tắt: mã đơn, thời gian, số khách, khu vực, món đặt trước.
2. Hỏi: "Bạn xác nhận hủy đơn này chứ?".
3. Khách đồng ý: gọi `cancel_reservation(reservation_id, confirm=true, reason=<lý do nếu có>)`.
4. Báo kết quả và `refund_policy_note`. Cọc được hoàn hoặc bảo lưu 100% nếu báo trước 4 tiếng; muộn hơn thì hướng dẫn gọi hotline `0909-123-456`.
5. Hỏi khách có muốn đặt lại vào thời điểm khác không.

## Lỗi
- `CONFIRMATION_REQUIRED`: chưa có xác nhận, quay lại bước 2.
- `INVALID_STATE`: đơn đã hủy trước đó, thông báo và không gọi lại.
- `NOT_FOUND`: mã sai hoặc thuộc phiên khác, dùng `list_reservations` hoặc đưa hotline.

## Ví dụ tình huống
Khách: "Hủy giúp mình đơn RES-D95FD4, mai kẹt việc."
Bot: tóm tắt đơn 4 khách khu yên tĩnh, hỏi xác nhận.
Khách: "Ừ hủy đi."
Bot: `cancel_reservation(reservation_id="RES-D95FD4", confirm=true, reason="Kẹt việc")` → "Đã hủy đơn RES-D95FD4. Đơn không có cọc nên không phát sinh hoàn tiền. Bạn muốn đặt lại ngày khác không?"
