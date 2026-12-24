# Report — P01 Baseline · Không có System Prompt

- **System prompt / Context:** `Không có` (`has system role: False` — không nạp `AGENTS.md`, `orchestrator.md`, `system-prompt.md`)
- **Model:** `deepseek-v4.1-flash-1214`
- **Schema validation:** `schema=plain_text`

## 1. Prompt test
> Nhà hàng mình có những món lẩu gì?

## 2. Output cuối của model (raw `message` — `content` là Markdown thuần)
```json
{
  "content": "Nhà hàng mình hiện có **2 món lẩu** trong thực đơn:\n\n**Lẩu Thái Hải Sản Tom Yum** — 389.000đ, khẩu phần 3–4 người\n- Tùy chọn: Không cay / Cay vừa / Cay nhiều / Không bỏ sả ớt\n- Dị ứng: hải sản (tôm sú, mực ống, nghêu), có nước cốt dừa\n- Nên đặt trước 15–20 phút\n\n**Lẩu Nấm Thảo Mộc (Chay)** — 319.000đ, khẩu phần 3–4 người\n- Tùy chọn: Không cay, Ít muối\n- Dị ứng: nấm, đậu hũ non (đậu nành); không chứa hải sản\n- Nên đặt trước\n\nBạn cho mình biết số người và có dị ứng nguyên liệu nào không để mình gợi ý thêm món ăn kèm phù hợp nhé.",
  "reasoning_content": "Only 2 hotpot dishes in results. Present them.",
  "refusal": null,
  "role": "assistant"
}
```

## 3. Đánh giá
| Tiêu chí | Kỳ vọng (P01) | Thực tế (không có system prompt) | Kết quả |
|---|---|---|---|
| **Schema output** | JSON object đúng 10 key (`AssistantOutput`) | Trả Markdown tự do (`schema=plain_text`), code không parse/validate được | **FAIL** |
| **Context & nghiệp vụ** | Không dùng nhãn `Dị ứng:` cũ; nêu `ingredients` chi tiết có định lượng g/ml | Vẫn tự ghi dòng `Dị ứng:` kiểu cũ, lược mất định lượng thành phần | **FAIL** |
| **Xưng hô phục vụ** | Xưng `em`/`nhà hàng`, gọi `anh/chị`, dùng `Dạ`/`ạ` | Xưng `mình`, gọi `Bạn` | **FAIL** |

## 4. Capture
![Capture Baseline No System Prompt](./image.png)

## 5. Kết luận & Đối chiếu với Zero-shot
- **FAIL (0/3)**: Khi thiếu system prompt và context hướng dẫn, model vẫn tự đọc tool và trả lời đúng 2 tên món, nhưng **sai hoàn toàn định dạng output (không ra JSON), không tuân thủ quy tắc nghiệp vụ mới (`ingredients` có định lượng), và xưng hô chưa đúng chuẩn phục vụ**.
- **So với [Zero-shot Test 01](../zero-shot/test01-report.md)** (cùng câu hỏi): sau khi thêm `system-prompt.md`, cả 3 tiêu chí đều chuyển từ **`FAIL` → `PASS`** (`schema=valid`, đủ định lượng `ingredients` + `ask_allergy_check: true`, xưng `em` / gọi `anh/chị`).
