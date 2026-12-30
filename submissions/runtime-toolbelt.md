# Agent Runtime, Harness, Autonomy & Tool Belt (A04, H01, H02, AG 01, AG 18)

- **Ngày chạy:** 2026-12-30
- **Runtime:** Tự viết Python loop — [chat_service.py](../apps/backend/app/services/chat_service.py), [config.py](../apps/backend/app/core/config.py), [tool_gate.py](../apps/backend/app/services/tool_gate.py), [agent_loader.py](../apps/backend/app/core/agent_loader.py)
- **Tool schema:** [schemas.py](../mcp_server/schemas.py) (`11` MCP tool + `2` meta-tool), [tools.py](../mcp_server/tools.py)
- **Eval & log:** [test_runtime_modes.py](../evals/test_runtime_modes.py) · [runtime-mode-logs.json](./runtime-mode-logs.json)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/test_runtime_modes.py --export
  ```

## 1. Mức tự chủ & lý do chọn Agent (`AG 01`)

- **Autonomy level:** **L2 — Bounded tool-use agent có HITL gate** (không chạy nền tự động L3/L4).
  - Tự chủ thực thi các thao tác chỉ đọc và cập nhật sở thích cá nhân không phá hủy (`read` + `memory`).
  - Mọi thao tác ghi đơn đặt bàn (`create_reservation`, `cancel_reservation`) bắt buộc dừng chờ người dùng xác nhận rõ ràng (`confirm=true`, `CONFIRMATION_REQUIRED`).
- **Vì sao dùng agent thay vì fixed workflow:** câu hỏi khách hàng tự do và đa ý định (vừa hỏi món chay, vừa hỏi bãi xe, vừa đặt bàn kèm món trước, đổi ý giữa chừng hoặc cung cấp thiếu thông tin), cần tự quyết định tool nào cần gọi, tự sửa tham số khi lỗi và kết hợp sở thích cá nhân. Workflow cố định sẽ vỡ nhánh khi thứ tự thông tin thay đổi.
- **Lý do tự viết Python loop:** kiểm soát trực tiếp 1 cổng `tool_gate.py`, gắn thẳng budget A01, checkpoint SQLite A02, compaction A05, evaluator O03 và trace SSE/SQLite.

## 2. Kiến trúc Harness & Cách chạy Skill (`H01`, `H02`)

- **H01 — Ranh giới Model vs Harness:**
  - **Model chỉ đề xuất:** phân loại ý định, chọn `delegate_agent` / `load_skill` / MCP tool kèm tham số, và soạn văn bản trả lời khách.
  - **Harness thực thi & kiểm soát:** kiểm tra schema cứng (`strict: true`), phân quyền tập trung qua [tool_gate.py](../apps/backend/app/services/tool_gate.py) (`allow` / `ask` / `deny`, ép `confirm=true` cho tool ghi), giới hạn lượt/token/thời gian/concurrency & `AGENT_KILL_SWITCH` ([config.py](../apps/backend/app/core/config.py)), lưu checkpoint SQLite ([plan_state.py](../apps/backend/app/services/plan_state.py)), chấm & sửa câu trả lời cuối ([response_evaluator.py](../apps/backend/app/services/response_evaluator.py)), và ghi trace có ẩn bí mật ([trace_service.py](../apps/backend/app/services/trace_service.py)).
- **H02 — 3 mức nạp Skill trong Harness:**
  1. **Discovery (quét metadata):** [agent_loader.py](../apps/backend/app/core/agent_loader.py) đọc frontmatter của `skills/*/SKILL.md` và chỉ đưa các skill khai báo trong `skills:` của từng subagent vào ngữ cảnh.
  2. **Activation (chọn & nạp):** subagent gọi `load_skill(skill_name)` → harness nạp toàn văn hướng dẫn, mở khóa đúng danh sách `allowed-tools` và ghi step `type="skill"` kèm `unlocked_tools` vào trace.
  3. **Resources & Scripts:** đọc thêm `references/`, `assets/` hoặc chạy script read-only (`validate_booking.py`) khi cần. Chi tiết log tại [s01-s07-skills.md](./s01-s07-skills.md).

## 3. So sánh Harness tự viết vs Framework có sẵn (`AG 18`)

| Trục | Harness Python tự viết (`restaurant-api`) | Claude Agent SDK | LangGraph |
|---|---|---|---|
| **Persistence** | SQLite WAL (`conversations`, `messages`, `agent_plans`, `user_memories`, `idempotency_keys`) — kiểm soát trực tiếp checkpoint/resume (`A02` 4/4 PASS) | Lưu session/thread theo SDK, ít tùy biến schema nghiệp vụ đặt bàn | Checkpointer đồ thị mạnh (Postgres/SQLite), phù hợp workflow phức tạp nhiều nhánh |
| **Approvals (HITL)** | 1 cổng tập trung `tool_gate.py` tách rõ `read` / `memory` / `write`, ép `confirm=true` (`CONFIRMATION_REQUIRED`) & khóa `owner_id` phía server | Hỗ trợ hook/permission callback theo SDK | Hỗ trợ `interrupt()` / `Command(resume=...)` ở cấp node |
| **Tracing** | `ExecutionTracer` stream trực tiếp SSE ra `TracePanel.tsx`, lưu SQLite `traces`, `redact_secrets()` và tính chi phí USD inline | Trace gắn hệ sinh thái Anthropic/OTel | Tích hợp sâu LangSmith (phụ thuộc dịch vụ ngoài nếu dùng bản cloud) |
| **Sandbox** | Không cấp shell/exec cho agent; mọi thao tác chỉ đi qua 11 local MCP tool (`stdio` / in-process) có allowlist cứng | Có lớp sandbox OS/container sẵn cho tác vụ coding/bash | Không có OS sandbox mặc định, phải ghép thêm bên ngoài |

- **Lý do chọn tự viết:** `chef-bot` chạy gọn trên 1 node Docker Compose với 3 subagent, SQLite WAL và không cần chạy code/shell tự do — tự viết Python loop giữ toàn quyền kiểm soát `tool_gate.py`, schema chặt, compaction, evaluator 6/6 và Trace UI mà không kéo thêm dependency hay hạ tầng ngoài.
- **Khi nào chuyển sang framework:** khi hệ thống cần chạy phân tán nhiều worker node, duyệt HITL kéo dài nhiều ngày (long-lived graph interrupts) hoặc cần OS sandbox để chạy mã động.

## 4. Danh sách tool & phân quyền

Nguồn: [schemas.py](../mcp_server/schemas.py), [runtime-mode-logs.json](./runtime-mode-logs.json) (`8` read / `2` write / `1` memory)

| Tool / Meta-tool | Quyền | Skill mở khóa | Agent |
|---|---|---|---|
| `delegate_agent` | `read` | — | `orchestrator` |
| `load_skill` | `read` | — | 3 subagent |
| `search_restaurant_info` | `read` | `policy-grounding` | `restaurant-info-advisor`, `menu-advisor`, `reservation-advisor` |
| `search_menu` | `read` | `dietary-menu-advisor` | `menu-advisor`, `reservation-advisor` |
| `check_table_availability` | `read` | `reservation-guard` | `reservation-advisor` |
| `estimate_booking_cost` | `read` | `reservation-guard` | `reservation-advisor` |
| `get_reservation` | `read` | `reservation-guard` | `reservation-advisor` |
| `list_reservations` | `read` | `reservation-guard` | `reservation-advisor` |
| `get_conversation_history` | `read` | cả 3 skill | 3 subagent |
| `get_user_memory` | `read` | mở sẵn (không cần `load_skill`) | `menu-advisor`, `reservation-advisor` |
| `save_user_memory` | `memory` | mở sẵn (không cần `load_skill`) | `menu-advisor`, `reservation-advisor` (tách khỏi `allow_write`) |
| `create_reservation` | `write` | `reservation-guard` | `reservation-advisor` (`confirm=true`) |
| `cancel_reservation` | `write` | `reservation-guard` | `reservation-advisor` (`confirm=true`) |

## 5. Kết quả kiểm thử (3/3 PASS)

Nguồn: [runtime-mode-logs.json](./runtime-mode-logs.json)

| ID | Check | `error_code` | `retryable` | Kết quả |
|---|---|---|---|---|
| `A04-1` | `8` read / `2` write / `1` memory; chỉ `reservation-advisor` khai báo `reservation-guard` | — | — | PASS |
| `A04-2` | Agent chỉ đọc (`allow_write=False`) gọi `create_reservation` / `check_table_availability` | `PERMISSION_DENIED` / `null` | `false` | PASS |
| `A04-3` | `reservation-advisor` gọi `create_reservation` / `cancel_reservation` với `confirm=false` | `CONFIRMATION_REQUIRED` | `true` | PASS |

## 6. Log thực tế

```json
{"error_code": "PERMISSION_DENIED", "retryable": false, "message": "Agent 'menu-advisor' chỉ có quyền đọc, không được gọi tool ghi 'create_reservation'."}
```
```json
{"error_code": "CONFIRMATION_REQUIRED", "retryable": true, "message": "Khách chưa xác nhận tạo đơn đặt bàn."}
```
