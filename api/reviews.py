"""Reviewer side of the approval workflow: queues, claim/release, approve,
confirm & forward, deny.

Scoping: a pending stage belongs to the stage (and, for program_head, the
submission's program) -- never to a person -- so whoever currently holds the
role sees it, including a newly appointed program head.

Every state change is one transaction with its review_actions row(s) and an
audit_log entry (ids/workflow facts only, never exam content); callers commit.
Stage rows are locked FOR UPDATE, so two reviewers can't both claim or act.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from api import audit, notifications
from api.review_schemas import AdminClaim, ReviewCounts, ReviewDetail, ReviewQueueItem
from api.submission_schemas import ActorRef, PrintRequestInfo
from api.submissions import submission_detail
from models.program import Program
from models.submission import (
    DENY_COMMENT_MIN_LENGTH,
    NEXT_STAGE,
    REVIEWER_STAGE_BY_ROLE,
    STAGE_SEQ,
    ExamSubmission,
    PrintRequest,
    ReviewAction,
    ReviewStage,
    SubmissionVersion,
)
from models.user import User


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review item not found")


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


# ------------------------------------------------------------------ scope


def my_stage(user: User) -> str:
    return REVIEWER_STAGE_BY_ROLE[user.role]


def _scope_filters(query, user: User):
    query = query.filter(ReviewStage.stage == my_stage(user))
    if user.role == "program_head":
        query = query.filter(ExamSubmission.program_id == user.program_id)
    return query


def _in_scope(user: User, stage: ReviewStage, sub: ExamSubmission) -> bool:
    if REVIEWER_STAGE_BY_ROLE.get(user.role) != stage.stage:
        return False
    return user.role != "program_head" or sub.program_id == user.program_id


def _is_live(stage: ReviewStage, version: SubmissionVersion, sub: ExamSubmission) -> bool:
    """The stage is the submission's current, actionable stage."""
    return sub.status == "in_review" and sub.current_version_id == version.id and sub.current_stage == stage.stage


def _load(db: Session, stage_id: int, *, for_update: bool = False):
    q = (
        db.query(ReviewStage, SubmissionVersion, ExamSubmission)
        .join(SubmissionVersion, SubmissionVersion.id == ReviewStage.version_id)
        .join(ExamSubmission, ExamSubmission.id == SubmissionVersion.submission_id)
        .filter(ReviewStage.id == stage_id)
    )
    if for_update:
        q = q.with_for_update(of=[ReviewStage, ExamSubmission])
    row = q.first()
    if row is None:
        raise _not_found()
    return row


def _load_visible(db: Session, user: User, stage_id: int, *, for_update: bool = False):
    """404 unless the caller may see this stage: in scope and live, or it's
    their own history (they claimed or decided it)."""
    stage, version, sub = _load(db, stage_id, for_update=for_update)
    own = user.id in (stage.claimed_by, stage.acted_by)
    if not (own or (_in_scope(user, stage, sub) and _is_live(stage, version, sub))):
        raise _not_found()
    return stage, version, sub


# ------------------------------------------------------------------ queue


def _claimed_at(db: Session, stage: ReviewStage) -> Optional[datetime]:
    return (
        db.query(func.max(ReviewAction.created_at))
        .filter(ReviewAction.version_id == stage.version_id, ReviewAction.stage == stage.stage, ReviewAction.action == "claim")
        .scalar()
    )


def _items(db: Session, rows) -> list[ReviewQueueItem]:
    """rows: (ReviewStage, ExamSubmission, version_id, version_no, copies, submitted_at, course_json)."""
    user_ids = {sub.faculty_id for _, sub, *_ in rows} | {st.claimed_by for st, *_ in rows if st.claimed_by}
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()} if user_ids else {}
    program_ids = {sub.program_id for _, sub, *_ in rows}
    programs = {p.id: p.code for p in db.query(Program).filter(Program.id.in_(program_ids)).all()} if program_ids else {}

    def ref(uid):
        if uid is None:
            return None
        u = users.get(uid)
        return ActorRef(id=uid, full_name=u.full_name if u else f"User #{uid}", role=u.role if u else "")

    items = []
    for stage, sub, _vid, version_no, copies, submitted_at, course in rows:
        course = course or {}
        items.append(
            ReviewQueueItem(
                stage_id=stage.id,
                stage=stage.stage,
                stage_status=stage.status,
                submission_id=sub.id,
                submission_status=sub.status,
                version_no=version_no,
                course_code=course.get("course_code") or "",
                course_title=course.get("course_title") or "",
                exam_term=course.get("exam_term") or "",
                faculty=ref(sub.faculty_id),
                program_code=programs.get(sub.program_id, ""),
                copies_requested=copies,
                submitted_at=submitted_at,
                claimed_by=ref(stage.claimed_by),
                claimed_at=_claimed_at(db, stage) if stage.claimed_by else None,
                acted_at=stage.acted_at,
                comment=stage.comment,
            )
        )
    return items


def _queue_query(db: Session):
    return (
        db.query(
            ReviewStage,
            ExamSubmission,
            SubmissionVersion.id,
            SubmissionVersion.version_no,
            SubmissionVersion.copies_requested,
            SubmissionVersion.submitted_at,
            # Only the course block of the snapshot -- never questions -- for list rows.
            SubmissionVersion.snapshot["course"],
        )
        .join(SubmissionVersion, SubmissionVersion.id == ReviewStage.version_id)
        .join(ExamSubmission, ExamSubmission.id == SubmissionVersion.submission_id)
    )


def _live(query):
    return query.filter(
        ExamSubmission.status == "in_review",
        ExamSubmission.current_version_id == SubmissionVersion.id,
    )


def queue(db: Session, user: User, tab: str) -> list[ReviewQueueItem]:
    q = _queue_query(db)
    if tab == "waiting":
        q = _live(_scope_filters(q, user)).filter(ReviewStage.status == "pending").order_by(SubmissionVersion.submitted_at)
    elif tab == "in_progress":
        q = _live(_scope_filters(q, user)).filter(ReviewStage.status == "on_process", ReviewStage.claimed_by == user.id)
        q = q.order_by(SubmissionVersion.submitted_at)
    else:  # done
        q = q.filter(ReviewStage.acted_by == user.id).order_by(ReviewStage.acted_at.desc()).limit(200)
    return _items(db, q.all())


def counts(db: Session, user: User) -> ReviewCounts:
    base = _live(_scope_filters(_queue_query(db), user))
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    return ReviewCounts(
        waiting=base.filter(ReviewStage.status == "pending").count(),
        in_progress=base.filter(ReviewStage.status == "on_process", ReviewStage.claimed_by == user.id).count(),
        done_this_week=db.query(func.count(ReviewStage.id))
        .filter(ReviewStage.acted_by == user.id, ReviewStage.acted_at >= week_ago)
        .scalar(),
    )


def detail(db: Session, user: User, stage_id: int) -> ReviewDetail:
    stage, version, sub = _load_visible(db, user, stage_id)
    row = (
        _queue_query(db).filter(ReviewStage.id == stage.id).one()
    )
    item = _items(db, [row])[0]
    sd = submission_detail(db, sub.assessment_id)
    this_version = next(v for v in sd.versions if v.version_no == version.version_no)
    live = _is_live(stage, version, sub)
    pr = db.query(PrintRequest).filter(PrintRequest.version_id == version.id).first()
    return ReviewDetail(
        item=item,
        faculty_note=version.faculty_note,
        content_hash=version.content_hash,
        snapshot=version.snapshot,
        version_stages=this_version.stages,
        print_request=PrintRequestInfo(status=pr.status, copies=pr.copies, printed_at=pr.printed_at) if pr else None,
        history=sd.timeline,
        can_claim=live and stage.status == "pending" and _in_scope(user, stage, sub),
        can_act=live and stage.status == "on_process" and stage.claimed_by == user.id,
        can_release=live and stage.status == "on_process" and stage.claimed_by == user.id,
    )


def snapshot_for(db: Session, user: User, stage_id: int) -> SubmissionVersion:
    """For exports: same visibility as the detail view."""
    _, version, _ = _load_visible(db, user, stage_id)
    return version


# ------------------------------------------------------------------ actions


def _record(db, sub, version, stage_name, actor: User, action, *, from_status=None, to_status=None, comment=None):
    db.add(
        ReviewAction(
            submission_id=sub.id, version_id=version.id, stage=stage_name, actor_id=actor.id, actor_role=actor.role,
            action=action, from_status=from_status, to_status=to_status, comment=comment,
        )
    )


def _audit(db, action, actor: User, sub, version, stage_name, request, **extra):
    audit.record(
        db, action, actor_id=actor.id, entity="submission", entity_id=sub.id,
        details={"version_no": version.version_no, "stage": stage_name, **extra}, request=request,
    )


def _require_claimer(db: Session, user: User, stage_id: int):
    stage, version, sub = _load_visible(db, user, stage_id, for_update=True)
    if not _is_live(stage, version, sub):
        raise _conflict("This review stage is no longer active.")
    if stage.status != "on_process" or stage.claimed_by != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only the reviewer who claimed this item can act on it."
        )
    return stage, version, sub


def claim(db: Session, user: User, stage_id: int, request=None) -> None:
    stage, version, sub = _load_visible(db, user, stage_id, for_update=True)
    if not (_in_scope(user, stage, sub) and _is_live(stage, version, sub)):
        raise _not_found()
    if stage.status == "on_process":
        holder = db.get(User, stage.claimed_by)
        who = "you" if stage.claimed_by == user.id else (holder.full_name if holder else "another reviewer")
        raise _conflict(f"Already claimed by {who}.")
    if stage.status != "pending":
        raise _conflict("This review stage is no longer active.")
    stage.status = "on_process"
    stage.claimed_by = user.id
    _record(db, sub, version, stage.stage, user, "claim", from_status="pending", to_status="on_process")
    _audit(db, audit.REVIEW_CLAIMED, user, sub, version, stage.stage, request)
    notifications.on_claimed(db, sub, version, stage.stage, actor=user)


def _release(db: Session, actor: User, stage, version, sub, comment: Optional[str], request) -> None:
    previous_holder = stage.claimed_by
    stage.status = "pending"
    stage.claimed_by = None
    _record(db, sub, version, stage.stage, actor, "release", from_status="on_process", to_status="pending", comment=comment)
    _audit(db, audit.REVIEW_RELEASED, actor, sub, version, stage.stage, request, released_from_user_id=previous_holder)


def release(db: Session, user: User, stage_id: int, request=None) -> None:
    stage, version, sub = _require_claimer(db, user, stage_id)
    _release(db, user, stage, version, sub, None, request)


def admin_release(db: Session, admin: User, stage_id: int, comment: Optional[str], request=None) -> None:
    stage, version, sub = _load(db, stage_id, for_update=True)
    if not _is_live(stage, version, sub) or stage.status != "on_process":
        raise _conflict("That item isn't currently claimed.")
    _release(db, admin, stage, version, sub, (comment or "").strip() or "Claim released by an administrator.", request)
    notifications.on_claim_released(db, sub, version, stage.stage, actor=admin)


def approve(db: Session, user: User, stage_id: int, comment: Optional[str], request=None) -> None:
    stage, version, sub = _require_claimer(db, user, stage_id)
    comment = (comment or "").strip() or None
    now = datetime.now(timezone.utc)
    stage.status = "approved"
    stage.acted_by = user.id
    stage.acted_at = now
    stage.comment = comment

    if stage.stage == "academic_office":
        # "Confirm & Forward": the office confirms the requested copies (it
        # doesn't edit them -- if they're wrong, it denies) and hands off to print.
        stage.copies_confirmed = version.copies_requested
        _record(
            db, sub, version, stage.stage, user, "confirm_copies",
            comment=f"Confirmed {version.copies_requested} copies",
        )
        _record(db, sub, version, stage.stage, user, "approve", from_status="on_process", to_status="approved", comment=comment)
        sub.status = "approved"
        sub.current_stage = "custodian"
        pr = PrintRequest(version_id=version.id, copies=version.copies_requested, status="pending")
        db.add(pr)
        db.flush()
        _audit(
            db, audit.REVIEW_APPROVED, user, sub, version, stage.stage, request,
            next_stage="custodian", copies_confirmed=version.copies_requested, print_request_id=pr.id,
        )
        notifications.on_forwarded_to_print(db, sub, version, version.copies_requested, actor=user)
        return

    next_stage = NEXT_STAGE[stage.stage]
    _record(db, sub, version, stage.stage, user, "approve", from_status="on_process", to_status="approved", comment=comment)
    db.add(ReviewStage(version_id=version.id, stage=next_stage, seq=STAGE_SEQ[next_stage], status="pending"))
    sub.current_stage = next_stage
    _audit(db, audit.REVIEW_APPROVED, user, sub, version, stage.stage, request, next_stage=next_stage)
    notifications.on_approved(db, sub, version, stage.stage, next_stage, actor=user)


def deny(db: Session, user: User, stage_id: int, comment: str, request=None) -> None:
    comment = (comment or "").strip()
    if len(comment) < DENY_COMMENT_MIN_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"A comment of at least {DENY_COMMENT_MIN_LENGTH} characters is required to deny.",
        )
    stage, version, sub = _require_claimer(db, user, stage_id)
    stage.status = "denied"
    stage.acted_by = user.id
    stage.acted_at = datetime.now(timezone.utc)
    stage.comment = comment
    # Returns to the author: status 'denied' is not a locked status, so editing
    # unlocks, and no later stage is created. current_stage stays where it stopped.
    sub.status = "denied"
    _record(db, sub, version, stage.stage, user, "deny", from_status="on_process", to_status="denied", comment=comment)
    _audit(db, audit.REVIEW_DENIED, user, sub, version, stage.stage, request)
    notifications.on_denied(db, sub, version, stage.stage, actor=user)


# ------------------------------------------------------------------ admin


def held_claims(db: Session) -> list[AdminClaim]:
    """Review-stage claims and custodian print claims currently held."""
    from api.printing import _claimed_at as print_claimed_at, held_print_claims

    rows = (
        db.query(ReviewStage, SubmissionVersion.version_no, ExamSubmission)
        .join(SubmissionVersion, SubmissionVersion.id == ReviewStage.version_id)
        .join(ExamSubmission, ExamSubmission.id == SubmissionVersion.submission_id)
        .filter(
            ReviewStage.status == "on_process",
            ExamSubmission.status == "in_review",
            ExamSubmission.current_version_id == SubmissionVersion.id,
        )
        .order_by(ReviewStage.id)
        .all()
    )
    users = {u.id: u for u in db.query(User).filter(User.id.in_({s.claimed_by for s, _, _ in rows})).all()} if rows else {}
    programs = {p.id: p.code for p in db.query(Program).all()}
    out = []
    for stage, version_no, sub in rows:
        u = users.get(stage.claimed_by)
        out.append(
            AdminClaim(
                kind="review",
                id=stage.id,
                stage=stage.stage,
                submission_id=sub.id,
                version_no=version_no,
                program_code=programs.get(sub.program_id, ""),
                claimed_by=ActorRef(id=stage.claimed_by, full_name=u.full_name if u else "?", role=u.role if u else ""),
                claimed_at=_claimed_at(db, stage),
            )
        )
    for pr, version, sub in held_print_claims(db):
        u = db.get(User, pr.claimed_by)
        out.append(
            AdminClaim(
                kind="print",
                id=pr.id,
                stage="custodian",
                submission_id=sub.id,
                version_no=version.version_no,
                program_code=programs.get(sub.program_id, ""),
                claimed_by=ActorRef(id=pr.claimed_by, full_name=u.full_name if u else "?", role=u.role if u else ""),
                claimed_at=print_claimed_at(db, version.id),
            )
        )
    return out
