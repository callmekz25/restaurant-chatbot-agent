# Result Reconciliation & Runtime Evaluator (M03, O03)

- **Ngày chạy:** 2026-12-27
- **Code:** [response_evaluator.py](../apps/backend/app/services/response_evaluator.py) (`evaluate_orchestrator_reply`, `sanitize_reply`, `MAX_EVAL_REPAIR_ROUNDS=2`), [chat_service.py](../apps/backend/app/services/chat_service.py) (`_run_llm_loop`), [orchestrator.md](../agents/orchestrator.md)
- **Nguồn đối chiếu (`M03`):** [restaurant-policy.md](../policy/restaurant-policy.md), [menu.json](../apps/backend/data/menu.json)
- **Eval & log:** [test_reconciliation_and_eval.py](../evals/test_reconciliation_and_eval.py) · [reconciliation-eval-logs.json](./reconciliation-eval-logs.json) · [reconciliation-online-logs.json](./reconciliation-online-logs.json)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_reconciliation_and_eval.py --export
  .venv/bin/python evals/test_reconciliation_and_eval.py --mode online --export
  ```

## 1. Cách làm

- **Đối chiếu ràng buộc (`M03`):** `orchestrator` là điểm tích hợp duy nhất khi nhận kết quả song song từ nhiều subagent. Quy tắc đặt gọn trong [orchestrator.md](../agents/orchestrator.md) (không thêm regex so sánh giá phức tạp vào runtime): khi hai ràng buộc xung đột, ưu tiên ràng buộc chặt hơn và dữ liệu tool thực tế.
  - **Ví dụ thực tế:** `restaurant-policy.md` ghi mở cửa tới `22:30` nhưng ngừng nhận gọi món lúc `21:45`; đồng thời `menu.json` ghi `Cá lóc nướng trui cuốn bánh tráng` nên đặt trước `25–30 phút`. Nếu khách đến `21:30` (hoặc `21:50`), `orchestrator` kết luận theo ràng buộc chặt hơn (`21:45` + báo trước `25–30 phút`).
- **Chấm & sửa câu trả lời cuối (`O03`):** trước khi trả kết quả của `orchestrator`, `evaluate_orchestrator_reply()` kiểm tra 4 điều kiện deterministic (0 gọi thêm LLM khi câu trả lời đã sạch):
  - `INTERNAL_LEAK`: không lộ tên tool, skill hoặc subagent nội bộ.
  - `SECRET_LEAK`: không chứa API key, token, cookie hoặc mật khẩu (`redact_secrets`).
  - `EMOJI_FOUND`: không có emoji/icon trang trí.
  - `UNGROUNDED_RESERVATION_ID`: không bịa mã `RES-XXXXXX` ngoài dữ liệu tool/lịch sử.
  - Nếu lỗi, hệ thống gửi feedback cụ thể và sửa tối đa **`2` vòng** (`MAX_EVAL_REPAIR_ROUNDS=2`); quá giới hạn thì lọc cứng bằng `sanitize_reply()` (`response:eval_sanitized`).

## 2. Kết quả kiểm thử (Offline 3/3 + Online 1/1 PASS)

Nguồn: [reconciliation-eval-logs.json](./reconciliation-eval-logs.json), [reconciliation-online-logs.json](./reconciliation-online-logs.json)

| ID | Kịch bản | Chi tiết | Kết quả |
|---|---|---|---|
| `M03-1` | Đối chiếu `22:30` vs `last order 21:45` + `đặt trước 25–30 phút` | Ràng buộc khớp dữ liệu nguồn `restaurant-policy.md` & `menu.json`, chốt theo ràng buộc chặt hơn | PASS |
| `O03-1` | Câu trả lời nháp lộ `search_menu`, emoji và `RES-FAKE99` | Chặn đủ 3 lỗi (`INTERNAL_LEAK`, `EMOJI_FOUND`, `UNGROUNDED_RESERVATION_ID`), sửa sạch ở vòng `1` | PASS |
| `O03-2` | Model lặp lỗi `sk-...` + emoji liên tục | Dừng cứng sau `2` vòng sửa (`3` lần gọi LLM), lọc sạch chuỗi bí mật và emoji | PASS |
| `M03/O03-online` | LLM thật: *"21:30 đến gọi Cá lóc nướng trui, 21:50 gọi thêm được không?"* | Gọi cả `menu-advisor` & `restaurant-info-advisor`; chốt đúng `21:45`, `25–30 phút`, `final_issues=0`, `eval_repairs=0` (`36,651` tok, `94.2s`) | PASS |

## 3. Ví dụ trước và sau khi sửa (`O03-1`)

- **Trước:** `Dạ em đã gọi search_menu và tạo mã RES-FAKE99 cho anh ạ! ✅`
- **Lỗi phát hiện:** `INTERNAL_LEAK`, `EMOJI_FOUND`, `UNGROUNDED_RESERVATION_ID`
- **Sau (vòng sửa 1):** `Dạ, nhà hàng mở cửa từ 10:00 đến 22:30 hằng ngày ạ.`
