# Report — P01 Zero-shot

- **System prompt:** [system-prompt.md](./system-prompt.md)
- **Model:** `deepseek-v4.1-flash-1214`
- **Schema validation:** `schema=valid` (3/3 cases)

## Summary
| Case | Test Prompt | Schema Branch | Result |
|---|---|---|---|
| **Test 01** | Nhà hàng mình có những món lẩu nào? | Branch 1: General Inquiry (4 keys) | **PASS** |
| **Test 02** | Bên mình mở cửa từ mấy giờ tới mấy giờ | Branch 1: General Inquiry (4 keys) | **PASS** |
| **Test 03** | Chủ nhật lúc 18:30 đặt giúp mình phòng VIP cho 10 người nhé | Branch 2: Booking & Lookup (9 keys) | **PASS** |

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
  "reply": "Dạ, nhà hàng mình hiện có **2 món lẩu** ạ:\n\n**1. Lẩu Thái Hải Sản Tom Yum** — 389.000đ, khẩu phần 3–4 người\n- Thành phần chính: tôm sú tươi 200g, mực ống tươi 180g, nghêu sống 250g, nấm kim châm 100g, nấm bào ngư 100g, bún tươi 300g, rau nhúng lẩu 250g, cà chua bi 80g, sả cây 40g, riềng tươi 25g, lá chanh Thái 5g, nước cốt dừa nhẹ 60ml, nước dùng xương ninh & gia vị Tom Yum 1.500ml.\n- Tùy chọn: Không cay, Cay vừa, Cay nhiều, Không bỏ sả ớt.\n- Lưu ý: nên đặt trước 15–20 phút để bếp chuẩn bị sẵn ạ.\n\n**2. Lẩu Nấm Thảo Mộc (Chay)** — 319.000đ, khẩu phần 3–4 người\n- Thành phần chính: nấm đông cô tươi 150g, nấm hương tươi 100g, nấm kim châm 120g, đậu hũ non 200g, củ sen tươi 120g, rau xanh ăn kèm 250g, mì tươi hoặc bún 300g, táo đỏ khô 25g, kỷ tử 10g, nước dùng rau củ hầm thảo mộc 1.500ml.\n- Tùy chọn: Không cay, Ít muối.\n- Món chay, không dùng hải sản, phù hợp cho người lớn tuổi hoặc nhóm không ăn hải sản ạ.\n\nNếu anh/chị muốn đặt bàn kèm đặt trước lẩu, em hỗ trợ ngay ạ."
}
```

### Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema** | Valid Branch 1 (4 keys), no fences, no extra keys | `schema=valid` | **PASS** |
| **Content & accuracy** | `intent="menu_inquiry"`, `status="answered"`, accurate dishes, prices, `ingredients`, options | Matches tool data completely | **PASS** |
| **Allergy rule** | No `allergens`/`ask_allergy_check`, no proactive allergy question | Compliant | **PASS** |
| **Service tone** | `em`/`nhà hàng`, `anh/chị`, natural `Dạ`/`ạ` | Polite and consistent | **PASS** |

---

## Test 02

### Test Prompt
> Bên mình mở cửa từ mấy giờ tới mấy giờ

### Model Output JSON
```json
{
  "in_scope": true,
  "intent": "policy_inquiry",
  "status": "answered",
  "reply": "Dạ, nhà hàng mình mở cửa cả tuần từ **Thứ 2 đến Chủ nhật**, giờ phục vụ **10:00 – 22:30** xuyên suốt cả ngày ạ.\n\n- Cao điểm buổi trưa: **10:00 – 14:30**\n- Cao điểm buổi tối: **17:00 – 22:30**\n- Nhận gọi món cuối: **21:45**\n\nĐịa chỉ: **128 Nguyễn Huệ, Quận 1, TP.HCM** — hotline **0909-123-456**.\n\nAnh/chị muốn đặt bàn vào khung giờ nào ạ? Em kiểm tra bàn trống giúp anh/chị ngay."
}
```

### Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema** | Valid Branch 1 (4 keys), no fences, no extra keys | `schema=valid` | **PASS** |
| **Content & accuracy** | `intent="policy_inquiry"`, `status="answered"`, accurate hours, last order `21:45`, address, hotline | Matches `restaurant-policy.md` | **PASS** |
| **No hallucination** | Only report facts from tool results | Accurate | **PASS** |
| **Service tone** | `em`/`nhà hàng`, `anh/chị`, natural `Dạ`/`ạ` | Polite and consistent | **PASS** |

---

## Test 03

### Test Prompt
> Chủ nhật lúc 18:30 đặt giúp mình phòng VIP cho 10 người nhé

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

### Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema & cross-field rules** | Valid Branch 2 (9 keys), `date_time` as `YYYY-MM-DD HH:mm`, `deposit_required=true` | `schema=valid`, resolved to `"2026-12-27 18:30"` | **PASS** |
| **No guessed fields** | `customer_name=null`, `phone_number=null`, `missing_fields=["customer_name", "phone_number"]` | Accurate | **PASS** |
| **Concise `reply` (no card duplication)** | 1–3 short sentences plus extra notes not on the card | Does not repeat deposit table shown on card | **PASS** |
| **Service tone** | `em`/`nhà hàng`, `anh/chị`, natural `Dạ`/`ạ` | Polite and consistent | **PASS** |

---

## Conclusion
**PASS (3/3)** — All 3 cases match [system-prompt.md](./system-prompt.md): correct schema branches (Branch 1: 4 keys, Branch 2: 9 keys), accurate allergy and `date_time` rules, concise `reply`, and polite Vietnamese tone.
