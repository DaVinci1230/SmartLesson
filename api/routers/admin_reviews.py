"""Admin: see and release held review claims (e.g. a reviewer is away or was
deactivated). No exam content -- ids, stages and people only."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from api import printing, reviews
from api.deps import get_db, require_admin
from api.review_schemas import AdminClaim, ReleaseRequest
from models.user import User

router = APIRouter(prefix="/api/admin/review-claims", tags=["admin-reviews"], dependencies=[Depends(require_admin)])


@router.get("", response_model=list[AdminClaim])
def list_claims(db: Session = Depends(get_db)):
    return reviews.held_claims(db)


@router.post("/{stage_id}/release", response_model=list[AdminClaim])
def release_claim(
    stage_id: int,
    request: Request,
    body: ReleaseRequest | None = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    reviews.admin_release(db, admin, stage_id, body.comment if body else None, request=request)
    db.commit()
    return reviews.held_claims(db)


@router.post("/print/{print_request_id}/release", response_model=list[AdminClaim])
def release_print_claim(
    print_request_id: int,
    request: Request,
    body: ReleaseRequest | None = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    printing.admin_release(db, admin, print_request_id, body.comment if body else None, request=request)
    db.commit()
    return reviews.held_claims(db)
