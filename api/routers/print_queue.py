"""Custodian print queue. Custodians only (router level)."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from api import printing
from api.deps import get_db, require_roles
from api.print_schemas import MarkPrintedRequest, PrintCounts, PrintDetail, PrintQueueItem, PrintTab
from models.user import User
from api.settings import export_branding
from services.snapshot_export import NothingToExport, render_test_paper

require_custodian = require_roles("custodian")

router = APIRouter(prefix="/api/print-queue", tags=["print-queue"], dependencies=[Depends(require_custodian)])


@router.get("", response_model=list[PrintQueueItem])
def list_print_jobs(tab: PrintTab = Query("waiting"), user: User = Depends(require_custodian), db: Session = Depends(get_db)):
    return printing.queue(db, user, tab)


@router.get("/counts", response_model=PrintCounts)
def print_counts(user: User = Depends(require_custodian), db: Session = Depends(get_db)):
    return printing.counts(db, user)


@router.get("/{pr_id}", response_model=PrintDetail)
def print_job(pr_id: int, user: User = Depends(require_custodian), db: Session = Depends(get_db)):
    return printing.detail(db, user, pr_id)


@router.post("/{pr_id}/claim", response_model=PrintDetail)
def claim(pr_id: int, request: Request, user: User = Depends(require_custodian), db: Session = Depends(get_db)):
    printing.claim(db, user, pr_id, request=request)
    db.commit()
    return printing.detail(db, user, pr_id)


@router.post("/{pr_id}/release", response_model=PrintDetail)
def release(pr_id: int, request: Request, user: User = Depends(require_custodian), db: Session = Depends(get_db)):
    printing.release(db, user, pr_id, request=request)
    db.commit()
    return printing.detail(db, user, pr_id)


@router.post("/{pr_id}/printed", response_model=PrintDetail)
def mark_printed(
    pr_id: int, request: Request, body: MarkPrintedRequest | None = None,
    user: User = Depends(require_custodian), db: Session = Depends(get_db),
):
    printing.mark_printed(db, user, pr_id, body.notes if body else None, request=request)
    db.commit()
    return printing.detail(db, user, pr_id)


@router.get("/{pr_id}/test-paper")
def test_paper(
    pr_id: int,
    request: Request,
    format: Literal["pdf", "docx"] = Query(...),
    user: User = Depends(require_custodian),
    db: Session = Depends(get_db),
):
    """The approved version's TEST PAPER ONLY: no answer key, correct answers,
    rubrics or sample answers. Audited on every download."""
    version = printing.test_paper_version(db, user, pr_id, format, request=request)
    try:
        rendered = render_test_paper(version.snapshot, format, version_no=version.version_no, branding=export_branding(db))
    except NothingToExport as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(e))
    db.commit()  # the audit entry
    return StreamingResponse(
        rendered.buffer,
        media_type=rendered.media_type,
        headers={"Content-Disposition": f'attachment; filename="{rendered.filename}"'},
    )
