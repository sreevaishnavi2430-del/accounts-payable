# Ledgerline AP Agent

An Accounts Payable assistant for a small Indian company, built for HackwithHyderabad 4.0. It helps one AP clerk review vendor invoices, explains its checks, and learns from the clerk's decisions through Hindsight memory.

## The problem

At month end, a clerk may have hundreds of invoices to review. Matching each invoice to its purchase order, checking GSTINs and amounts, catching duplicates, and confirming payment terms is repetitive and makes vendor-specific exceptions easy to miss.

## The solution

Ledgerline checks an invoice against SQLite facts and recommends `APPROVE`, `HOLD`, or `QUERY_VENDOR`. When memory is enabled, it retrieves relevant vendor experience from Hindsight and uses it to interpret recurring exceptions. The clerk approves, rejects, or corrects the recommendation; that outcome becomes experience the agent can recall on a later invoice. The Memory ON/OFF control makes the difference visible.

The demo data is synthetic. Vendor names and GSTIN-like values are fictional and must not be used as real supplier records.

## Architecture

```mermaid
flowchart LR
    Clerk[AP clerk]
    UI[React + Vite]
    API[FastAPI]
    Rules[Deterministic checks]
    DB[(SQLite facts)]
    Agent[Invoice agent]
    Gemini[Gemini via call_llm]
    Hindsight[Hindsight Cloud experience]

    Clerk --> UI
    UI -->|REST| API
    API --> Agent
    Agent --> Rules
    Rules --> DB
    Agent -->|invoice + flags + recalled experience| Gemini
    Agent -->|recall by vendor| Hindsight
    API -->|save decision, status, clerk action| DB
    API -->|retain clerk outcome| Hindsight
```

SQLite is the source for vendors, POs, invoice details, payment status, and the operational decision record. Hindsight stores learned experience: recurring vendor quirks and the clerk's past resolutions. See [docs/memory_architecture.md](docs/memory_architecture.md) for the data flow and code references.

## Repository map

- `backend/db.py` — SQLAlchemy models and SQLite setup.
- `backend/rules.py` — deterministic PO, duplicate, GSTIN, amount, and payment-term checks.
- `backend/agent.py` — optional Hindsight recall, prompt construction, JSON validation, and fallback decisions.
- `backend/llm.py` — Gemini call behind `call_llm(prompt)`.
- `backend/memory.py` — Hindsight retain/recall adapter.
- `backend/main.py` — FastAPI routes and CORS for the Vite development server.
- `backend/seed.py` — load SQLite facts and vendor experience into Hindsight.
- `data/generate_seed.py` — deterministic synthetic invoice generator.
- `frontend/` — React + Vite AP clerk screen.

## Setup

Use Python 3.10 or newer and Node.js 20 or newer.

1. From the project root, create and activate a Python environment, then install backend packages:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and enter your Hindsight Cloud API URL/key and Gemini API key. Keep `.env` local; it is ignored by Git.

   ```powershell
   Copy-Item .env.example .env
   ```

   `GEMINI_MODEL` defaults to `gemini-3.1-flash-lite`. Change it in `.env` if your Gemini account uses a different available model.

3. Install the frontend packages:

   ```powershell
   cd frontend
   npm install
   cd ..
   ```

4. Generate the reproducible seed file and load the synthetic facts plus clerk experience:

   ```powershell
   python data/generate_seed.py
   python -m backend.seed
   ```

   Seeding creates 8 vendors and 166 invoices in `data/ap_agent.db` (150 settled historical interactions and 16 pending month-end invoices), and retains one replaceable experience document per vendor in Hindsight. The Hindsight credentials must be valid before running the seed command. To reset SQLite back to a clean demo state at any time, run `python -m backend.reset_demo` (add `--with-hindsight` to re-retain the baseline vendor documents).

## Run the app

Start the backend in one terminal from the project root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

Start Vite in a second terminal:

```powershell
cd frontend
npm run dev
```

Open the local URL printed by Vite (usually `http://localhost:5173`). The frontend API base defaults to `http://127.0.0.1:8000`; override it by setting `VITE_API_BASE_URL` in `frontend/.env`.

FastAPI's interactive API explorer is at `http://127.0.0.1:8000/docs`.

## API at a glance

- `GET /health` — backend/database availability.
- `GET /invoices` — invoice queue; optional `status` filter.
- `POST /invoices/{invoice_id}/process?use_memory=true` — run invoice checks and recommendation.
- `POST /invoices/{invoice_id}/feedback` — record `approve`, `reject`, or `correct` feedback and retain the outcome.
- `GET /vendors` — vendor profiles.
- `GET /vendors/{vendor_id}/memory` — inspect recalled vendor experience (`recall`).
- `GET /vendors/{vendor_id}/policy` — synthesize the vendor's learned policy (`reflect`).
- `GET /stats/learning-curve` — cumulative agreement between recommendations and final clerk decisions.

## Band AI

We signed up for Band, connected GitHub, Codex and Claude Code as integrations, and used Band to coordinate coding agents during development. In a Band room, we asked an agent to review the repo and list what's needed to deploy the backend.

![Band room showing the agents’ review summary](docs/screenshots/band-room-review.png)

![Band agents configured for the project](docs/screenshots/band-agents.png)

## Screenshots

### Dashboard

![Ledgerline AP dashboard with the invoice queue, Hindsight memory inspector, and learning signal](docs/screenshots/dashboard.png)

### Memory ON/OFF comparison

![Invoice recommendation comparison with and without Hindsight memory](docs/screenshots/memory-comparison.png)

## Build check

From `frontend/`, run `npm run build` to build the production assets in `frontend/dist/`.
