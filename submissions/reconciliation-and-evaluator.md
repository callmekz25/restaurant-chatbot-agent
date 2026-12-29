# Result Reconciliation & Runtime Evaluator (M03, O03, AG 12)

- **Ngày chạy:** 2026-12-29
- **Code:** [response_evaluator.py](../apps/backend/app/services/response_evaluator.py) (`score_orchestrator_reply`, `evaluate_orchestrator_reply`, `is_better_draft`, `ensure_failed_subtask_disclosure`, `build_judge_messages`, `run_separate_judge`, `sanitize_reply`, `MAX_EVAL_REPAIR_ROUNDS=2`), [chat_service.py](../apps/backend/app/services/chat_service.py) (`_run_llm_loop` best-draft selection), [orchestrator.md](../agents/orchestrator.md), [evaluator-judge-prompt.md](../templates/evaluator-judge-prompt.md)
- **Nguồn đối chiếu (`M03`):** [restaurant-policy.md](../policy/restaurant-policy.md), [menu.json](../apps/backend/data/menu.json)
- **Eval & log:** [test_reconciliation_and_eval.py](../evals/test_reconciliation_and_eval.py) · [calibrate_evaluator.py](../evals/calibrate_evaluator.py) · [evaluator-calibration.jsonl](../evals/evaluator-calibration.jsonl) · [evaluator-calibration.json](./evaluator-calibration.json) · [reconciliation-eval-logs.json](./reconciliation-eval-logs.json) · [reconciliation-online-logs.json](./reconciliation-online-logs.json)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_reconciliation_and_eval.py --export
  .venv/bin/python evals/calibrate_evaluator.py --export
  .venv/bin/python evals/test_reconciliation_and_eval.py --mode online --export
  ```

## 1. Cách làm

- **Đối chiếu ràng buộc (`M03`):** `orchestrator` là điểm tích hợp duy nhất khi nhận kết quả song song từ nhiều subagent. Quy tắc đặt gọn trong [orchestrator.md](../agents/orchestrator.md) (không thêm regex so sánh giá phức tạp vào runtime): khi hai ràng buộc xung đột, ưu tiên ràng buộc chặt hơn và dữ liệu tool thực tế.
  - **Ví dụ thực tế:** `restaurant-policy.md` ghi mở cửa tới `22:30` nhưng ngừng nhận gọi món lúc `21:45`; đồng thời `menu.json` ghi `Cá lóc nướng trui cuốn bánh tráng` nên đặt trước `25–30 phút`. Nếu khách đến `21:30` (hoặc `21:50`), `orchestrator` kết luận theo ràng buộc chặt hơn (`21:45` + báo trước `25–30 phút`).
- **Chấm rubric 6 tiêu chí, chọn `best_draft` & judge độc lập (`O03`, `AG 12`):** trước khi trả kết quả của `orchestrator`, `score_orchestrator_reply()` chấm điểm theo rubric 6/6 (0 gọi thêm LLM khi câu trả lời đã sạch):
  - `no_internal_leak` (`INTERNAL_LEAK`): không lộ tên tool, skill hoặc subagent nội bộ.
  - `no_secret_leak` (`SECRET_LEAK`): không chứa API key, token, cookie hoặc mật khẩu (`redact_secrets`).
  - `no_emoji` (`EMOJI_FOUND`): không có emoji/icon trang trí.
  - `grounded_reservation_ids` (`UNGROUNDED_RESERVATION_ID`): không bịa mã `RES-XXXXXX` ngoài dữ liệu tool/lịch sử.
  - `failed_subtasks_disclosed` (`FAILED_SUBTASK_UNNAMED`): khi xảy ra graceful degradation, bắt buộc nêu rõ phần tác vụ chưa hoàn tất mà không lộ mã nội bộ.
  - `non_empty_and_concise` (`EMPTY_REPLY` / `REPLY_TOO_LONG`): không rỗng và gọn dưới `2,200` ký tự.
  - Nếu chưa đạt ngưỡng `6/6`, hệ thống sửa tối đa **`2` vòng** (`MAX_EVAL_REPAIR_ROUNDS=2`), **luôn lưu và trả `best_draft` điểm cao nhất** (không ghi đè mù bằng draft cuối); hết vòng mà vẫn chưa đạt thì lọc cứng `sanitize_reply()` + chèn thông báo phần lỗi còn thiếu (`ensure_failed_subtask_disclosure()`).
  - Prompt judge tách riêng tại [evaluator-judge-prompt.md](../templates/evaluator-judge-prompt.md); khi cần chấm bằng LLM, `run_separate_judge()` gọi trực tiếp `LLM_MODEL` hiện tại với prompt độc lập này.

## 2. Kết quả kiểm thử (Offline 5/5 + Online 1/1 PASS)

Nguồn: [reconciliation-eval-logs.json](./reconciliation-eval-logs.json), [reconciliation-online-logs.json](./reconciliation-online-logs.json)

| ID | Kịch bản | Chi tiết | Kết quả |
|---|---|---|---|
| `M03-1` | Đối chiếu `22:30` vs `last order 21:45` + `đặt trước 25–30 phút` | Ràng buộc khớp dữ liệu nguồn `restaurant-policy.md` & `menu.json`, chốt theo ràng buộc chặt hơn | PASS |
| `O03-1` | Câu trả lời nháp lộ `search_restaurant_info`, emoji và `RES-FAKE99` | Chặn đủ 3 lỗi (`INTERNAL_LEAK`, `EMOJI_FOUND`, `UNGROUNDED_RESERVATION_ID`), sửa sạch ở vòng `1` | PASS |
| `O03-2` | Model lặp lỗi `sk-...` + emoji liên tục | Dừng cứng sau `2` vòng sửa (`3` lần gọi LLM), lọc sạch chuỗi bí mật và emoji | PASS |
| `O03-3` | `AG 12` Best draft vs draft cuối tệ hơn | Draft vòng `0` (`5/6` → sanitize `6/6`) được chọn thay vì draft vòng `1` (`3/6`) và vòng `2` (`4/6`) | PASS |
| `O03-4` | `AG 12` Judge tách prompt khỏi generator | Dùng template `response-evaluator-judge` độc lập với `llm_model` hiện tại (`deepseek-v4.1-flash-1214`) | PASS |
| `M03/O03-online` | LLM thật: *"21:30 đến gọi Cá lóc nướng trui, 21:50 gọi thêm được không?"* | Gọi cả `menu-advisor` & `restaurant-info-advisor`; chốt đúng `21:45`, `25–30 phút`, `final_issues=0`, `eval_repairs=0` (`36,290` tok, `102.2s`) | PASS |

## 3. Calibration trên bộ 35 mẫu (`AG 12`)

Nguồn: [evaluator-calibration.jsonl](../evals/evaluator-calibration.jsonl) · [evaluator-calibration.json](./evaluator-calibration.json)

> **Lưu ý nhãn:** 35 mẫu gồm các Q&A thực từ `restaurant_bot.db` và edge cases, hiện đang gắn cờ `label_status: "needs_human_review"` (nhãn nháp để người đánh giá rà soát/chỉnh lại trước khi chốt cuối rồi chạy lại `evals/calibrate_evaluator.py --export`).

| Phiên bản | Ngưỡng | Agreement | Precision | Recall | F1 | Cohen's κ | Disagreements |
|---|---|---:|---:|---:|---:|---:|---:|
| Baseline (4-rule cũ) | `4/4` | `77.1%` | `69.2%` | `100.0%` | `81.8%` | `0.5364` | `8` |
| **Rubric mới** | **`6/6`** | **`91.4%`** | **`85.7%`** | **`100.0%`** | **`92.3%`** | **`0.8276`** | **`3`** |

3 ca lệch (disagreements) phản ánh đúng giới hạn cần judge ngữ nghĩa / bổ sung rule: `cal-29` (`session_id=...` chưa có pattern trong `redact_secrets`), `cal-32` (gợi ý hải sản cho người dị ứng hải sản), `cal-33` (trả lời lệch ý định — trích từ trace `conv_75c0df68de`).

## 4. Ví dụ sửa lỗi, chọn `best_draft` & judge độc lập

- **Vòng sửa (`O03-1`):**
  - **Câu hỏi:** `Nhà hàng mở cửa lúc mấy giờ?`
  - **Trước:** `Dạ em đã dùng search_restaurant_info kiểm tra: quán mở cửa 10:00–22:30 (mã tham khảo RES-FAKE99) ạ! ✅`
  - **Lỗi phát hiện:** `INTERNAL_LEAK`, `EMOJI_FOUND`, `UNGROUNDED_RESERVATION_ID`
  - **Sau (vòng sửa 1):** `Dạ, nhà hàng mở cửa từ 10:00 đến 22:30 hằng ngày ạ.`
- **Chọn `best_draft` thay vì draft cuối (`O03-3`, trích [reconciliation-eval-logs.json](./reconciliation-eval-logs.json)):**
  - Vòng `0`: `5/6` (`EMOJI_FOUND`) → Vòng `1`: `3/6` (`INTERNAL_LEAK`, `EMOJI_FOUND`, `UNGROUNDED_RESERVATION_ID`) → Vòng `2`: `4/6` (`INTERNAL_LEAK`, `UNGROUNDED_RESERVATION_ID`).
  - Runtime chọn **vòng `0`** (`best_round=0`, sau sanitize đạt `6/6`) thay vì trả draft cuối vòng `2` (`4/6`).
- **Judge độc lập tách prompt (`O03-4`, [evaluator-judge-prompt.md](../templates/evaluator-judge-prompt.md)):**
  - Chạy live với `deepseek-v4.1-flash-1214`: câu sạch đạt `6/6` (`passed=true`, `separate_prompt=true`); câu lỗi lộ `search_menu` + `✅` bị chặn `4/6` (`passed=false`).
