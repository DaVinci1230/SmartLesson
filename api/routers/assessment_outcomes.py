from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from api.db_mappers import outcome_to_response
from api.deps import enforce_edit_lock, get_assessment, get_db, require_author
from api.repositories import outcomes as outcomes_repo
from api.repositories import tos_slots as tos_slots_repo
from api.schemas import MessageResponse, OutcomeBulkRequest, OutcomeCreateRequest, OutcomeResponse, OutcomeUpdateRequest

# Router-level: every route here (current and future) is author-only, and
# write routes are refused while the assessment is under review.
router = APIRouter(prefix="/api/assessments/{assessment_id}/outcomes", tags=["assessment-outcomes"], dependencies=[Depends(require_author), Depends(enforce_edit_lock)])

_REGEN_MESSAGE = "Regenerate the TOS to apply outcome changes."


def _guard_tos_exists(db: Session, assessment_id: int) -> None:
    if tos_slots_repo.exists_for_assessment(db, assessment_id):
        raise HTTPException(status_code=409, detail=_REGEN_MESSAGE)


@router.get("", response_model=list[OutcomeResponse])
def list_outcomes(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    return [outcome_to_response(o) for o in outcomes_repo.list_for_assessment(db, assessment.id)]


@router.post("", response_model=OutcomeResponse)
def create_outcome(
    body: OutcomeCreateRequest, assessment=Depends(get_assessment), db: Session = Depends(get_db)
):
    _guard_tos_exists(db, assessment.id)
    outcome = outcomes_repo.create(db, assessment.id, body.text, body.hours)
    return outcome_to_response(outcome)


@router.post("/bulk", response_model=list[OutcomeResponse])
def bulk_set_outcomes(
    body: OutcomeBulkRequest, assessment=Depends(get_assessment), db: Session = Depends(get_db)
):
    _guard_tos_exists(db, assessment.id)
    rows = outcomes_repo.bulk_replace(db, assessment.id, [(o.text, o.hours) for o in body.outcomes])
    return [outcome_to_response(o) for o in rows]


@router.put("/{outcome_id}", response_model=OutcomeResponse)
def update_outcome(
    outcome_id: int,
    body: OutcomeUpdateRequest,
    assessment=Depends(get_assessment),
    db: Session = Depends(get_db),
):
    _guard_tos_exists(db, assessment.id)
    outcome = outcomes_repo.get(db, assessment.id, outcome_id)
    if outcome is None:
        raise HTTPException(status_code=404, detail=f"Outcome {outcome_id} not found")
    outcome = outcomes_repo.update(db, outcome, body.text, body.hours)
    return outcome_to_response(outcome)


@router.delete("/{outcome_id}", response_model=MessageResponse)
def delete_outcome(outcome_id: int, assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    _guard_tos_exists(db, assessment.id)
    outcome = outcomes_repo.get(db, assessment.id, outcome_id)
    if outcome is None:
        raise HTTPException(status_code=404, detail=f"Outcome {outcome_id} not found")
    outcomes_repo.delete(db, outcome)
    return MessageResponse(message=f"Outcome {outcome_id} deleted")
