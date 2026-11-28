"""Render TOS (xlsx) and TQS (docx/pdf/csv) exports from an exam snapshot
(services/exam_snapshot.py). Pure functions of the snapshot -- no DB access --
so the same code renders a live assessment (snapshot built on the fly) and a
frozen submission version (snapshot read from submission_versions).
"""
import io
from dataclasses import dataclass
from typing import Literal, Optional

from api.sanitize import escape_questions_for_pdf, escape_text_for_pdf, sanitize_csv_buffer
from services.tos_service import generate_tos_from_assigned_slots
from services.tos_template_renderer import export_tos_fixed_template
from services.tqs_export_service import tqs_export_service

TqsFormat = Literal["docx", "pdf", "csv"]

CONTENT_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "csv": "text/csv",
}


# tqs_export_service branches on a fixed set of type names ('MCQ' shows the
# choices; 'Short Answer' an answer line; 'Essay'/'Problem Solving' answer
# space). Snapshots store the canonical id plus the teacher's free-text label
# (e.g. "Multiple Choice (MCQ)"), so the renderer must get the kind, not the
# label -- passing the label silently dropped every MCQ's choices.
_RENDER_KIND = {
    "mcq": "MCQ",
    "short_answer": "Short Answer",
    "identification": "Short Answer",
    "essay": "Essay",
    "problem_solving": "Problem Solving",
    "drawing_diagram": "Essay",
}
_ANSWER_FIELDS = ("correct_answer", "answer_key", "sample_answer")


class NothingToExport(Exception):
    """The snapshot has no TOS slots / no questions to render."""


@dataclass
class RenderedFile:
    buffer: io.BytesIO
    filename: str
    media_type: str


def _exam_term(snapshot: dict) -> str:
    return snapshot["course"].get("exam_term") or "Midterm"


def _suffix(version_no: Optional[int]) -> str:
    return f"_v{version_no}" if version_no else ""


def tqs_questions(snapshot: dict) -> list[dict]:
    """The question dicts tqs_export_service expects, joined to their TOS slot."""
    slots = {s["slot_id"]: s for s in snapshot["tos_slots"]}
    out = []
    for q in snapshot["questions"]:
        s = slots.get(q["slot_id"])
        if s is None:
            continue  # can't happen for a valid snapshot (FK), but never crash an export
        label = s["display_label"]
        out.append(
            {
                "question_number": q["question_number"],
                "slot_id": q["slot_id"],
                "type": _RENDER_KIND.get(s["question_type"], label),
                "question_type": label,
                "question_text": q["stem"],
                "bloom_level": s["bloom_level"],
                "bloom": s["bloom_level"],
                "points": s["points"],
                "outcome_text": s["outcome_text"],
                # export_to_csv does `q.get('choices', [])` -- a present-but-None key
                # skips that default and crashes on len(None), so normalize here.
                "choices": q.get("choices") or [],
                "correct_answer": q.get("correct_answer") or "",
                "answer_key": q.get("answer_key") or "",
                "sample_answer": q.get("sample_answer") or "",
            }
        )
    return out


def render_tqs(
    snapshot: dict,
    format: TqsFormat,
    *,
    course_name: Optional[str] = None,
    exam_title: Optional[str] = None,
    instructor_name: str = "",
    shuffle_choices: bool = False,
    generate_versions: bool = False,
    num_versions: int = 2,
    version_no: Optional[int] = None,
    branding: Optional[dict] = None,
) -> RenderedFile:
    """branding: {institution_name, college_name} for the document header
    (from Settings -> Branding; not part of the frozen snapshot)."""
    inst = (branding or {}).get("institution_name")
    college = (branding or {}).get("college_name")
    questions = tqs_questions(snapshot)
    if not questions:
        raise NothingToExport("No generated questions to export")
    exam_term = _exam_term(snapshot)

    if format == "docx":
        buf = tqs_export_service.export_to_docx(
            questions, course_name=course_name, exam_title=exam_title, exam_term=exam_term,
            instructor_name=instructor_name, shuffle_choices=shuffle_choices,
            generate_versions=generate_versions, num_versions=num_versions,
            institution_name=inst, college_name=college,
        )
    elif format == "pdf":
        buf = tqs_export_service.export_to_pdf(
            escape_questions_for_pdf(questions),
            course_name=escape_text_for_pdf(course_name),
            exam_title=escape_text_for_pdf(exam_title),
            exam_term=exam_term,
            instructor_name=escape_text_for_pdf(instructor_name),
            shuffle_choices=shuffle_choices,
            generate_versions=generate_versions, num_versions=num_versions,
            institution_name=inst, college_name=college,
        )
    else:  # csv
        sanitized = sanitize_csv_buffer(tqs_export_service.export_to_csv(questions))
        buf = io.BytesIO(sanitized.getvalue().encode("utf-8"))

    course_code = snapshot["course"].get("course_code") or "Exam"
    return RenderedFile(buf, f"TQS_{course_code}_{exam_term}{_suffix(version_no)}.{format}", CONTENT_TYPES[format])


def render_tos(snapshot: dict, *, version_no: Optional[int] = None, branding: Optional[dict] = None) -> RenderedFile:
    slots = snapshot["tos_slots"]
    if not slots:
        raise NothingToExport("No TOS has been generated yet")

    # The template renderer expects positional outcome ids (0..n-1 in display
    # order), not database ids.
    outcomes = sorted(snapshot["outcomes"], key=lambda o: o["sort_order"])
    position = {o["id"]: i for i, o in enumerate(outcomes)}
    outcomes_for_export = [{"id": i, "text": o["description"], "hours": o["hours"]} for i, o in enumerate(outcomes)]
    assigned = [
        {
            "outcome_id": position[s["outcome_id"]],
            "outcome_text": s["outcome_text"],
            "bloom_level": s["bloom_level"],
            "question_type": s["display_label"],
            "points": s["points"],
        }
        for s in slots
    ]
    tos_items_matrix, _bloom_totals, points_matrix = generate_tos_from_assigned_slots(assigned)

    course = snapshot["course"]
    meta = {
        "name": course.get("instructor"),
        "subject_code": course.get("course_code"),
        "title": course.get("course_title"),
        "semester": course.get("semester"),
        "exam_term": _exam_term(snapshot),
        "academic_year": course.get("academic_year"),
        "schedule": "",
        "course": "",
        "exam_date": "",
        "course_content": "",
        "institution_name": (branding or {}).get("institution_name"),
        "college_name": (branding or {}).get("college_name"),
    }
    excel = export_tos_fixed_template(
        meta, outcomes_for_export, tos_items_matrix, len(assigned), sum(a["points"] for a in assigned),
        points_matrix=points_matrix,
    )
    course_code = course.get("course_code") or "TOS"
    return RenderedFile(excel, f"TOS_{course_code}_{_exam_term(snapshot)}{_suffix(version_no)}.xlsx", CONTENT_TYPES["xlsx"])


def render_test_paper(
    snapshot: dict, format: Literal["docx", "pdf"], *, version_no: Optional[int] = None, branding: Optional[dict] = None
) -> RenderedFile:
    """The printable test paper for the custodian: questions and choices only.
    Never contains an answer key, correct answers, rubrics or sample answers --
    the answer fields are blanked out of the data AND the answer-key section is
    switched off, so neither a renderer bug nor a flag mistake can leak them."""
    questions = tqs_questions(snapshot)
    if not questions:
        raise NothingToExport("No questions to print")
    for q in questions:
        for f in _ANSWER_FIELDS:
            q[f] = ""
    exam_term = _exam_term(snapshot)
    course = snapshot["course"]
    if format == "docx":
        buf = tqs_export_service.export_to_docx(
            questions, course_name=course.get("course_title") or None, exam_term=exam_term,
            instructor_name=course.get("instructor") or "", include_answer_key=False,
            institution_name=(branding or {}).get("institution_name"), college_name=(branding or {}).get("college_name"),
        )
    else:
        buf = tqs_export_service.export_to_pdf(
            escape_questions_for_pdf(questions),
            course_name=escape_text_for_pdf(course.get("course_title") or None),
            exam_term=exam_term,
            instructor_name=escape_text_for_pdf(course.get("instructor") or ""),
            include_answer_key=False,
            institution_name=(branding or {}).get("institution_name"), college_name=(branding or {}).get("college_name"),
        )
    code = course.get("course_code") or "Exam"
    return RenderedFile(buf, f"TestPaper_{code}_{exam_term}{_suffix(version_no)}.{format}", CONTENT_TYPES[format])
