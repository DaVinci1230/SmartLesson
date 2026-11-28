from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.config import FRONTEND_ORIGIN
from core.database import init_db
from services.ai_provider import get_provider_status
from api.routers import (
    admin_audit,
    admin_programs,
    admin_reviews,
    admin_settings,
    admin_users,
    auth,
    branding,
    notifications,
    print_queue,
    reviews,
)
from api.routers import (
    assessment_bloom,
    assessment_course,
    assessment_export,
    assessment_outcomes,
    assessment_question_types,
    assessment_questions,
    assessment_submission,
    assessment_syllabus,
    assessment_tos,
    assessment_tqs,
    assessments,
)
from api.schemas import HealthResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="SmartLesson API",
    description="REST API for SmartLesson's syllabus-to-exam workflow",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Bearer-token auth (no cookies) means no CSRF surface, so allow_credentials stays
# False; the origin allowlist is still explicit rather than a wildcard.
#
# expose_headers: browsers only expose a small CORS-safelisted set of response
# headers to JS by default (Content-Disposition isn't one of them), so without
# this, frontend code fetching a file download (TOS/export endpoints) can
# never read the server-suggested filename -- it silently gets `null`.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
)

app.include_router(auth.router)

# PUBLIC (no auth): institution/college names + logo for the login page. Nothing else.
app.include_router(branding.router)

# Admin-only (router-level require_admin). Accounts, programs, audit log --
# never exam content.
app.include_router(admin_users.router)
app.include_router(admin_programs.router)
app.include_router(admin_audit.router)
app.include_router(admin_reviews.router)
app.include_router(admin_settings.router)

# Reviewer queues/actions: program_head, qa_officer, academic_office.
app.include_router(reviews.router)

# Custodian print queue.
app.include_router(print_queue.router)

# Every signed-in user's own notifications.
app.include_router(notifications.router)

# DB-backed routes under /api/assessments/... -- authors only (faculty +
# program_head), via router-level require_author on every assessment router.
app.include_router(assessments.router)
app.include_router(assessment_course.router)
app.include_router(assessment_syllabus.router)
app.include_router(assessment_outcomes.router)
app.include_router(assessment_bloom.router)
app.include_router(assessment_question_types.router)
app.include_router(assessment_tos.router)
app.include_router(assessment_tqs.router)
app.include_router(assessment_questions.router)
app.include_router(assessment_export.router)
# Submit / withdraw / status -- the only assessment router without the edit lock.
app.include_router(assessment_submission.router)


@app.get("/health", response_model=HealthResponse)
def health():
    provider_name, provider_status = get_provider_status()
    return HealthResponse(
        status="ok",
        service="SmartLesson API",
        version="1.0.0",
        ai_provider=provider_name,
        ai_provider_status=provider_status,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="127.0.0.1", port=8000, reload=True)
