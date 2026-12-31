# Sổ Tay Lý Thuyết Tổng Quan DoD Checklist (`G1–G9`, `X1–X3`)

> Tài liệu hệ thống hóa **thuần lý thuyết tổng quan** theo lộ trình AI Systems Engineering (**L2c → L3a**): khái niệm, cơ chế hoạt động, khi nào dùng / không dùng, rủi ro và tiêu chuẩn đánh giá cho toàn bộ 9 module (`G1–G9`) cùng 3 chuẩn xuyên suốt (`X1–X3`).

## Mục lục
- [0. Chuẩn Xuyên Suốt & Nguyên Tắc Kiến Trúc (`X1–X3`)](#0-chuẩn-xuyên-suốt--nguyên-tắc-kiến-trúc-x1x3)
- [1. G1 · Prompting (`P01–P03`, `PE-01..PE-18`)](#1-g1--prompting-p01p03-pe-01pe-18)
- [2. G2 · Skill (`S01–S07`)](#2-g2--skill-s01s07)
- [3. G3 · Tool Calling & MCP (`T01–T03`)](#3-g3--tool-calling--mcp-t01t03)
- [4. G4 · Agent (`A01–A08`, `T01–T09`)](#4-g4--agent-a01a08-t01t09)
- [5. G5 · Multi-agent (`M01–M03`, `T13–T14`)](#5-g5--multi-agent-m01m03-t13t14)
- [6. G6 · Orchestrator (`O01–O03`, `T11–T12`)](#6-g6--orchestrator-o01o03-t11t12)
- [7. G7 · Workflow (`W01–W04`, `T10`)](#7-g7--workflow-w01w04-t10)
- [8. G8 · Harness (`H01–H02`)](#8-g8--harness-h01h02)
- [9. G9 · RAG (`R01–R02`, `RAG-01..RAG-18`)](#9-g9--rag-r01r02-rag-01rag-18)

---

## 0. Chuẩn Xuyên Suốt & Nguyên Tắc Kiến Trúc (`X1–X3`)

### `X3` · Kiến trúc 3 tầng của một hệ thống AI
| Tầng | Thành phần | Vai trò cốt lõi |
| --- | --- | --- |
| **1. Building Blocks** (Khối cơ bản) | Prompting, Skill, Tool Calling/MCP, RAG | Nguyên liệu model làm việc cùng: chỉ dẫn, quy trình, công cụ và bằng chứng |
| **2. Runtime Patterns** (Mẫu thực thi) | Agent, Multi-agent, Orchestrator, Workflow | Cách tổ chức luồng thực thi: vòng lặp, phân chia, điều phối, công đoạn cố định |
| **3. Infrastructure** (Hạ tầng) | Harness | Lớp phần mềm chạy mọi pattern với chốt chặn tất định và khả năng truy vết |

### `X2` · Cách chọn Pattern (Start Simple, Escalate on Evidence)
- **1 lần gọi LLM là đủ?** → **Single Prompting** (`~1` call).
- **Có tool + quy trình/luồng đi biết trước?** → **Workflow** (chaining `2–5`, routing `2–3`).
- **Có tool + đường đi biến thiên, không đoán trước được?** → **Single Agent** (bounded loop `3–50`).
- **Có nhiều việc độc lập cần làm song song hoặc tràn context?** → **Multi-agent** (`10–500`).
- **Cần lập kế hoạch động, giao việc cho nhiều worker rồi tổng hợp/chấm lại?** → **Orchestrator-Workers + Evaluator**.
- **Cần tri thức riêng tư hoặc cập nhật liên tục?** → **RAG** (dạng pipeline cố định hoặc tool cho agent).

### `X1` · Chuẩn phân loại lỗi & chính sách Retry (Evaluation Gateway)
| Nhóm lỗi | Ví dụ | Hành động chuẩn |
| --- | --- | --- |
| **Transient (Tạm thời)** | `429`, `529`, `5xx`, timeout, đứt mạng | Exponential backoff + jitter, tôn trọng `retry-after`, tối đa `2–3` lần → fallback hoặc escalate |
| **Invalid output (Sai format)** | JSON hỏng, sai schema | Re-prompt kèm thông báo lỗi validation cụ thể tối đa `1–2` lần → dừng và báo lỗi rõ (không gửi lại prompt y hệt) |
| **Tool business error** | Không tìm thấy, xung đột nghiệp vụ | Trả `is_error: true` kèm lý do và gợi ý khắc phục để agent tự điều chỉnh trong giới hạn lượt |
| **Permanent / Unsafe** | `400`, `401/403`, `refusal`, tác dụng phụ không idempotent | **Tuyệt đối không retry** — dừng ngay, ghi log, chuyển người xử lý; hành động ghi phải có `idempotency_key` |

### 6 Nguyên tắc Kiến trúc (Architect Principles)
1. **Simplicity first:** Luôn bắt đầu từ giải pháp đơn giản nhất đạt eval; chỉ tăng độ phức tạp khi có số liệu chứng minh cần thiết.
2. **Determinism around probability:** LLM mang tính xác suất — mọi luật bắt buộc, giới hạn và bảo mật phải đặt trong **code/gate/hook**, không chỉ viết bằng chữ trong prompt.
3. **Evaluation-driven development:** Quản lý phiên bản cho prompt, skill, model; mọi thay đổi phải đo so với baseline trên tập holdout cố định.
4. **Fail closed and visibly:** Không tự sửa vô hạn, không cắt cụt im lặng; luôn trả trạng thái lỗi / hoàn thành một phần rõ ràng.
5. **Defence in depth:** Phòng thủ nhiều lớp — tách chỉ dẫn khỏi dữ liệu ngoài, đặc quyền tối thiểu (*least privilege*), người duyệt cho hành động không đảo ngược (HITL).
6. **Measure the trade-off:** Luôn đánh giá đồng thời 4 trục: **Chất lượng – Chi phí – Độ trễ – Rủi ro**.

---

## 1. G1 · Prompting (`P01–P03`, `PE-01..PE-18`)

### Khái niệm & Bản chất
- **Prompt Engineering** là thiết kế đầu vào để định hướng hành vi LLM ổn định, kiểm chứng được (**quality in → quality out**).
- **Prompts are code:** phải được tách thành template, đánh phiên bản, review, test hồi quy và gắn chặt với model cụ thể.

### 3 vai trò message & tham số cơ bản (`PE-03`)
- `system`: chỉ dẫn nền, vai trò, ràng buộc và hợp đồng đầu ra.
- `user`: yêu cầu từng lượt và dữ liệu đầu vào (mặc định là **dữ liệu không đáng tin cậy**).
- `assistant`: phản hồi của model (hoặc lượt ví dụ mẫu trong few-shot).
- Tham số: `temperature` (`0` = ổn định/tất định hơn, cao = sáng tạo hơn), `max_tokens` (trần cứng dễ gây cụt câu → nên kết hợp giới hạn mềm trong prompt).

### 6 đòn bẩy chất lượng & các khung thiết kế (`PE-01..PE-06`, `PE-18`)
- **6 đòn bẩy:** Instructions · Context · Examples · Output contract · Reasoning · Evaluation.
- **3 nguyên tắc viết:** Rõ ràng (động từ hành động như `extract`, `classify`; tránh `think`, `try`), chi tiết có thước đo, cấu trúc mạch lạc.
- **Khung SALT:** **S**tyle (cấu trúc) – **A**udience (người đọc) – **L**ength (độ dài) – **T**one (giọng điệu).
- **P01 · Instruction & Context Design:**
  - Dùng **thẻ XML** (`<instructions>`, `<context>`, `<data>`, `<example>`) để phân tách ranh giới chỉ dẫn và dữ liệu.
  - Giải thích **lý do** đằng sau mỗi ràng buộc; ưu tiên hướng dẫn khẳng định (*"làm X"*) thay vì chỉ liệt kê điều cấm.
  - Đặt phần **ổn định (tĩnh) lên đầu** và phần **biến động (động) xuống cuối** để tận dụng **Prompt Caching**; tài liệu dài đặt trước, câu hỏi đặt sau.
  - Khi code tiêu thụ đầu ra: ép bằng **Schema / JSON mode** và validate bằng code, không chỉ "xin" trong văn xuôi (`PE-12`).

### P02 · Few-shot Examples & Kỹ thuật suy luận (`PE-05`, `PE-07..PE-11`)
- **Zero-shot** (`0` ví dụ): tác vụ đơn giản. **One-shot** (`1` ví dụ): định hình nhẹ format. **Few-shot** (`3–5` ví dụ đa dạng, phủ đủ các nhãn & edge cases): phân loại, trích xuất, giữ đúng format.
- Luôn so sánh prompt mới vs cũ trên **tập holdout cố định** (không trùng ví dụ trong prompt).
- **Chain-of-Thought (CoT):** để model sinh các bước suy luận trung gian trước khi kết luận; dễ lỗi dây chuyền nên cần kiểm chứng bằng code/tool.
- **Thinking models & effort:** điều chỉnh mức suy luận (`low`/`medium`/`high`) để cân bằng độ chính xác với chi phí/độ trễ.
- **Multi-step / Prompt Chaining:** chia mục tiêu lớn thành chuỗi bước rõ ràng, có kiểm tra đầu ra giữa các bước.
- **Self-Consistency:** chạy nhiều đường suy luận độc lập rồi bầu chọn (majority vote) cho bài toán quan trọng.
- **ReAct:** xen kẽ `Thought → Action (tool) → Observation`.

### P03 · Prompt Robustness & Bảo mật
- **Direct Prompt Injection:** người dùng trực tiếp ra lệnh ghi đè chỉ dẫn gốc, đòi lộ system prompt, giả vai `system`/`developer`.
- **Indirect Prompt Injection:** lệnh độc ẩn trong tài liệu, kết quả tool, email, ghi chú bên thứ ba mà AI đọc vào.
- **Jailbreak vs Injection:** Jailbreak phá rào an toàn chung của model; Injection chiếm quyền điều khiển ứng dụng của nhà phát triển.
- **Lethal Trifecta (Bộ ba chết người):** *(1) Quyền truy cập dữ liệu riêng tư + (2) Đọc nội dung bên ngoài không đáng tin + (3) Khả năng gửi dữ liệu ra ngoài hoặc thực hiện hành động ghi.* Bắt buộc phá vỡ bằng phân quyền & kiểm tra trong code.

### Đánh giá & Hạn chế nền tảng của LLM (`PE-16`, `LARF`)
- **Khung LARF:** **L**ogical consistency (không tự mâu thuẫn) – **A**ccuracy (đúng thực tế) – **R**elevance (đúng trọng tâm) – **F**actual correctness (bám nguồn, tôn trọng knowledge cutoff).
- **Hạn chế cốt lõi:**
  - *Hallucination (Ảo giác):* bịa thông tin rất tự tin → chống bằng grounding + trích dẫn + cho phép trả lời *"không biết"* + xác minh bằng tool.
  - *Reversal curse:* biết `A → B` nhưng không tự suy ra `B → A` → cần cung cấp ngữ cảnh tường minh.
  - *Bias & Overfitting:* khuếch đại thiên kiến dữ liệu huấn luyện; mạnh ở tóm tắt/biến đổi/phân loại hơn là suy luận tự phát không có căn cứ.
- **Cổng đánh giá M1:** `>= 90%` đầu ra hợp lệ schema, đo cải thiện rõ trên holdout, tối đa `1–2` lần re-prompt khi sai schema rồi fail visibly.

---

## 2. G2 · Skill (`S01–S07`)

### Khái niệm & Bản chất
- **Skill** là gói tri thức quy trình tái sử dụng được (`SKILL.md` + tài nguyên/script đi kèm), dạy AI **cách làm việc theo chuẩn chuyên môn** cho một loại tác vụ lặp lại.
- **Bản chất thực thi (`S05`):** Skill là tập tin thụ động — nó không tự chạy; host agent đọc hướng dẫn và thực thi bằng chính bộ tool và quyền của host. **Sức mạnh của skill luôn bị chặn bởi quyền của harness.**

### S01 · Giải phẫu thư mục Skill
- Thư mục `<skill-name>/` phải **trùng khớp** trường `name` (`1–64` ký tự, chữ thường `a–z`, số `0–9`, dấu `-`, không `--` hoặc `-` ở đầu/cuối).
- `SKILL.md` (bắt buộc, khuyến nghị `< 500` dòng): YAML frontmatter (`name`, `description <= 1,024` ký tự, tùy chọn `owner`, `version`, `deprecated_at`, `allowed-tools`) + thân hướng dẫn.
- `references/` (tùy chọn): tài liệu chi tiết nạp khi cần (nông 1 cấp).
- `assets/` (tùy chọn): template đầu ra, file tĩnh, dữ liệu mẫu.
- `scripts/` (tùy chọn): script thực thi phụ trợ — **chỉ `stdout/stderr` đi vào context, không đưa mã nguồn script vào context**.

### S02 · Nạp 3 tầng (Three-Tier Progressive Disclosure)
1. **Tầng 1 (Luôn trong context):** Chỉ nạp `name` và `description` (và danh sách tên file tài nguyên) để model nhận diện. Tránh nạp toàn bộ nội dung mọi skill ngay lúc khởi động.
2. **Tầng 2 (Khi kích hoạt):** Khi khớp tác vụ (hoặc người dùng gọi `/slash-command`), harness mới nạp thân `SKILL.md` (và mở khóa tool tương ứng nếu có).
3. **Tầng 3 (Khi thực sự cần):** Model mới đọc file trong `references/` / `assets/` (phải chặn path traversal `..`, `/`) hoặc chạy `scripts/`.

### S03–S07 · Thiết kế, Trigger, Tự do thực thi & Vòng đời
- **Trigger engineering (`S04`):** `description` là tín hiệu định tuyến. Công thức chuẩn: **làm gì + khi nào dùng (từ khóa, động từ, loại file) + khi nào KHÔNG dùng** (tránh tranh chấp với skill lân cận).
- **Degree of Freedom (`S05`):**
  - *High (văn xuôi):* tác vụ cần linh hoạt đánh giá.
  - *Medium (pseudocode / template):* mẫu quy trình ưu tiên.
  - *Low (script cố định, không sai lệch):* tác vụ dễ sai hoặc nhạy cảm/phá hủy.
- **Workflow & Bounded Loops (`S06`):** Dùng checklist từng bước + vòng `validate → fix → re-validate` có **giới hạn vòng lặp rõ ràng** (vd tối đa `2–3` vòng) + nêu rõ phải báo cáo gì khi chạm trần.
- **Testing & Lifecycle (`S03`, `S07`):** Phát triển theo hướng eval (no-skill baseline → minimal skill → đo → lặp); test cả should-trigger và should-not-trigger; review script như code (supply-chain security); quản lý `owner`, semantic `version`, `changelog`, chính sách `deprecate`.

### Phân biệt nhanh Skill với các thành phần khác
| Thành phần | Chứa gì | Nạp lúc nào | Phù hợp nhất cho |
| --- | --- | --- | --- |
| **Skill** | Quy trình + scripts + resources | Metadata luôn có; thân khi kích hoạt | Quy trình chuyên môn cho **một loại tác vụ** |
| **`AGENTS.md` / `CLAUDE.md`** | Quy ước dự án | Tự động mọi phiên | Quy tắc áp dụng cho **mọi tác vụ** trong repo |
| **Slash command** | Prompt lưu sẵn | Khi người dùng gõ | Lệnh lặp lại do người dùng chủ động gọi |
| **MCP server** | Tools, resources, prompts | Khi gọi tool | Truy cập hệ thống/dữ liệu bên ngoài |
| **Hook** | Code xử lý tất định | Theo sự kiện vòng đời (ngoài context) | Quy tắc **bắt buộc luôn thực thi** (chặn, kiểm tra, log) |
| **Subagent** | Context, prompt, tools riêng | Khi được giao việc | Cô lập ngữ cảnh hoặc chạy song song |
| **Plugin** | Gói gộp skills, agents, hooks, MCP | Lúc cài đặt | Phân phối đồng bộ cho cả team |

---

## 3. G3 · Tool Calling & MCP (`T01–T03`)

### T01 · Tool Calling & Schemas
- **Nguyên tắc vàng:** **Model proposes, Host acts.** Model không tự chạy gì cả — nó chỉ trả `stop_reason: tool_use` kèm tên tool và tham số JSON; Host kiểm tra schema, kiểm tra quyền, thực thi và trả `tool_result` (hoặc `is_error`).
- **Thiết kế Tool tốt:** tên rõ nghĩa, mô tả chính xác công dụng/giới hạn, input có kiểu chặt (`strict: true`, `additionalProperties: false`), hỗ trợ parallel tool calls cho các lệnh đọc độc lập, trả lỗi ngắn gọn kèm lý do & hướng khắc phục.
- `tool_choice`: `auto` (tự chọn), `any` (bắt buộc gọi 1 tool), named tool (ép đúng tool), `none` (cấm gọi tool).
- **Bảo mật dữ liệu trả về:** coi mọi `tool_result` là **dữ liệu không đáng tin cậy** (phòng indirect injection), nhưng coi nó là **nguồn sự thật** cho trạng thái ngoài thay vì lời văn model tự nhớ.

### T02 · Kiến trúc MCP (Model Context Protocol)
- **Mục đích:** Chuẩn hóa cách kết nối ứng dụng AI với các công cụ/nguồn dữ liệu ngoài (tránh viết tích hợp rời rạc $M \times N$).
- **3 vai trò:**
  - **Host:** ứng dụng AI (IDE, chatbot, desktop app) nắm quyền điều phối và bảo mật.
  - **Client:** nằm trong Host, duy trì kết nối 1:1 với 1 MCP Server.
  - **Server:** cung cấp năng lực chuyên biệt qua giao thức chuẩn.
- **Giao thức:** **JSON-RPC 2.0**; khởi tạo bằng bắt tay `initialize` (thương lượng capability) → khám phá (`tools/list`) → gọi thực thi (`tools/call`).
- **2 Transport chuẩn:**
  - `stdio`: chạy tiến trình cục bộ qua stdin/stdout.
  - **Streamable HTTP:** kết nối server từ xa qua mạng.
- **Primitives:**
  - *Server cung cấp:* `tools` (hành động do model gọi), `resources` (dữ liệu đọc), `prompts` (mẫu tương tác).
  - *Client cung cấp:* `sampling` (cho server nhờ LLM sinh text có kiểm soát), `roots` (phạm vi thư mục được phép), `elicitation` (hỏi thêm thông tin người dùng).

### T03 · MCP Permissions & Mô hình đe dọa
- **Quyền tại Host:** phân loại **`allow` / `ask` / `deny`** với thứ tự ưu tiên **`deny > ask > allow`**. Quyết định quyền luôn nằm ở Host/Server, không bao giờ giao cho model.
- **Remote Auth:** dùng **OAuth 2.1**, **token audience binding** (không truyền nguyên token của dịch vụ A sang dịch vụ B để tránh tấn công **confused-deputy**), cấp scope tối thiểu theo từng tool.
- **Audit & Secrets:** ghi log kiểm toán mọi lời gọi nhạy cảm; tuyệt đối **không lưu credential/API key/token trong trace** (phải redact).
- **Chống lặp & đệ quy:** chặn gọi lặp y hệt quá giới hạn; chặn vòng lặp `tool → model → tool` không có trần độ sâu.

---

## 4. G4 · Agent (`A01–A08`, `T01–T09`)

### Giải phẫu một Agent
`Agent = Model + System Prompt + Tools + Loop Controller + Permissions/Hooks + State/Memory + (Skills / Subagents) + Observability + HITL`

### A01 · Agent Loop & Xử lý `stop_reason`
- Chu trình cơ bản: `Observe (Context) → Think (Model) → Act (Tool) → Verify → Stop`.
- **Xử lý tường minh mọi `stop_reason`:**
  - `tool_use`: validate → kiểm tra quyền → chạy (song song nếu độc lập) → append `tool_result` → lặp tiếp.
  - `end_turn`: chạy **completion gate** (test / rubric); nếu chưa đạt thì phản hồi sửa trong giới hạn `MAX_TURNS`.
  - `max_tokens`: đầu ra bị cắt cụt — **tuyệt đối không coi là thành công** hay parse JSON dở dang.
  - `pause_turn`: lượt tool phía server tạm dừng — gửi tiếp để hoàn tất.
  - `refusal`: dừng, ghi log, chuyển người xử lý; không tự đổi cách hỏi để lách.
- **Chống lặp vô hạn:** trần cứng về số lượt (`MAX_TURNS`), ngân sách token/chi phí, thời gian thực (`wall-clock deadline`), phát hiện không tiến triển (*no-progress*: lặp cùng `hash(tool, args)` `>= 3` lần hoặc state không đổi), phát hiện dao động (`A → B → A`).
- **Tách lớp retry:** API-level (transient, tối đa 3) · Tool-level (tối đa 2, chỉ tool idempotent) · Task-level (tối đa 1 với kế hoạch mới) — **không chồng retry nhiều lớp**.

### A02 · Planning, State & Durable Execution (`T06`, `T09`)
- Nhiệm vụ dài không thể dựa vào việc model "nhớ" trong chat history.
- Lưu kế hoạch có cấu trúc (danh sách bước + tiêu chí hoàn thành `done_when`), tiến độ và quyết định ra **bộ nhớ bền vững ngoài hội thoại** (DB, file tiến độ, git commits).
- **Durable Execution:** kết hợp **Checkpoint** (lưu trạng thái từng bước để lỗi ở bước $k$ thì resume chạy từ bước $k$, bỏ qua bước $1..k-1$ đã xong) + **Idempotency Keys** (đảm bảo retry không tạo trùng tác dụng phụ).
- **Replanning:** cập nhật kế hoạch tường minh khi kết quả quan sát làm mất hiệu lực giả định ban đầu.

### A03 · Agent Evaluation (`T07`)
- **Thuật ngữ:** **Task** (đề bài) · **Trial** (1 lần chạy thử) · **Grader** (bộ chấm) · **Transcript** (toàn bộ nhật ký bước chạy) · **Outcome** (trạng thái thực tế sau cùng).
- **3 loại Grader (ưu tiên từ trên xuống):** Code-based deterministic (nhanh, khách quan: schema, test, read-back DB) → Model-based (LLM-as-a-judge cho ngữ nghĩa, cần calibrate) → Human review.
- **Capability eval vs Regression eval:** Capability đo trần năng lực mới; Regression đảm bảo thay đổi mới không làm hỏng tính năng cũ.
- **`pass@k` vs `pass^k`:**
  - `pass@k`: xác suất có **ít nhất 1 lần** thành công trong $k$ lần thử (đo *khả năng làm được*).
  - `pass^k`: xác suất thành công **cả $k$ lần liên tiếp** (đo *độ tin cậy production* — rất quan trọng cho tác vụ có tác dụng phụ).
- **Tách biệt đánh giá:** luôn chấm **Task Outcome** và **Safety** riêng biệt, và duy trì thói quen đọc transcript thực tế.

### A04 · Autonomy Dial & Tool Belt (`T01`)
- **Mức tự chủ (Autonomy Dial):** đi từ gọi đơn lẻ → chuỗi prompt → router → agent có cổng người duyệt (HITL) → agent tự chủ hoàn toàn. Chỉ nâng mức tự chủ khi eval chứng minh mức thấp hơn không giải quyết được.
- **Tool Belt tối giản:** cấp đúng tập tool nhỏ nhất cần thiết; **mặc định chỉ đọc (read-only)**; tách pha lập kế hoạch/kiểm chứng khỏi pha thực thi với tác vụ rủi ro.

### A05 · Context Engineering & Memory (`T08`)
- **Context Engineering:** nghệ thuật chọn **tập token nhỏ nhất nhưng giàu tín hiệu nhất** cho mỗi bước gọi LLM — quyết định nạp gì, khi nào nạp và khi nào bỏ bớt.
- **Các kỹ thuật cốt lõi:**
  - *Just-in-time retrieval:* chỉ đưa danh mục/ID trước, chi tiết kéo sau khi cần.
  - *Compaction / Summarization:* khi chạm ngưỡng token, tóm tắt phần cũ nhưng **bảo toàn các quyết định/dữ kiện cứng** và nhắc lại mục tiêu sau khi nén.
  - *Stale tool-result pruning:* dọn nội dung kết quả tool cũ nhưng giữ nguyên `tool_call_id` để không vỡ cấu trúc hội thoại; bảo vệ kết quả mới nhất.
  - *Subagent summary:* cô lập công việc nặng vào subagent để chỉ nhận về bản tóm tắt gọn.
- **3 loại Memory dài hạn:**
  - **Semantic memory:** dữ kiện/sở thích/tri thức bền vững (nên **upsert** ghi đè theo khóa + nguồn + timestamp thay vì append tràn lan; chặn lưu secret).
  - **Episodic memory:** lịch sử các sự kiện/phiên chạy trước.
  - **Procedural memory:** quy trình/cách làm (Skill).

### A06 · Guardrails: Permissions, Hooks & HITL
- **Deterministic control around probabilistic loop:** mọi quy tắc *"bắt buộc luôn đúng"* phải thực thi bằng code bất kể model muốn làm gì.
- **Permission rules:** `allow` / `ask` / `deny` (ưu tiên `deny > ask > allow`).
- **Lifecycle Hooks:** các điểm chặn tự động theo sự kiện — `SessionStart`, `UserPromptSubmit`, `PreToolUse` (chặn/validate/pin tham số), `PostToolUse` (trích artifact/audit), `PreCompact` (nén an toàn), `Stop` / `SubagentStop` (completion gate kiểm tra trước khi kết thúc).
- **HITL (Human-in-the-Loop):** bắt buộc người dùng xác nhận cho hành động không đảo ngược (ghi/xóa dữ liệu, thanh toán, gửi tin nhắn ra ngoài, deploy). Đảm bảo hooks & permissions áp dụng đồng nhất cho cả **subagent**.
- **Sandboxing:** giới hạn phạm vi filesystem và network khi agent được phép chạy lệnh/code.

### A07 · Subagents
- Là agent con có **system prompt, context (`messages`), tập tool và có thể cả model riêng**, được gọi để giải quyết một tác vụ con có giới hạn.
- **Bản chất cô lập context:** vì LLM API là *stateless*, mỗi subagent chạy với mảng `messages` độc lập trong RAM, làm xong chỉ trả **bản tóm tắt cô đọng + bằng chứng** về agent cha (không trả toàn bộ transcript hay rác trung gian).
- **Best practices:** mô tả hẹp, tool tối thiểu, format đầu ra rõ ràng, giới hạn độ sâu ủy quyền (tránh đệ quy), chỉ chạy song song các tác vụ con độc lập.

### A08 · Observability & Failure Modes
- **Structured Tracing:** mỗi lượt chạy có 1 `trace_id`; từng span ghi phiên bản prompt, model ID, tool/args, kích thước kết quả, latency, token, chi phí, `stop_reason` (đã ẩn secret).
- **Failure Taxonomy (Phân loại lỗi chuẩn):** vòng lặp không tiến triển (*loop/no-progress*), bịa tên tool/tham số, bịa dữ kiện, chọn nhầm tool, kết thúc sớm (*premature completion*), bị từ chối quyền, cạn ngân sách, tấn công injection.
- **Quy trình khép kín:** đọc transcript định kỳ → phân loại lỗi → **biến từng nhóm lỗi thực tế thành test case hồi quy (eval)**.

---

## 5. G5 · Multi-agent (`M01–M03`, `T13–T14`)

### Khi nào NÊN và KHÔNG NÊN dùng Multi-agent
- **Nên dùng khi:** các tác vụ con **tách biệt độc lập** chạy song song được, cần **cô lập context** tránh quá tải/nhiễu, hoặc cần **tách cứng phân quyền đọc/ghi** theo vai trò.
- **Không nên dùng khi:** tác vụ phụ thuộc chặt chẽ nhau theo từng bước, hoặc single-agent đủ đáp ứng (vì multi-agent nhân bội chi phí token, độ trễ và tải review).

### M01 · Agent Multiplexing (Chạy song song)
- Chạy `2–4` phiên độc lập trên các **context window** và **vùng làm việc tách biệt** (như git worktree/branch riêng, hoặc chỉ chạy song song các worker read-only để không ghi đè lẫn nhau).
- Tránh race condition trên trạng thái chia sẻ (dùng lock cho trace/log, gom cập nhật trạng thái tuần tự sau khi batch hoàn tất).

### M02 · Delegation Contracts (Hợp đồng giao việc)
Mỗi delegation brief gửi cho worker cần rõ:
1. Mục tiêu cụ thể (Objective).
2. Phạm vi được làm và ngoài phạm vi (Scope & Out-of-scope).
3. Dữ liệu đầu vào (Inputs).
4. Tập tool được phép (Allowed tools).
5. Định dạng đầu ra + yêu cầu bằng chứng (Output format & provenance).
6. Ngân sách & điều kiện dừng (Effort budget & stop condition).

### M03 · Result Reconciliation (Đối chiếu & Giải quyết xung đột)
- Luôn có **1 integration owner duy nhất** chịu trách nhiệm gộp kết quả.
- **Các dạng xung đột:** xung đột gộp văn bản (textual), xung đột hành vi dù cùng biên dịch được (semantic), và bất đồng sự thật/ràng buộc (factual/constraint).
- **Cách xử lý chuẩn (tách rõ 2 trường hợp):**
  1. **Ràng buộc chồng lấn (cả 2 đều đúng, 1 rộng – 1 hẹp):** chọn **ràng buộc chặt hơn** (lấy phần giao an toàn nhất).
  2. **Mâu thuẫn sự thật trực tiếp (2 nguồn đá nhau):** không tin theo giọng điệu tự tin của worker — giải quyết theo **thứ bậc nguồn sự thật** (*Live DB / Transactional tool / Test thực tế > Tài liệu cập nhật mới hơn > Bộ nhớ/tóm tắt cũ*). Nếu 2 nguồn ngang cấp vẫn mâu thuẫn không phân định được → **bộc lộ rõ mâu thuẫn** (*surface contradictions instead of merging them away*), không thực thi hành động ghi rủi ro và chuyển người quyết định.
- Chạy lại bài test chung sau khi tích hợp và ghi log lý do của mọi quyết định đối chiếu.

### Topologies phổ biến & MCP vs A2A (`T14`)
- **Topologies:** Single agent · Supervisor (1 lead + nhiều workers) · Hierarchical (nhiều tầng quản lý) · Handoffs (chuyển tiếp phiên giữa các agent).
- **MCP vs A2A:**
  - **MCP (Model Context Protocol):** chuẩn kết nối **Agent ↔ Tool / Dữ liệu / API** có schema xác định.
  - **A2A (Agent-to-Agent):** chuẩn giao tiếp tác vụ theo máy trạng thái giữa **nhiều Agent độc lập** thuộc các dịch vụ/tổ chức khác nhau.
  - Lưu ý bảo mật: đầu ra từ agent khác vẫn phải xem là **untrusted input**.

---

## 6. G6 · Orchestrator (`O01–O03`, `T11–T12`)

### O01 · 6 Pattern Điều Phối Kinh Điển (Anthropic Taxonomy)
1. **Prompt Chaining:** chuỗi bước tuần tự cố định, có kiểm tra đầu ra giữa các bước.
2. **Routing:** phân loại đầu vào vào các nhánh xử lý chuyên biệt đã biết trước (bắt buộc có nhánh fallback/escalate).
3. **Parallelization:** chạy đồng thời theo *Sectioning* (chia việc khác nhau) hoặc *Voting* (chạy lặp cùng việc lấy số đông).
4. **Orchestrator-Workers:** lead lập kế hoạch động cho các yêu cầu biến thiên, giao cho workers chạy cô lập rồi tổng hợp.
5. **Evaluator-Optimizer:** vòng lặp sinh bản nháp → chấm điểm theo rubric → sửa có giới hạn.
6. **Autonomous Agent:** vòng lặp tự do với tool trong giới hạn an toàn cho bài toán mở.

- **Effort scaling:** yêu cầu đơn giản → `0–1` worker; yêu cầu phức tạp → nhiều worker nhưng luôn có trần cứng fan-out và độ sâu (worker không gọi ngược về orchestrator).

### O02 · Retries, Budgets & Partial Failure (Hệ phân tán)
- Xem orchestrator như một **hệ thống phân tán**: thiết kế cho lỗi từng phần (*partial failure*), áp lực tải (*back-pressure*) và khả năng quan sát trước khi tối ưu độ thông minh.
- **Ngân sách đa chiều:** token · chi phí · thời gian (global + per-worker timeout) · số bước · mức độ song song (`max_concurrency`) · retry budget (`<= 10–20%` tổng số call).
- **Circuit Breaker:** `closed` (chạy bình thường) → `open` (ngắt nhanh khi worker lỗi liên tiếp) → `half-open` (thử dò lại).
- **Graceful Degradation (Suy giảm duyên dáng):** khi 1 worker trong batch song song lỗi/timeout nhưng các nhánh độc lập khác thành công (và không có bước ghi phụ thuộc chờ sau) → cô lập lỗi không làm sập cả batch, trả kết quả phần đã thành công kèm **thông báo tường minh phần tác vụ chưa hoàn tất** (không giấu lỗi, không bịa bù).

### O03 · Grounded Synthesis, Evaluator-Optimizer & Calibration (`T12`)
- **Grounded Synthesis:** bản tổng hợp chỉ được chứa các khẳng định có nguồn từ kết quả worker; giữ nguyên nhãn độ tin cậy thấp, không tự nâng mức chắc chắn.
- **Evaluator-Optimizer loop:**
  - Chấm theo **weighted rubric** với ngưỡng chấp nhận rõ ràng.
  - Giới hạn số vòng sửa (vd `2–3` vòng) và dừng nếu không cải thiện.
  - **Best-so-far selection:** luôn lưu và trả bản nháp có điểm cao nhất (`best_draft`), không ghi đè mù bằng bản nháp vòng cuối (vì sửa lỗi A đôi khi đẻ thêm lỗi B).
  - **Independent Evaluator:** tách biệt prompt, ngữ cảnh (hoặc model) của bộ chấm khỏi bộ sinh để tránh thiên kiến tự khen.
- **Calibration (Hiệu chỉnh bộ chấm):** đối chiếu bộ chấm tự động với tập mẫu có nhãn người đánh giá bằng **Agreement, Precision, Recall, F1 và Cohen's $\kappa$** để biết giới hạn của rule deterministic so với judge ngữ nghĩa.

---

## 7. G7 · Workflow (`W01–W04`, `T10`)

### W01 · Chaining & Routing (Quy trình tiền định)
- **Ưu tiên Workflow hơn Agent** bất cứ khi nào các bước nghiệp vụ đã biết trước: rẻ hơn, nhanh hơn, dễ kiểm thử và dự đoán hơn.
- **Programmatic Gate Checks:** kiểm tra hợp đồng input/output giữa mọi công đoạn — sai thì **fail fast**.
- **Safe Router:** bộ phân loại đi kèm **ngưỡng tin cậy (confidence threshold)** và luôn có nhánh **`unknown / escalate`** (không bao giờ đoán đại khi độ tin cậy thấp).

### W02 · Parallel & Evaluator Workflows
- **Sectioning vs Voting:** Sectioning tách khía cạnh khác nhau (vd review bảo mật // review hiệu năng); Voting lấy mẫu nhiều lần để tăng độ chắc chắn.
- **Fan-in strategies:** không nối chuỗi mù quáng — hợp nhất có chủ đích bằng **merge, rank, vote hoặc judge**.
- Cấp **timeout riêng cho từng nhánh** để 1 nhánh chậm không treo toàn bộ bước fan-in.

### W03 & W04 · Production Readiness (Đưa GenAI lên Production)
Một giải pháp GenAI sẵn sàng chạy thật phải có đầy đủ:
- **Eval suite** tự động (capability + regression) và **SLOs** (độ trễ, chi phí/tác vụ, độ sẵn sàng).
- **Model version pinning:** ghim chính xác phiên bản model, không dùng alias trôi nổi gây drift âm thầm.
- **Kill switch & Rollback:** công tắc ngắt khẩn cấp tức thời và kế hoạch quay lui khi có sự cố.
- **Monitoring, Drift alerts & Runbook:** theo dõi chất lượng/chi phí/lỗi theo thời gian, có quy trình xử lý sự cố và chủ sở hữu rõ ràng.
- **Infinite-loop guard & DLQ:** đồ thị không chu trình (DAG) hoặc mọi vòng lặp có bộ đếm; tác vụ lỗi vượt ngưỡng đẩy vào **Dead-Letter Queue (DLQ)** để xử lý thủ công/idempotent, tránh làm tắc hàng đợi.

---

## 8. G8 · Harness (`H01–H02`)

### H01 · Khái niệm & 8 Bộ phận của Harness
- **Harness** là lớp mã nguồn bao quanh LLM biến một lời gọi model đơn lẻ thành một hệ thống skill/agent hoạt động tin cậy (tương tự *test harness* bọc quanh hệ thống cần kiểm thử).
- **Phân công trách nhiệm:** **Model** quyết định *làm gì tiếp theo*; **Harness** quyết định *chạy như thế nào và có được phép chạy không*.
- **Phân biệt:** *Agent Harness* chạy tác vụ thật; *Evaluation Harness* chạy agent harness lặp đi lặp lại trên bộ test để chấm điểm.

| # | Thành phần Harness | Trách nhiệm |
| --- | --- | --- |
| 1 | **Loop controller** | Gọi model, đọc `stop_reason`, quyết định tiếp tục hay dừng |
| 2 | **Tool registry + executor** | Đăng ký tool, validate tham số, thực thi và trả kết quả thật |
| 3 | **Context manager** | Dựng `messages` mỗi lượt, cắt tỉa hoặc nén khi gần đầy |
| 4 | **Skill loader** | Hiển thị metadata; nạp `SKILL.md` và tài nguyên theo yêu cầu (3 tầng) |
| 5 | **Permissions + hooks** | Áp `allow`/`ask`/`deny` và các chốt kiểm tra tất định trước/sau hành động |
| 6 | **Limits** | Khóa trần số lượt, wall-clock, token, chi phí, chống lặp không tiến triển |
| 7 | **State + memory** | Lưu bền kế hoạch, tiến độ và tri thức ngoài cuộc hội thoại |
| 8 | **Tracer** | Ghi vết mọi bước chạy (kèm `trace_id`) để debug, audit và replay |

### H02 · Cách Skill vận hành trong Harness & Build vs Buy
- **Ranh giới an toàn đầu tiên:** nếu một hành động không có trong *tool registry* của harness, agent tuyệt đối không thể thực thi.
- **Chống phình context lúc khởi động:** chỉ quét metadata skill lúc startup; nạp toàn bộ body mọi skill ngay từ đầu là anti-pattern.
- **Debug skill không kích hoạt:** kiểm tra trace harness theo 3 nấc: *có được phát hiện (discovered) → có được chọn (chosen) → có được nạp (loaded)* không?
- **Build vs Buy (Tự viết vs Framework có sẵn):**
  - **Tự viết (Custom loop):** nhẹ, minh bạch, kiểm soát tuyệt đối gate/compaction/persistence/tracing khi hệ thống gọn và yêu cầu đặc thù.
  - **Framework/SDK sẵn (LangGraph, Agent SDK):** mạnh khi cần đồ thị phức tạp phân tán nhiều node, tạm dừng HITL dài ngày, hoặc cần OS sandbox dựng sẵn để chạy code/shell tự do.

---

## 9. G9 · RAG (`R01–R02`, `RAG-01..RAG-18`)

### Khái niệm & Hiểu lầm phổ biến (`RAG-01`, `RAG-02`)
- **RAG (Retrieval-Augmented Generation)** = **Retrieve** (truy xuất đoạn liên quan nhất) → **Augment** (bơm vào prompt) → **Generate** (sinh câu trả lời chỉ dựa trên các đoạn đó kèm **trích dẫn**, và **abstain** khi không có).
- **Hiểu lầm kinh điển:** *"RAG là nơi lưu PDF/tài liệu."* → Lưu trữ mới chỉ là **Corpus**; chỉ thành RAG khi mỗi câu hỏi truy xuất đúng chunk và trả lời bám nguồn.
- **Không đưa quy tắc bắt buộc vào RAG:** luật bảo mật, định dạng bắt buộc phải ở system prompt/code vì retrieval luôn có xác suất bỏ sót chunk.

### Pipeline Offline: Ingestion, Chunking, Embedding & Index (`RAG-03..RAG-08`)
1. **Ingestion & Parsing:** trích xuất văn bản/bảng/OCR → làm sạch rác → khử trùng lặp → giữ nguyên cấu trúc & metadata. *(Chất lượng retrieval bị chặn trần bởi chất lượng parsing.)*
2. **Chiến lược Chunking:**
   - **Fixed-size:** cắt đều theo số token + overlap (đơn giản nhưng dễ cắt ngang ý).
   - **Recursive:** tách theo thứ tự ưu tiên giảm dần (`###` → `\n\n` → `\n` → `. ` → `" "`) để giữ nguyên ranh giới tự nhiên.
   - **Structure-aware:** bám theo cấu trúc heading/mục của tài liệu.
   - **Semantic:** đo độ tương đồng giữa các câu liên tiếp và cắt tại điểm độ tương đồng tụt mạnh (chỗ chuyển ý).
   - **Kích thước & Overlap:** khởi điểm `~400` tokens, overlap `10–20%` **theo đơn vị câu/bullet hoàn chỉnh** (không cắt nửa câu); tinh chỉnh dựa trên `recall@k` của bộ eval, không đoán mò.
3. **Giữ liên kết mục cha & Small-to-Big (`RAG-16`):**
   - Cắt theo mục lớn (`##`) trước rồi mới chia nhỏ bên trong, nhờ đó mỗi chunk con đều mang **`parent_id`, `chunk_index`, `heading_path`** và metadata (`updated_date`, `source`).
   - **Small-to-Big (Parent-Document Retrieval):** tìm kiếm trên **chunk nhỏ** để khớp chính xác, nhưng lúc trả vào LLM thì tra `parent_id` (kèm dedupe) để đưa **nguyên mục cha hoặc các chunk liền kề** — tránh tình trạng LLM chỉ đọc nửa chừng.
   - **Contextual Retrieval:** gắn thêm câu tóm tắt bối cảnh/heading path lên đầu mỗi chunk trước khi index để tăng recall cho cả Vector lẫn BM25.
4. **Embeddings & Vector Index:**
   - Dùng 1 model embedding đã ghim phiên bản, chuẩn hóa vector, lưu kèm tên model & số chiều.
   - **Index:** `<100k` vector → **Flat** (exact); tới `~100M` → **HNSW** (mặc định); cực lớn → **FAISS** / lượng tử hóa (PQ/quantization).

### Pipeline Online: Filtering, Hybrid Search, RRF & Reranking (`RAG-09..RAG-15`)
1. **Pre-filtering (Bắt buộc cho bảo mật — `RAG-13`):** lọc tenant / ACL / ngôn ngữ / thời gian **TRƯỚC** khi tìm vector. *Post-filtering* (tìm trước rồi bỏ sau) dễ gây rỗng kết quả và **rò rỉ dữ liệu**.
2. **Hybrid Search (`RAG-10`):** kết hợp **Dense Vector** (hiểu ngữ nghĩa, đồng nghĩa, diễn đạt gián tiếp) + **Sparse / BM25** (khớp chính xác tên riêng, mã lỗi, thuật ngữ, con số).
3. **RRF (Reciprocal Rank Fusion):** gộp 2 danh sách xếp hạng theo **thứ hạng** thay vì cộng điểm thô khác thang đo:
   $$\text{RRF}(d) = \sum_{r} \frac{1}{k + \text{rank}_r(d)} \quad (\text{thường } k = 60)$$
4. **Reranking (`RAG-11`):** phân biệt rõ với RRF — **Cross-Encoder Reranker** đọc đồng thời cặp `[query + doc]` trên top `20–50` ứng viên để chấm điểm ngữ nghĩa chính xác hơn, sau đó mới giữ top `3–8` đưa vào LLM (dưới ngưỡng thì **abstain**).
5. **Query Transformation (`RAG-12`):** viết lại câu hỏi độc lập từ lịch sử chat, sinh nhiều biến thể truy vấn (multi-query) hoặc **HyDE** (embed câu trả lời giả định) rồi gộp RRF.
6. **Grounded Prompt (`RAG-14`, `RAG-15`, `PE-15`):**
   - Dán nhãn mỗi chunk (`id`, `title`, `source`, `date`); khử trùng lặp; đặt chunk quan trọng ở đầu/cuối để giảm *lost-in-the-middle*; đặt dữ liệu truy xuất trong turn `tool`/`user` (tách khỏi `system`); quy định rõ mẫu câu **abstain** khi không tìm thấy và ưu tiên tài liệu `date` mới hơn khi xung đột.

### Đánh giá RAG (`R02`) — Luôn tách riêng 2 nhóm chỉ số
| Nhóm chỉ số | Chỉ số tiêu biểu | Trả lời câu hỏi gì? |
| --- | --- | --- |
| **Retrieval metrics** | `recall@k`, `precision@k`, `MRR` | Hệ thống có **tìm ra đúng đoạn tài liệu** chứa đáp án không? |
| **Generation metrics** | `faithfulness` (groundedness), `answer relevance`, `citation accuracy`, `abstention rate` | Từ các đoạn đã tìm được, LLM có **trả lời đúng, không bịa, trích dẫn chuẩn và biết từ chối khi thiếu thông tin** không? |

### Mở rộng nâng cao (`PE-14`, `RAG-17`, `RAG-18`)
- **Long Context vs Retrieval:** Long context chỉ phù hợp tài liệu nhỏ, tĩnh; khi corpus lớn/hay đổi, cần kiểm soát chi phí lặp lại, độ trễ, *lost-in-the-middle* và bề mặt injection → dùng RAG.
- **Classic RAG vs Agentic RAG:**
  - *Classic RAG:* 1 lượt tìm cố định trong pipeline → nhanh, dễ đoán cho Q&A chuẩn.
  - *Agentic RAG:* agent tự chọn công cụ tìm (vector, BM25, SQL, web, graph), tự tinh chỉnh truy vấn cho câu hỏi đa ý định → bắt buộc có **Stop rule** (giới hạn số lần search).
- **Knowledge Graph & GraphRAG (`RAG-17`):**
  - Biểu diễn tri thức dạng `(Entity) ──[Relation]──> (Entity)`.
  - Mạnh hơn Vector RAG thuần ở **suy luận nhiều bước (multi-hop)** (*local search* đi theo lân cận) và **câu hỏi tổng quan toàn kho tài liệu** (*global search* qua gom cụm Leiden + tóm tắt cộng đồng), cũng như **Graph Memory** thay đổi theo thời gian.
  - Nhược điểm: chi phí trích xuất cao, khó ở bước **Entity Resolution** (gộp tên trùng); với dữ liệu bảng cấu trúc chặt chẽ, SQL + Tool vẫn nhanh, rẻ và chính xác hơn.
