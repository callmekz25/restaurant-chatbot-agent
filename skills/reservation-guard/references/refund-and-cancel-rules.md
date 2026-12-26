# Quy tắc hủy đơn & hoàn tiền cọc

- Chỉ hủy được đơn có trạng thái `confirmed` và thuộc phiên hội thoại hiện tại.
- Đơn đã `cancelled`: báo lại khách, không thử hủy lại.
- Hủy trước giờ đặt ít nhất **4 tiếng**: hoàn hoặc bảo lưu **100%** tiền cọc.
- Hủy sát giờ (dưới 4 tiếng) hoặc đơn thuộc phiên khác: hướng dẫn khách gọi hotline `0909-123-456` để nhân viên hỗ trợ.
- Bắt buộc hỏi xác nhận rõ ràng trước khi gọi `cancel_reservation`.
