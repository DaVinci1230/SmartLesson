from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from services.question_type_service import (
    QuestionType,
    compute_question_type_totals,
    get_default_question_types,
    normalize_question_type,
    validate_question_type_distribution,
)
from api.db_mappers import question_type_cfg_to_response
from api.deps import enforce_edit_lock, get_assessment, get_db, require_author
from api.repositories import question_types as question_types_repo
from api.schemas import QuestionTypeResponse, QuestionTypeUpdateRequest, QuestionTypeUpdateResponse

# Router-level: every route here (current and future) is author-only, and
# write routes are refused while the assessment is under review.
router = APIRouter(prefix="/api/assessments/{assessment_id}/question-types", tags=["assessment-question-types"], dependencies=[Depends(require_author), Depends(enforce_edit_lock)])


def _default_response(qt: QuestionType) -> QuestionTypeResponse:
    return QuestionTypeResponse(
        id=qt.id, type=qt.type, items=qt.items,
        points_per_item=qt.points_per_item, total_points=qt.total_points(),
    )


@router.get("/defaults", response_model=list[QuestionTypeResponse])
def defaults():
    return [_default_response(qt) for qt in get_default_question_types()]


@router.get("", response_model=list[QuestionTypeResponse])
def get_question_types(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    rows = question_types_repo.list_for_assessment(db, assessment.id)
    if not rows:
        return [_default_response(qt) for qt in get_default_question_types()]
    return [question_type_cfg_to_response(r) for r in rows]


@router.put("", response_model=QuestionTypeUpdateResponse)
def put_question_types(
    body: QuestionTypeUpdateRequest, assessment=Depends(get_assessment), db: Session = Depends(get_db)
):
    question_types = [
        QuestionType(type=qt.type, items=qt.items, points_per_item=qt.points_per_item)
        for qt in body.question_types
    ]

    is_valid, errors = validate_question_type_distribution(question_types, body.total_test_items)
    if not is_valid:
        raise HTTPException(status_code=422, detail=errors)

    rows = []
    seen_canonical = set()
    for qt in question_types:
        canonical = normalize_question_type(qt.type)
        if canonical is None:
            raise HTTPException(
                status_code=422,
                detail=f"Unrecognized question type: {qt.type!r}. Must map to one of the 6 supported types.",
            )
        if canonical in seen_canonical:
            raise HTTPException(
                status_code=422,
                detail=f"'{qt.type}' and another configured type both normalize to '{canonical}'.",
            )
        seen_canonical.add(canonical)
        rows.append(
            {
                "question_type": canonical,
                "display_label": qt.type,
                "item_count": qt.items,
                "points_per_item": qt.points_per_item,
            }
        )

    created = question_types_repo.replace_all(db, assessment.id, rows)
    total_items, total_points = compute_question_type_totals(question_types)

    return QuestionTypeUpdateResponse(
        question_types=[question_type_cfg_to_response(c) for c in created],
        total_items=total_items,
        total_points=total_points,
    )
