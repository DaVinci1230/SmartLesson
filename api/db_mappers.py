"""Builds the exact same Pydantic response shapes as api/mappers.py and
api/routers/*.py's in-memory builders, but sourced from ORM rows + joins
instead of session-store dicts. See api/repositories/ for the queries that
produce the (Question, TosSlot, display_label) tuples these expect.
"""
from api.schemas import MissingSlot, OutcomeResponse, QuestionResponse, QuestionTypeResponse, TOSSlotResponse


def outcome_to_response(o) -> OutcomeResponse:
    return OutcomeResponse(id=o.id, text=o.description, hours=o.hours)


def question_type_cfg_to_response(qt) -> QuestionTypeResponse:
    return QuestionTypeResponse(
        id=str(qt.id),
        type=qt.display_label,
        items=qt.item_count,
        points_per_item=qt.points_per_item,
        total_points=qt.item_count * qt.points_per_item,
    )


def tos_slot_to_response(slot, display_label: str) -> TOSSlotResponse:
    return TOSSlotResponse(
        slot_id=slot.slot_id,
        outcome_id=slot.outcome_id,
        bloom_level=slot.bloom_level,
        question_type=display_label,
        item_count=1,
        points=slot.points,
    )


def missing_slot_to_response(slot, display_label: str) -> MissingSlot:
    return MissingSlot(
        slot_id=slot.slot_id,
        outcome_id=slot.outcome_id,
        outcome_text=slot.outcome_text,
        bloom_level=slot.bloom_level,
        question_type=display_label,
        points=slot.points,
    )


def question_row_to_response(question, slot, display_label: str) -> QuestionResponse:
    return QuestionResponse(
        question_number=question.question_number,
        slot_id=question.slot_id,
        type=display_label,
        question_text=question.stem,
        bloom_level=slot.bloom_level,
        points=slot.points,
        outcome_text=slot.outcome_text,
        choices=question.choices,
        correct_answer=question.correct_answer,
        answer_key=question.answer_key,
        sample_answer=question.sample_answer,
        created_at=question.created_at.isoformat() if question.created_at else None,
        updated_at=question.updated_at.isoformat() if question.updated_at else None,
    )
