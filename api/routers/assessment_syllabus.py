import io
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from core.config import MAX_SYLLABUS_UPLOAD_MB
from services.exceptions import PDFParsingError
from services.pdf_service import extract_syllabus_details
from api.deps import enforce_edit_lock, get_assessment, get_db, get_gemini_key, require_author
from api.repositories import assessments as assessments_repo
from api.schemas import SyllabusExtractionResponse, SyllabusOutcomesResponse

# Router-level: every route here (current and future) is author-only, and
# write routes are refused while the assessment is under review.
router = APIRouter(prefix="/api/assessments/{assessment_id}", tags=["assessment-syllabus"], dependencies=[Depends(require_author), Depends(enforce_edit_lock)])


@router.post("/syllabus/upload", response_model=SyllabusExtractionResponse)
async def upload_syllabus(
    file: UploadFile = File(...),
    exam_term: Literal["Midterm", "Final"] = Form("Midterm"),
    assessment=Depends(get_assessment),
    db: Session = Depends(get_db),
    api_key: str = Depends(get_gemini_key),
):
    if not (file.filename or "").lower().endswith(".pdf") and file.content_type != "application/pdf":
        raise HTTPException(status_code=415, detail="Only PDF files are supported")

    content = await file.read()
    max_bytes = MAX_SYLLABUS_UPLOAD_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {MAX_SYLLABUS_UPLOAD_MB}MB limit")

    try:
        extracted = extract_syllabus_details(io.BytesIO(content), exam_term=exam_term, api_key=api_key)
    except PDFParsingError as e:
        raise HTTPException(status_code=422, detail=str(e))

    course_details = {
        "course_code": extracted.get("course_code", ""),
        "course_title": extracted.get("course_title", ""),
        "semester": extracted.get("semester", ""),
        "academic_year": extracted.get("academic_year", ""),
        "instructor": extracted.get("instructor", ""),
        "total_hours": extracted.get("total_hours", 0.0),
        "exam_term": exam_term,
    }
    assessments_repo.update_course_details(db, assessment, course_details)
    assessments_repo.set_syllabus_filename(db, assessment, file.filename or "")
    assessments_repo.set_syllabus_outcomes(db, assessment, extracted.get("learning_outcomes", []), exam_term)

    return SyllabusExtractionResponse(
        **course_details,
        learning_outcomes=extracted.get("learning_outcomes", []),
    )


@router.get("/syllabus/outcomes", response_model=SyllabusOutcomesResponse)
def get_syllabus_outcomes(assessment=Depends(get_assessment)):
    data = assessment.extracted_syllabus_outcomes or {"learning_outcomes": [], "exam_term": None}
    return SyllabusOutcomesResponse(**data)
