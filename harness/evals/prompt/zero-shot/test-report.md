 # Report — P01 Zero-shot

- **System prompt:** [system-prompt.md](./system-prompt.md)
- **Model:** `deepseek-v4.1-flash-1214`
- **Schema validation:** `schema=valid` (3/3 case)


## Tổng quan kết quả
| Case | Prompt test | Nhánh schema | Kết quả |
|---|---|---|---|
| **Test 01** | Nhà hàng mình có những món lẩu nào? | Nhánh 1: Hỏi đáp chung (4 key) | **PASS** |
| **Test 02** | Bên mình mở cửa từ mấy giờ tới mấy giờ | Nhánh 1: Hỏi đáp chung (4 key) | **PASS** |
| **Test 03** | Chủ nhật lúc 18:30 đặt giúp mình phòng VIP cho 10 người nhé | Nhánh 2: Đặt bàn và tra cứu đơn (9 key) | **PASS** |

---

## Test 01

### Prompt test
> Nhà hàng mình có những món lẩu nào?

### Output JSON của model
```json
{
  "in_scope": true,
  "intent": "menu_inquiry",
  "status": "answered",
  "reply": "Dạ, nhà hàng mình hiện có **2 món lẩu** ạ:\n\n**1. Lẩu Thái Hải Sản Tom Yum** — 389.000đ, khẩu phần 3–4 người\n- Thành phần chính: tôm sú tươi 200g, mực ống tươi 180g, nghêu sống 250g, nấm kim châm 100g, nấm bào ngư 100g, bún tươi 300g, rau nhúng lẩu 250g, cà chua bi 80g, sả cây 40g, riềng tươi 25g, lá chanh Thái 5g, nước cốt dừa nhẹ 60ml, nước dùng xương ninh & gia vị Tom Yum 1.500ml.\n- Tùy chọn: Không cay, Cay vừa, Cay nhiều, Không bỏ sả ớt.\n- Lưu ý: nên đặt trước 15–20 phút để bếp chuẩn bị sẵn ạ.\n\n**2. Lẩu Nấm Thảo Mộc (Chay)** — 319.000đ, khẩu phần 3–4 người\n- Thành phần chính: nấm đông cô tươi 150g, nấm hương tươi 100g, nấm kim châm 120g, đậu hũ non 200g, củ sen tươi 120g, rau xanh ăn kèm 250g, mì tươi hoặc bún 300g, táo đỏ khô 25g, kỷ tử 10g, nước dùng rau củ hầm thảo mộc 1.500ml.\n- Tùy chọn: Không cay, Ít muối.\n- Món chay, không dùng hải sản, phù hợp cho người lớn tuổi hoặc nhóm không ăn hải sản ạ.\n\nNếu anh/chị muốn đặt bàn kèm đặt trước lẩu, em hỗ trợ ngay ạ."
}
```

### Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output** | Đúng Nhánh 1 (4 key), không bọc fence, không key lạ | `schema=valid` | **PASS** |
| **Context và nghiệp vụ** | `intent="menu_inquiry"`, `status="answered"`, đúng dữ liệu 2 món lẩu từ tool | Khớp đầy đủ tên món, giá, định lượng `ingredients` và tùy chọn | **PASS** |
| **Quy tắc dị ứng** | Không dùng `allergens`/`ask_allergy_check`, không tự hỏi khách có dị ứng không | Không xuất hiện field cũ hoặc câu hỏi dị ứng thừa | **PASS** |
| **Xưng hô phục vụ** | Xưng `em`/`nhà hàng`, gọi `anh/chị`, dùng tự nhiên `Dạ`/`ạ` | Đúng xưng hô lịch sự, thân thiện | **PASS** |

---

## Test 02

### Prompt test
> Bên mình mở cửa từ mấy giờ tới mấy giờ

### Output JSON của model
```json
{
  "in_scope": true,
  "intent": "policy_inquiry",
  "status": "answered",
  "reply": "Dạ, nhà hàng mình mở cửa cả tuần từ **Thứ 2 đến Chủ nhật**, giờ phục vụ **10:00 – 22:30** xuyên suốt cả ngày ạ.\n\n- Cao điểm buổi trưa: **10:00 – 14:30**\n- Cao điểm buổi tối: **17:00 – 22:30**\n- Nhận gọi món cuối: **21:45**\n\nĐịa chỉ: **128 Nguyễn Huệ, Quận 1, TP.HCM** — hotline **0909-123-456**.\n\nAnh/chị muốn đặt bàn vào khung giờ nào ạ? Em kiểm tra bàn trống giúp anh/chị ngay."
}
```

### Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output** | Đúng Nhánh 1 (4 key), không bọc fence, không key lạ | `schema=valid` | **PASS** |
| **Context và nghiệp vụ** | `intent="policy_inquiry"`, `status="answered"`, đúng giờ mở cửa, gọi món cuối `21:45`, địa chỉ, hotline | Khớp dữ liệu chính sách từ tool | **PASS** |
| **Không bịa dữ liệu** | Chỉ trả đúng thông tin từ tool | Đúng từng mốc giờ và địa chỉ trong `restaurant-policy.md` | **PASS** |
| **Xưng hô phục vụ** | Xưng `em`/`nhà hàng`, gọi `anh/chị`, dùng tự nhiên `Dạ`/`ạ` | Đúng xưng hô lịch sự, thân thiện | **PASS** |

---

## Test 03

### Prompt test
> Chủ nhật lúc 18:30 đặt giúp mình phòng VIP cho 10 người nhé

### Output JSON của model
```json
{
  "in_scope": true,
  "intent": "booking",
  "status": "need_info",
  "reservation_id": null,
  "booking": {
    "customer_name": null,
    "phone_number": null,
    "date_time": "2026-12-27 18:30",
    "party_size": 10,
    "area": "vip",
    "preorders": []
  },
  "missing_fields": [
    "customer_name",
    "phone_number"
  ],
  "deposit_required": true,
  "needs_confirmation": false,
  "reply": "Dạ, Chủ nhật **2026-12-27 lúc 18:30** vẫn còn phòng VIP cho đoàn 10 khách ạ. Anh/chị cho em xin **tên** và **số điện thoại** để em giữ phòng nhé. Lưu ý phòng VIP miễn phụ thu khi hóa đơn từ 3.000.000đ và hoàn/bảo lưu 100% cọc khi báo trước 4 tiếng ạ."
}
```

### Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output và logic chéo** | Đúng Nhánh 2 (9 key), `date_time` dạng `YYYY-MM-DD HH:mm`, `deposit_required=true` | `schema=valid`, quy đổi Chủ nhật thành `2026-12-27 18:30` | **PASS** |
| **Không tự đoán thông tin thiếu** | Để `customer_name=null`, `phone_number=null`, `missing_fields=["customer_name", "phone_number"]` | Đúng chính xác, không gọi `create_reservation` | **PASS** |
| **Gọn `reply`, không lặp card** | 1–3 câu ngắn kèm lưu ý chưa có trên card | Không lặp lại bảng cọc/phụ thu mà card đã hiển thị | **PASS** |
| **Xưng hô phục vụ** | Xưng `em`/`nhà hàng`, gọi `anh/chị`, dùng tự nhiên `Dạ`/`ạ` | Đúng xưng hô lịch sự, thân thiện | **PASS** |

---

## Kết luận
**PASS (3/3)** — Cả 3 case đều khớp [system-prompt.md](./system-prompt.md): đúng nhánh schema (Nhánh 1: 4 key, Nhánh 2: 9 key), đúng quy tắc dị ứng và `date_time`, `reply` gọn không lặp card, và đúng xưng hô phục vụ.
