"""Reviewer queues and actions. Program heads, QA officers and Academic Office
only (router level); per-item scoping (stage + program) is in api/reviews.py."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from api import reviews
from api.deps import get_db, require_roles
from api.review_schemas import ApproveRequest, DenyRequest, ReviewCounts, ReviewDetail, ReviewQueueItem, ReviewTab
from models.submission import REVIEWER_STAGE_BY_ROLE
from models.user import User
from api.settings import export_branding
from services.snapshot_export import NothingToExport, RenderedFile, render_tos, render_tqs

require_reviewer = require_roles(*REVIEWER_STAGE_BY_ROLE)

router = APIRouter(prefix="/api/reviews", tags=["reviews"], dependencies=[Depends(require_reviewer)])


def _file(rendered: RenderedFile) -> StreamingResponse:
    return StreamingResponse(
        rendered.buffer,
        media_type=rendered.media_type,
        headers={"Content-Disposition": f'attachment; filename="{rendered.filename}"'},
    )


@router.get("", response_model=list[ReviewQueueItem])
def list_reviews(
    tab: ReviewTab = Query("waiting"), user: User = Depends(require_reviewer), db: Session = Depends(get_db)
):
    return reviews.queue(db, user, tab)


@router.get("/counts", response_model=ReviewCounts)
def review_counts(user: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    return reviews.counts(db, user)


@router.get("/{stage_id}", response_model=ReviewDetail)
def review_detail(stage_id: int, user: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    return reviews.detail(db, user, stage_id)


@router.get("/{stage_id}/tos/export")
def review_tos_export(stage_id: int, user: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    version = reviews.snapshot_for(db, user, stage_id)
    try:
        return _file(render_tos(version.snapshot, version_no=version.version_no, branding=export_branding(db)))
    except NothingToExport as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/{stage_id}/tqs/export")
def review_tqs_export(
    stage_id: int,
    format: Literal["docx", "pdf", "csv"] = Query(...),
    user: User = Depends(require_reviewer),
    db: Session = Depends(get_db),
):
    version = reviews.snapshot_for(db, user, stage_id)
    try:
        return _file(render_tqs(version.snapshot, format, version_no=version.version_no, branding=export_branding(db)))
    except NothingToExport as e:
        raise HTTPException(status_code=409, detail=str(e))


def _act(fn, db: Session, user: User, stage_id: int, *args, request: Request) -> ReviewDetail:
    fn(db, user, stage_id, *args, request=request)
    db.commit()
    return reviews.detail(db, user, stage_id)


@router.post("/{stage_id}/claim", response_model=ReviewDetail)
def claim(stage_id: int, request: Request, user: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    return _act(reviews.claim, db, user, stage_id, request=request)


@router.post("/{stage_id}/release", response_model=ReviewDetail)
def release(stage_id: int, request: Request, user: User = Depends(require_reviewer), db: Session = Depends(get_db)):
    return _act(reviews.release, db, user, stage_id, request=request)


@router.post("/{stage_id}/approve", response_model=ReviewDetail)
def approve(
    stage_id: int, request: Request, body: ApproveRequest | None = None,
    user: User = Depends(require_reviewer), db: Session = Depends(get_db),
):
    """Approve and forward. At the Academic Office stage this is "Confirm &
    Forward": copies confirmed as requested, submission approved, print request
    created for the custodian."""
    return _act(reviews.approve, db, user, stage_id, body.comment if body else None, request=request)


@router.post("/{stage_id}/deny", response_model=ReviewDetail)
def deny(
    stage_id: int, body: DenyRequest, request: Request,
    user: User = Depends(require_reviewer), db: Session = Depends(get_db),
):
    return _act(reviews.deny, db, user, stage_id, body.comment, request=request)
