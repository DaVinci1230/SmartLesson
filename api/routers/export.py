import io
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from services.tqs_export_service import tqs_export_service
from api.deps import get_session_store
from api.sanitize import escape_questions_for_pdf, escape_text_for_pdf, sanitize_csv_buffer

router = APIRouter(prefix="/api/tqs", tags=["export"])

_CONTENT_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "csv": "text/csv",
}


@router.get("/export")
def export_tqs(
    format: Literal["docx", "pdf", "csv"] = Query(...),
    course_name: Optional[str] = Query(None),
    exam_title: Optional[str] = Query(None),
    instructor_name: str = Query(""),
    shuffle_choices: bool = Query(False),
    generate_versions: bool = Query(False),
    num_versions: int = Query(2, ge=1, le=10),
    store: dict = Depends(get_session_store),
):
    questions = store.get("generated_tqs", [])
    if not questions:
        raise HTTPException(status_code=404, detail="No generated questions in this session")

    course_details = store.get("course_details", {})
    exam_term = course_details.get("exam_term", "Midterm")
    course_code = course_details.get("course_code", "Exam")

    if format == "docx":
        # python-docx treats text literally -- no escaping needed (confirmed in audit).
        buf = tqs_export_service.export_to_docx(
            questions, course_name=course_name, exam_title=exam_title, exam_term=exam_term,
            instructor_name=instructor_name, shuffle_choices=shuffle_choices,
            generate_versions=generate_versions, num_versions=num_versions,
        )
    elif format == "pdf":
        # ReportLab's Paragraph interprets a small XML markup dialect -- escape all
        # free text before it ever reaches the (untouched) export service.
        safe_questions = escape_questions_for_pdf(questions)
        buf = tqs_export_service.export_to_pdf(
            safe_questions,
            course_name=escape_text_for_pdf(course_name),
            exam_title=escape_text_for_pdf(exam_title),
            exam_term=exam_term,
            instructor_name=escape_text_for_pdf(instructor_name),
            shuffle_choices=shuffle_choices,
            generate_versions=generate_versions, num_versions=num_versions,
        )
    else:  # csv
        raw_buf = tqs_export_service.export_to_csv(questions)
        sanitized = sanitize_csv_buffer(raw_buf)
        buf = io.BytesIO(sanitized.getvalue().encode("utf-8"))

    filename = f"TQS_{course_code}_{exam_term}.{format}"
    return StreamingResponse(
        buf,
        media_type=_CONTENT_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
