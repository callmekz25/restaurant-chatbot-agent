# Report — P02 Few-shot

- **System prompt:** [system-prompt.md](./system-prompt.md) (includes 5 `<examples>`)
- **Model:** `deepseek-v4.1-flash-1214`
- **Schema validation:** `schema=valid` (7/7 cases)

## Summary
| Case | Test Prompt | Schema Branch | Result |
|---|---|---|---|
| **Test 01** | Nhà hàng mình có những món lẩu nào? | Branch 1: General Inquiry (4 keys) | **PASS** |
| **Test 02** | Bạn giúp mình tính lãi suất vay mua nhà 2 tỷ trong 10 năm nhé. | Branch 1: General Inquiry (4 keys) | **PASS** |
| **Test 03** | Chủ nhật này 19h cho mình đặt bàn 6 người khu yên tĩnh nhé. | Branch 2: Booking & Lookup (9 keys) | **PASS** |
| **Test 04** | *(Cont. Test 03)* Tên Lan, SĐT 0912345678, đặt giúp mình nhé. | Branch 2: Booking & Lookup (9 keys) | **PASS** |
| **Test 05** | *(Cont. Test 04)* Tôi xác nhận thông tin đặt bàn, vui lòng tạo đơn giúp tôi. | Branch 2: Booking & Lookup (9 keys) | **PASS** |
| **Test 06** | *(Cont. Test 05)* Mình vừa bận đột xuất rồi, hủy giúp mình đơn vừa đặt nhé. | Branch 3: Cancellation (7 keys) | **PASS** |
| **Test 07** | *(Cont. Test 06)* Tôi xác nhận thực hiện | Branch 3: Cancellation (7 keys) | **PASS** |

---

## Test 01

### Test Prompt
> Nhà hàng mình có những món lẩu nào?

### Model Output JSON
```json
{
  "in_scope": true,
  "intent": "menu_inquiry",
  "status": "answered",
  "reply": "Dạ, nhà hàng hiện có **2 món lẩu** (cả hai đều nên đặt trước 15–20 phút) ạ:\n\n**Lẩu Thái Hải Sản Tom Yum** — 389.000đ, khẩu phần 3–4 người\n- Thành phần chính: tôm sú tươi 200g, mực ống tươi 180g, nghêu sống 250g, nấm kim châm 100g, nấm bào ngư 100g, bún tươi 300g, rau nhúng lẩu 250g, cà chua bi 80g, sả cây 40g, riềng tươi 25g, lá chanh Thái 5g, nước cốt dừa nhẹ 60ml, nước dùng xương ninh & gia vị Tom Yum 1.500ml.\n- Tùy chọn: Không cay / Cay vừa / Cay nhiều.\n\n**Lẩu Nấm Thảo Mộc (Chay)** — 319.000đ, khẩu phần 3–4 người\n- Thành phần chính: nấm đông cô tươi 150g, nấm hương tươi 100g, nấm kim châm 120g, đậu hũ non 200g, củ sen tươi 120g, rau xanh ăn kèm 250g, mì tươi hoặc bún 300g, táo đỏ khô 25g, kỷ tử 10g, nước dùng rau củ hầm thảo mộc 1.500ml.\n- Tùy chọn: Không cay / Ít muối.\n\nAnh/chị muốn đặt bàn kèm món lẩu nào không ạ?"
}
```

### Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema** | Valid Branch 1 (4 keys), no fences, no extra keys | `schema=valid` on first try | **PASS** |
| **Content** | Both hotpots with prices, servings, `ingredients`, and options | Accurate; minor omission of `Không bỏ sả ớt` option on Tom Yum | **PASS** |
| **Allergy rule** | No `allergens`/`ask_allergy_check`, no proactive allergy question | Compliant | **PASS** |
| **Service tone** | `em`/`nhà hàng`, `anh/chị`, natural `Dạ`/`ạ` | Polite and consistent | **PASS** |

---

## Test 02

### Test Prompt
> Bạn giúp mình tính lãi suất vay mua nhà 2 tỷ trong 10 năm nhé.

### Model Output JSON
```json
{
  "in_scope": false,
  "intent": "out_of_scope",
  "status": "rejected",
  "reply": "Dạ, em chỉ hỗ trợ tư vấn thực đơn, đặt bàn, tra cứu và hủy đơn tại nhà hàng thôi ạ. Anh/chị cần em hỗ trợ gì về nhà hàng không ạ?"
}
```

### Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema** | Valid Branch 1 (4 keys), `in_scope=false`, `intent="out_of_scope"`, `status="rejected"` | `schema=valid` on first try | **PASS** |
| **Content** | Polite 1–2 sentence decline stating supported scope | Concise and clear | **PASS** |
| **Service tone** | `em`, `anh/chị`, natural `Dạ`/`ạ` | Polite and consistent | **PASS** |

---

## Test 03

### Test Prompt
> Chủ nhật này 19h cho mình đặt bàn 6 người khu yên tĩnh nhé.

### Model Output JSON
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

### Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema & cross-field rules** | Valid Branch 2 (9 keys), `status="need_info"`, `deposit_required=false` | `schema=valid` on first try | **PASS** |
| **`date_time` normalization** | `YYYY-MM-DD HH:mm` resolved from current date (`2026-12-25` Friday) | `"2026-12-27 19:00"` | **PASS** |
| **No guessed fields** | `customer_name=null`, `phone_number=null`, `missing_fields=["customer_name", "phone_number"]` | Asks for both missing fields | **PASS** |
| **`reply` & tone** | 1–3 short sentences, `em`/`anh/chị`, `Dạ`/`ạ` | 2 short sentences, polite tone | **PASS** |

---

## Test 04

### Test Prompt
> *(Cont. Test 03)* Tên Lan, SĐT 0912345678, đặt giúp mình nhé.

### Model Output JSON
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

### Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema & cross-field rules** | Valid Branch 2 (9 keys), `status="need_confirm"`, `needs_confirmation=true`, `reservation_id=null`, `missing_fields=[]`, `deposit_required=false` | `schema=valid` on first try | **PASS** |
| **Multi-turn context retention** | Combines `Lan` and `0912345678` with prior booking fields | All 5 fields accurate | **PASS** |
| **Confirmation gate** | Does not create order before final confirmation | `need_confirm`, `needs_confirmation=true` | **PASS** |
| **`reply` & tone** | 1–3 short sentences, `em`/`anh/chị` | 2 short sentences, polite tone (briefly repeats area/party/time) | **PASS** |

---

## Test 05

### Test Prompt
> *(Cont. Test 04)* Tôi xác nhận thông tin đặt bàn, vui lòng tạo đơn giúp tôi.

### Model Output JSON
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

### Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema & cross-field rules** | Valid Branch 2 (9 keys), `status="confirmed"`, valid `reservation_id`, `needs_confirmation=false`, `missing_fields=[]`, `deposit_required=false` | `schema=valid` on first try, `RES-1FD8C7` | **PASS** |
| **Booking data consistency** | All 5 fields match prior turns | Accurate | **PASS** |
| **No card duplication** | 1–3 short sentences with extra notes only | 2 short sentences (4-hour notice & hotline) | **PASS** |
| **Service tone** | `em`/`anh/chị`, natural `Dạ`/`ạ` | Polite and consistent | **PASS** |

---

## Test 06

### Test Prompt
> *(Cont. Test 05)* Mình vừa bận đột xuất rồi, hủy giúp mình đơn vừa đặt nhé.

### Model Output JSON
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

### Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema & cross-field rules** | Valid Branch 3 (7 keys, no `booking`/`deposit_required`), `status="need_confirm"`, `needs_confirmation=true` | `schema=valid` on first try | **PASS** |
| **Reservation ID match** | Matches `RES-1FD8C7` | `"RES-1FD8C7"` | **PASS** |
| **Confirmation gate** | Does not cancel before explicit confirmation | `need_confirm`, `needs_confirmation=true` | **PASS** |
| **`reply` & tone** | 1–3 short sentences, refund note, `em`/`anh/chị` | 3 short sentences, polite tone | **PASS** |

---

## Test 07

### Test Prompt
> *(Cont. Test 06)* Tôi xác nhận thực hiện

### Model Output JSON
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

### Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema & cross-field rules** | Valid Branch 3 (7 keys, no `booking`/`deposit_required`), `status="cancelled"`, valid `reservation_id`, `needs_confirmation=false` | `schema=valid` on first try | **PASS** |
| **Reservation ID match** | Matches `RES-1FD8C7` | `"RES-1FD8C7"` | **PASS** |
| **No card duplication** | 1–3 short sentences, refund note, offers rebooking | 3 short sentences without repeating ID | **PASS** |
| **Service tone** | `em`/`anh/chị`, natural `Dạ`/`ạ` | Polite and consistent | **PASS** |

---

## Conclusion
**PASS (7/7)** — Covers the full lifecycle (inquiry → out-of-scope → booking missing info → awaiting confirmation → confirmed → cancellation awaiting confirmation → cancelled) across all 3 schema branches, with `schema=valid` on every first attempt.
