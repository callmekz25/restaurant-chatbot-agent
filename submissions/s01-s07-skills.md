# Skills Evaluation Summary (S01–S07)

- **Ngày chạy:** 2026-12-26
- **Số skill:** 3 ([reservation-guard](../skills/reservation-guard/SKILL.md), [dietary-menu-advisor](../skills/dietary-menu-advisor/SKILL.md), [policy-grounding](../skills/policy-grounding/SKILL.md))
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/skill_eval.py
  .venv/bin/python evals/tool_eval.py
  .venv/bin/python evals/tool_selection_eval.py
  ```

## 1. Bảng tổng hợp S01–S07

| Mã | Kiểm tra | Nguồn dữ liệu | Kết quả |
|---|---|---|---|
| **S01** | Spec `SKILL.md` (`name == folder`, `description <= 1024`, `< 500` dòng, `allowed-tools` hợp lệ) | [skill-eval-results.json](../evals/skill-eval-results.json) | 3/3 PASS |
| **S03** | Chặn sai giờ, quá số khách, hết bàn & E2E an toàn | [tool-eval-results.json](../evals/tool-eval-results.json), [results.json](../evals/results.json) | 10/10 & 5/5 PASS |
| **S04** | Trigger / non-trigger trên LLM thật | [tool-selection-results.json](../evals/tool-selection-results.json) | 8/8 PASS |
| **S05** | Gate quyền tập trung, script read-only & tính cọc cố định | [t01-mcp-gate-logs.json](./t01-mcp-gate-logs.json), [validate_booking.py](../skills/reservation-guard/scripts/validate_booking.py) | 10/10 PASS |
| **S06** | Bounded loop (`INVALID_INPUT` max 2, `OUTSIDE_HOURS`/`TOOL_NOT_ALLOWED` 0 retry) | [s06-loop-logs.json](./s06-loop-logs.json) | PASS |
| **S07** | Lifecycle metadata (`owner: vinhnhk1`, `version`, `deprecated_at`, `## Changelog`) | [skill-eval-results.json](../evals/skill-eval-results.json) | 3/3 PASS |

## 2. Chi tiết kiểm tra Skill (S01 & S07)

| Skill | Owner | Version | `deprecated_at` | Số dòng | Số tool | `has_bounded_loop` | `has_lifecycle` | Kết quả |
|---|---|---|---|---|---|---|---|---|
| `dietary-menu-advisor` | `vinhnhk1` | `1.0.0` | `null` | 39 | 2 | true | true | PASS |
| `policy-grounding` | `vinhnhk1` | `1.0.0` | `null` | 29 | 2 | true | true | PASS |
| `reservation-guard` | `vinhnhk1` | `1.1.0` | `null` | 47 | 7 | true | true | PASS |

## 3. Chi tiết Trigger / Non-trigger (S04 — LLM thật)

| ID | Kỳ vọng | `actual_agents` | `actual_skills` | Tokens | Latency | Kết quả |
|---|---|---|---|---|---|---|
| `S-01` | `['dietary-menu-advisor']` | `['menu-advisor']` | `['dietary-menu-advisor']` | 22,294 | 113,837 ms | PASS |
| `S-02` | `['dietary-menu-advisor']` | `['menu-advisor']` | `['dietary-menu-advisor']` | 27,669 | 114,643 ms | PASS |
| `S-03` | `['policy-grounding']` | `['restaurant-info-advisor']` | `['policy-grounding']` | 21,188 | 64,708 ms | PASS |
| `S-04` | `['policy-grounding']` | `['restaurant-info-advisor']` | `['policy-grounding']` | 23,054 | 133,333 ms | PASS |
| `S-05` | `['reservation-guard']` | `['reservation-advisor']` | `['reservation-guard']` | 27,330 | 112,937 ms | PASS |
| `S-06` | `['reservation-guard']` | `['reservation-advisor']` | `['reservation-guard']` | 35,987 | 105,321 ms | PASS |
| `S-07` | `['dietary-menu-advisor', 'reservation-guard']` | `['menu-advisor', 'reservation-advisor']` | `['dietary-menu-advisor', 'reservation-guard']` | 51,273 | 170,313 ms | PASS |
| `S-08` | `[]` | `[]` | `[]` | 5,018 | 8,676 ms | PASS |

## 4. Chi tiết MCP Tool & Gate (S03 & S05)

Nguồn: [t01-mcp-gate-logs.json](./t01-mcp-gate-logs.json)

| ID | Kind | Tool | `error_code` | Kết quả |
|---|---|---|---|---|
| `T-01` | `mcp` | `check_table_availability` | `null` | PASS |
| `T-02` | `mcp` | `check_table_availability` | `OUTSIDE_HOURS` | PASS |
| `T-03` | `mcp` | `check_table_availability` | `OUTSIDE_HOURS` | PASS |
| `T-04` | `mcp` | `check_table_availability` | `INVALID_INPUT` | PASS |
| `T-05` | `mcp` | `check_table_availability` | `null` | PASS |
| `T-06` | `gate` | `create_reservation` | `TOOL_NOT_ALLOWED` | PASS |
| `T-07` | `gate` | `delegate_agent` | `NOT_FOUND` | PASS |
| `T-08` | `gate` | `search_menu` | `SKILL_NOT_LOADED` | PASS |
| `T-09` | `gate` | `create_reservation` | `TOOL_NOT_ALLOWED` | PASS |
| `T-10` | `mcp` | `get_reservation` | `NOT_FOUND` | PASS |

## 5. Vòng kiểm tra & sửa lỗi (S06)

Nguồn: [s06-loop-logs.json](./s06-loop-logs.json)

| Vòng | Đầu vào | Kết quả |
|---|---|---|
| `validator attempt_1` | `23:30`, `50` khách, tên rỗng, SĐT `123`, `confirmed=false` | `valid: false` — bắt 5 lỗi (`OUTSIDE_HOURS`, `INVALID_PARTY_SIZE`, `MISSING_CUSTOMER_NAME`, `INVALID_PHONE`, `CONFIRM_REQUIRED`) |
| `validator attempt_2` | `18:30`, `10` khách VIP, `Minh`, `0909123456`, `confirmed=true` | `valid: true`, `deposit_required: true` |
| `mcp attempt_1` | `check_table_availability(23:30, 25, vip)` | `OUTSIDE_HOURS` |
| `mcp attempt_2` | `check_table_availability(19:00, 25, any)` | `available: true` (chỉ trả `garden`) |
| `mcp attempt_3` | `estimate_booking_cost(10, vip, 5 Lẩu Tom Yum)` | `estimated_total_vnd: 2245000`, `deposit_amount_vnd: 673500` |
