---
name: updating-reservations
description: >-
  Đổi thời gian, số khách hoặc khu vực của đơn đặt bàn đang hoạt động sau khi
  khách xác nhận, tự kiểm tra bàn trống và tính lại yêu cầu đặt cọc.
allowed-tools: update_reservation
---

## Khi nào dùng
Khách muốn dời giờ, thêm hoặc bớt người, chuyển khu vực. Hủy hẳn thì dùng `canceling-reservations`. Món đặt trước chưa sửa được ở đây: hướng dẫn khách hủy rồi đặt lại hoặc báo nhân viên khi đến quán.

## Quy trình
0. Chỉ sửa được đơn thuộc phiên hiện tại. Đơn ở phiên khác thì hướng dẫn gọi hotline để xác minh danh tính.
1. Xác định đơn bằng `finding-reservations`, chỉ sửa đơn `confirmed`.
2. Xác định rõ thay đổi; thiếu giá trị mới thì hỏi khách.
3. `update_reservation` tự kiểm tra bàn trống cho khung mới. Muốn xem trước thì nạp thêm `booking-tables` và gọi `check_table_availability`.
4. Tóm tắt dạng **trước → sau**, nêu rõ nếu đơn sẽ chuyển sang cần cọc từ 8 khách hoặc VIP. Hỏi xác nhận.
5. Khách đồng ý: gọi `update_reservation(reservation_id, confirm=true, date_time?, party_size?, area?)`, chỉ truyền trường thay đổi.
6. Báo kết quả và `deposit_policy_note`. Đổi giờ trong vòng 4 tiếng trước giờ hẹn: nhắc chính sách và hotline.

## Lỗi
- `NO_AVAILABILITY`: đề xuất giờ hoặc khu vực khác, không tự chọn thay khách.
- `CONFIRMATION_REQUIRED`: quay lại bước xin xác nhận.
- `INVALID_INPUT`: không có trường thay đổi hoặc giá trị sai; hỏi lại khách.

## Ví dụ tình huống
- "Đổi RES-D95FD4 sang 20:00" → tóm tắt "19:00 → 20:00", xác nhận, gọi `update_reservation(date_time="Tối thứ 7 20:00", confirm=true)`.
- "Thêm 5 người nữa, tổng 9" → báo đơn nay cần cọc 30% tối thiểu 500.000đ, xác nhận, gọi `update_reservation(party_size=9, confirm=true)`.
- "Chuyển sang sân vườn" → kiểm tra bàn khu `garden`, xác nhận, cập nhật.
