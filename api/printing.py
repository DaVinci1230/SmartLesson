"""Custodian print queue (Phase D): the global queue of approved exams, claim
/ release, test-paper download (never the answer key), and Mark Printed.

Same rules as the review stages: one holder per job (row lock), only the
holder acts, every change is one transaction with a review_actions row, an
audit_log entry (ids only) and notifications.
"""
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from api import audit, notifications
from api.print_schemas import PrintCounts, PrintDetail, PrintQueueItem
from api.submission_schemas import ActorRef
from models.program import Program
from models.submission import ExamSubmission, PrintRequest, ReviewAction, ReviewStage, SubmissionVersion
from models.user import User


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Print job not found")


def _base(db: Session):
    return (
        db.query(PrintRequest, SubmissionVersion, ExamSubmission)
        .join(SubmissionVersion, SubmissionVersion.id == PrintRequest.version_id)
        .join(ExamSubmission, ExamSubmission.id == SubmissionVersion.submission_id)
        # Only jobs for the submission's current, approved (or printed) version.
        .filter(
            ExamSubmission.current_version_id == SubmissionVersion.id,
            ExamSubmission.status.in_(("approved", "printed")),
        )
    )


def _load(db: Session, pr_id: int, *, for_update: bool = False):
    q = _base(db).filter(PrintRequest.id == pr_id)
    if for_update:
        q = q.with_for_update(of=[PrintRequest, ExamSubmission])
    row = q.first()
    if row is None:
        raise _not_found()
    return row


def _claimed_at(db: Session, version_id: int) -> Optional[datetime]:
    return (
        db.query(func.max(ReviewAction.created_at))
        .filter(ReviewAction.version_id == version_id, ReviewAction.stage == "custodian", ReviewAction.action == "claim")
        .scalar()
    )


def _items(db: Session, rows) -> list[PrintQueueItem]:
    user_ids = set()
    for pr, _v, sub in rows:
        user_ids |= {sub.faculty_id, pr.claimed_by, pr.printed_by}
    user_ids.discard(None)
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()} if user_ids else {}
    programs = {p.id: p.code for p in db.query(Program).all()}
    approved = dict(
        db.query(ReviewStage.version_id, ReviewStage.acted_at)
        .filter(ReviewStage.version_id.in_([v.id for _, v, _ in rows] or [0]), ReviewStage.stage == "academic_office")
        .all()
    )

    def ref(uid):
        if uid is None:
            return None
        u = users.get(uid)
        return ActorRef(id=uid, full_name=u.full_name if u else f"User #{uid}", role=u.role if u else "")

    out = []
    for pr, version, sub in rows:
        course = (version.snapshot or {}).get("course", {})
        out.append(
            PrintQueueItem(
                print_request_id=pr.id,
                status=pr.status,
                submission_id=sub.id,
                submission_status=sub.status,
                version_no=version.version_no,
                course_code=course.get("course_code") or "",
                course_title=course.get("course_title") or "",
                exam_term=course.get("exam_term") or "",
                faculty=ref(sub.faculty_id),
                program_code=programs.get(sub.program_id, ""),
                copies=pr.copies,
                approved_at=approved.get(version.id),
                claimed_by=ref(pr.claimed_by),
                claimed_at=_claimed_at(db, version.id) if pr.claimed_by else None,
                printed_by=ref(pr.printed_by),
                printed_at=pr.printed_at,
                notes=pr.notes,
            )
        )
    return out


def queue(db: Session, user: User, tab: str) -> list[PrintQueueItem]:
    q = _base(db)
    if tab == "waiting":
        q = q.filter(PrintRequest.status == "pending").order_by(PrintRequest.id)
    elif tab == "printing":
        q = q.filter(PrintRequest.status == "on_process", PrintRequest.claimed_by == user.id).order_by(PrintRequest.id)
    else:
        q = q.filter(PrintRequest.status == "printed").order_by(PrintRequest.printed_at.desc()).limit(200)
    return _items(db, q.all())


def counts(db: Session, user: User) -> PrintCounts:
    q = _base(db)
    return PrintCounts(
        waiting=q.filter(PrintRequest.status == "pending").count(),
        printing=_base(db).filter(PrintRequest.status == "on_process", PrintRequest.claimed_by == user.id).count(),
        printed=_base(db).filter(PrintRequest.status == "printed").count(),
    )


def detail(db: Session, user: User, pr_id: int) -> PrintDetail:
    row = _load(db, pr_id)
    pr = row[0]
    mine = pr.status == "on_process" and pr.claimed_by == user.id
    return PrintDetail(
        item=_items(db, [row])[0],
        can_claim=pr.status == "pending",
        can_release=mine,
        can_mark_printed=mine,
        can_download=mine,
    )


def _record(db, sub, version, actor: User, action, *, from_status, to_status, comment=None):
    db.add(
        ReviewAction(
            submission_id=sub.id, version_id=version.id, stage="custodian", actor_id=actor.id, actor_role=actor.role,
            action=action, from_status=from_status, to_status=to_status, comment=comment,
        )
    )


def _audit(db, action, actor: User, pr, sub, version, request, **extra):
    audit.record(
        db, action, actor_id=actor.id, entity="print_request", entity_id=pr.id,
        details={"submission_id": sub.id, "version_no": version.version_no, **extra}, request=request,
    )


def _require_holder(db: Session, user: User, pr_id: int):
    pr, version, sub = _load(db, pr_id, for_update=True)
    if pr.status != "on_process" or pr.claimed_by != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the custodian who claimed this print job can do that."
        )
    return pr, version, sub


def claim(db: Session, user: User, pr_id: int, request=None) -> None:
    pr, version, sub = _load(db, pr_id, for_update=True)
    if pr.status == "on_process":
        holder = db.get(User, pr.claimed_by)
        who = "you" if pr.claimed_by == user.id else (holder.full_name if holder else "another custodian")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Already claimed by {who}.")
    if pr.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This print job is already printed.")
    pr.status = "on_process"
    pr.claimed_by = user.id
    _record(db, sub, version, user, "claim", from_status="pending", to_status="on_process")
    _audit(db, audit.PRINT_CLAIMED, user, pr, sub, version, request)


def _release(db, actor: User, pr, version, sub, comment, request) -> None:
    previous = pr.claimed_by
    pr.status = "pending"
    pr.claimed_by = None
    _record(db, sub, version, actor, "release", from_status="on_process", to_status="pending", comment=comment)
    _audit(db, audit.PRINT_RELEASED, actor, pr, sub, version, request, released_from_user_id=previous)


def release(db: Session, user: User, pr_id: int, request=None) -> None:
    pr, version, sub = _require_holder(db, user, pr_id)
    _release(db, user, pr, version, sub, None, request)


def admin_release(db: Session, admin: User, pr_id: int, comment: Optional[str], request=None) -> None:
    pr, version, sub = _load(db, pr_id, for_update=True)
    if pr.status != "on_process":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That print job isn't currently claimed.")
    _release(db, admin, pr, version, sub, (comment or "").strip() or "Claim released by an administrator.", request)
    notifications.on_claim_released(db, sub, version, "custodian", actor=admin)


def mark_printed(db: Session, user: User, pr_id: int, notes: Optional[str], request=None) -> None:
    pr, version, sub = _require_holder(db, user, pr_id)
    notes = (notes or "").strip() or None
    pr.status = "printed"
    pr.printed_by = user.id
    pr.printed_at = datetime.now(timezone.utc)
    pr.notes = notes
    sub.status = "printed"
    _record(db, sub, version, user, "mark_printed", from_status="on_process", to_status="printed", comment=notes)
    _audit(db, audit.PRINT_PRINTED, user, pr, sub, version, request, copies=pr.copies)
    notifications.on_printed(db, sub, version, pr.copies, actor=user)


def test_paper_version(db: Session, user: User, pr_id: int, fmt: str, request=None) -> SubmissionVersion:
    """Only the holder, while printing. Every download is audited."""
    pr, version, sub = _require_holder(db, user, pr_id)
    _audit(db, audit.PRINT_TEST_PAPER_DOWNLOADED, user, pr, sub, version, request, format=fmt)
    return version


def held_print_claims(db: Session):
    return _base(db).filter(PrintRequest.status == "on_process").order_by(PrintRequest.id).all()
