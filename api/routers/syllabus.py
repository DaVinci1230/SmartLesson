import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from core.config import MAX_SYLLABUS_UPLOAD_MB
from services.exceptions import PDFParsingError
from services.pdf_service import extract_syllabus_details
from api.deps import get_session_store
from api.schemas import CourseDetails, SyllabusExtractionResponse

router = APIRouter(prefix="/api", tags=["syllabus"])


@router.post("/syllabus/upload", response_model=SyllabusExtractionResponse)
async def upload_syllabus(
    file: UploadFile = File(...),
    exam_term: str = Form("Midterm"),
):
    if not (file.filename or "").lower().endswith(".pdf") and file.content_type != "application/pdf":
        raise HTTPException(status_code=415, detail="Only PDF files are supported")

    content = await file.read()
    max_bytes = MAX_SYLLABUS_UPLOAD_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {MAX_SYLLABUS_UPLOAD_MB}MB limit")

    try:
        extracted = extract_syllabus_details(io.BytesIO(content), exam_term=exam_term)
    except PDFParsingError as e:
        raise HTTPException(status_code=422, detail=str(e))

    return SyllabusExtractionResponse(
        course_code=extracted.get("course_code", ""),
        course_title=extracted.get("course_title", ""),
        semester=extracted.get("semester", ""),
        academic_year=extracted.get("academic_year", ""),
        instructor=extracted.get("instructor", ""),
        learning_outcomes=extracted.get("learning_outcomes", []),
        exam_term=exam_term,
    )


@router.get("/course-details", response_model=CourseDetails)
def get_course_details(store: dict = Depends(get_session_store)):
    return CourseDetails(**store.get("course_details", {}))


@router.put("/course-details", response_model=CourseDetails)
def put_course_details(body: CourseDetails, store: dict = Depends(get_session_store)):
    store["course_details"] = body.model_dump()
    return body
