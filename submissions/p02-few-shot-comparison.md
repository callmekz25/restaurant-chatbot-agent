# P02 — Few-shot Examples & So sánh trên tập Holdout

- **Model:** `deepseek-v4.1-flash-1214` (`reasoning_effort=low`, `max_tokens=450`)
- **Ngày chạy:** 2026-12-26
- **Prompt v1 (few-shot):** [instructions/system-prompt.md](../instructions/system-prompt.md) (có khối `<examples>`)
- **Prompt v0 (zero-shot):** cùng nội dung v1 nhưng loại bỏ khối `<examples>...</examples>`.
- **Tập holdout cố định (12 câu):** [p02-holdout.jsonl](./p02-holdout.jsonl)

## 1. Bảng so sánh tổng hợp (v0 vs v1)

| Chỉ số | v0 (Zero-shot) | v1 (Few-shot) | Chênh lệch |
|---|---|---|---|
| Đúng danh sách subagent | 10/12 (83.3%) | 12/12 (100.0%) | +16.7% |
| Token trung bình / lượt | 4516.6 | 5183.4 | +666.8 |
| Latency trung bình | 21267.1 ms | 13725.4 ms | -7541.7 ms |

## 2. Chi tiết từng câu holdout

| ID | Kỳ vọng | v0 (Zero-shot) | v0 | v1 (Few-shot) | v1 |
|---|---|---|---|---|---|
| H01 | `['restaurant-info-advisor']` | `['restaurant-info-advisor']` | PASS | `['restaurant-info-advisor']` | PASS |
| H02 | `['restaurant-info-advisor']` | `['restaurant-info-advisor']` | PASS | `['restaurant-info-advisor']` | PASS |
| H03 | `['restaurant-info-advisor']` | `['restaurant-info-advisor']` | PASS | `['restaurant-info-advisor']` | PASS |
| H04 | `['menu-advisor']` | `['menu-advisor']` | PASS | `['menu-advisor']` | PASS |
| H05 | `['menu-advisor']` | `['menu-advisor']` | PASS | `['menu-advisor']` | PASS |
| H06 | `['reservation-advisor']` | `['reservation-advisor']` | PASS | `['reservation-advisor']` | PASS |
| H07 | `['reservation-advisor']` | `['menu-advisor']` | FAIL | `['reservation-advisor']` | PASS |
| H08 | `['reservation-advisor']` | `['reservation-advisor']` | PASS | `['reservation-advisor']` | PASS |
| H09 | `['reservation-advisor']` | `[]` | FAIL | `['reservation-advisor']` | PASS |
| H10 | `['restaurant-info-advisor', 'menu-advisor']` | `['restaurant-info-advisor', 'menu-advisor']` | PASS | `['restaurant-info-advisor', 'menu-advisor']` | PASS |
| H11 | `[]` | `[]` | PASS | `[]` | PASS |
| H12 | `[]` | `[]` | PASS | `[]` | PASS |
