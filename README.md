# Restaurant Booking & Pre-Order Bot

Conversational Vietnamese restaurant assistant for policy Q&A, menu and allergy advice, table availability checks, cost/deposit estimation, reservation booking, lookup, and cancellation with full conversation execution traces.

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
├── submissions/         # Checkpoint reports, logs & captures (T01–T03, S01–S07, P01–P03)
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

3. Start the backend API (SQLite initializes and seeds `menu.json` automatically on startup):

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
.venv/bin/python evals/tool_eval.py            # 15 cases: schemas, gate allow/ask/deny, secret redaction, stdio MCP
.venv/bin/python evals/skill_eval.py           # SKILL.md spec, bounded loops & lifecycle checks
.venv/bin/python evals/rag_eval.py             # Policy & menu retrieval evaluation
.venv/bin/python evals/test_prompt_injection.py

# Live evaluations (uses configured .env LLM credentials)
.venv/bin/python evals/tool_selection_eval.py
.venv/bin/python evals/run_eval.py

# Frontend type-check and production build
cd apps/frontend && npm run build

# Smoke-test the local MCP server over stdio directly
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}\n' \
  | PYTHONPATH=./apps/backend:. .venv/bin/python ./mcp_server/server.py
```

## Submissions & checkpoints

- Tools & MCP (T01–T03): [submissions/t01-t03-mcp.md](submissions/t01-t03-mcp.md) and [submissions/t01-mcp-gate-logs.json](submissions/t01-mcp-gate-logs.json)
- Skills (S01–S07): [submissions/s01-s07-skills.md](submissions/s01-s07-skills.md)
- Prompting (P01–P03): [submissions/](submissions/)
