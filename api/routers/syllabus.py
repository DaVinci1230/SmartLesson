import io
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from core.config import MAX_SYLLABUS_UPLOAD_MB
from services.exceptions import PDFParsingError
from services.pdf_service import extract_syllabus_details
from api.deps import get_gemini_key, get_session_store
from api.schemas import CourseDetails, SyllabusExtractionResponse, SyllabusOutcomesResponse

router = APIRouter(prefix="/api", tags=["syllabus"])


@router.post("/syllabus/upload", response_model=SyllabusExtractionResponse)
async def upload_syllabus(
    file: UploadFile = File(...),
    exam_term: Literal["Midterm", "Final"] = Form("Midterm"),
    store: dict = Depends(get_session_store),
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

    course_details = CourseDetails(
        course_code=extracted.get("course_code", ""),
        course_title=extracted.get("course_title", ""),
        semester=extracted.get("semester", ""),
        academic_year=extracted.get("academic_year", ""),
        instructor=extracted.get("instructor", ""),
        total_hours=extracted.get("total_hours", 0.0),
        exam_term=exam_term,
    )
    # Persist for this session -- course_details feeds the TOS/TQS export headers
    # (api/routers/tos.py, api/routers/export.py); syllabus_outcomes is a separate key
    # so a future "Use PDF Learning Outcomes" import button can pull the outcomes back
    # without re-uploading/re-parsing the PDF.
    store["course_details"] = course_details.model_dump()
    store["syllabus_outcomes"] = {
        "learning_outcomes": extracted.get("learning_outcomes", []),
        "exam_term": exam_term,
    }

    return SyllabusExtractionResponse(
        course_code=course_details.course_code,
        course_title=course_details.course_title,
        semester=course_details.semester,
        academic_year=course_details.academic_year,
        instructor=course_details.instructor,
        total_hours=course_details.total_hours,
        learning_outcomes=extracted.get("learning_outcomes", []),
        exam_term=exam_term,
    )


@router.get("/syllabus/outcomes", response_model=SyllabusOutcomesResponse)
def get_syllabus_outcomes(store: dict = Depends(get_session_store)):
    return store.get("syllabus_outcomes", {"learning_outcomes": [], "exam_term": None})


@router.get("/course-details", response_model=CourseDetails)
def get_course_details(store: dict = Depends(get_session_store)):
    return CourseDetails(**store.get("course_details", {}))


@router.put("/course-details", response_model=CourseDetails)
def put_course_details(body: CourseDetails, store: dict = Depends(get_session_store)):
    store["course_details"] = body.model_dump()
    return body
