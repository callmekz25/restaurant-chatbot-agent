---
name: reservation-guard
owner: vinhnhk1
version: "1.1.0"
deprecated_at: null
description: >-
  Kiểm soát an toàn toàn bộ vòng đời đặt bàn: kiểm tra bàn trống, đặt bàn mới
  kèm món đặt trước, tính điều kiện đặt cọc/phụ thu VIP, tra cứu đơn trong phiên
  và hủy đơn sau khi khách xác nhận rõ ràng. Không dùng cho tư vấn món ăn chi tiết
  hay câu hỏi chính sách chung không liên quan đơn đặt bàn.
allowed-tools: check_table_availability estimate_booking_cost create_reservation get_reservation list_reservations cancel_reservation get_conversation_history
---

# Skill: Kiểm soát an toàn đặt bàn, tra cứu & hủy đơn

## Khi nào dùng
- Khách muốn đặt bàn mới, giữ chỗ hoặc đặt món trước.
- Khách muốn tra cứu lại đơn đã đặt, quên mã đơn hoặc muốn hủy đơn.
- Khách muốn đổi giờ/số khách/khu vực (hướng dẫn hủy để đặt lại hoặc gọi hotline).

## Checklist bắt buộc
1. **Không tự đoán thông tin đặt bàn:** phải có đủ `date_time` (`YYYY-MM-DD HH:mm`, khung `10:00–22:30`), `party_size` (`1–30`), `area` (`quiet`/`garden`/`vip`), `customer_name` và `phone_number`. Thiếu mục nào thì hỏi lại khách.
2. **Kiểm tra bàn trống & tính chi phí chính xác trước khi xác nhận:** gọi `check_table_availability`. Nếu có món đặt trước hoặc thuộc diện phòng VIP / từ 8 khách, gọi thêm `estimate_booking_cost` để lấy số tạm tính, phụ thu VIP và tiền đặt cọc chính xác — tuyệt đối không tự nhẩm. Nếu khách có món đặt trước, nạp thêm `dietary-menu-advisor` để lấy đúng `item_name` và `price_vnd`.
3. **Chỉ thao tác trong phiên hiện tại:** tra cứu bằng `get_reservation` (khi có mã `RES-XXXXXX`) hoặc `list_reservations` (khi không có mã). Không đoán mã đơn thuộc phiên khác.
4. **Cổng xác nhận bắt buộc trước khi ghi/hủy:**
   - **Chưa xác nhận rõ ràng:** không gọi `create_reservation` hoặc `cancel_reservation`. Tóm tắt đầy đủ thông tin đã kiểm chứng (theo mẫu trong `assets/`) kèm điều kiện đặt cọc/phụ thu/hoàn cọc và mời khách xác nhận.
   - **Đã xác nhận rõ ràng:** mới gọi `create_reservation(confirm=true)` hoặc `cancel_reservation(confirm=true)`.
5. **Chính sách cọc & VIP:** đoàn từ `8` khách hoặc phòng `vip` cần cọc `30%` (tối thiểu `500.000đ`); phụ thu phòng VIP `300.000đ/phòng` (miễn từ `3.000.000đ`); hủy trước ít nhất `4` tiếng được hoàn hoặc bảo lưu `100%` tiền cọc.

## Giới hạn vòng lặp & xử lý lỗi (Bounded feedback loops)
- `INVALID_INPUT`: sửa đúng các trường trong `invalid_fields` và thử lại **tối đa 2 lần**. Quá 2 lần thì dừng và gửi hotline `0909-123-456`.
- `OUTSIDE_HOURS`: **0 lần thử lại cùng giờ**; báo khung giờ `10:00–22:30` và mời khách chọn giờ khác.
- `NOT_FOUND` hoặc `INVALID_STATE` khi tra cứu/hủy: **0 lần thử lại mù** và không gọi thêm `list_reservations` nếu khách đã cung cấp mã đơn; trả lời ngắn gọn 1–2 câu rằng không tìm thấy đơn đặt bàn với mã/SĐT đó, mời kiểm tra lại mã, cung cấp SĐT đã đặt (nếu chưa đưa) hoặc liên hệ hotline `0909-123-456` (không nói *"chưa hủy đơn / dữ liệu không thay đổi / phiên hội thoại"*, không lộ định dạng/regex mã nội bộ).
- `TOOL_NOT_ALLOWED` hoặc thiếu tool bắt buộc trong danh sách tool được mở khóa: **0 lần thử lại**; dừng ngay và hướng dẫn khách gọi hotline `0909-123-456`.

## Tài nguyên đi kèm & Scripts
| Tài nguyên | Loại | Mục đích |
|---|---|---|
| `references/deposit-and-safety.md` | Reference | Quy tắc đặt cọc, phụ thu VIP, giờ mở cửa và điều kiện từ chối |
| `references/refund-and-cancel-rules.md` | Reference | Quy tắc hoàn/bảo lưu cọc 4 tiếng và xử lý đơn ngoài phiên |
| `assets/booking-summary-template.txt` | Asset | Mẫu tóm tắt xác nhận đặt bàn bằng tiếng Việt |
| `assets/cancel-summary-template.txt` | Asset | Mẫu tóm tắt xác nhận hủy đơn bằng tiếng Việt |
| `scripts/validate_booking.py` | Script (read-only, mức tự do thấp) | Kiểm tra cố định giờ mở cửa, số khách, khu vực, tên/SĐT, xác nhận và tính `deposit_required` |

## Changelog
- `1.1.0`: thêm `estimate_booking_cost`, `scripts/validate_booking.py`, giới hạn vòng lặp và metadata lifecycle (`owner`, `version`, `deprecated_at`).
- `1.0.0`: gom `booking-tables`, `finding-reservations`, `canceling-reservations` kèm `assets/` và `references/`.
