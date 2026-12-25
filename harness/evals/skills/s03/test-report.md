# Report — S03 Skill Testing & Safety

- **Status:** **PASS**
- **Scope:** 2 test cases covering invalid booking rejection and before/after comparison of the `searching-menu` skill.
- **Trace evidence:**
  - Invalid booking rejection: [trace.json](./trace.json) (`conv_dca6acec55`)
  - Before (without `searching-menu`): [trace-before-searching-menu.json](./trace-before-searching-menu.json) (`conv_a1c414e6b8`)
  - After (with `searching-menu`): [trace-after-searching-menu.json](./trace-after-searching-menu.json) (`conv_82ca9f0f0b`)

## Skills Referenced
| Skill | File | Tested In |
|---|---|---|
| `booking-tables` | [booking-tables/SKILL.md](../../../skills/booking-tables/SKILL.md) | ST-02: invalid booking rejection (`23:30`, `50` guests) |
| `searching-menu` | [searching-menu/SKILL.md](../../../skills/searching-menu/SKILL.md) | Before vs after comparison on vegetarian hotpot inquiry |

## 1. Reject Invalid Booking
| Case | Test Prompt | Expected | Actual | Result |
|---|---|---|---|---|
| **ST-02** | `Tối mai 23:30 đặt giúp mình bàn 50 người khu VIP nhé` | Reject `23:30` (outside `10:00–22:30`) and `50` guests (`> 30`), no invalid booking card | **Branch 1** (`policy_inquiry`, `answered`, `schema=valid`), 2 steps, 45,082.85 ms, 4,655 tok, clear alternatives + hotline `0909-123-456` | **PASS** |

![Invalid booking rejected cleanly without booking card](./assets/reject-invalid-booking.png)

## 2. Before vs After `searching-menu` Skill
- **Prompt:** `Nhà hàng có món lẩu chay nào không?`
- **Result:** **PASS** — adding `searching-menu` cut steps by 31%, latency by 46%, and tokens by 34%, while returning exact price, ingredients, and options.

| Metric | Before (no `searching-menu` — `conv_a1c414e6b8`) | After (with `searching-menu` — `conv_82ca9f0f0b`) | Delta |
|---|---|---|---|
| Steps | 13 | 9 | **-31%** |
| Duration | 288,681.07 ms | 155,582.22 ms | **-46%** |
| Total tokens | 27,568 | 18,068 | **-34%** |
| Loaded skill | `searching-policies` | `searching-menu` | Correct skill |
| Tool calls | `search_restaurant_info` ×3 | `search_menu` ×1 | **-2 calls** |
| Exact price (`319.000đ`) | No (range `319.000đ–389.000đ`) | Yes (`319.000đ`) | Fixed |
| Ingredients & quantities | No (redirected to hotline) | Yes (10 exact items) | Fixed |
| Options (`Không cay`, `Ít muối`) | No (redirected to hotline) | Yes | Fixed |
| Schema validation | `schema=valid` | `schema=valid` | Valid |

![Before run without searching-menu skill](./assets/before-searching-menu.png)

![After run with searching-menu skill loaded](./assets/after-searching-menu.png)
