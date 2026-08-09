from fastapi import APIRouter, Depends, HTTPException

from services.question_type_service import (
    QuestionType,
    compute_question_type_totals,
    get_default_question_types,
    validate_question_type_distribution,
)
from api.deps import get_session_store
from api.schemas import QuestionTypeResponse, QuestionTypeUpdateRequest, QuestionTypeUpdateResponse

router = APIRouter(prefix="/api/question-types", tags=["question-types"])


def _to_response(qt: QuestionType) -> QuestionTypeResponse:
    return QuestionTypeResponse(
        id=qt.id, type=qt.type, items=qt.items,
        points_per_item=qt.points_per_item, total_points=qt.total_points(),
    )


@router.get("/defaults", response_model=list[QuestionTypeResponse])
def defaults():
    return [_to_response(qt) for qt in get_default_question_types()]


@router.get("", response_model=list[QuestionTypeResponse])
def get_question_types(store: dict = Depends(get_session_store)):
    stored = store.get("question_types")
    if stored is None:
        return [_to_response(qt) for qt in get_default_question_types()]
    return [_to_response(QuestionType.from_dict(d)) for d in stored]


@router.put("", response_model=QuestionTypeUpdateResponse)
def put_question_types(body: QuestionTypeUpdateRequest, store: dict = Depends(get_session_store)):
    question_types = [QuestionType(type=qt.type, items=qt.items, points_per_item=qt.points_per_item)
                       for qt in body.question_types]

    is_valid, errors = validate_question_type_distribution(question_types, body.total_test_items)
    if not is_valid:
        raise HTTPException(status_code=422, detail=errors)

    total_items, total_points = compute_question_type_totals(question_types)
    store["question_types"] = [qt.to_dict() for qt in question_types]

    return QuestionTypeUpdateResponse(
        question_types=[_to_response(qt) for qt in question_types],
        total_items=total_items,
        total_points=total_points,
    )
