# SmartLesson

An AI-assisted syllabus-to-exam workflow: upload a course syllabus (or enter details manually), define learning outcomes, weight them against Bloom's Taxonomy, and generate a Table of Specifications (TOS) and a full Test Question Set (TQS) via Google Gemini — with DOCX/PDF/CSV export.

## Architecture

Decoupled backend + frontend:

- **Backend** — FastAPI (`api/`), with business logic in `services/`, configuration in `core/`, and data models in `models/`. JWT-based auth against a single configured admin account; per-session state is held in-process (see `api/store.py`) rather than a database.
- **Frontend** — Next.js 14 (App Router) in `frontend/`, TypeScript + Tailwind, calling the backend over `NEXT_PUBLIC_API_BASE_URL`.

## Running locally

### Quick start

`start.bat` (Windows) / `start.sh` (Mac/Linux) launch both servers for you: they detect your virtualenv, check `.env` exists (stopping with a clear message if not, rather than starting a backend that immediately crashes), start the backend and frontend each in their own terminal window, and wait for the backend's `/health` check to actually pass before starting the frontend.

```powershell
# Windows
start.bat
```

```bash
# Mac/Linux
./start.sh
```

Still requires the `.env` file and `frontend/.env.local` described below to exist first — the scripts check for `.env` but don't create it for you.

### Manual setup

Two processes, in two terminals.

#### Backend (port 8000)

```powershell
venv\Scripts\activate
uvicorn api.main:app --reload --port 8000
```

Requires a `.env` file at the repo root with:

```env
GEMINI_API_KEY=...
JWT_SECRET_KEY=...
ADMIN_USERNAME=...
ADMIN_PASSWORD_HASH=...      # bcrypt hash, not a plaintext password
```

Generate `ADMIN_PASSWORD_HASH` with:

```powershell
python -c "import bcrypt; print(bcrypt.hashpw(b'your-password', bcrypt.gensalt()).decode())"
```

Once running: API docs at `http://127.0.0.1:8000/docs`, health check at `/health`.

#### Frontend (port 3000)

```powershell
cd frontend
npm install
npm run dev
```

Requires `frontend/.env.local` with `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000` (see `frontend/.env.example`). Open `http://localhost:3000` — it redirects to `/login`.

## Repository layout

```
api/            FastAPI app: routers, schemas, auth
services/       Business logic (PDF/syllabus extraction, TOS/TQS generation, export)
core/           Configuration
models/         Data models
frontend/       Next.js 14 app (wizard UI: Course/Syllabus → Outcomes → Bloom Weights → Question Types → TOS → Questions)
legacy/         Retired Streamlit prototype and its archived development docs — see below
```

## Legacy

The original implementation was a single-file Streamlit app (`legacy/app.py`); it's been superseded by the `api/` + `frontend/` split above and is kept only for reference. Its extensive development history — feature write-ups, bug-fix root causes, algorithm rationale — is archived under [`legacy/streamlit_docs/`](legacy/streamlit_docs/INDEX.md).
