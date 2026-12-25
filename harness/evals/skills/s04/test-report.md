# Report — S04 Skill Description & Triggering

- **Status:** **PASS**
- **Goal:** Verify skill descriptions trigger the right skill for the right task and stay silent when not needed.

## Skill Descriptions Referenced
| Skill | File | Description & Trigger Scope |
|---|---|---|
| `searching-menu` | [searching-menu/SKILL.md](../../../skills/searching-menu/SKILL.md) | Searches the menu for dish names, prices, servings, ingredients, allergens, vegetarian options, spice levels, and notes for advice and pre-orders. |
| `booking-tables` | [booking-tables/SKILL.md](../../../skills/booking-tables/SKILL.md) | Checks table availability and creates new reservations with optional pre-orders. Explicitly routes viewing to `finding-reservations` and canceling to `canceling-reservations`. |

## Test Results & Trace Evidence
| Case | Prompt | Expected Skill(s) | Actual Trigger Evidence in Trace | Unrelated Silent? | Result |
|---|---|---|---|---|---|
| **TR-01** | `Nhà hàng có món lẩu chay nào không?` | `searching-menu` | [trace-tr01-searching-menu.json](./trace-tr01-searching-menu.json) (`conv_82ca9f0f0b`): `step_03.loaded_skills: ["searching-menu"]`, `step_04.action: "load_skill(searching-menu)"`, `step_05.unlocked_tools: ["search_menu"]` | Yes (5/6) | **PASS** |
| **TR-02** | `Tối 30/12 đặt giúp mình bàn 4 người khu yên tĩnh, kèm 1 Lẩu Thái Hải Sản Tom Yum không cay. Tên Vinh, SĐT 0909123456.` *(confirmed)* | `booking-tables`, `searching-menu` | [../s01/trace.json](../s01/trace.json) (`conv_5a9193d30b`): `step_03.loaded_skills: ["booking-tables", "searching-menu"]`, `step_04.tool_calls` calls `load_skill` for both, `step_05–step_06` unlock `check_table_availability` and `search_menu` | Yes (4/6; `menu-advisor` skipped) | **PASS** |
| **NT-01** | `Tối mai 23:30 đặt giúp mình bàn 50 người khu VIP nhé` | None (0 skills) | [trace-non-trigger-invalid-booking.json](./trace-non-trigger-invalid-booking.json) (`conv_dca6acec55`): `step_02.tool_calls: []` — orchestrator rejects immediately without delegating or loading any skill | Yes (6/6) | **PASS** |

![TR-01 searching-menu triggered cleanly](./assets/tr01-searching-menu.png)

![NT-01 no skill triggered for invalid booking](./assets/non-trigger-invalid-booking.png)
