from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models.question import Question
from models.question_type_cfg import QuestionTypeCfg
from models.tos import TosSlot


def _joined_query(db: Session, assessment_id: int):
    return (
        db.query(Question, TosSlot, QuestionTypeCfg.display_label)
        .join(
            TosSlot,
            (TosSlot.assessment_id == Question.assessment_id) & (TosSlot.slot_id == Question.slot_id),
        )
        .join(
            QuestionTypeCfg,
            (QuestionTypeCfg.assessment_id == TosSlot.assessment_id)
            & (QuestionTypeCfg.question_type == TosSlot.question_type),
        )
        .filter(Question.assessment_id == assessment_id)
    )


def list_for_assessment(db: Session, assessment_id: int) -> list[tuple]:
    """Each row: (Question, TosSlot, display_label), ordered by question_number."""
    return _joined_query(db, assessment_id).order_by(Question.question_number).all()


def get_by_number(db: Session, assessment_id: int, question_number: int) -> Optional[tuple]:
    return _joined_query(db, assessment_id).filter(Question.question_number == question_number).first()


def get_question_only(db: Session, assessment_id: int, question_number: int) -> Optional[Question]:
    return (
        db.query(Question)
        .filter(Question.assessment_id == assessment_id, Question.question_number == question_number)
        .first()
    )


def missing_slots(db: Session, assessment_id: int) -> list[TosSlot]:
    """tos_slots with no matching question row yet."""
    covered = select(Question.slot_id).where(Question.assessment_id == assessment_id)
    return (
        db.query(TosSlot)
        .filter(TosSlot.assessment_id == assessment_id, ~TosSlot.slot_id.in_(covered))
        .all()
    )


def next_question_number(db: Session, assessment_id: int) -> int:
    max_num = (
        db.query(func.max(Question.question_number))
        .filter(Question.assessment_id == assessment_id)
        .scalar()
    )
    return (max_num or 0) + 1


def delete_all_for_assessment(db: Session, assessment_id: int) -> None:
    db.query(Question).filter(Question.assessment_id == assessment_id).delete()
    db.commit()


def insert_batch_chunked(db: Session, assessment_id: int, rows: list[dict], chunk_size: int = 10) -> list[Question]:
    """rows: [{slot_id, question_number, stem, choices, correct_answer, answer_key, sample_answer}].
    Commits after each chunk so a failure partway through doesn't lose already-written
    questions -- the Gemini calls that produced `rows` already fully completed before
    this is ever invoked; no DB transaction is open during any of them.
    """
    created = []
    for i in range(0, len(rows), chunk_size):
        chunk = rows[i : i + chunk_size]
        for r in chunk:
            q = Question(assessment_id=assessment_id, **r)
            db.add(q)
            created.append(q)
        db.commit()
    for q in created:
        db.refresh(q)
    return created


def update(db: Session, question: Question, fields: dict) -> Question:
    for k, v in fields.items():
        setattr(question, k, v)
    db.commit()
    db.refresh(question)
    return question


def delete(db: Session, question: Question) -> None:
    assessment_id = question.assessment_id
    db.delete(question)
    db.commit()
    _renumber(db, assessment_id)


def _renumber(db: Session, assessment_id: int) -> None:
    """Re-pack question_number to a contiguous 1..N after a delete. Flushes one
    row at a time (ascending) so no intermediate UPDATE collides with
    uq_questions_assessment_number -- each target number was just vacated by
    the previous row in this same ascending pass.
    """
    rows = (
        db.query(Question)
        .filter(Question.assessment_id == assessment_id)
        .order_by(Question.question_number)
        .all()
    )
    for i, q in enumerate(rows, start=1):
        if q.question_number != i:
            q.question_number = i
            db.flush()
    db.commit()
