from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from models.outcome import LearningOutcome


def list_for_assessment(db: Session, assessment_id: int) -> list[LearningOutcome]:
    return (
        db.query(LearningOutcome)
        .filter(LearningOutcome.assessment_id == assessment_id)
        .order_by(LearningOutcome.sort_order)
        .all()
    )


def get(db: Session, assessment_id: int, outcome_id: int) -> Optional[LearningOutcome]:
    o = db.get(LearningOutcome, outcome_id)
    if o is None or o.assessment_id != assessment_id:
        return None
    return o


def create(db: Session, assessment_id: int, text: str, hours: float) -> LearningOutcome:
    max_sort = (
        db.query(func.max(LearningOutcome.sort_order))
        .filter(LearningOutcome.assessment_id == assessment_id)
        .scalar()
    )
    outcome = LearningOutcome(
        assessment_id=assessment_id, description=text, hours=hours, sort_order=(max_sort or 0) + 1
    )
    db.add(outcome)
    db.commit()
    db.refresh(outcome)
    return outcome


def bulk_replace(db: Session, assessment_id: int, outcomes: list[tuple]) -> list[LearningOutcome]:
    """outcomes: list of (text, hours) tuples, in the desired final order."""
    db.query(LearningOutcome).filter(LearningOutcome.assessment_id == assessment_id).delete()
    db.flush()
    created = []
    for i, (text, hours) in enumerate(outcomes, start=1):
        o = LearningOutcome(assessment_id=assessment_id, description=text, hours=hours, sort_order=i)
        db.add(o)
        created.append(o)
    db.commit()
    for o in created:
        db.refresh(o)
    return created


def update(db: Session, outcome: LearningOutcome, text: Optional[str], hours: Optional[float]) -> LearningOutcome:
    if text is not None:
        outcome.description = text
    if hours is not None:
        outcome.hours = hours
    db.commit()
    db.refresh(outcome)
    return outcome


def delete(db: Session, outcome: LearningOutcome) -> None:
    db.delete(outcome)
    db.commit()
