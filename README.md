# SmartLesson AI

An AI-assisted syllabus-to-exam workflow: upload a course syllabus (or enter details manually), define learning outcomes, weight them against Bloom's Taxonomy, and generate a Table of Specifications (TOS) and a full Test Question Set (TQS) via Google Gemini — with DOCX/PDF/CSV export.

## Architecture

Decoupled backend + frontend:

- **Backend** — FastAPI (`api/`), with business logic in `services/`, configuration in `core/`, and SQLAlchemy models in `models/` on PostgreSQL. Schema changes are Alembic migrations (`alembic/`). Accounts live in the `users` table with role-based access (see *Roles* below); JWTs carry the user id and role, and the server re-checks both against the database on every request.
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

Apply migrations before the first start and after every pull (the API refuses to start against a database that isn't at the latest revision; `start.bat`/`start.sh` do this for you):

```powershell
python -m alembic upgrade head
```

A database created **before** Alembic was introduced already has the baseline tables, so stamp it once (after taking a `pg_dump` backup), then upgrade:

```powershell
python -m alembic stamp 0001
python -m alembic upgrade head
```

Once running: API docs at `http://127.0.0.1:8000/docs`, health check at `/health`.

#### Bootstrap admin and accounts

On startup the `.env` `ADMIN_USERNAME`/`ADMIN_PASSWORD_HASH` account is inserted as an administrator **only if it doesn't exist yet** — it is never overwritten, so a password changed in the app survives restarts. Everyone else is created in the admin UI (**Users → New user**), which generates a temporary password shown once; the user must change it at first sign-in. Passwords are at least 10 characters. Five wrong passwords lock an account for 15 minutes; an admin password reset clears the lock.

Locked out of the admin account? Break-glass reset from the repo root (prompts twice, never echoes):

```powershell
python -m scripts.reset_admin            # or: --username other_admin
```

Moving assessments between authors (e.g. off the bootstrap admin, who may not own any):

```powershell
python -m scripts.reassign_assessments --from-user 1 --to-user <username-or-id> --dry-run
python -m scripts.reassign_assessments --from-user 1 --to-user <username-or-id>
```

#### Tests

```powershell
python -m pytest
```

Runs against `TEST_DATABASE_URL` (never `DATABASE_URL`): migrates it to head, runs the suite, then downgrades to base — so migrations up/down and model-vs-migration drift are tested on every run.

#### Frontend (port 3000)

```powershell
cd frontend
npm install
npm run dev
```

Requires `frontend/.env.local` with `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000` (see `frontend/.env.example`). Open `http://localhost:3000` — it redirects to `/login`.

## Branding and theme

- **Theme:** institutional navy + gold, defined once as CSS variables in `frontend/src/app/globals.css` and mapped in `tailwind.config.ts` (no hard-coded colors in components). All text/background pairs meet WCAG AA (ratios are listed beside the tokens). Fonts: Playfair Display (headings) and Inter (body) via `next/font`, bundled at build time.
- **Configurable branding** (`system_settings`, migration 0006): institution name, college name, logo. Admins edit them in **Settings → Branding** (live login-page preview; every change audited). The logo (PNG/JPG/SVG, ≤ 500 KB) is stored in the database so `pg_dump` backups include it; SVGs with scripts, event handlers, external links or DOCTYPE/ENTITY declarations are rejected.
- **Public:** `GET /api/branding` (institution_name, college_name, logo_url) and the logo image itself — nothing else is reachable without signing in.
- The names appear on the login page, sidebar/topbar, footer, and at the top of exported TOS (row 1, title in row 2 — data rows unchanged) and question papers.

## Roles

| Role | Lands on | Can access |
|---|---|---|
| Administrator | `/admin` | Users, programs, audit log. **No exam content** — every `/api/assessments` route returns 403. |
| Faculty | `/dashboard` | Their own assessments (wizard). Belongs to one program. |
| Program Head | `/dashboard` | Everything faculty can, plus Reviews (Phase C). One active program head per program. |
| QA Officer / Academic Office / Custodian | `/reviews` | Reviews (placeholder until the approval workflow lands). Not program-scoped. |

Authorization is enforced by router-level `require_roles(...)` dependencies on the backend; the frontend's role guards and navigation only mirror it.

## Exam approval workflow

Faculty → Program Head (of the faculty's program) → QA Officer → Academic Office → Custodian (print). Implemented end to end: author side (Phase B), review stages (Phase C), custodian print queue (Phase D) and notifications + role dashboards (Phase E).

- **Readiness** — `GET /api/assessments/{id}/submission-readiness`: course details (code, title, exam term), TOS generated, every TOS slot has a question.
- **Submit** — `POST /api/assessments/{id}/submit` `{copies_requested, faculty_note?}`: in one transaction, freezes a snapshot of the whole exam into `submission_versions` (SHA-256 `content_hash` of canonical JSON), opens the first review stage (`program_head`, or straight to `qa_officer` with a recorded *skip* when the submitter is a program head), and records the action + an audit entry (no exam content).
- **Edit lock** — while a submission is in review / approved / printed, every assessment write route answers `409 This assessment is under review and cannot be edited.`; reads and exports keep working.
- **Withdraw** — `POST /api/assessments/{id}/withdraw`, only while the current stage is still pending (unclaimed). Unlocks editing; the next submit is a new version.
- **Status** — `GET /api/assessments/{id}/submission`: versions, stages and the full action timeline.
- **Frozen exports** — `GET /api/assessments/{id}/versions/{n}/tos/export` and `/tqs/export?format=docx|pdf|csv` render from the stored snapshot. Live exports render from a snapshot built on the fly, through the same code (`services/snapshot_export.py`).

**Review stages** (`/api/reviews`, program heads / QA officers / Academic Office):

- **Queues** — `GET /api/reviews?tab=waiting|in_progress|done` (+ `/counts`). Pending stages belong to the stage — and for program heads, the submission's program — not to a person, so a newly appointed program head inherits them. List rows carry course code/title, faculty, program, version, copies and dates; never question content.
- **Claim / release** — `POST /api/reviews/{stage_id}/claim` (pending → on_process, one holder at a time) and `/release` (claimer). Admins can release any held claim: `/api/admin/review-claims` (audited).
- **Review** — `GET /api/reviews/{stage_id}`: the frozen snapshot, copies, faculty note, earlier stages' comments and the full history; `/tos/export` and `/tqs/export?format=pdf|docx` render that version.
- **Approve** — claimer only; opens the next stage (Program Head → QA Officer → Academic Office). At the Academic Office it is **Confirm & Forward**: copies confirmed as requested, submission `approved`, and a `print_requests` row created for the custodian.
- **Deny** — claimer only, comment of at least 10 characters; submission `denied`, editing unlocks, no later stages. A resubmission is the next version and always restarts at the first stage (Program Head, or QA Officer when the submitter is a program head).
- Submitting is refused (409) while the faculty's program has no active Program Head. Withdrawing marks the still-pending stage `cancelled`.

**Print queue** (`/api/print-queue`, custodians): global Waiting / Printing / Done queue of approved exams (rows: course, faculty, program, version, copies confirmed, approved date — no question content). Claim → *Printing*; only the claimer can download and mark printed; admins can release a print claim from the Review Claims page. `GET /api/print-queue/{id}/test-paper?format=pdf|docx` is the **test paper only** — answer fields are blanked and the answer-key section is switched off (`services/snapshot_export.render_test_paper`); every download is audited. **Mark printed** sets the job and the submission to `printed`.

**Notifications** (`/api/notifications`, every user, own rows only): submitted/resubmitted → first-stage users; claimed → faculty; approved → faculty + next-stage users; denied → faculty (stage and role, never the comment); confirm & forward → faculty + all custodians; printed → faculty; admin claim release → that stage's users. Only active users are notified, never the actor. Bodies carry identifiers only (course code, term, version, stage/role names, copies) — never questions, answers, outcomes, comments or notes. The topbar bell polls every 30 s.

`submission_versions` and `review_actions` are immutable at the database level (triggers reject UPDATE/DELETE/TRUNCATE), and an assessment with review history can't be deleted.

## Repository layout

```
api/            FastAPI app: routers, schemas, auth, audit log helper
alembic/        Database migrations (0001 baseline, 0002 roles/programs/audit, 0003 review workflow, 0004 review stages/print requests, 0005 notifications, 0006 system settings)
scripts/        Operational CLIs (reset_admin, reassign_assessments)
services/       Business logic (PDF/syllabus extraction, TOS/TQS generation, export)
core/           Configuration, database engine/startup checks
models/         Data models
frontend/       Next.js 14 app (wizard UI: Course/Syllabus → Outcomes → Bloom Weights → Question Types → TOS → Questions)
legacy/         Retired Streamlit prototype and its archived development docs — see below
```

## Legacy

The original implementation was a single-file Streamlit app (`legacy/app.py`); it's been superseded by the `api/` + `frontend/` split above and is kept only for reference. Its extensive development history — feature write-ups, bug-fix root causes, algorithm rationale — is archived under [`legacy/streamlit_docs/`](legacy/streamlit_docs/INDEX.md).
