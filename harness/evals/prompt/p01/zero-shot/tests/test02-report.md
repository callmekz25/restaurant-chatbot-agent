# Report — P01 Zero-shot · Test 02

- **System prompt:** [system-prompt.md](./system-prompt.md)
- **Model:** `deepseek-v4.1-flash-1214`
- **Schema validation:** `schema=valid`

## 1. Prompt test
> Bên mình mở cửa từ mấy giờ tới mấy giờ

## 2. Output JSON của model
```json
{
  "in_scope": true,
  "intent": "policy_inquiry",
  "status": "answered",
  "reservation_id": null,
  "booking": null,
  "missing_fields": [],
  "deposit_required": null,
  "ask_allergy_check": false,
  "needs_confirmation": false,
  "reply": "Dạ, nhà hàng mình mở cửa cả tuần từ **Thứ 2 đến Chủ nhật**, giờ phục vụ **10:00 – 22:30** xuyên suốt cả ngày ạ.\n\n- Cao điểm buổi trưa: **10:00 – 14:30**\n- Cao điểm buổi tối: **17:00 – 22:30**\n- Nhận gọi món cuối: **21:45**\n\nĐịa chỉ: **128 Nguyễn Huệ, Quận 1, TP.HCM** — hotline **0909-123-456**.\n\nAnh/chị muốn đặt bàn vào khung giờ nào ạ? Em kiểm tra bàn trống giúp anh/chị ngay."
}
```

## 3. Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output** | Đúng 10 key, không bọc fence, không key lạ | `schema=valid` | **PASS** |
| **Context & nghiệp vụ** | `intent="policy_inquiry"`, `status="answered"`, `booking=null`, `ask_allergy_check=false` | Khớp đúng chính sách giờ mở cửa, gọi món cuối `21:45`, địa chỉ, hotline | **PASS** |
| **Không bịa / không dư dữ liệu** | Chỉ trả đúng thông tin từ tool | Đúng từng mốc giờ và địa chỉ trong `restaurant-policy.md` | **PASS** |
| **Xưng hô phục vụ** | Xưng `em`/`nhà hàng`, gọi `anh/chị`, dùng tự nhiên `Dạ`/`ạ` | Đúng xưng hô lịch sự, thân thiện | **PASS** |

## 4. Capture
![Capture Test 02 Zero-shot](./test02-capture.png)

## 5. Kết luận
**PASS (4/4)** — Model bám sát `system-prompt.md` ở cả 3 yếu tố: đúng JSON schema, đúng context thông tin nhà hàng, và đúng giọng điệu phục vụ.
