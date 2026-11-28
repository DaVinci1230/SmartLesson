#!/usr/bin/env bash
# One-click local dev startup for Mac/Linux. POSIX-ish; requires bash for arrays-free logic.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "============================================"
echo "  SmartLesson - Local Dev Startup"
echo "============================================"
echo

# --- Detect a virtual environment (don't assume a path -- check what's actually there) ---
VENV_ACTIVATE=""
for candidate in venv .venv env; do
  if [ -f "$candidate/bin/activate" ]; then
    VENV_ACTIVATE="$candidate/bin/activate"
    break
  fi
done

if [ -n "$VENV_ACTIVATE" ]; then
  echo "[OK] Found virtual environment: $VENV_ACTIVATE"
else
  echo "[WARN] No virtual environment found (checked venv/, .venv/, env/)."
  echo "       Continuing with system Python -- this will fail if dependencies"
  echo "       aren't installed globally. Create one with: python3 -m venv venv"
fi
echo

# --- .env must exist before we start the backend, or it crashes immediately on import ---
if [ ! -f ".env" ]; then
  echo "[ERROR] No .env file found at repo root."
  echo
  echo "Create one with these required variables:"
  echo "  GEMINI_API_KEY=your-gemini-api-key"
  echo "  JWT_SECRET_KEY=some-random-secret-string"
  echo "  ADMIN_USERNAME=your-admin-username"
  echo "  ADMIN_PASSWORD_HASH=bcrypt-hash-of-your-password"
  echo
  echo "Generate ADMIN_PASSWORD_HASH with:"
  echo "  python3 -c \"import bcrypt; print(bcrypt.hashpw(b'your-password', bcrypt.gensalt()).decode())\""
  echo
  echo "Not starting the backend, since it would just crash on startup without these."
  exit 1
fi
echo "[OK] .env file found."
echo

# --- Open a new terminal window running $2, titled $1; falls back to a background
# process with logged output if no known terminal emulator is available. ---
open_terminal() {
  local title="$1"
  local cmd="$2"
  if [ -n "${TERM_PROGRAM:-}" ] && [ "$TERM_PROGRAM" = "Apple_Terminal" ] && command -v osascript >/dev/null 2>&1; then
    osascript -e "tell application \"Terminal\" to do script \"$cmd\"" >/dev/null
  elif command -v osascript >/dev/null 2>&1 && [ "$(uname)" = "Darwin" ]; then
    osascript -e "tell application \"Terminal\" to do script \"$cmd\"" >/dev/null
  elif command -v gnome-terminal >/dev/null 2>&1; then
    gnome-terminal --title="$title" -- bash -c "$cmd; exec bash"
  elif command -v konsole >/dev/null 2>&1; then
    konsole --new-tab -p tabtitle="$title" -e bash -c "$cmd; exec bash" &
  elif command -v xterm >/dev/null 2>&1; then
    xterm -T "$title" -e bash -c "$cmd; exec bash" &
  else
    echo "[WARN] No terminal emulator detected (tried Terminal.app, gnome-terminal, konsole, xterm)."
    echo "       Running '$title' in the background instead; output goes to /tmp/${title// /_}.log"
    nohup bash -c "$cmd" > "/tmp/${title// /_}.log" 2>&1 &
  fi
}

# --- Apply database migrations before the backend starts (the API refuses to
# start against a database that isn't at the latest revision) ---
echo "Applying database migrations (alembic upgrade head)..."
if ! ( [ -n "$VENV_ACTIVATE" ] && source "$VENV_ACTIVATE"; python -m alembic upgrade head ); then
  echo
  echo "[ERROR] Database migration failed -- not starting the backend."
  echo "        Check that PostgreSQL is running and DATABASE_URL in .env is correct."
  echo "        A database created before Alembic was introduced must be stamped once"
  echo "        first (after a backup): python -m alembic stamp 0001"
  exit 1
fi
echo "[OK] Database schema is up to date."
echo

# --- Start backend in its own window ---
echo "Starting backend (uvicorn) in a new window..."
if [ -n "$VENV_ACTIVATE" ]; then
  BACKEND_CMD="cd \"$SCRIPT_DIR\" && source \"$VENV_ACTIVATE\" && uvicorn api.main:app --reload --port 8000"
else
  BACKEND_CMD="cd \"$SCRIPT_DIR\" && uvicorn api.main:app --reload --port 8000"
fi
open_terminal "SmartLesson Backend" "$BACKEND_CMD"
echo

# --- Poll the real health endpoint instead of a blind fixed wait ---
echo "Waiting for backend to become healthy at http://localhost:8000/health ..."
BACKEND_UP=0
for i in $(seq 1 30); do
  HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/health 2>/dev/null || echo "000")
  if [ "$HTTP_CODE" = "200" ]; then
    BACKEND_UP=1
    break
  fi
  sleep 1
done

if [ "$BACKEND_UP" = "1" ]; then
  echo "[OK] Backend is up (healthy after ${i}s)."
else
  echo "[WARN] Backend did not respond with a healthy status within 30 seconds."
  echo "       Check the 'SmartLesson Backend' window for errors -- common causes:"
  echo "       missing/invalid .env values, or dependencies not installed"
  echo "       (pip install -r requirements.txt)."
fi
echo

# --- Start frontend in its own window ---
echo "Starting frontend (npm run dev) in a new window..."
FRONTEND_CMD="cd \"$SCRIPT_DIR/frontend\" && npm run dev"
open_terminal "SmartLesson Frontend" "$FRONTEND_CMD"
echo

echo "============================================"
echo "  Startup complete"
echo "============================================"
echo "  Backend API docs:   http://localhost:8000/docs"
echo "  Frontend app:       http://localhost:3000"
echo
echo "  If the 'SmartLesson Backend' window shows an error: check your .env"
echo "  values (GEMINI_API_KEY, JWT_SECRET_KEY, ADMIN_USERNAME,"
echo "  ADMIN_PASSWORD_HASH) and that dependencies are installed"
echo "  (pip install -r requirements.txt)."
echo
echo "  If the 'SmartLesson Frontend' window shows an error: run \"npm install\""
echo "  inside the frontend/ folder first, then re-run this script."
