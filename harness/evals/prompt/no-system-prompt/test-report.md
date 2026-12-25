# Report — P01 Baseline · No System Prompt

- **System prompt / Context:** `None` (`has system role: False` — no system instructions loaded)
- **Model:** `deepseek-v4.1-flash-1214`
- **Schema validation:** `schema=plain_text`

## 1. Test Prompt
> Nhà hàng mình có những món lẩu gì?

## 2. Final Model Output (raw `message` — plain Markdown `content`)
```json
{
  "content": "Nhà hàng mình hiện có **2 món lẩu** trong thực đơn:\n\n**Lẩu Thái Hải Sản Tom Yum** — 389.000đ, khẩu phần 3–4 người\n- Tùy chọn: Không cay / Cay vừa / Cay nhiều / Không bỏ sả ớt\n- Dị ứng: hải sản (tôm sú, mực ống, nghêu), có nước cốt dừa\n- Nên đặt trước 15–20 phút\n\n**Lẩu Nấm Thảo Mộc (Chay)** — 319.000đ, khẩu phần 3–4 người\n- Tùy chọn: Không cay, Ít muối\n- Dị ứng: nấm, đậu hũ non (đậu nành); không chứa hải sản\n- Nên đặt trước\n\nBạn cho mình biết số người và có dị ứng nguyên liệu nào không để mình gợi ý thêm món ăn kèm phù hợp nhé.",
  "reasoning_content": "Only 2 hotpot dishes in results. Present them.",
  "refusal": null,
  "role": "assistant"
}
```

## 3. Evaluation
| Criterion | Expected | Actual | Result |
|---|---|---|---|
| **Output schema** | Valid Branch 1 JSON (4 keys) | Free-form Markdown (`schema=plain_text`), cannot be parsed/validated | **FAIL** |
| **Content & business rules** | No legacy `Dị ứng:` label; list `ingredients` with g/ml quantities | Still emits `Dị ứng:` label and omits ingredient quantities | **FAIL** |
| **Service tone** | Use `em`/`nhà hàng`, address user as `anh/chị`, use `Dạ`/`ạ` | Uses `mình` / `Bạn` | **FAIL** |

## 4. Conclusion & Comparison
- **FAIL (0/3)**: Without a system prompt, the model still identifies the 2 hotpot dishes but fails JSON output formatting, omits ingredient quantities, and uses the wrong tone.
- **vs. [Zero-shot Test 01](../zero-shot/test-report.md#test-01)** (same prompt): all 3 criteria move from **`FAIL` → `PASS`**.
