"""Author side of the approval workflow: readiness, submit, withdraw, status,
and exports rendered from a frozen version.

Deliberately NOT guarded by enforce_edit_lock (submit/withdraw are how the
lock is entered and left); everything here is still owner-only via
get_assessment, and author-only at router level.
"""
from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from api import submissions
from api.deps import get_assessment, get_db, require_author
from api.submission_schemas import ReadinessResponse, SubmissionDetail, SubmitRequest, WithdrawRequest
from models.submission import LOCKED_STATUSES
from models.user import User
from api.settings import export_branding
from services.snapshot_export import NothingToExport, RenderedFile, render_tos, render_tqs

router = APIRouter(
    prefix="/api/assessments/{assessment_id}",
    tags=["assessment-submission"],
    dependencies=[Depends(require_author)],
)


def _file(rendered: RenderedFile) -> StreamingResponse:
    return StreamingResponse(
        rendered.buffer,
        media_type=rendered.media_type,
        headers={"Content-Disposition": f'attachment; filename="{rendered.filename}"'},
    )


@router.get("/submission-readiness", response_model=ReadinessResponse)
def submission_readiness(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    checklist = submissions.readiness_checklist(db, assessment)
    sub = submissions.latest_submission(db, assessment.id)
    ready = all(i.ok for i in checklist)
    return ReadinessResponse(
        ready=ready,
        can_submit=ready and not (sub and sub.status in LOCKED_STATUSES),
        submission_status=sub.status if sub else None,
        checklist=checklist,
    )


@router.post("/submit", response_model=SubmissionDetail)
def submit(
    body: SubmitRequest,
    request: Request,
    assessment=Depends(get_assessment),
    user: User = Depends(require_author),
    db: Session = Depends(get_db),
):
    submissions.submit(
        db, assessment, user, copies_requested=body.copies_requested, faculty_note=body.faculty_note, request=request
    )
    db.commit()
    return submissions.submission_detail(db, assessment.id)


@router.post("/withdraw", response_model=SubmissionDetail)
def withdraw(
    request: Request,
    body: Optional[WithdrawRequest] = Body(None),
    assessment=Depends(get_assessment),
    user: User = Depends(require_author),
    db: Session = Depends(get_db),
):
    submissions.withdraw(db, assessment, user, comment=body.comment if body else None, request=request)
    db.commit()
    return submissions.submission_detail(db, assessment.id)


@router.get("/submission", response_model=SubmissionDetail)
def submission_status(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    return submissions.submission_detail(db, assessment.id)


def _version_or_404(db: Session, assessment_id: int, version_no: int):
    version = submissions.get_version(db, assessment_id, version_no)
    if version is None:
        raise HTTPException(status_code=404, detail="Version not found")
    return version


@router.get("/versions/{version_no}/tos/export")
def export_version_tos(version_no: int, assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    """The TOS exactly as submitted in that version (from the frozen snapshot)."""
    version = _version_or_404(db, assessment.id, version_no)
    try:
        return _file(render_tos(version.snapshot, version_no=version.version_no, branding=export_branding(db)))
    except NothingToExport as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/versions/{version_no}/tqs/export")
def export_version_tqs(
    version_no: int,
    format: Literal["docx", "pdf", "csv"] = Query(...),
    assessment=Depends(get_assessment),
    db: Session = Depends(get_db),
):
    """The question set exactly as submitted in that version (from the frozen snapshot)."""
    version = _version_or_404(db, assessment.id, version_no)
    try:
        return _file(render_tqs(version.snapshot, format, version_no=version.version_no, branding=export_branding(db)))
    except NothingToExport as e:
        raise HTTPException(status_code=409, detail=str(e))
