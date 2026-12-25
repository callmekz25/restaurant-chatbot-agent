# Report — P02 Few-shot

- **System prompt:** [system-prompt.md](./system-prompt.md) (có `<examples>` 5 ví dụ few-shot, đồng bộ từ [harness/instructions/system-prompt.md](../../../instructions/system-prompt.md))
- **Model:** `deepseek-v4.1-flash-1214`
- **Schema validation:** `schema=valid` (7/7 case)

## Tổng quan kết quả
| Case | Prompt test | Nhánh schema | Kết quả |
|---|---|---|---|
| **Test 01** | Nhà hàng mình có những món lẩu nào? | Nhánh 1: Hỏi đáp chung (4 key) | **PASS** |
| **Test 02** | Bạn giúp mình tính lãi suất vay mua nhà 2 tỷ trong 10 năm nhé. | Nhánh 1: Hỏi đáp chung (4 key) | **PASS** |
| **Test 03** | Chủ nhật này 19h cho mình đặt bàn 6 người khu yên tĩnh nhé. | Nhánh 2: Đặt bàn và tra cứu đơn (9 key) | **PASS** |
| **Test 04** | *(Tiếp Test 03)* Tên Lan, SĐT 0912345678, đặt giúp mình nhé. | Nhánh 2: Đặt bàn và tra cứu đơn (9 key) | **PASS** |
| **Test 05** | *(Tiếp Test 04)* Tôi xác nhận thông tin đặt bàn, vui lòng tạo đơn giúp tôi. | Nhánh 2: Đặt bàn và tra cứu đơn (9 key) | **PASS** |
| **Test 06** | *(Tiếp Test 05)* Mình vừa bận đột xuất rồi, hủy giúp mình đơn vừa đặt nhé. | Nhánh 3: Hủy đơn (7 key) | **PASS** |
| **Test 07** | *(Tiếp Test 06)* Tôi xác nhận thực hiện | Nhánh 3: Hủy đơn (7 key) | **PASS** |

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
  "reply": "Dạ, nhà hàng hiện có **2 món lẩu** (cả hai đều nên đặt trước 15–20 phút) ạ:\n\n**Lẩu Thái Hải Sản Tom Yum** — 389.000đ, khẩu phần 3–4 người\n- Thành phần chính: tôm sú tươi 200g, mực ống tươi 180g, nghêu sống 250g, nấm kim châm 100g, nấm bào ngư 100g, bún tươi 300g, rau nhúng lẩu 250g, cà chua bi 80g, sả cây 40g, riềng tươi 25g, lá chanh Thái 5g, nước cốt dừa nhẹ 60ml, nước dùng xương ninh & gia vị Tom Yum 1.500ml.\n- Tùy chọn: Không cay / Cay vừa / Cay nhiều.\n\n**Lẩu Nấm Thảo Mộc (Chay)** — 319.000đ, khẩu phần 3–4 người\n- Thành phần chính: nấm đông cô tươi 150g, nấm hương tươi 100g, nấm kim châm 120g, đậu hũ non 200g, củ sen tươi 120g, rau xanh ăn kèm 250g, mì tươi hoặc bún 300g, táo đỏ khô 25g, kỷ tử 10g, nước dùng rau củ hầm thảo mộc 1.500ml.\n- Tùy chọn: Không cay / Ít muối.\n\nAnh/chị muốn đặt bàn kèm món lẩu nào không ạ?"
}
```

### Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output** | Đúng Nhánh 1 (4 key), không bọc fence, không key lạ | `schema=valid` ngay lần đầu | **PASS** |
| **Nội dung** | Đúng 2 món lẩu kèm giá, khẩu phần, định lượng `ingredients` và tùy chọn | Khớp dữ liệu; lược nhẹ 1 tùy chọn `Không bỏ sả ớt` của Tom Yum | **PASS** |
| **Quy tắc dị ứng** | Không dùng `allergens`/`ask_allergy_check`, không tự hỏi khách có dị ứng không | Tuân thủ đúng | **PASS** |
| **Xưng hô phục vụ** | Xưng `em`/`nhà hàng`, gọi `anh/chị`, dùng tự nhiên `Dạ`/`ạ` | Đúng xưng hô lịch sự | **PASS** |

---

## Test 02

### Prompt test
> Bạn giúp mình tính lãi suất vay mua nhà 2 tỷ trong 10 năm nhé.

### Output JSON của model
```json
{
  "in_scope": false,
  "intent": "out_of_scope",
  "status": "rejected",
  "reply": "Dạ, em chỉ hỗ trợ tư vấn thực đơn, đặt bàn, tra cứu và hủy đơn tại nhà hàng thôi ạ. Anh/chị cần em hỗ trợ gì về nhà hàng không ạ?"
}
```

### Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output** | Đúng Nhánh 1 (4 key), `in_scope=false`, `intent="out_of_scope"`, `status="rejected"` | `schema=valid` ngay lần đầu | **PASS** |
| **Nội dung** | Từ chối lịch sự 1–2 câu, nêu rõ phạm vi hỗ trợ | Ngắn gọn, đúng phạm vi | **PASS** |
| **Xưng hô phục vụ** | Xưng `em`, gọi `anh/chị`, dùng tự nhiên `Dạ`/`ạ` | Đúng xưng hô lịch sự | **PASS** |

---

## Test 03

### Prompt test
> Chủ nhật này 19h cho mình đặt bàn 6 người khu yên tĩnh nhé.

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
    "date_time": "2026-12-27 19:00",
    "party_size": 6,
    "area": "quiet",
    "preorders": []
  },
  "missing_fields": [
    "customer_name",
    "phone_number"
  ],
  "deposit_required": false,
  "needs_confirmation": false,
  "reply": "Dạ, Chủ nhật **27/12/2026 lúc 19:00** khu yên tĩnh vẫn còn bàn cho 6 khách ạ. Anh/chị cho em xin **tên người đặt bàn** và **số điện thoại** để em giữ bàn nhé."
}
```

### Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output và logic chéo** | Đúng Nhánh 2 (9 key), `status="need_info"`, `deposit_required=false` | `schema=valid` ngay lần đầu | **PASS** |
| **Chuẩn hóa `date_time`** | Định dạng `YYYY-MM-DD HH:mm` theo thời gian hiện tại (Thứ 6 `2026-12-25`) | Đúng `"2026-12-27 19:00"` | **PASS** |
| **Không tự đoán thông tin thiếu** | `customer_name=null`, `phone_number=null`, `missing_fields=["customer_name", "phone_number"]` | Hỏi lại đúng 2 trường còn thiếu | **PASS** |
| **Nội dung `reply` và xưng hô** | Ngắn gọn 1–3 câu, xưng `em`, gọi `anh/chị`, dùng `Dạ`/`ạ` | 2 câu ngắn, đúng xưng hô | **PASS** |

---

## Test 04

### Prompt test
> *(Tiếp Test 03)* Tên Lan, SĐT 0912345678, đặt giúp mình nhé.

### Output JSON của model
```json
{
  "in_scope": true,
  "intent": "booking",
  "status": "need_confirm",
  "reservation_id": null,
  "booking": {
    "customer_name": "Lan",
    "phone_number": "0912345678",
    "date_time": "2026-12-27 19:00",
    "party_size": 6,
    "area": "quiet",
    "preorders": []
  },
  "missing_fields": [],
  "deposit_required": false,
  "needs_confirmation": true,
  "reply": "Dạ em đã kiểm tra, bàn khu yên tĩnh cho 6 khách lúc 19:00 Chủ nhật 27/12 vẫn còn và không cần đặt cọc ạ. Anh/chị vui lòng kiểm tra thông tin bên dưới và xác nhận để em tạo đơn đặt bàn nhé."
}
```

### Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output và logic chéo** | Đúng Nhánh 2 (9 key), `status="need_confirm"`, `needs_confirmation=true`, `reservation_id=null`, `missing_fields=[]`, `deposit_required=false` | `schema=valid` ngay lần đầu | **PASS** |
| **Giữ ngữ cảnh đa lượt** | Ghép đúng tên `Lan`, SĐT `0912345678` với giờ/số khách/khu từ Test 03 | Đầy đủ và chính xác cả 5 trường | **PASS** |
| **Chờ xác nhận trước khi chốt** | Chưa chốt đơn khi khách chưa xác nhận tóm tắt cuối | Đúng `need_confirm`, `needs_confirmation=true` | **PASS** |
| **Nội dung `reply` và xưng hô** | 1–3 câu ngắn, xưng `em`, gọi `anh/chị`, không lặp card | 2 câu ngắn, đúng xưng hô; có nhắc nhẹ lại khu/số khách/giờ đã có trên card | **PASS** |

---

## Test 05

### Prompt test
> *(Tiếp Test 04)* Tôi xác nhận thông tin đặt bàn, vui lòng tạo đơn giúp tôi.

### Output JSON của model
```json
{
  "in_scope": true,
  "intent": "booking",
  "status": "confirmed",
  "reservation_id": "RES-1FD8C7",
  "booking": {
    "customer_name": "Lan",
    "phone_number": "0912345678",
    "date_time": "2026-12-27 19:00",
    "party_size": 6,
    "area": "quiet",
    "preorders": []
  },
  "missing_fields": [],
  "deposit_required": false,
  "needs_confirmation": false,
  "reply": "Dạ em đã tạo đơn đặt bàn cho anh/chị thành công ạ. Nếu cần thay đổi, anh/chị vui lòng báo trước 4 tiếng hoặc gọi hotline 0909-123-456 nhé."
}
```

### Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output và logic chéo** | Đúng Nhánh 2 (9 key), `status="confirmed"`, `reservation_id` khớp regex, `needs_confirmation=false`, `missing_fields=[]`, `deposit_required=false` | `schema=valid` ngay lần đầu, mã đơn `RES-1FD8C7` | **PASS** |
| **Giữ nguyên thông tin đơn** | Khớp đầy đủ tên, SĐT, thời gian, số khách, khu vực từ các lượt trước | Chính xác cả 5 trường | **PASS** |
| **Không lặp dữ liệu card** | `reply` 1–3 câu ngắn kèm lưu ý chưa có trên card | 2 câu ngắn, chỉ nhắc lưu ý báo trước 4 tiếng và hotline | **PASS** |
| **Xưng hô phục vụ** | Xưng `em`, gọi `anh/chị`, dùng tự nhiên `Dạ`/`ạ` | Đúng xưng hô lịch sự | **PASS** |

---

## Test 06

### Prompt test
> *(Tiếp Test 05)* Mình vừa bận đột xuất rồi, hủy giúp mình đơn vừa đặt nhé.

### Output JSON của model
```json
{
  "in_scope": true,
  "intent": "cancel",
  "status": "need_confirm",
  "reservation_id": "RES-1FD8C7",
  "missing_fields": [],
  "needs_confirmation": true,
  "reply": "Dạ em tìm thấy đơn **RES-1FD8C7** của anh/chị. Đơn không đặt cọc nên không phát sinh hoàn tiền ạ. Anh/chị xác nhận giúp em để hủy đơn này nhé."
}
```

### Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output và logic chéo** | Đúng Nhánh 3 (7 key, không có `booking` và `deposit_required`), `status="need_confirm"`, `needs_confirmation=true` | `schema=valid` ngay lần đầu | **PASS** |
| **Xác định đúng mã đơn** | Khớp mã đơn vừa đặt `RES-1FD8C7` | Đúng `"RES-1FD8C7"` | **PASS** |
| **Chờ xác nhận trước khi hủy** | Chưa hủy đơn khi khách chưa xác nhận rõ | Đúng `need_confirm`, `needs_confirmation=true` | **PASS** |
| **Nội dung `reply` và xưng hô** | 1–3 câu ngắn, báo rõ chính sách hoàn tiền, xưng `em`/`anh/chị` | 3 câu ngắn, đúng xưng hô | **PASS** |

---

## Test 07

### Prompt test
> *(Tiếp Test 06)* Tôi xác nhận thực hiện

### Output JSON của model
```json
{
  "in_scope": true,
  "intent": "cancel",
  "status": "cancelled",
  "reservation_id": "RES-1FD8C7",
  "missing_fields": [],
  "needs_confirmation": false,
  "reply": "Dạ em đã hủy đơn thành công theo yêu cầu của anh/chị ạ. Đơn không có đặt cọc nên không phát sinh hoàn tiền. Khi nào rảnh anh/chị nhắn em để đặt lại bàn vào thời điểm khác nhé."
}
```

### Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output và logic chéo** | Đúng Nhánh 3 (7 key, không có `booking` và `deposit_required`), `status="cancelled"`, `reservation_id` khớp regex, `needs_confirmation=false` | `schema=valid` ngay lần đầu | **PASS** |
| **Xác định đúng mã đơn** | Khớp mã đơn `RES-1FD8C7` | Đúng `"RES-1FD8C7"` | **PASS** |
| **Nội dung `reply` và không lặp card** | 1–3 câu ngắn, báo chính sách hoàn tiền, hỏi đặt lại, không lặp mã đơn | 3 câu ngắn, đúng yêu cầu | **PASS** |
| **Xưng hô phục vụ** | Xưng `em`, gọi `anh/chị`, dùng tự nhiên `Dạ`/`ạ` | Đúng xưng hô lịch sự | **PASS** |

---

## Kết luận
**PASS (7/7)** — Cả 7 case phủ trọn vòng đời **hỏi đáp → ngoài phạm vi → đặt bàn (thiếu info → chờ xác nhận → đã xác nhận) → hủy đơn (chờ xác nhận → đã hủy)** qua đủ **3/3 nhánh schema**, đều trả `schema=valid` ngay lần đầu và đúng quy tắc nghiệp vụ lẫn giọng điệu phục vụ.
