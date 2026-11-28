from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from services.tqs_service import generate_tqs, get_tqs_statistics
from api.db_mappers import missing_slot_to_response, question_row_to_response
from api.deps import enforce_edit_lock, get_assessment, get_db, get_gemini_key, require_author
from api.repositories import question_types as question_types_repo
from api.repositories import questions as questions_repo
from api.repositories import tos_slots as tos_slots_repo
from api.schemas import TQSGenerateRequest, TQSGenerateResponse, TQSStats

# Router-level: every route here (current and future) is author-only, and
# write routes are refused while the assessment is under review.
router = APIRouter(prefix="/api/assessments/{assessment_id}/tqs", tags=["assessment-tqs"], dependencies=[Depends(require_author), Depends(enforce_edit_lock)])


def _slot_dicts_with_labels(db: Session, assessment_id: int):
    """Slot dicts shaped exactly like the in-memory assigned_slots, using the
    display LABEL (not the canonical id) for question_type -- generate_batch_questions()
    normalizes it internally for prompt selection, and the alias map only recognizes
    the display forms ("short answer", "problem solving", ...), not the canonical
    underscored ids ("short_answer", ...). Passing canonical here would silently
    break prompt selection for 3 of the 6 types.
    """
    pairs = tos_slots_repo.list_for_assessment_with_labels(db, assessment_id)
    slot_dicts = [
        {
            "slot_id": slot.slot_id,
            "outcome_id": slot.outcome_id,
            "outcome_text": slot.outcome_text,
            "bloom_level": slot.bloom_level,
            "question_type": label,
            "points": slot.points,
        }
        for slot, label in pairs
    ]
    return slot_dicts, pairs


def _run_generation(slots: list, api_key: str, shuffle: bool, original_total_items: int = None) -> list:
    try:
        return generate_tqs(slots, api_key=api_key, shuffle=shuffle, original_total_items=original_total_items)
    except EnvironmentError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


def _persist_questions(db: Session, assessment_id: int, generated_questions: list, starting_number: int = None):
    rows = []
    for i, q in enumerate(generated_questions):
        number = starting_number + i if starting_number is not None else q["question_number"]
        rows.append(
            {
                "slot_id": q["slot_id"],
                "question_number": number,
                "stem": q.get("question_text", ""),
                "choices": q.get("choices"),
                "correct_answer": q.get("correct_answer"),
                "answer_key": q.get("answer_key"),
                "sample_answer": q.get("sample_answer"),
            }
        )
    return questions_repo.insert_batch_chunked(db, assessment_id, rows)


def _missing_slots_response(db: Session, assessment_id: int) -> list:
    missing = questions_repo.missing_slots(db, assessment_id)
    result = []
    for slot in missing:
        label = question_types_repo.label_for(db, assessment_id, slot.question_type)
        result.append(missing_slot_to_response(slot, label or slot.question_type))
    return result


def _stats_dict(db: Session, assessment_id: int) -> dict:
    """get_tqs_statistics() reads the old short keys "type"/"bloom" (not
    "question_type"/"bloom_level") -- matching the dual-key shape the
    in-memory questions always carried.
    """
    rows = questions_repo.list_for_assessment(db, assessment_id)
    plain = [{"type": label, "bloom": slot.bloom_level, "points": slot.points} for _q, slot, label in rows]
    return get_tqs_statistics(plain)


@router.post("/generate", response_model=TQSGenerateResponse)
def generate(
    body: TQSGenerateRequest,
    assessment=Depends(get_assessment),
    db: Session = Depends(get_db),
    api_key: str = Depends(get_gemini_key),
):
    slot_dicts, _pairs = _slot_dicts_with_labels(db, assessment.id)
    if not slot_dicts:
        raise HTTPException(status_code=409, detail="No TOS has been generated yet")

    # Gemini runs to completion with no DB transaction open at all.
    generated_questions = _run_generation(slot_dicts, api_key, body.shuffle, original_total_items=len(slot_dicts))

    questions_repo.delete_all_for_assessment(db, assessment.id)
    _persist_questions(db, assessment.id, generated_questions)
    assessment.status = "tqs_generated"
    db.commit()

    rows = questions_repo.list_for_assessment(db, assessment.id)
    return TQSGenerateResponse(
        questions=[question_row_to_response(q, s, label) for q, s, label in rows],
        stats=_stats_dict(db, assessment.id),
        missing_slots=_missing_slots_response(db, assessment.id),
    )


@router.post("/generate-missing", response_model=TQSGenerateResponse)
def generate_missing(
    assessment=Depends(get_assessment),
    db: Session = Depends(get_db),
    api_key: str = Depends(get_gemini_key),
):
    all_slot_dicts, _pairs = _slot_dicts_with_labels(db, assessment.id)
    if not all_slot_dicts:
        raise HTTPException(status_code=409, detail="No TOS has been generated yet")

    missing_slots_orm = questions_repo.missing_slots(db, assessment.id)
    missing_slot_ids = {s.slot_id for s in missing_slots_orm}
    missing_slot_dicts = [s for s in all_slot_dicts if s["slot_id"] in missing_slot_ids]

    if missing_slot_dicts:
        new_questions = _run_generation(
            missing_slot_dicts, api_key, shuffle=False, original_total_items=len(all_slot_dicts)
        )
        start = questions_repo.next_question_number(db, assessment.id)
        _persist_questions(db, assessment.id, new_questions, starting_number=start)
        assessment.status = "tqs_generated"
        db.commit()

    rows = questions_repo.list_for_assessment(db, assessment.id)
    return TQSGenerateResponse(
        questions=[question_row_to_response(q, s, label) for q, s, label in rows],
        stats=_stats_dict(db, assessment.id),
        missing_slots=_missing_slots_response(db, assessment.id),
    )


@router.get("/stats", response_model=TQSStats)
def stats(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    return TQSStats(**_stats_dict(db, assessment.id))
