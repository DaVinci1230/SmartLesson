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

# Validate required API keys
if not GEMINI_API_KEY:
    raise ValueError(
        "GEMINI_API_KEY environment variable is not set. "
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

# SQLAlchemy engine SQL logging -- off by default; the seed upsert never logs
# password_hash regardless of this setting (see core/database.py).
SQL_ECHO = os.getenv("SQL_ECHO", "false").strip().lower() in ("1", "true", "yes")
