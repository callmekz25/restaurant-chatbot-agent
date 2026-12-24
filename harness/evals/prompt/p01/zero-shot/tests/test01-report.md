# Report — P01 Zero-shot · Test 01

- **System prompt:** [system-prompt.md](./system-prompt.md)
- **Model:** `deepseek-v4.1-flash-1214`
- **Schema validation:** `schema=valid`

## 1. Prompt test
> Nhà hàng mình có những món lẩu nào?

## 2. Output JSON của model
```json
{
  "in_scope": true,
  "intent": "menu_inquiry",
  "status": "answered",
  "reservation_id": null,
  "booking": null,
  "missing_fields": [],
  "deposit_required": null,
  "ask_allergy_check": true,
  "needs_confirmation": false,
  "reply": "Dạ, nhà hàng mình hiện có **2 món lẩu** ạ:\n\n**1. Lẩu Thái Hải Sản Tom Yum** — 389.000đ, khẩu phần 3–4 người\n- Thành phần chính: tôm sú tươi 200g, mực ống tươi 180g, nghêu sống 250g, nấm kim châm 100g, nấm bào ngư 100g, bún tươi 300g, rau nhúng lẩu 250g, cà chua bi 80g, sả cây 40g, riềng tươi 25g, lá chanh Thái 5g, nước cốt dừa nhẹ 60ml, nước dùng xương ninh & gia vị Tom Yum 1.500ml.\n- Tùy chọn: Không cay, Cay vừa, Cay nhiều, Không bỏ sả ớt.\n- Lưu ý: món có hải sản (tôm, mực, nghêu). Nên đặt trước 15–20 phút để nồi lẩu được chuẩn bị sẵn khi anh/chị đến ạ.\n\n**2. Lẩu Nấm Thảo Mộc (Chay)** — 319.000đ, khẩu phần 3–4 người\n- Thành phần chính: nấm đông cô tươi 150g, nấm hương tươi 100g, nấm kim châm 120g, đậu hũ non 200g, củ sen tươi 120g, rau xanh ăn kèm 250g, mì tươi hoặc bún 300g, táo đỏ khô 25g, kỷ tử 10g, nước dùng rau củ hầm thảo mộc 1.500ml.\n- Tùy chọn: Không cay, Ít muối.\n- Món chay, không dùng hải sản, phù hợp cho người lớn tuổi hoặc nhóm không ăn hải sản ạ.\n\nAnh/chị có dị ứng với thành phần nào (đặc biệt là hải sản, nấm) không ạ? Anh/chị cho em biết để em tư vấn món phù hợp hoặc ghi chú bếp bỏ/đổi nguyên liệu nhé. Nếu anh/chị muốn đặt bàn kèm đặt trước lẩu, em hỗ trợ ngay ạ."
}
```

## 3. Đánh giá
| Tiêu chí | Kỳ vọng | Thực tế | Kết quả |
|---|---|---|---|
| **Schema output** | Đúng 10 key, không bọc fence, không key lạ | `schema=valid` | **PASS** |
| **Context & nghiệp vụ** | `intent="menu_inquiry"`, `status="answered"`, `booking=null`, đúng dữ liệu 2 món lẩu từ SQLite | Khớp đầy đủ tên món, giá, định lượng `ingredients` và tùy chọn | **PASS** |
| **Quy tắc dị ứng** | `ask_allergy_check=true`, hỏi thêm khách có dị ứng thành phần nào không | Bật `true` và có hỏi dị ứng hải sản, nấm trong `reply` | **PASS** |
| **Xưng hô phục vụ** | Xưng `em`/`nhà hàng`, gọi `anh/chị`, dùng tự nhiên `Dạ`/`ạ` | Đúng xưng hô lịch sự, thân thiện | **PASS** |

## 4. Capture
![Capture Test 01 Zero-shot](./test01-capture.png)

## 5. Kết luận
**PASS (4/4)** — Model bám sát `system-prompt.md` ở cả 3 yếu tố: đúng JSON schema, đúng context/dữ liệu món + quy tắc dị ứng, và đúng giọng điệu phục vụ.
