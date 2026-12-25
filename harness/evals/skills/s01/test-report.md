# Report — S01 Agent Skill Anatomy

- **Result:** **PASS**
- **Trace evidence:** [trace.json](./trace.json) (`conv_5a9193d30b`)

![Progressive disclosure trace](./assets/booking-tables-skill-trace.png)

## Skills Referenced
| Skill | File | Role in Trace |
|---|---|---|
| `booking-tables` | [booking-tables/SKILL.md](../../../skills/booking-tables/SKILL.md) | Loaded at `step_05` (`unlocked_tools: ["check_table_availability"]`) |
| `searching-menu` | [searching-menu/SKILL.md](../../../skills/searching-menu/SKILL.md) | Loaded at `step_06` (`unlocked_tools: ["search_menu"]`) |

## Evidence from `trace.json`

| Layer | Step | Evidence |
|---|---|---|
| Layer 1 — Metadata only | `step_04` (`llm:reservation-advisor:turn_1`) | `tools_sent`: `["load_skill"]` |
| Layer 2 — Load `SKILL.md` | `step_05` (`booking-tables`) | `unlocked_tools`: `["check_table_availability"]` |
| Layer 2 — Load `SKILL.md` | `step_06` (`searching-menu`) | `unlocked_tools`: `["search_menu"]` |
| Layer 3 — Execute MCP tools | `step_07`–`step_09` | `tools_sent`: `["load_skill", "search_menu", "check_table_availability"]`; called `mcp:search_menu` (597.68 ms) and `mcp:check_table_availability` (1.36 ms) |

## Skill Check
All 6 folders in [harness/skills/](../../../skills/) match their frontmatter `name` and include `description`, `allowed-tools`, `Workflow`, error handling, and examples. Only **2/6** skills were loaded for this request.
