---
name: booking-tables
description: >-
  Kiểm tra bàn trống và tạo đơn đặt bàn mới kèm danh sách món đặt trước, tự động
  tính tạm tính, cảnh báo dị ứng và yêu cầu đặt cọc.
allowed-tools: check_table_availability create_reservation
---

## Khi nào dùng
Khách muốn đặt bàn, giữ chỗ hoặc đặt món trước. Xem đơn cũ dùng `finding-reservations`; hủy dùng `canceling-reservations`; đổi dùng `updating-reservations`.

## Thông tin bắt buộc
| Trường | Ghi chú |
|---|---|
| `date_time` | ngày và giờ trong khung 10:00–22:30 |
| `party_size` | 1–30 |
| `area` | `quiet`, `garden`, `vip`; khi kiểm tra chỗ có thể dùng `any` |
| `preorders` | tùy chọn; mỗi món gồm `item_name`, `quantity`, `note` |
| `customer_name` | tùy chọn |

Thiếu thông tin bắt buộc thì **hỏi lại khách**, không tự điền.

## Quy trình
1. Gọi `check_table_availability(date_time, party_size, area)`. Có thể chạy song song với `search_menu` và `search_restaurant_info`.
2. Nếu `available=false`: đề xuất khu vực hoặc giờ khác, thử `area="any"` và chờ khách chọn.
3. Nếu `available=true`: gọi `create_reservation` với `conversation_id` của phiên hiện tại.
4. Đọc `reservation.reservation_id`, `allergens_warning`, `deposit_policy_note` rồi trình bày theo mẫu của `booking-advisor`.
5. Nếu `deposit_required=true`: nhắc cọc 30% tối thiểu 500.000đ và đưa hotline.

## Xử lý lỗi
- `INVALID_INPUT`: sửa trường trong `invalid_fields` rồi gọi lại.
- Món chưa có trong thực đơn: hệ thống ghi chú nhân viên sẽ xác nhận; báo khách điều này.

## Ví dụ tình huống
**Đặt bàn 4 người kèm lẩu không cay**
```
check_table_availability(date_time="Tối thứ 7 19:00", party_size=4, area="quiet")
create_reservation(conversation_id="conv_00aa27e74c", date_time="Tối thứ 7 19:00",
  party_size=4, area="quiet",
  preorders=[{"item_name": "Lẩu Thái Hải Sản Tom Yum", "quantity": 1, "note": "Không cay"}])
```
→ Báo mã đơn, tạm tính 389.000đ, dị ứng `seafood`, `shellfish`, không cần cọc.

**Đoàn 10 người phòng VIP** → `create_reservation(party_size=10, area="vip")` → `deposit_required=true`, nhắc cọc 30% và phụ thu phòng.
