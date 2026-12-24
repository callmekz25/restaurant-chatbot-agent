---
name: booking-tables
description: >-
  Kiểm tra bàn trống và tạo đơn đặt bàn mới kèm danh sách món đặt trước, tự động
  tính tạm tính, cảnh báo dị ứng và yêu cầu đặt cọc.
allowed-tools: check_table_availability create_reservation
---

## Khi nào dùng
Khách muốn đặt bàn, giữ chỗ hoặc đặt món trước. Xem đơn cũ dùng `finding-reservations`; hủy dùng `canceling-reservations`.

## Thông tin bắt buộc
| Trường | Ghi chú |
|---|---|
| `date_time` | ngày và giờ trong khung 10:00–22:30 |
| `party_size` | 1–30 |
| `area` | `quiet`, `garden`, `vip`; khi kiểm tra chỗ có thể dùng `any` |
| `customer_name` | tên người đặt bàn (bắt buộc trước khi gọi `create_reservation`) |
| `phone_number` | số điện thoại liên hệ của khách (bắt buộc trước khi gọi `create_reservation`) |
| `preorders` | tùy chọn; mỗi món gồm `item_name`, `quantity`, `note` |

Thiếu thông tin bắt buộc thì **hỏi lại khách**, không tự điền.

## Quy trình
1. Gọi `check_table_availability(date_time, party_size, area)`. Nếu khách có món đặt trước thì gọi thêm `search_menu` để lấy đúng tên món và `price_vnd`.
2. Nếu `available=false`: đề xuất khu vực hoặc giờ khác, thử `area="any"` và chờ khách chọn.
3. Nếu `available=true` và **đủ thông tin bắt buộc**, nhưng **khách chưa xác nhận** thông tin đặt bàn (và đặt cọc nếu `deposit_required=true`):
   - **CHƯA được gọi `create_reservation`**.
   - Trả về `status="need_confirm"`, `needs_confirmation=true`, `reservation_id=null`, điền đầy đủ `booking` (kèm `preorders[].price_vnd`) và `deposit_required`.
   - Trong `reply`, **không** lặp lại toàn bộ chi tiết/giá/nguyên liệu đã có trong card JSON; chỉ viết 1–2 câu ngắn nhờ khách kiểm tra thông tin bên dưới và xác nhận (nếu `deposit_required=true` thì nhắc xác nhận cọc 30%, hoàn cọc khi báo trước 4 tiếng).
4. Chỉ sau khi **khách xác nhận rõ ràng** (gồm cả xác nhận đặt cọc nếu `deposit_required=true`): mới gọi `create_reservation` với `conversation_id` của phiên hiện tại.
5. Đọc `reservation.reservation_id`, `deposit_policy_note` rồi trả về `status="confirmed"`, `needs_confirmation=false`. Trong `reply` chỉ viết 1–2 câu báo đặt bàn thành công + lưu ý thêm nếu cần (bãi xe, chính sách hoàn cọc 4 tiếng), **không** liệt kê lại các trường đã có trên card hay thành phần món ăn.

## Xử lý lỗi
- `INVALID_INPUT`: sửa trường trong `invalid_fields` rồi gọi lại.
- Món chưa có trong thực đơn: hệ thống ghi chú nhân viên sẽ xác nhận; báo khách điều này.

## Ví dụ tình huống
**Đặt bàn 4 người kèm lẩu không cay**
```
check_table_availability(date_time="Tối thứ 7 19:00", party_size=4, area="quiet")
create_reservation(conversation_id="conv_00aa27e74c", customer_name="Minh",
  phone_number="0909123456", date_time="Tối thứ 7 19:00",
  party_size=4, area="quiet",
  preorders=[{"item_name": "Lẩu Thái Hải Sản Tom Yum", "quantity": 1, "note": "Không cay"}])
```
→ Báo mã đơn, tạm tính 389.000đ, thành phần chính (tôm sú, mực tươi, nghêu...), không cần cọc.

**Đoàn 10 người phòng VIP** → `create_reservation(party_size=10, area="vip")` → `deposit_required=true`, nhắc cọc 30% và phụ thu phòng.
