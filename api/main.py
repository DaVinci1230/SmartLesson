from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.config import FRONTEND_ORIGIN
from api.routers import auth, bloom, export, outcomes, question_types, questions, syllabus, tos, tqs
from api.schemas import HealthResponse

app = FastAPI(
    title="SmartLesson API",
    description="REST API for SmartLesson's syllabus-to-exam workflow",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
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
app.include_router(syllabus.router)
app.include_router(outcomes.router)
app.include_router(bloom.router)
app.include_router(question_types.router)
app.include_router(tos.router)
app.include_router(tqs.router)
app.include_router(questions.router)
app.include_router(export.router)


@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(status="ok", service="SmartLesson API", version="1.0.0")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="127.0.0.1", port=8000, reload=True)
