@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================
echo   SmartLesson - Local Dev Startup
echo ============================================
echo.

REM --- Detect a virtual environment (don't assume a path -- check what's actually there) ---
set "VENV_ACTIVATE="
if exist "venv\Scripts\activate.bat" set "VENV_ACTIVATE=venv\Scripts\activate.bat"
if not defined VENV_ACTIVATE if exist ".venv\Scripts\activate.bat" set "VENV_ACTIVATE=.venv\Scripts\activate.bat"
if not defined VENV_ACTIVATE if exist "env\Scripts\activate.bat" set "VENV_ACTIVATE=env\Scripts\activate.bat"

if defined VENV_ACTIVATE (
    echo [OK] Found virtual environment: !VENV_ACTIVATE!
) else (
    echo [WARN] No virtual environment found ^(checked venv\, .venv\, env\^).
    echo        Continuing with system Python -- this will fail if dependencies
    echo        aren't installed globally. Create one with: python -m venv venv
)
echo.

REM --- .env must exist before we start the backend, or it crashes immediately on import ---
if not exist ".env" (
    echo [ERROR] No .env file found at repo root.
    echo.
    echo Create one with these required variables:
    echo   GEMINI_API_KEY=your-gemini-api-key
    echo   JWT_SECRET_KEY=some-random-secret-string
    echo   ADMIN_USERNAME=your-admin-username
    echo   ADMIN_PASSWORD_HASH=bcrypt-hash-of-your-password
    echo.
    echo Generate ADMIN_PASSWORD_HASH with:
    echo   python -c "import bcrypt; print(bcrypt.hashpw(b'your-password', bcrypt.gensalt()).decode())"
    echo.
    echo Not starting the backend, since it would just crash on startup without these.
    echo.
    pause
    exit /b 1
)
echo [OK] .env file found.
echo.

REM --- Apply database migrations before the backend starts (the API refuses to
REM     start against a database that isn't at the latest revision) ---
echo Applying database migrations (alembic upgrade head)...
if defined VENV_ACTIVATE (
    call "!VENV_ACTIVATE!"
)
python -m alembic upgrade head
if errorlevel 1 (
    echo.
    echo [ERROR] Database migration failed -- not starting the backend.
    echo         Check that PostgreSQL is running and DATABASE_URL in .env is correct.
    echo         A database created before Alembic was introduced must be stamped once
    echo         first ^(after a backup^): python -m alembic stamp 0001
    echo.
    pause
    exit /b 1
)
echo [OK] Database schema is up to date.
echo.

REM --- Start backend in its own window ---
echo Starting backend (uvicorn) in a new window...
if defined VENV_ACTIVATE (
    start "SmartLesson Backend" cmd /k "call "!VENV_ACTIVATE!" && uvicorn api.main:app --reload --port 8000"
) else (
    start "SmartLesson Backend" cmd /k "uvicorn api.main:app --reload --port 8000"
)
echo.

REM --- Poll the real health endpoint instead of a blind fixed wait ---
echo Waiting for backend to become healthy at http://localhost:8000/health ...
set "BACKEND_UP=0"
set /a "ATTEMPTS=0"

:HEALTHCHECK_LOOP
set /a "ATTEMPTS+=1"
set "HEALTH_CODE="
curl -s -o nul -w "%%{http_code}" http://localhost:8000/health > "%TEMP%\smartlesson_health.txt" 2>nul
set /p HEALTH_CODE=<"%TEMP%\smartlesson_health.txt"
if "!HEALTH_CODE!"=="200" (
    set "BACKEND_UP=1"
    goto HEALTHCHECK_DONE
)
if !ATTEMPTS! GEQ 30 goto HEALTHCHECK_DONE
timeout /t 1 /nobreak >nul
goto HEALTHCHECK_LOOP

:HEALTHCHECK_DONE
del "%TEMP%\smartlesson_health.txt" >nul 2>&1

if "!BACKEND_UP!"=="1" (
    echo [OK] Backend is up ^(healthy after !ATTEMPTS! second^(s^)^).
) else (
    echo [WARN] Backend did not respond with a healthy status within 30 seconds.
    echo        Check the "SmartLesson Backend" window for errors -- common causes:
    echo        missing/invalid .env values, or dependencies not installed
    echo        ^(pip install -r requirements.txt^).
)
echo.

REM --- Start frontend in its own window ---
echo Starting frontend (npm run dev) in a new window...
start "SmartLesson Frontend" cmd /k "cd /d "%~dp0frontend" && npm run dev"
echo.

echo ============================================
echo   Startup complete
echo ============================================
echo   Backend API docs:   http://localhost:8000/docs
echo   Frontend app:       http://localhost:3000
echo.
echo   If the "SmartLesson Backend" window shows an error: check your .env
echo   values (GEMINI_API_KEY, JWT_SECRET_KEY, ADMIN_USERNAME,
echo   ADMIN_PASSWORD_HASH) and that dependencies are installed
echo   (pip install -r requirements.txt).
echo.
echo   If the "SmartLesson Frontend" window shows an error: run "npm install"
echo   inside the frontend\ folder first, then re-run this script.
echo.
pause
