from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from services.tqs_service import generate_question
from api.db_mappers import question_row_to_response
from api.deps import enforce_edit_lock, get_assessment, get_db, get_gemini_key, require_author
from api.repositories import questions as questions_repo
from api.schemas import DeleteResponse, QuestionResponse, QuestionUpdateRequest, UpdateResponse

# Router-level: every route here (current and future) is author-only, and
# write routes are refused while the assessment is under review.
router = APIRouter(prefix="/api/assessments/{assessment_id}/questions", tags=["assessment-questions"], dependencies=[Depends(require_author), Depends(enforce_edit_lock)])

_LOCKED_FIELDS_MESSAGE = (
    "Bloom level, question type, and points are defined by the TOS. Regenerate the TOS to change them."
)

# Which of the type-specific answer fields each canonical question type accepts.
# Differs from the old QuestionAPIService on purpose for "identification": that
# service only ever branched on MCQ / Short Answer / else(Essay, Problem Solving,
# Drawing) -- it had no dedicated Identification case, so an Identification
# question fell into the catch-all "else" and got sample_answer, not answer_key.
# This mapping deliberately groups identification with short_answer instead, per
# instruction -- flagged here since it's a real behavior change, not a port.
_ALLOWED_FIELDS_BY_TYPE = {
    "mcq": {"choices", "correct_answer"},
    "short_answer": {"answer_key"},
    "identification": {"answer_key"},
    "essay": {"sample_answer"},
    "problem_solving": {"sample_answer"},
    "drawing_diagram": {"sample_answer"},
}
_TYPE_SPECIFIC_FIELDS = {"choices", "correct_answer", "answer_key", "sample_answer"}


@router.get("", response_model=list[QuestionResponse])
def list_questions(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    rows = questions_repo.list_for_assessment(db, assessment.id)
    return [question_row_to_response(q, s, label) for q, s, label in rows]


@router.get("/{question_id}", response_model=QuestionResponse)
def get_question(question_id: int, assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    row = questions_repo.get_by_number(db, assessment.id, question_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Question {question_id} not found")
    question, slot, label = row
    return question_row_to_response(question, slot, label)


@router.put("/{question_id}", response_model=UpdateResponse)
def update_question(
    question_id: int,
    body: QuestionUpdateRequest,
    assessment=Depends(get_assessment),
    db: Session = Depends(get_db),
):
    row = questions_repo.get_by_number(db, assessment.id, question_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Question {question_id} not found")
    question, slot, label = row

    # QuestionUpdateRequest's own validators already cover text length, choices
    # count, correct_answer range, bloom_level enum, and points range. Note:
    # the request schema has no `question_type` field at all, so that part of
    # the "locked fields" rule can never actually be triggered today.
    update_data = body.model_dump(exclude_unset=True)

    # bloom_level/points are owned by tos_slots, not questions (3NF) -- a question
    # update must NOT silently rewrite the TOS blueprint. Identical values are a
    # no-op and accepted; a differing value is rejected outright.
    if "bloom_level" in update_data and update_data["bloom_level"] is not None:
        if update_data["bloom_level"] != slot.bloom_level:
            raise HTTPException(status_code=422, detail=_LOCKED_FIELDS_MESSAGE)
    if "points" in update_data and update_data["points"] is not None:
        if round(float(update_data["points"]), 2) != round(float(slot.points), 2):
            raise HTTPException(status_code=422, detail=_LOCKED_FIELDS_MESSAGE)

    # Type-specific answer fields: reject any field that doesn't belong to this
    # question's actual (canonical) type, restoring the old QuestionAPIService's
    # per-type gating (see _ALLOWED_FIELDS_BY_TYPE for the one deliberate change).
    allowed_fields = _ALLOWED_FIELDS_BY_TYPE.get(slot.question_type, set())
    for field in _TYPE_SPECIFIC_FIELDS:
        if field in update_data and update_data[field] is not None and field not in allowed_fields:
            raise HTTPException(
                status_code=422,
                detail=f"'{field}' is not applicable to question type '{slot.question_type}'.",
            )

    if "question_text" in update_data and update_data["question_text"] is not None:
        question.stem = update_data["question_text"].strip()
    if "choices" in update_data:
        choices = update_data["choices"]
        question.choices = [str(c).strip() for c in choices] if choices else choices
    if "correct_answer" in update_data:
        question.correct_answer = update_data["correct_answer"]
    if "answer_key" in update_data:
        answer_key = update_data["answer_key"]
        question.answer_key = answer_key.strip() if answer_key else answer_key
    if "sample_answer" in update_data:
        question.sample_answer = update_data["sample_answer"]

    db.commit()
    db.refresh(question)
    db.refresh(slot)

    return UpdateResponse(
        success=True,
        message=f"Question {question_id} updated successfully",
        data=question_row_to_response(question, slot, label),
        errors=[],
    )


@router.delete("/{question_id}", response_model=DeleteResponse)
def delete_question(question_id: int, assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    question = questions_repo.get_question_only(db, assessment.id, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail=f"Question {question_id} not found")
    questions_repo.delete(db, question)
    return DeleteResponse(success=True, message=f"Question {question_id} deleted")


@router.post("/{question_id}/regenerate", response_model=QuestionResponse)
def regenerate_question(
    question_id: int,
    assessment=Depends(get_assessment),
    db: Session = Depends(get_db),
    api_key: str = Depends(get_gemini_key),
):
    row = questions_repo.get_by_number(db, assessment.id, question_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Question {question_id} not found")
    question, slot, label = row

    slot_dict = {
        "slot_id": slot.slot_id,
        "outcome_id": slot.outcome_id,
        "outcome_text": slot.outcome_text,
        "bloom_level": slot.bloom_level,
        "question_type": label,
        "points": slot.points,
    }

    try:
        new_question = generate_question(slot_dict, api_key)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Regeneration failed: {e}")

    if not new_question:
        raise HTTPException(status_code=502, detail="Regeneration failed: AI did not return a usable question")

    # slot_id (and therefore question_number, via the unchanged question row) is
    # preserved -- this is an UPDATE of the existing row, never an insert.
    question.stem = new_question.get("question_text", "")
    question.choices = new_question.get("choices")
    question.correct_answer = new_question.get("correct_answer")
    question.answer_key = new_question.get("answer_key")
    question.sample_answer = new_question.get("sample_answer")
    question.regenerated = True
    db.commit()
    db.refresh(question)

    return question_row_to_response(question, slot, label)
