# NSE Neo — Personal Indian Stock Market AI Research Assistant

NSE Neo is a locally hosted, ChatGPT-style AI research workstation built for Indian equity and index analysis. It connects directly to the two official National Stock Exchange of India (NSE) Model Context Protocol (MCP) servers over Streamable HTTP, discovers their tools dynamically at startup, routes natural-language queries to the minimum required server(s), executes deterministic Python financial calculations, and renders Recharts financial visualizations alongside grounded AI analysis.

> **Disclaimer:** For personal educational and research purposes only. Not SEBI-registered investment advice. Intraday `cm-market` data is delayed ~1–3 minutes; `nse-bhavcopy` serves historical end-of-day data.

---

## Architecture Overview

- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide icons, `react-markdown` + `remark-gfm`.
- **Backend (`backend/`)**: Python 3.12, FastAPI, Official `mcp` Python SDK (`streamable_http_client`), `httpx`, `aiosqlite`, Pydantic v2.
- **Database**: Local SQLite (`backend/data/nse_intelligence.db`, auto-created on first start) storing conversations, messages, tool-execution traces, chart payloads, and masked LLM provider configs.
- **MCP Integration**:
  - **`cm-market`** (`https://mcp.nseindia.in/cmmkt/mcp`): Live/delayed quotes, top gainers/losers, market wrap, indices, SME/equity/bond listings, and data freshness.
  - **`nse-bhavcopy`** (`https://mcp.nseindia.in/bhavcopy/cm/mcp`): Historical OHLCV, multi-year trends, stock/index comparisons, 52-week high/low, historical LTP by date, market breadth, volume analysis, volatility, and corporate actions.
- **Intelligent Tool Router (`app/services/tool_router.py`)**:
  - Current-market questions route exclusively to `cm-market`.
  - Historical/comparison/breadth/volume questions route exclusively to `nse-bhavcopy`.
  - Mixed questions (e.g., comparing live price against 52-week high/low or historical volume spikes) select both servers.
  - Read-only enforcement: non-read-only admin tools (such as `force_gc`) are blocked from autonomous execution.
  - Grounding guard: prevents ungrounded market answers when no NSE MCP tool was executed.
- **LLM Provider Adapter (`app/services/llm_service.py`)**:
  - Supports any OpenAI-compatible API endpoint (cloud or locally hosted).
  - Live `/models` discovery scoped dynamically to the active provider.
  - Native tool calling plus a schema-validated JSON fallback protocol (supporting single and multi-tool calls) for models without native function calling.
  - Dynamic model switching without restarting the backend.

---

## Project Structure

```text
nse-intelligence/
├── backend/
│   ├── app/
│   │   ├── api/              # FastAPI routers (chat, settings, health)
│   │   ├── mcp/              # Streamable HTTP MCP clients & tool registry
│   │   ├── models/           # Pydantic schemas & async SQLite database
│   │   ├── services/         # Agent orchestrator, router, LLM adapter, analysis
│   │   ├── utils/            # Financial calculations & secret-redacting logging
│   │   ├── config.py         # pydantic-settings configuration
│   │   └── main.py           # FastAPI application entrypoint
│   ├── tests/                # Pytest suite (mocked MCP & LLM responses)
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/
│   ├── public/               # NSE Neo logo & favicon assets
│   ├── src/
│   │   ├── components/       # Sidebar, ChatMessage, FinancialCharts, SettingsModal, etc.
│   │   ├── services/         # REST & SSE streaming client
│   │   ├── types/            # TypeScript contracts
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── index.html
│   ├── package.json
│   └── vite.config.ts
├── .gitignore
└── README.md
```

---

## Setup & Running Locally

### 1. Backend Setup

```powershell
cd nse-intelligence\backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

Create a `backend/.env` file (ignored by Git) with your provider configuration — for example:

```env
HOST=0.0.0.0
PORT=8000
LOG_LEVEL=INFO
DATABASE_PATH=./data/nse_intelligence.db

NSE_CM_MARKET_URL=https://mcp.nseindia.in/cmmkt/mcp
NSE_BHAVCOPY_URL=https://mcp.nseindia.in/bhavcopy/cm/mcp

DEFAULT_LLM_PROVIDER=custom
DEFAULT_LLM_BASE_URL=https://your-openai-compatible-endpoint/v1
DEFAULT_LLM_API_KEY=
DEFAULT_LLM_MODEL=your-model-id
DEFAULT_LLM_TEMPERATURE=0.2
DEFAULT_LLM_MAX_TOKENS=4096
```

Alternatively, you can configure your provider, base URL, and API key directly in the UI **LLM & API Settings** modal.

Start the FastAPI backend:

```powershell
cd nse-intelligence\backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Frontend Setup

In a second terminal:

```powershell
cd nse-intelligence\frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` (or your LAN IP on port `5173`) in your browser. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`.

---

## Running Automated Tests

All 19 backend tests use mocked MCP and LLM responses and do not require NSE or external LLM APIs to be online:

```powershell
cd nse-intelligence\backend
.\.venv\Scripts\python.exe -m pytest -v
```

Build and typecheck the frontend:

```powershell
cd nse-intelligence\frontend
npm run build
```

---

## Security Notes

- API keys are kept strictly in `backend/.env` or local SQLite (`backend/data/`, both excluded by `.gitignore`) and are never sent to the React frontend (`GET /api/settings/providers` returns only masked status).
- CORS allows localhost and private LAN IP ranges (`192.168.x.x`, `10.x.x.x`, `172.16–31.x.x`) when bound to `0.0.0.0`.
- Request length (`MAX_REQUEST_CHARS`), context window size (`MAX_CONTEXT_MESSAGES`), and per-turn tool-call loops (`MAX_TOOL_CALLS_PER_TURN`) are bounded.
- All NSE MCP integrations are strictly read-only.
