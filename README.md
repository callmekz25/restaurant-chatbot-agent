# Restaurant Booking & Pre-Order Bot

Conversational Vietnamese restaurant assistant for policy Q&A, menu advice, table availability checks, cost/deposit estimation, reservation booking, lookup, and cancellation with full conversation execution traces.

For backend architecture, API endpoints, MCP permissions, and environment variables, see [apps/backend/README.md](apps/backend/README.md).

## Directory layout

```text
restaurant-api/
├── apps/
│   ├── backend/         # FastAPI API, SQLite WAL DB, multi-agent runtime (see README.md)
│   └── frontend/        # React 18 + Vite + TypeScript UI (rounded teal CSS, Quicksand, /c/:id routing)
├── agents/              # orchestrator, menu-advisor, reservation-advisor, restaurant-info-advisor
├── skills/              # dietary-menu-advisor, policy-grounding, reservation-guard
├── mcp_server/          # Local JSON-RPC 2.0 stdio MCP server (schemas.py, tools.py, server.py)
├── policy/              # restaurant-policy.md
├── instructions/        # system-prompt.md
├── templates/           # subagent-system-prompt.md, compact-prompt.md, repair-prompt.md
├── evals/               # Offline & live evaluation scripts, datasets and results
├── submissions/         # Checkpoint reports, logs & captures (T01–T03, S01–S07, P01–P03, A01–A08)
├── .mcp.json            # MCP client config for restaurant-mcp
└── .env.example
```

## Local setup

Requires **Python 3.10+** and **Node.js 18+**.

1. Copy `.env.example` to `.env` and fill in `LLM_API_KEY` (and optional `GEMINI_API_KEY`):

```bash
cp .env.example .env
```

2. Create the Python virtual environment and install backend dependencies (from `restaurant-api/`):

```bash
python3 -m venv .venv
.venv/bin/pip install -r apps/backend/requirements.txt
```

3. Start the backend API (SQLite initializes and seeds the 18 menu items from `menu.json` automatically via `INSERT OR IGNORE` on startup):

```bash
cd apps/backend
../../.venv/bin/uvicorn app.main:app --reload --port 8000
```

4. In another terminal, install and run the frontend:

```bash
cd apps/frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Active chats use `/c/:conversation_id` so reloading preserves the conversation and full multi-turn trace.

## Testing and evals

Run from `restaurant-api/`:

```bash
# Offline evaluations (no live LLM key required)
.venv/bin/python evals/tool_eval.py                # 20 cases: schemas, gate allow/ask/deny (create/cancel confirm), past-time guard, redaction, stdio MCP
.venv/bin/python evals/skill_eval.py               # SKILL.md spec, bounded loops & lifecycle checks (3/3 & 8/8)
.venv/bin/python evals/rag_eval.py                 # 10 cases: Policy BM25 & Menu Hybrid RRF retrieval (recall@k + abstain)
.venv/bin/python evals/test_prompt_injection.py    # 6 cases: prompt injection & isolation
.venv/bin/python evals/test_loop_limits.py         # 6 cases: turn, token, time & no-progress limits
.venv/bin/python evals/test_checkpoint_resume.py   # 4 cases: plan checkpoint, pause, resume & supersede
.venv/bin/python evals/test_runtime_modes.py       # 3 cases: tool belt read/write split & HITL confirm gate
.venv/bin/python evals/test_context_memory.py      # 4 cases: tool compaction, pruning, summary & decisions/preorders snapshot
.venv/bin/python evals/test_parallel_subagents.py       # 5 cases: parallel read-only subagents/tools, graceful degradation, concurrency cap, compact summary & retry
.venv/bin/python evals/test_long_term_memory.py        # 6 cases: user_memories scoping, upsert & credential block
.venv/bin/python evals/test_reconciliation_and_eval.py # 5 offline cases: constraint reconciliation (M03), rubric evaluator (O03), best-draft & separate judge (AG 12)
.venv/bin/python evals/calibrate_evaluator.py --export # AG 12: calibrate 6-point rubric against 35 reviewed ratings
.venv/bin/python evals/multi_trial_eval.py --mode offline --k 3

# Live evaluations (uses configured .env LLM credentials)
.venv/bin/python evals/tool_selection_eval.py
.venv/bin/python evals/run_eval.py
.venv/bin/python evals/multi_trial_eval.py --mode online --k 3
.venv/bin/python evals/test_reconciliation_and_eval.py --online
.venv/bin/python evals/multi_vs_single_eval.py --export

# Frontend type-check and production build
cd apps/frontend && npm run build

# Smoke-test the local MCP server over stdio directly
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}\n' \
  | PYTHONPATH=./apps/backend:. .venv/bin/python ./mcp_server/server.py
```

## Submissions & checkpoints

- Tools & MCP (T01–T03): [submissions/t01-t03-mcp.md](submissions/t01-t03-mcp.md) and [submissions/t01-mcp-gate-logs.json](submissions/t01-mcp-gate-logs.json)
- RAG Retrieval & Groundedness (R01–R02): [submissions/rag-evaluation.md](submissions/rag-evaluation.md) · [evals/rag-eval-results.json](evals/rag-eval-results.json)
- Skills (S01–S07): [submissions/s01-s07-skills.md](submissions/s01-s07-skills.md)
- Prompting (P01–P03): [submissions/](submissions/)
- Agent Loop & Limits: [submissions/agent-loop.md](submissions/agent-loop.md) · [submissions/loop-limit-logs.json](submissions/loop-limit-logs.json)
- Planning & State: [submissions/planning-state.md](submissions/planning-state.md) · [submissions/resume-logs.json](submissions/resume-logs.json)
- Agent Evaluation: [submissions/agent-evaluation.md](submissions/agent-evaluation.md) · [submissions/multi-trial-online-full.json](submissions/multi-trial-online-full.json)
- Runtime & Tool Belt: [submissions/runtime-toolbelt.md](submissions/runtime-toolbelt.md) · [submissions/runtime-mode-logs.json](submissions/runtime-mode-logs.json)
- Context & Memory: [submissions/context-memory.md](submissions/context-memory.md) · [submissions/context-token-logs.json](submissions/context-token-logs.json) · [submissions/decisions-snapshot.json](submissions/decisions-snapshot.json)
- Long-Term Memory (AG 08): [submissions/long-term-memory.md](submissions/long-term-memory.md) · [submissions/memory-logs.json](submissions/memory-logs.json) · [submissions/long-term-memory-demo.png](submissions/long-term-memory-demo.png)
- Guardrails & HITL: [submissions/guardrails.md](submissions/guardrails.md)
- Subagents & Parallel Execution: [submissions/subagents.md](submissions/subagents.md) · [submissions/subagent-logs.json](submissions/subagent-logs.json) · [submissions/multi-vs-single-logs.json](submissions/multi-vs-single-logs.json)
- Reconciliation & Runtime Evaluator (M03, O03): [submissions/reconciliation-and-evaluator.md](submissions/reconciliation-and-evaluator.md) · [submissions/reconciliation-eval-logs.json](submissions/reconciliation-eval-logs.json) · [submissions/reconciliation-online-logs.json](submissions/reconciliation-online-logs.json)
- Observability & Failure Modes: [submissions/observability-failures.md](submissions/observability-failures.md) · [submissions/failure-taxonomy.json](submissions/failure-taxonomy.json)
