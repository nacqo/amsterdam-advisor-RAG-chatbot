# Amsterdam Expat Advisor

A grounded chatbot that advises expats in Amsterdam on legal, housing, finance,
transport, and daily-life questions. Informational answers are retrieved from a
curated knowledge base (RAG); salary/tax/rent/budget arithmetic is done by
deterministic tools, not the LLM. Optional voice (Whisper speech-to-text + OpenAI
text-to-speech) and PDF/Markdown upload that re-indexes the knowledge base.

Providers: **OpenRouter** powers chat; **OpenAI** powers embeddings and voice
(OpenRouter has no embeddings or audio endpoints). Conversation memory persists in
**PostgreSQL** when configured, otherwise in process.

> ⚠️ **An OpenAI API key is required to run this project.** It is not optional: the
> knowledge base is embedded with OpenAI `text-embedding-3-small`, so `ingest.py` will
> not build the vector store and RAG search will not work without it. The same key also
> powers voice (Whisper + TTS). A separate **OpenRouter** key is required for chat.
> Put both in `backend/.env` (see [Environment variables](#environment-variables-backendenv-copy-from-envexample)).

Everything below is verified with live API calls: RAG retrieval (111 indexed chunks),
single- and multi-tool calls, cross-process Postgres memory, and a TTS→Whisper voice
round-trip. See "Verification" at the end.

---

# 1. Project Structure

Each file's description is its own module docstring / header comment, so code and
docs stay in sync.

```
amsterdam-advisor/
├── README.md                  This file.
├── data/                      Knowledge base (curated Markdown; drop a .pdf/.md here to ingest).
│   ├── legal_immigration_residence.md   IND highly-skilled-migrant permit: requirements, process, rights.
│   ├── legal_tenant_rights.md           Huurcommissie, deposit cap, rent points, disputes.
│   ├── finance_taxes_30_ruling.md       30% ruling overview + Dutch income-tax basics.
│   ├── finance_30_ruling_2025_update.md Expat Scheme 2025 (30%->27% in 2027), eligibility, duration.
│   ├── finance_health_insurance.md      Mandatory basisverzekering, 4-month rule, CAK fines, costs.
│   ├── finance_allowances_toeslagen.md  Zorg/huur/kinder toeslag: limits, DigiD/BSN, deadlines.
│   ├── finance_cost_of_living.md        Typical monthly costs for an Amsterdam expat.
│   ├── housing_market.md                Renting/buying, neighbourhoods, the housing crunch.
│   ├── daily_life_neighborhoods.md      Neighbourhood guide by lifestyle.
│   ├── daily_life_transport.md          Cycling, GVB/NS, OVpay, getting around.
│   ├── daily_life_newcomer_setup.md     First month: BSN, registration, bank, GP, licence.
│   └── KNOWLEDGE_BASE_STRUCTURE.md      KB index (skipped by ingest, not embedded).
│
├── backend/                   Python API, RAG, agent, tools, voice.
│   ├── config.py              "Central configuration. All env vars, keys, URLs, and model names live here."
│   ├── ingest.py              "Knowledge-base ingestion: PDF + Markdown -> clean -> chunk -> embed -> Chroma."
│   ├── retrieval.py           "Vector-store construction and retrieval helpers."
│   ├── tools.py               "Deterministic calculator tools for the Amsterdam advisor agent."
│   ├── agent.py               "The Amsterdam advisor agent: RAG grounding + calculator tools + memory."
│   ├── memory.py              "Conversation-memory checkpointer factory."
│   ├── transcription.py       "Voice support: Whisper speech-to-text and OpenAI text-to-speech."
│   ├── api.py                 "FastAPI surface for the Amsterdam advisor."
│   ├── requirements.txt       Pinned Python dependencies.
│   ├── .env.example           Template for required keys / settings.
│   └── tests/                 Offline unit tests (no API key needed).
│       ├── test_tools.py      Calculator math: net salary, rent affordability, budget.
│       └── test_units.py      Ingestion cleaning, config validation, agent helpers, tool output.
│
└── frontend/                  Next.js chat UI (text + voice + file upload).
    ├── lib/api.ts             "Single client for the backend. Calls the FastAPI server directly (CORS enabled)."
    ├── pages/index.tsx        Main chat page: multi-chat history (localStorage), input, voice, upload, sources dropdown.
    ├── pages/_app.tsx         Next.js app shell: loads global Tailwind styles.
    ├── components/ChatMessage.tsx   Renders a single chat bubble with timestamp.
    ├── components/ToolBadge.tsx     Badge naming which calculator tool the agent used.
    ├── tailwind.config.js     Theme: subtle Dutch palette (oranje accent, flag red/blue) + Lexend font.
    └── styles/globals.css     Tailwind base styles + Dutch tricolour accent strip.
```

**Data flow:** UI → `POST /chat` → `agent.py` retrieves KB context (`retrieval.py`)
into the system prompt, runs the LangGraph agent with the three tools (`tools.py`),
persists the turn via the checkpointer (`memory.py`), and returns the answer plus
sources and the tools it called.

---

# 2. Requirements & Dependencies (run it yourself)

## Prerequisites

| Need | Why | Notes |
|------|-----|-------|
| Python 3.9+ | backend | This machine uses `/usr/bin/python3` (3.9) because Homebrew's Python has a broken `pyexpat`. Any clean 3.10+ works elsewhere. |
| Node.js 18+ | frontend | Verified on Node 22. |
| OpenRouter API key | chat | openrouter.ai → Keys. Needs a small credit balance. |
| OpenAI API key | embeddings + voice | platform.openai.com → API keys, with billing enabled. Required to build the vector DB and for voice. |
| PostgreSQL 16 (optional) | persistent memory | `brew install postgresql@16`. Without it, memory is in-process. |

## Backend dependencies (`backend/requirements.txt`)

Install with `pip install -r backend/requirements.txt`. Pinned, verified versions:

```
langchain==0.3.30                      # core framework
langchain-openai==0.3.35               # chat + embedding clients
langchain-community==0.3.31
langchain-chroma==0.2.6                # Chroma vector store integration
langgraph==0.6.11                      # agent runtime + checkpointers
chromadb==1.5.9                        # local vector database
openai==2.41.0                         # Whisper STT + TTS
fastapi==0.114.2                       # HTTP API
uvicorn[standard]==0.39.0              # ASGI server
python-multipart==0.0.20               # file/audio uploads
pydantic==2.13.4                       # models + validation
pydantic-settings==2.11.0              # env-driven config
python-dotenv==1.2.1                   # .env loading
tenacity==9.1.2                        # retry/backoff on API calls
pypdf==6.13.1                          # PDF text extraction
pytest==8.4.2                          # tests
langgraph-checkpoint-postgres==2.0.25  # persistent memory (optional)
psycopg[binary]==3.2.13                # Postgres driver (optional)
psycopg-pool==3.2.8                    # Postgres connection pool (optional)
```

## Frontend dependencies (`frontend/package.json`)

Install with `npm install`. Runtime: `next@14`, `react@18`, `react-dom@18`.
Dev: `typescript@5`, `tailwindcss@3`, `postcss`, `autoprefixer`, `@types/*`.

## Environment variables (`backend/.env`, copy from `.env.example`)

```bash
OPENROUTER_API_KEY=sk-or-v1-...        # required: chat
OPENAI_API_KEY=sk-...                  # required for RAG + voice (embeddings, Whisper, TTS)
DATABASE_URL=postgresql://USER@localhost:5432/amsterdam_advisor   # optional: persistent memory
# Optional overrides (see config.py for defaults): CHAT_MODEL, TEMPERATURE, RETRIEVAL_K, TTS_VOICE
```

Frontend env (`frontend/.env.local`, optional): `NEXT_PUBLIC_API_URL=http://localhost:8000`.

## Full setup, from zero

```bash
# 1. Backend
cd backend
/usr/bin/python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then paste your real keys into .env

# 2. (optional) PostgreSQL for persistent memory
brew install postgresql@16
brew services start postgresql@16
createdb amsterdam_advisor      # then set DATABASE_URL in .env

# 3. Build the vector database (needs OPENAI_API_KEY)
python ingest.py                # data/*.md + *.pdf -> Chroma (≈111 chunks)

# 4. Run the API
python api.py                   # http://localhost:8000

# 5. Frontend (separate terminal)
cd ../frontend
npm install
npm run dev                     # http://localhost:3000
```

## Tests

```bash
cd backend && source venv/bin/activate
python -m pytest tests/ -q      # 18 offline tests, no API key, no tokens
```

## API reference

| Method | Path        | Purpose                                   |
|--------|-------------|-------------------------------------------|
| GET    | /health     | liveness, KB chunk count, voice status    |
| POST   | /chat       | grounded answer + sources + tools_used    |
| POST   | /transcribe | audio file → text (Whisper)               |
| POST   | /speak      | text → MP3 (TTS)                           |
| POST   | /upload     | add PDF/MD to KB, optional re-index        |

---

## Verification (live, real calls)

- **Chat** via OpenRouter `openai/gpt-4o-mini`.
- **Tools**: agent chained `calculate_net_salary` → `calculate_rent_affordability`
  on one question; returned the tools' exact figures.
- **RAG**: 111 chunks indexed; queries retrieve the right source files and ground the
  answer.
- **Postgres memory**: a fact written in one process was recalled in a separate fresh
  process; a different `thread_id` correctly saw nothing.
- **Voice**: TTS → MP3 → Whisper transcribed it back correctly.
- **Offline**: 18 unit tests pass; FastAPI validation returns 422/503/400 as expected.

## Known limitations

- Tax math is a documented 2024 estimate (brackets + general/labour credits), not tax
  advice. Edge cases (AOW age, incomes past the ruling cap) are simplified.
- No auth / rate limiting yet — add before any public deployment.
- Re-indexing on `/upload` rebuilds the whole collection (fine at this KB size).
