from typing import Optional

from sqlalchemy.orm import Session

from models.question_type_cfg import QuestionTypeCfg
from models.tos import TosSlot


def exists_for_assessment(db: Session, assessment_id: int) -> bool:
    return db.query(TosSlot.slot_id).filter(TosSlot.assessment_id == assessment_id).first() is not None


def list_for_assessment(db: Session, assessment_id: int) -> list[TosSlot]:
    return db.query(TosSlot).filter(TosSlot.assessment_id == assessment_id).all()


def list_for_assessment_with_labels(db: Session, assessment_id: int) -> list[tuple]:
    """Each tos_slot paired with its question type's display label (joined through
    question_type_cfg) -- slots store the canonical id, but API responses must show
    the same free-text label the teacher configured, matching the old endpoints."""
    return (
        db.query(TosSlot, QuestionTypeCfg.display_label)
        .join(
            QuestionTypeCfg,
            (QuestionTypeCfg.assessment_id == TosSlot.assessment_id)
            & (QuestionTypeCfg.question_type == TosSlot.question_type),
        )
        .filter(TosSlot.assessment_id == assessment_id)
        .all()
    )


def get(db: Session, assessment_id: int, slot_id: str) -> Optional[TosSlot]:
    return db.get(TosSlot, (assessment_id, slot_id))


def replace_all(db: Session, assessment_id: int, slots: list[dict]) -> list[TosSlot]:
    """slots: [{slot_id, outcome_id, outcome_text, bloom_level, question_type (canonical), points}].
    Deletes any existing slots first -- the DB's ON DELETE CASCADE on questions.
    (assessment_id, slot_id) takes care of dropping their questions too.

    Does NOT commit -- the caller (TOS generate) commits once together with the
    assessment's status update, so delete+insert+status land in one transaction.
    """
    db.query(TosSlot).filter(TosSlot.assessment_id == assessment_id).delete()
    db.flush()
    created = []
    for s in slots:
        row = TosSlot(assessment_id=assessment_id, **s)
        db.add(row)
        created.append(row)
    db.flush()
    return created
