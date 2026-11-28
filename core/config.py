import os
from dotenv import load_dotenv

# override=True: .env must always win over any stale OS-level environment
# variable of the same name (e.g. a leftover `setx` from earlier machine
# setup) -- otherwise python-dotenv's default silently keeps the OS value
# and edits to .env have no effect.
load_dotenv(override=True)

# Database configuration
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError(
        "DATABASE_URL environment variable is not set. "
        "Set it to your PostgreSQL connection string, e.g. "
        "postgresql+psycopg2://user:password@localhost:5432/smartlesson"
    )

# API Keys
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# AI provider selection -- mock (dev/tests, no network), gemini, or ollama
# (local model; see services/ai_provider.py).
AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").strip().lower()
if AI_PROVIDER not in ("mock", "gemini", "ollama"):
    raise ValueError(f"AI_PROVIDER must be one of mock, gemini, ollama (got {AI_PROVIDER!r})")

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
GEMINI_TIMEOUT = float(os.getenv("GEMINI_TIMEOUT", "60"))

# Ollama (local model) settings -- read regardless of AI_PROVIDER, same as the
# Gemini settings above, so switching AI_PROVIDER=ollama at runtime needs no
# other config change.
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "120"))
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))

# Caps how many questions are requested per single AI call when grouping
# same-type/bloom/outcome slots together (services/tqs_service.py). None
# means "use the provider's own default": gemini/mock keep today's
# max_batch_size=8 (split_large_batches); ollama defaults to 1 -- one
# question per call, since a 3B local model handles a 1-question prompt far
# more reliably than an N-question batch prompt.
_ai_batch_size_raw = os.getenv("AI_BATCH_SIZE")
if _ai_batch_size_raw is not None:
    AI_BATCH_SIZE = int(_ai_batch_size_raw)
elif AI_PROVIDER == "ollama":
    AI_BATCH_SIZE = 1
else:
    AI_BATCH_SIZE = None

# GEMINI_API_KEY is only required when it's actually the active provider.
if AI_PROVIDER == "gemini" and not GEMINI_API_KEY:
    raise ValueError(
        "GEMINI_API_KEY environment variable is not set. Required when AI_PROVIDER=gemini. "
        "Please add it to your .env file or set it as an environment variable."
    )

# FastAPI auth configuration (used by the api/ package, not by app.py)
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME")
ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH")

if not JWT_SECRET_KEY:
    raise ValueError(
        "JWT_SECRET_KEY environment variable is not set. "
        "Please add it to your .env file or set it as an environment variable."
    )
if not ADMIN_USERNAME or not ADMIN_PASSWORD_HASH:
    raise ValueError(
        "ADMIN_USERNAME and ADMIN_PASSWORD_HASH environment variables must both be set. "
        "Generate a hash with: python -c \"import bcrypt; print(bcrypt.hashpw(b'YOUR_PASSWORD', bcrypt.gensalt()).decode())\""
    )

# CORS / uploads
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")
MAX_SYLLABUS_UPLOAD_MB = int(os.getenv("MAX_SYLLABUS_UPLOAD_MB", "10"))
MAX_TOS_UPLOAD_MB = int(os.getenv("MAX_TOS_UPLOAD_MB", "5"))

# SQLAlchemy engine SQL logging -- off by default; the admin seed never logs
# password_hash regardless of this setting (see core/database.py).
SQL_ECHO = os.getenv("SQL_ECHO", "false").strip().lower() in ("1", "true", "yes")

# Login lockout: after LOGIN_MAX_FAILURES consecutive bad passwords for one
# username, that account refuses logins for LOGIN_LOCKOUT_MINUTES. An admin
# password reset clears the lock.
LOGIN_MAX_FAILURES = int(os.getenv("LOGIN_MAX_FAILURES", "5"))
LOGIN_LOCKOUT_MINUTES = int(os.getenv("LOGIN_LOCKOUT_MINUTES", "15"))

# Applies to every password set through the app (change-password, break-glass
# CLI). bcrypt only hashes the first 72 bytes, so longer input is rejected
# rather than silently truncated.
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_BYTES = 72
