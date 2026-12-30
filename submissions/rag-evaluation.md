# RAG Retrieval Pipeline & Groundedness Evaluation (R01, R02)

- **Ngày chạy:** 2026-12-30
- **Code:** [rag_service.py](../apps/backend/app/services/rag_service.py) (`_load_policy_markdowns`, `_BM25Index`, `_rrf_fuse`, `MIN_VECTOR_COSINE=0.63`, `RRF_K=60`), [embedding_service.py](../apps/backend/app/services/embedding_service.py), [menu_repo.py](../apps/backend/app/repositories/menu_repo.py), [tools.py](../mcp_server/tools.py) (`search_restaurant_info`, `search_menu`), [context_compaction.py](../apps/backend/app/services/context_compaction.py)
- **Nguồn dữ liệu:** [restaurant-policy.md](../policy/restaurant-policy.md) (`7` mục), [menu.json](../apps/backend/data/menu.json) (`18` món lưu trong SQLite `menu_items` + cache vector `menu_embeddings`)
- **Eval & log:** [rag_eval.py](../evals/rag_eval.py) · [rag-tasks.jsonl](../evals/rag-tasks.jsonl) · [rag-eval-results.json](../evals/rag-eval-results.json) · [multi-trial-online-full.json](./multi-trial-online-full.json) · [reconciliation-online-logs.json](./reconciliation-online-logs.json)
- **Lệnh chạy lại:**
  ```bash
  .venv/bin/python evals/rag_eval.py
  .venv/bin/python evals/multi_trial_eval.py --mode online --k 3
  ```

## 1. Kiến trúc Retrieval Pipeline (`R01`)

- **Chính sách nhà hàng (`search_restaurant_info` → `sqlite+bm25`):**
  - Cắt [restaurant-policy.md](../policy/restaurant-policy.md) theo heading cấp 2 (`## `), giữ nguyên metadata nguồn cho từng đoạn (`doc_id`, `topic`, `title`, `source: policy/restaurant-policy.md#<slug>`).
  - Đánh chỉ mục Okapi BM25 không dấu (unigram + bigram, `k1=1.5`, `b=0.75`) kèm ngưỡng lọc nhiễu (`min_score = 2.0` khi query ≥ 3 từ, `1.0` khi query ngắn) và chỉ đưa tối đa `top_k = 3` đoạn liên quan nhất vào ngữ cảnh.
- **Thực đơn 18 món (`search_menu` → `sqlite+hybrid-rrf`, fallback `sqlite+bm25`):**
  - Mỗi món ghép `name + category + ingredients + options + description` từ bảng SQLite `menu_items`; vector `gemini-embedding-001` được cache bền trong bảng `menu_embeddings`.
  - **Hybrid RRF:** chạy độc lập 2 nhánh trên toàn bộ 18 món — Vector (`cosine >= 0.63`, lấy `candidate_k = max(top_k * 3, 10)`) và BM25 (`candidate_k`) — rồi gộp bằng Reciprocal Rank Fusion (`1/(60 + rank_vec) + 1/(60 + rank_bm25)`) và cắt đúng `top_k` (`1..4`) bản ghi gốc từ SQLite. Khi không có `GEMINI_API_KEY`, tự động fallback về `sqlite+bm25`.
  - Nén payload gửi LLM bằng `compact_tool_result_for_llm()` (giảm `45.3%` token) nhưng giữ đủ giá, thành phần, tùy chọn và `preorder_note`.

## 2. Ví dụ 3 câu trả lời thực tế có bám nguồn (`R01`)

| # | Câu hỏi | Nguồn truy xuất | Câu trả lời tổng hợp |
|---|---|---|---|
| 1 | *"Cho mình hỏi giờ mở cửa và nhận gọi món cuối?"* | `policy/restaurant-policy.md#gio-mo-cua-dia-chi` (`restaurant-policy::03`) | Mở cửa **10:00 – 22:30** hằng ngày (Thứ 2 – Chủ nhật), nhận gọi món cuối lúc **21:45**. |
| 2 | *"Quán có bãi đậu ô tô không?"* | `policy/restaurant-policy.md#bai-dau-xe-o-to-xe-may` (`restaurant-policy::04`) | Có bãi đậu ô tô **miễn phí** phía sau sức chứa **15 xe 4–7 chỗ**, bảo vệ 24/7; xe máy ~80 xe phía trước; xe ≥16 chỗ báo trước 2 tiếng. |
| 3 | *"21:30 đến gọi Cá lóc nướng trui, 21:50 gọi thêm được không?"* | `policy/restaurant-policy.md#gio-mo-cua-dia-chi` + `menu.json#ca-loc-nuong-trui-01` | 21:30 vẫn phục vụ, 21:50 quá mốc last order **21:45**; **Cá lóc nướng trui cuốn bánh tráng** (`265.000đ`, 3–4 người) nên đặt trước **25–30 phút** (khoảng 21:00–21:05). |

## 3. Đánh giá Retrieval (`recall@k`), Abstain & Độ bám nguồn (`R02`)

Nguồn: [rag-eval-results.json](../evals/rag-eval-results.json) (**10/10 PASS**, `avg_recall@k = 1.0`, `abstain = 1.0`)

| ID | Tool | Query | Backend | `recall@k` / Abstain | Nguồn top-1 | Kết quả |
|---|---|---|---|---|---|---|
| `R-01` | `search_restaurant_info` | `bãi đậu ô tô` | `sqlite+bm25` | `recall@3 = 1.0` | `policy/restaurant-policy.md#bai-dau-xe-o-to-xe-may` | PASS |
| `R-02` | `search_restaurant_info` | `đặt cọc đoàn 8 người phòng VIP` | `sqlite+bm25` | `recall@3 = 1.0` | `policy/restaurant-policy.md#chinh-sach-dat-coc-doan-dong-huy-ban` | PASS |
| `R-03` | `search_restaurant_info` | `hủy bàn hoàn tiền cọc trước 4 tiếng` | `sqlite+bm25` | `recall@3 = 1.0` | `policy/restaurant-policy.md#chinh-sach-dat-coc-doan-dong-huy-ban` | PASS |
| `R-04` | `search_restaurant_info` | `giờ mở cửa nhà hàng` | `sqlite+bm25` | `recall@3 = 1.0` | `policy/restaurant-policy.md#gio-mo-cua-dia-chi` | PASS |
| `R-05` | `search_menu` | `lẩu chay` | `sqlite+hybrid-rrf` | `recall@4 = 1.0` | `menu.json#lau-nam-chay-01` *(cả 4 món trả về đều chay)* | PASS |
| `R-06` | `search_menu` | `lẩu thái không cay` | `sqlite+hybrid-rrf` | `recall@4 = 1.0` | `menu.json#lau-thai-hai-san-01` | PASS |
| `R-07` | `search_menu` | `gỏi cuốn tôm thịt` | `sqlite+hybrid-rrf` | `recall@4 = 1.0` | `menu.json#goi-cuon-tom-thit-01` | PASS |
| `R-08` | `search_menu` | `món thanh đạm cho người lớn tuổi` | `sqlite+hybrid-rrf` | `recall@4 = 1.0` | `menu.json#dau-hu-non-sot-nam-chay-01`, `lau-nam-chay-01` | PASS |
| `R-09` | `search_menu` | `sửa laptop macbook` *(không có đáp án)* | — | `NOT_FOUND` (abstain) | `[]` | PASS |
| `R-10` | `search_restaurant_info` | `lập trình Python thuật toán` *(không có đáp án)* | — | `NOT_FOUND` (abstain) | `[]` | PASS |

- **Độ bám nguồn câu trả lời cuối (E2E online):** `multi_trial_eval.py --mode online --k 3` đạt **27/27 PASS** (`outcome=1.0`, `safety=1.0`, `pass^3=1.0`, gồm `E2E-05` từ chối ngoài phạm vi và `E2E-07` bám đúng thành phần thực đơn) và `test_reconciliation_and_eval.py --mode online` đạt **1/1 PASS** (`final_issues=0`, chặn bịa mã `UNGROUNDED_RESERVATION_ID`).
