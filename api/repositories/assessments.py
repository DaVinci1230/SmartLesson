from typing import Optional

from sqlalchemy.orm import Session

from models.assessment import Assessment

COURSE_DETAIL_FIELDS = (
    "course_code", "course_title", "semester", "academic_year",
    "instructor", "total_hours", "exam_term",
)


def create(db: Session, user_id: int, course_details: dict) -> Assessment:
    assessment = Assessment(user_id=user_id, **{f: course_details[f] for f in COURSE_DETAIL_FIELDS})
    db.add(assessment)
    db.commit()
    db.refresh(assessment)
    return assessment


def list_for_user(db: Session, user_id: int) -> list[Assessment]:
    return (
        db.query(Assessment)
        .filter(Assessment.user_id == user_id)
        .order_by(Assessment.created_at.desc())
        .all()
    )


def get_for_user(db: Session, assessment_id: int, user_id: int) -> Optional[Assessment]:
    a = db.get(Assessment, assessment_id)
    if a is None or a.user_id != user_id:
        return None
    return a


def delete(db: Session, assessment: Assessment) -> None:
    db.delete(assessment)
    db.commit()


def set_status(db: Session, assessment: Assessment, status: str) -> None:
    assessment.status = status
    db.commit()


def update_course_details(db: Session, assessment: Assessment, data: dict) -> Assessment:
    for field in COURSE_DETAIL_FIELDS:
        if field in data:
            setattr(assessment, field, data[field])
    db.commit()
    db.refresh(assessment)
    return assessment


def set_syllabus_outcomes(db: Session, assessment: Assessment, outcomes: list, exam_term: str) -> None:
    assessment.extracted_syllabus_outcomes = {"learning_outcomes": outcomes, "exam_term": exam_term}
    db.commit()


def set_syllabus_filename(db: Session, assessment: Assessment, filename: str) -> None:
    assessment.syllabus_filename = filename
    db.commit()


def set_uploaded_tos_raw(db: Session, assessment: Assessment, data: dict) -> None:
    assessment.uploaded_tos_raw = data
    db.commit()
