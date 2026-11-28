import io
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from services.tqs_export_service import tqs_export_service
from api.deps import get_assessment, get_db, require_author
from api.repositories import assessments as assessments_repo
from api.repositories import questions as questions_repo
from api.sanitize import escape_questions_for_pdf, escape_text_for_pdf, sanitize_csv_buffer

# Router-level: every route here (current and future) is author-only.
router = APIRouter(prefix="/api/assessments/{assessment_id}/tqs", tags=["assessment-export"], dependencies=[Depends(require_author)])

_CONTENT_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "csv": "text/csv",
}


def _questions_as_dicts(db: Session, assessment_id: int) -> list:
    rows = questions_repo.list_for_assessment(db, assessment_id)
    return [
        {
            "question_number": q.question_number,
            "slot_id": q.slot_id,
            "type": label,
            "question_type": label,
            "question_text": q.stem,
            "bloom_level": s.bloom_level,
            "bloom": s.bloom_level,
            "points": s.points,
            "outcome_text": s.outcome_text,
            # export_to_csv does `q.get('choices', [])` -- a present-but-None key
            # skips that default and crashes on len(None), so normalize here.
            "choices": q.choices or [],
            "correct_answer": q.correct_answer or "",
            "answer_key": q.answer_key or "",
            "sample_answer": q.sample_answer or "",
        }
        for q, s, label in rows
    ]


@router.get("/export")
def export_tqs(
    format: Literal["docx", "pdf", "csv"] = Query(...),
    course_name: Optional[str] = Query(None),
    exam_title: Optional[str] = Query(None),
    instructor_name: str = Query(""),
    shuffle_choices: bool = Query(False),
    generate_versions: bool = Query(False),
    num_versions: int = Query(2, ge=1, le=10),
    assessment=Depends(get_assessment),
    db: Session = Depends(get_db),
):
    questions = _questions_as_dicts(db, assessment.id)
    if not questions:
        raise HTTPException(status_code=404, detail="No generated questions in this session")

    exam_term = assessment.exam_term or "Midterm"
    course_code = assessment.course_code or "Exam"

    if format == "docx":
        buf = tqs_export_service.export_to_docx(
            questions, course_name=course_name, exam_title=exam_title, exam_term=exam_term,
            instructor_name=instructor_name, shuffle_choices=shuffle_choices,
            generate_versions=generate_versions, num_versions=num_versions,
        )
    elif format == "pdf":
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
    assessments_repo.set_status(db, assessment, "exported")

    return StreamingResponse(
        buf,
        media_type=_CONTENT_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
