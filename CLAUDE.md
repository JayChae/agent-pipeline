# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# agent-system

A web-based node editor and agent workflow execution/monitoring system: users visually assemble AI agents (drag & drop), connect them into a graph, run it, and watch nodes light up live.

Two halves:
- `backend/` — FastAPI + Pydantic AI + SQLModel/SQLite. Validates and executes graphs; exposes status via polling.
- `frontend/` — React 19 + React Flow v12 + Vite + Tailwind v4 + shadcn/ui. The editor + run-monitor UI.

The clean, current design blueprint lives in [`_architecture/`](_architecture/) — **start there**: [전체/overview](_architecture/index.md) · [backend](_architecture/backend.md) · [frontend](_architecture/frontend.md). It describes the system as it is today (current design only — no roadmap or version history) and is the source of truth for the current design.

The code is also heavily commented in Korean, and some comments cite section numbers (`§7`, `§13`, …) from the older `_docs/Architecture.md` (a mixed design + progress + history doc). Read it when a comment references a specific section number, but treat `_architecture/` as the authoritative description of how things are shaped now.

## Commands

### Backend (run from `backend/`)
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"          # ".[dev]" pulls in pytest + httpx for tests
cp .env.example .env             # then fill ANTHROPIC_API_KEY / OPENAI_API_KEY
uvicorn app.main:app --reload    # http://localhost:8000/docs

pytest                                       # all tests
pytest tests/test_executor.py                # one file
pytest tests/test_executor.py::test_execute_end_to_end_in_memory_emit   # one test
python -m app.run_cli test       # end-to-end demo with no API key (forces TestModel)
python -m app.run_cli            # same demo, real model if OPENAI_API_KEY is set
```
Tests need **no API key**: they inject `TestModel` via `execute(..., model_override=...)`.

### Frontend (run from `frontend/`)
```bash
pnpm install
pnpm dev        # http://localhost:5173
pnpm build      # tsc -b && vite build  (type-check is part of the build)
pnpm lint       # eslint
```
No frontend test runner is configured.

## Architecture

### Execution pipeline (the spine)
`graph` (React Flow `{nodes, edges, viewport}` JSON) → `validate_graph` → `topo_sort` → run node-by-node → `emit` one `LogEvent` row per state change → frontend polls and reconstructs node state.

**Key seam: `executor.execute()` does not know about the DB.** It takes an injected `emit(node_id, event, data)` async callback. This is what lets the *same* executor be reused by the FastAPI background task (`runs.py` via `runlog.make_emit`, which writes rows) and by the CLI (`run_cli.py`, which prints to console). Never make the executor import the DB.

Backend modules and their big-picture role:
- [graph.py](backend/app/graph.py) — pure functions only (`validate_graph`, `topo_sort`, `gather_upstream_outputs`, `build_deps`). No DB, no async. Easy to test; executor just composes these.
- [executor.py](backend/app/executor.py) — `execute()` walks topo order; `run_node()` dispatches by node type. On any node failure it attaches `partial_outputs`/`failed_node` to the exception and re-raises (caller finalizes the Run).
- [agent_factory.py](backend/app/agent_factory.py) — `build_agent(node.data)` → a pydantic-ai `Agent`. Principle: **role = prompt, data = deps** (`NodeDeps` carries input text + upstream outputs; a `@system_prompt` injects them). Output is **always plain text (`str`)** — structured output was removed (simplification v3).
- [metrics.py](backend/app/metrics.py) — pure: extracts tokens/cost/duration/attempts and `tool_calls` from a run result. Kept separate so the DB-free executor path never touches DB code.
- [runlog.py](backend/app/runlog.py) — `make_emit(run_id)`: one `LogEvent` row per emit, short DB session per write, accumulates `total_tokens`/`total_cost` onto the Run on `done` events.
- [runs.py](backend/app/runs.py) — `/api/runs`: `start` (creates Run, launches background task with a timeout cost-safety-pin), polling `GET /{id}?since=cursor` (returns only nodes changed since the cursor — a *delta*), `cancel` (idempotent). Background tasks are held in a module-level dict so GC doesn't drop them and cancel can find them.
- [pipelines.py](backend/app/pipelines.py) — `/api/pipelines` CRUD. Saving does **not** validate the graph (drafts allowed); delete is **soft** (`deleted_at`) so a Run's FK to its pipeline survives.
- [main.py](backend/app/main.py) — app/CORS/router wiring + lifespan: `init_db()` then **reap orphan runs** (any `running` Run at boot is from a dead process → marked `error`).

### Node model
Three node types: `input` (exactly 1), `agent` (0+, **labels must be unique**), `output` (exactly 1).
- **Input** does no LLM call — it only contributes the run's free-text input via deps (its output is `None`, excluded from upstream gathering).
- **Output** aggregates its upstream agents' outputs into `{label: text}` → that dict is the Run's `final_result`.
- An **Agent**'s behavior is set entirely by its prompt, not a subtype. Its output is always a `str`.
- Run input is a single free-text blob under the agreed key `RUNTIME_INPUT_KEY = "input"` — there is no input schema/validation (simplification v3).

`validate_graph` enforces the counts, unique agent labels (duplicates would silently overwrite fan-in outputs), required `model`, valid tool ids, and that every edge points at a real node.

### Polling, not SSE
Frontend polls `GET /api/runs/{id}?since=cursor` ~every second; the backend returns only nodes changed since `cursor`. [useRunPolling.ts](frontend/src/lib/useRunPolling.ts) is the **only** `useEffect`/`setInterval` in the frontend. It accumulates deltas into a full `run.nodes` and stops on `done`/`error`.

### Cross-cutting contracts (two-sided — change both ends together)
A mismatch here fails **silently**, not loudly:
- `MODEL_OPTIONS` ([constants.ts](frontend/src/lib/constants.ts)) ↔ model strings `build_agent` accepts. Bare `"openai:"` is rejected — use `"openai-chat:"` / `"anthropic:"`.
- `TOOL_OPTIONS` ids (constants.ts) ↔ `TOOL_REGISTRY` keys ([tools.py](backend/app/tools.py)). Mismatch → the tool is silently dropped from the agent.
- `RUNTIME_INPUT_KEY` (constants.ts) ↔ `graph.py`. Mismatch → the run executes with empty input, silently.
- `NodeState` ([schemas.py](backend/app/schemas.py)) uses `extra="ignore"`: any `LogEvent.data` key **not declared there is silently dropped** from the polling response. When you emit a new field, add it to `NodeState` too.

### Frontend conventions
- Data is loaded via React Router **loaders/actions** ([routeData.ts](frontend/src/lib/routeData.ts)), not `useEffect`. [api.ts](frontend/src/lib/api.ts) is the **single** network layer (the only place axios is used).
- [EditorPage.tsx](frontend/src/pages/EditorPage.tsx) owns `nodes`/`edges` state under a single `<ReactFlowProvider>`. `nodeTypes` must stay a module-scope const (creating it in render causes infinite re-render).
- Run "glow" merges `status`/`output` into node data via **functional `setNodes`** (not `updateNodeData`) so the live update doesn't mark the graph dirty.

### Storage
SQLite `dev.db`, path fixed relative to [db.py](backend/app/db.py) so it's the same DB regardless of CWD. WAL + `busy_timeout` + FK enforcement are set per-connection. Single-process MVP. `graph`, `inputs`, `final_result`, and `LogEvent.data` are JSON columns. `create_all` only creates missing tables — there is no column migration tooling yet.

## References

Always check the official documentation before developing!

- Pydantic AI: https://ai.pydantic.dev/ (Agent, `run_stream_events`, `StructuredDict`, `Tool.from_schema`, `output_validator`, deps)
- React Flow v12: https://reactflow.dev/ (custom nodes, drag&drop, `updateNodeData`, `toObject`)
- FastAPI SSE: `StreamingResponse(media_type="text/event-stream")`, `sse-starlette`
- SQLModel: https://sqlmodel.tiangolo.com/ (JSON 컬럼 = `Field(sa_column=Column(JSON))`)
- shadcn ui: (https://ui.shadcn.com/docs/components/)
