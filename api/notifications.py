"""In-app notifications: who gets told what, at each workflow event.

Recipients are "all ACTIVE users of a stage": the program's program head for
the program_head stage, and everyone with the role for qa_officer /
academic_office / custodian. The actor is never notified of their own action.

Messages carry identifiers only -- course code, exam term, version, stage and
role names, faculty name, copies. Never questions, answers, outcomes, reviewer
comments or faculty notes (the tracker shows comments to those allowed).

Rows are added to the caller's session; they commit with the action itself.
"""
from datetime import datetime, timezone
from typing import Iterable, Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from models.notification import Notification
from models.submission import REVIEWER_STAGE_BY_ROLE, ExamSubmission, PrintRequest, ReviewStage, SubmissionVersion
from models.user import User

STAGE_TITLE = {
    "program_head": "Program Head",
    "qa_officer": "QA Officer",
    "academic_office": "Academic Office",
    "custodian": "Custodian",
}


# ------------------------------------------------------------------ recipients


def stage_user_ids(db: Session, stage: str, program_id: Optional[int]) -> list[int]:
    q = db.query(User.id).filter(User.is_active.is_(True), User.role == stage)
    if stage == "program_head":
        q = q.filter(User.program_id == program_id)
    return [uid for (uid,) in q.all()]


def _notify(db: Session, recipients: Iterable[int], type_: str, sub: ExamSubmission, title: str, body: str, *, actor: User) -> None:
    for uid in sorted(set(recipients) - {actor.id}):
        db.add(Notification(recipient_id=uid, type=type_, submission_id=sub.id, title=title, body=body))


def _ref(version: SubmissionVersion) -> str:
    """e.g. 'CS101 (Midterm) v2' -- identifiers only."""
    course = (version.snapshot or {}).get("course", {})
    code = course.get("course_code") or "Untitled exam"
    term = course.get("exam_term")
    return f"{code}{f' ({term})' if term else ''} v{version.version_no}"


# ------------------------------------------------------------------ events


def on_submitted(db, sub, version, first_stage: str, *, actor: User, resubmission: bool) -> None:
    verb = "resubmitted" if resubmission else "submitted"
    _notify(
        db, stage_user_ids(db, first_stage, sub.program_id), "review_waiting", sub,
        f"New exam to review: {_ref(version)}",
        f"{actor.full_name} {verb} {_ref(version)}. It is waiting at the {STAGE_TITLE[first_stage]} stage.",
        actor=actor,
    )


def on_claimed(db, sub, version, stage: str, *, actor: User) -> None:
    _notify(
        db, [sub.faculty_id], "claimed", sub,
        "Your exam is being reviewed",
        f"Your exam {_ref(version)} is being reviewed by the {STAGE_TITLE[stage]}.",
        actor=actor,
    )


def on_approved(db, sub, version, stage: str, next_stage: str, *, actor: User) -> None:
    _notify(
        db, [sub.faculty_id], "approved", sub,
        f"Approved by the {STAGE_TITLE[stage]}",
        f"Your exam {_ref(version)} was approved by the {STAGE_TITLE[stage]} and forwarded to the {STAGE_TITLE[next_stage]}.",
        actor=actor,
    )
    _notify(
        db, stage_user_ids(db, next_stage, sub.program_id), "review_waiting", sub,
        f"New exam to review: {_ref(version)}",
        f"{_ref(version)} was approved by the {STAGE_TITLE[stage]} and is waiting at the {STAGE_TITLE[next_stage]} stage.",
        actor=actor,
    )


def on_denied(db, sub, version, stage: str, *, actor: User) -> None:
    # The comment itself is NOT included -- the faculty reads it on the tracker.
    _notify(
        db, [sub.faculty_id], "denied", sub,
        "Your exam was returned for revision",
        f"Your exam {_ref(version)} was returned at the {STAGE_TITLE[stage]} stage by the {STAGE_TITLE[stage]}. "
        "Open it to see the reviewer's comments, make the changes and resubmit.",
        actor=actor,
    )


def on_forwarded_to_print(db, sub, version, copies: int, *, actor: User) -> None:
    _notify(
        db, [sub.faculty_id], "forwarded_to_print", sub,
        "Approved and forwarded for printing",
        f"Your exam {_ref(version)} was approved by the Academic Office and forwarded for printing ({copies} copies).",
        actor=actor,
    )
    _notify(
        db, stage_user_ids(db, "custodian", None), "print_waiting", sub,
        f"New print job: {_ref(version)}",
        f"{_ref(version)} is approved and ready to print ({copies} copies).",
        actor=actor,
    )


def on_printed(db, sub, version, copies: int, *, actor: User) -> None:
    _notify(
        db, [sub.faculty_id], "printed", sub,
        "Your exam has been printed",
        f"Your exam {_ref(version)} has been printed ({copies} copies).",
        actor=actor,
    )


def on_claim_released(db, sub, version, stage: str, *, actor: User) -> None:
    _notify(
        db, stage_user_ids(db, stage, sub.program_id), "claim_released", sub,
        f"Available again: {_ref(version)}",
        f"A held claim on {_ref(version)} at the {STAGE_TITLE[stage]} stage was released by an administrator. "
        "Anyone at that stage can claim it now.",
        actor=actor,
    )


# ------------------------------------------------------------------ reading


def _link(db: Session, user: User, n: Notification) -> str:
    """Where clicking takes this user. Derived at read time from the current
    state, so it never points at a stage the user can't open any more."""
    if n.submission_id is None:
        return "/"
    sub = db.get(ExamSubmission, n.submission_id)
    if sub is None:
        return "/"
    if sub.faculty_id == user.id:
        return f"/wizard/{sub.assessment_id}/questions"
    if user.role == "custodian":
        pr = db.query(PrintRequest).filter(PrintRequest.version_id == sub.current_version_id).first()
        return f"/print-queue/{pr.id}" if pr else "/print-queue"
    stage_name = REVIEWER_STAGE_BY_ROLE.get(user.role)
    if stage_name:
        st = (
            db.query(ReviewStage)
            .filter(ReviewStage.version_id == sub.current_version_id, ReviewStage.stage == stage_name)
            .first()
        )
        return f"/reviews/{st.id}" if st else "/reviews"
    return "/"


def unread_count(db: Session, user: User) -> int:
    return (
        db.query(func.count(Notification.id))
        .filter(Notification.recipient_id == user.id, Notification.read_at.is_(None))
        .scalar()
    )


def list_for(db: Session, user: User, limit: int) -> list[tuple[Notification, str]]:
    rows = (
        db.query(Notification)
        .filter(Notification.recipient_id == user.id)
        .order_by(Notification.id.desc())
        .limit(limit)
        .all()
    )
    return [(n, _link(db, user, n)) for n in rows]


def mark_read(db: Session, user: User, notification_id: int) -> None:
    n = db.get(Notification, notification_id)
    if n is None or n.recipient_id != user.id:  # someone else's: indistinguishable from missing
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    if n.read_at is None:
        n.read_at = datetime.now(timezone.utc)


def mark_all_read(db: Session, user: User) -> int:
    return (
        db.query(Notification)
        .filter(Notification.recipient_id == user.id, Notification.read_at.is_(None))
        .update({Notification.read_at: datetime.now(timezone.utc)}, synchronize_session=False)
    )
