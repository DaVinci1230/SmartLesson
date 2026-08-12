from fastapi import APIRouter, Depends, HTTPException

from services.tqs_service import generate_tqs, get_tqs_statistics
from api.deps import get_session_store, get_gemini_key
from api.mappers import question_to_response
from api.schemas import MissingSlot, TQSGenerateRequest, TQSGenerateResponse, TQSStats

router = APIRouter(prefix="/api/tqs", tags=["tqs"])


def _compute_missing_slots(assigned_slots: list, questions: list) -> list:
    covered = {q["slot_id"] for q in questions}
    return [
        MissingSlot(
            slot_id=s["slot_id"], outcome_id=s["outcome_id"], outcome_text=s["outcome_text"],
            bloom_level=s["bloom_level"], question_type=s["question_type"], points=s["points"],
        )
        for s in assigned_slots if s["slot_id"] not in covered
    ]


def _run_generation(slots: list, api_key: str, shuffle: bool, original_total_items: int = None) -> list:
    try:
        return generate_tqs(slots, api_key=api_key, shuffle=shuffle, original_total_items=original_total_items)
    except EnvironmentError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.post("/generate", response_model=TQSGenerateResponse)
def generate(
    body: TQSGenerateRequest,
    store: dict = Depends(get_session_store),
    api_key: str = Depends(get_gemini_key),
):
    tos = store.get("tos")
    if not tos or not tos.get("assigned_slots"):
        raise HTTPException(status_code=409, detail="No TOS has been generated yet")

    questions = _run_generation(
        tos["assigned_slots"], api_key, body.shuffle,
        original_total_items=len(tos["assigned_slots"]),
    )

    store["generated_tqs"] = questions
    stats = get_tqs_statistics(questions)
    store["tqs_stats"] = stats

    return TQSGenerateResponse(
        questions=[question_to_response(q) for q in questions],
        stats=stats,
        missing_slots=_compute_missing_slots(tos["assigned_slots"], questions),
    )


@router.post("/generate-missing", response_model=TQSGenerateResponse)
def generate_missing(
    store: dict = Depends(get_session_store),
    api_key: str = Depends(get_gemini_key),
):
    tos = store.get("tos")
    if not tos or not tos.get("assigned_slots"):
        raise HTTPException(status_code=409, detail="No TOS has been generated yet")

    existing = store.get("generated_tqs", [])
    missing = _compute_missing_slots(tos["assigned_slots"], existing)

    if missing:
        missing_slot_dicts = [
            s for s in tos["assigned_slots"] if s["slot_id"] in {m.slot_id for m in missing}
        ]
        # original_total_items is the FULL exam size (not len(missing_slot_dicts))
        # so the missing-percentage abort threshold judges this retry against the
        # whole exam, not against however few slots happen to still be missing.
        new_questions = _run_generation(
            missing_slot_dicts, api_key, shuffle=False,
            original_total_items=len(tos["assigned_slots"]),
        )
        merged = existing + new_questions
        for i, q in enumerate(merged, start=1):
            q["question_number"] = i
        store["generated_tqs"] = merged
    else:
        merged = existing

    stats = get_tqs_statistics(merged)
    store["tqs_stats"] = stats

    return TQSGenerateResponse(
        questions=[question_to_response(q) for q in merged],
        stats=stats,
        missing_slots=_compute_missing_slots(tos["assigned_slots"], merged),
    )


@router.get("/stats", response_model=TQSStats)
def stats(store: dict = Depends(get_session_store)):
    cached = store.get("tqs_stats")
    if cached is not None:
        return TQSStats(**cached)
    return TQSStats(**get_tqs_statistics(store.get("generated_tqs", [])))
