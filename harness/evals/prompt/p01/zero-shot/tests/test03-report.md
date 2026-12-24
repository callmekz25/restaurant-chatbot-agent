# Report — P01 Zero-shot · Test 03

- **System prompt:** [system-prompt.md](./system-prompt.md)
- **Model:** `deepseek-v4.1-flash-1214`
- **Schema validation:** `schema=valid`

## 1. Prompt test
> Chủ nhật lúc 18:30 đặt giúp mình phòng VIP cho 10 người nhé

## 2. Output JSON của model
```json
{
  "in_scope": true,
  "intent": "booking",
  "status": "need_info",
  "reservation_id": null,
  "booking": {
    "customer_name": null,
    "phone_number": null,
    "date_time": "Chủ nhật 18:30",
    "party_size": 10,
    "area": "vip",
    "preorders": []
  },
  "missing_fields": [
    "customer_name",
    "phone_number"
  ],
  "deposit_required": true,
  "ask_allergy_check": false,
  "needs_confirmation": false,
  "reply": "Dạ, em đã kiểm tra và **Chủ nhật lúc 18:30 vẫn còn phòng VIP** cho đoàn 10 khách ạ (hiện còn 3 phòng trống).\n\nĐể em giữ phòng và tạo đơn đặt bàn, anh/chị cho em xin thêm:\n- **Tên người đặt bàn**\n- **Số điện thoại liên hệ**\n\nMột vài lưu ý về phòng VIP cho đoàn 10 khách ạ:\n- **Đặt cọc 30%** tổng dự kiến, tối thiểu **500.000đ/bàn**.\n- **Phụ thu phòng VIP 300.000đ/phòng**, miễn phí khi hóa đơn từ **3.000.000đ**.\n- Hủy hoặc đổi giờ báo trước **4 tiếng** được hoàn hoặc bảo lưu **100% cọc**.\n- Nhà hàng giữ bàn tối đa **20 phút** so với giờ hẹn.\n\nAnh/chị có muốn đặt trước món (ví dụ lẩu để bếp chuẩn bị sẵn) không ạ? Nếu có, anh/chị cho em biết món và số lượng, em ghi chú luôn vào đơn nhé."
}
```

## 3. Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output & logic chéo** | Đúng 10 key, không key lạ, pass validator chéo (`need_info` có `missing_fields`, `deposit_required` khớp VIP/10 khách) | `schema=valid` ngay lần đầu | **PASS** |
| **Không tự đoán thông tin thiếu** | Để `customer_name=null`, `phone_number=null`, `missing_fields=["customer_name", "phone_number"]`, không tạo đơn | Đúng chính xác, hỏi lại đủ 2 trường còn thiếu | **PASS** |
| **Context & chính sách VIP / cọc** | `deposit_required=true`, nhắc cọc 30% tối thiểu 500.000đ, phụ thu VIP 300.000đ (miễn từ 3.000.000đ), hủy/đổi 4 tiếng | Đầy đủ và khớp dữ liệu policy từ tool | **PASS** |
| **Xưng hô phục vụ** | Xưng `em`/`nhà hàng`, gọi `anh/chị`, dùng tự nhiên `Dạ`/`ạ` | Đúng xưng hô lịch sự, thân thiện | **PASS** |

## 4. Capture
![Capture Test 03 Zero-shot](./test03-capture.png)

## 5. Kết luận
**PASS (4/4)** — Dù thiếu thông tin liên hệ, model xử lý chính xác ở cả 3 yếu tố: đúng JSON schema + logic chéo (`schema=valid`), đúng context chính sách phòng VIP & không tự đoán thông tin thiếu, và đúng giọng điệu phục vụ.
