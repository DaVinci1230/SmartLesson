from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_session_store
from api.schemas import (
    OutcomeBulkRequest,
    OutcomeCreateRequest,
    OutcomeResponse,
    OutcomeUpdateRequest,
)
from api.schemas import MessageResponse

router = APIRouter(prefix="/api/outcomes", tags=["outcomes"])


def _next_id(outcomes: list) -> int:
    return max((o["id"] for o in outcomes), default=-1) + 1


@router.get("", response_model=list[OutcomeResponse])
def list_outcomes(store: dict = Depends(get_session_store)):
    return store.get("outcomes", [])


@router.post("", response_model=OutcomeResponse)
def create_outcome(body: OutcomeCreateRequest, store: dict = Depends(get_session_store)):
    outcomes = store.setdefault("outcomes", [])
    new_outcome = {"id": _next_id(outcomes), "text": body.text, "hours": body.hours}
    outcomes.append(new_outcome)
    return new_outcome


@router.post("/bulk", response_model=list[OutcomeResponse])
def bulk_set_outcomes(body: OutcomeBulkRequest, store: dict = Depends(get_session_store)):
    outcomes = [{"id": i, "text": o.text, "hours": o.hours} for i, o in enumerate(body.outcomes)]
    store["outcomes"] = outcomes
    return outcomes


@router.put("/{outcome_id}", response_model=OutcomeResponse)
def update_outcome(outcome_id: int, body: OutcomeUpdateRequest, store: dict = Depends(get_session_store)):
    for outcome in store.get("outcomes", []):
        if outcome["id"] == outcome_id:
            if body.text is not None:
                outcome["text"] = body.text
            if body.hours is not None:
                outcome["hours"] = body.hours
            return outcome
    raise HTTPException(status_code=404, detail=f"Outcome {outcome_id} not found")


@router.delete("/{outcome_id}", response_model=MessageResponse)
def delete_outcome(outcome_id: int, store: dict = Depends(get_session_store)):
    outcomes = store.get("outcomes", [])
    remaining = [o for o in outcomes if o["id"] != outcome_id]
    if len(remaining) == len(outcomes):
        raise HTTPException(status_code=404, detail=f"Outcome {outcome_id} not found")
    store["outcomes"] = remaining
    return MessageResponse(message=f"Outcome {outcome_id} deleted")
