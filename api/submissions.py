"""Workflow logic shared by the author-side submission routes (and, from
Phase C, the reviewer routes): readiness, submit, withdraw, and read models.

Every state change here happens in ONE transaction together with its
review_actions row(s) and its audit_log entry; callers commit.
"""
from typing import Iterable, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import audit, notifications
from api.submission_schemas import (
    ActorRef,
    ChecklistItem,
    PrintRequestInfo,
    ReviewSummary,
    StageInfo,
    SubmissionDetail,
    SubmissionInfo,
    TimelineEntry,
    VersionInfo,
)
from models.assessment import Assessment
from models.program import Program
from models.question import Question
from models.submission import (
    LOCKED_STATUSES,
    RESUBMITTABLE_STATUSES,
    SKIP_PROGRAM_HEAD_COMMENT,
    STAGE_SEQ,
    ExamSubmission,
    PrintRequest,
    ReviewAction,
    ReviewStage,
    SubmissionVersion,
)
from models.tos import TosSlot
from models.user import User
from services.exam_snapshot import build_snapshot, content_hash

_COURSE_REQUIRED = (("course_code", "course code"), ("course_title", "course title"), ("exam_term", "exam term"))


# ------------------------------------------------------------------ readiness


def readiness_checklist(db: Session, assessment: Assessment) -> list[ChecklistItem]:
    missing = [label for field, label in _COURSE_REQUIRED if not (getattr(assessment, field) or "").strip()]
    slot_count = db.query(func.count()).select_from(TosSlot).filter(TosSlot.assessment_id == assessment.id).scalar()
    covered = select(Question.slot_id).where(Question.assessment_id == assessment.id)
    uncovered = (
        db.query(func.count())
        .select_from(TosSlot)
        .filter(TosSlot.assessment_id == assessment.id, ~TosSlot.slot_id.in_(covered))
        .scalar()
    )
    return [
        ChecklistItem(
            key="course_details",
            label="Course details complete (code, title, exam term)",
            ok=not missing,
            detail=f"Missing: {', '.join(missing)}" if missing else None,
        ),
        ChecklistItem(
            key="tos_generated",
            label="Table of Specifications generated",
            ok=slot_count > 0,
            detail=None if slot_count else "Generate the TOS first.",
        ),
        ChecklistItem(
            key="questions_complete",
            label="Every TOS slot has a question",
            ok=slot_count > 0 and uncovered == 0,
            detail=(
                None
                if slot_count and not uncovered
                else (f"{uncovered} of {slot_count} slots have no question yet." if slot_count else "No TOS slots yet.")
            ),
        ),
    ]


# ------------------------------------------------------------------ helpers


def latest_submission(db: Session, assessment_id: int, *, for_update: bool = False) -> Optional[ExamSubmission]:
    q = db.query(ExamSubmission).filter(ExamSubmission.assessment_id == assessment_id).order_by(ExamSubmission.id.desc())
    if for_update:
        q = q.with_for_update()
    return q.first()


def current_stage_row(db: Session, sub: ExamSubmission) -> Optional[ReviewStage]:
    if sub.current_version_id is None or sub.current_stage not in STAGE_SEQ:
        return None
    return (
        db.query(ReviewStage)
        .filter(ReviewStage.version_id == sub.current_version_id, ReviewStage.stage == sub.current_stage)
        .first()
    )


def _can_withdraw(sub: ExamSubmission, stage: Optional[ReviewStage]) -> bool:
    return (
        sub.status == "in_review" and stage is not None and stage.status == "pending" and stage.claimed_by is None
    )


def _lock_assessment(db: Session, assessment_id: int) -> None:
    """Serializes submit/withdraw per assessment (row lock until commit)."""
    db.execute(select(Assessment.id).where(Assessment.id == assessment_id).with_for_update())


def _action(db: Session, sub: ExamSubmission, version: Optional[SubmissionVersion], actor: User, action: str, **kw) -> None:
    db.add(
        ReviewAction(
            submission_id=sub.id,
            version_id=version.id if version else None,
            actor_id=actor.id,
            actor_role=actor.role,
            action=action,
            **kw,
        )
    )


# ------------------------------------------------------------------ submit / withdraw


def submit(
    db: Session, assessment: Assessment, user: User, *, copies_requested: int, faculty_note: Optional[str], request=None
) -> ExamSubmission:
    _lock_assessment(db, assessment.id)
    sub = latest_submission(db, assessment.id, for_update=True)
    if sub is not None and sub.status in LOCKED_STATUSES:
        detail = (
            "This assessment is already under review."
            if sub.status == "in_review"
            else f"This assessment has already been {sub.status}; it can't be resubmitted."
        )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)

    checklist = readiness_checklist(db, assessment)
    if not all(item.ok for item in checklist):
        raise HTTPException(
            status_code=422,
            detail={
                "message": "This assessment isn't ready to submit yet.",
                "checklist": [item.model_dump() for item in checklist],
            },
        )

    # A faculty submission must have someone to review it at the first stage.
    # (Program heads skip that stage, so this only applies to faculty.)
    if user.role != "program_head":
        has_head = (
            db.query(User.id)
            .filter(User.program_id == user.program_id, User.role == "program_head", User.is_active.is_(True))
            .first()
        )
        if not has_head:
            program = db.get(Program, user.program_id)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{program.code if program else 'Your program'} has no active Program Head. "
                "Please contact the administrator.",
            )

    snapshot = build_snapshot(db, assessment)
    previous_status = sub.status if sub else None
    is_resubmission = sub is not None
    if sub is None:
        sub = ExamSubmission(
            assessment_id=assessment.id, faculty_id=user.id, program_id=user.program_id, status="in_review"
        )
        db.add(sub)
        db.flush()
        version_no = 1
    else:
        assert sub.status in RESUBMITTABLE_STATUSES
        version_no = (
            db.query(func.max(SubmissionVersion.version_no)).filter(SubmissionVersion.submission_id == sub.id).scalar()
            or 0
        ) + 1
        sub.faculty_id = user.id
        sub.program_id = user.program_id

    version = SubmissionVersion(
        submission_id=sub.id,
        version_no=version_no,
        snapshot=snapshot,
        content_hash=content_hash(snapshot),
        copies_requested=copies_requested,
        faculty_note=faculty_note,
        submitted_by=user.id,
    )
    db.add(version)
    db.flush()

    sub.current_version_id = version.id
    sub.status = "in_review"
    _action(
        db, sub, version, user, "resubmit" if is_resubmission else "submit",
        from_status=previous_status, to_status="in_review", comment=faculty_note,
    )

    # Routing. A program head never reviews their own exam at the program_head stage.
    if user.role == "program_head":
        _action(db, sub, version, user, "skip", stage="program_head", comment=SKIP_PROGRAM_HEAD_COMMENT)
        first_stage = "qa_officer"
    else:
        first_stage = "program_head"
    db.add(ReviewStage(version_id=version.id, stage=first_stage, seq=STAGE_SEQ[first_stage], status="pending"))
    sub.current_stage = first_stage
    notifications.on_submitted(db, sub, version, first_stage, actor=user, resubmission=is_resubmission)

    audit.record(
        db,
        audit.SUBMISSION_SUBMITTED,
        actor_id=user.id,
        entity="submission",
        entity_id=sub.id,
        # Ids and workflow facts only -- never exam content (admins read audit_log).
        details={
            "assessment_id": assessment.id,
            "version_no": version_no,
            "copies_requested": copies_requested,
            "routed_to": first_stage,
            "resubmission": is_resubmission,
        },
        request=request,
    )
    return sub


def withdraw(db: Session, assessment: Assessment, user: User, *, comment: Optional[str], request=None) -> ExamSubmission:
    _lock_assessment(db, assessment.id)
    sub = latest_submission(db, assessment.id, for_update=True)
    if sub is None or sub.status != "in_review":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This assessment isn't under review.")
    stage = current_stage_row(db, sub)
    if not _can_withdraw(sub, stage):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A reviewer has already started on this submission, so it can no longer be withdrawn.",
        )
    version = db.get(SubmissionVersion, sub.current_version_id)
    withdrawn_stage = sub.current_stage
    stage.status = "cancelled"
    sub.status = "withdrawn"
    sub.current_stage = None
    _action(
        db, sub, version, user, "withdraw",
        stage=withdrawn_stage, from_status="in_review", to_status="withdrawn", comment=(comment or "").strip() or None,
    )
    audit.record(
        db,
        audit.SUBMISSION_WITHDRAWN,
        actor_id=user.id,
        entity="submission",
        entity_id=sub.id,
        details={"assessment_id": assessment.id, "version_no": version.version_no, "stage": withdrawn_stage},
        request=request,
    )
    return sub


# ------------------------------------------------------------------ read models


def review_summaries(db: Session, assessment_ids: Iterable[int]) -> dict[int, ReviewSummary]:
    ids = list(assessment_ids)
    if not ids:
        return {}
    latest_ids = (
        select(func.max(ExamSubmission.id)).where(ExamSubmission.assessment_id.in_(ids)).group_by(ExamSubmission.assessment_id)
    )
    rows = (
        db.query(ExamSubmission, SubmissionVersion.version_no, ReviewStage.status)
        .outerjoin(SubmissionVersion, SubmissionVersion.id == ExamSubmission.current_version_id)
        .outerjoin(
            ReviewStage,
            (ReviewStage.version_id == ExamSubmission.current_version_id)
            & (ReviewStage.stage == ExamSubmission.current_stage),
        )
        .filter(ExamSubmission.id.in_(latest_ids))
        .all()
    )
    return {
        sub.assessment_id: ReviewSummary(
            submission_id=sub.id,
            status=sub.status,
            current_stage=sub.current_stage,
            current_stage_status=stage_status,
            version_no=version_no,
        )
        for sub, version_no, stage_status in rows
    }


def submission_detail(db: Session, assessment_id: int) -> SubmissionDetail:
    sub = latest_submission(db, assessment_id)
    if sub is None:
        return SubmissionDetail()

    versions = (
        db.query(SubmissionVersion)
        .filter(SubmissionVersion.submission_id == sub.id)
        .order_by(SubmissionVersion.version_no.desc())
        .all()
    )
    version_no_by_id = {v.id: v.version_no for v in versions}
    stages = (
        db.query(ReviewStage)
        .filter(ReviewStage.version_id.in_(version_no_by_id.keys()))
        .order_by(ReviewStage.seq)
        .all()
    )
    actions = db.query(ReviewAction).filter(ReviewAction.submission_id == sub.id).order_by(ReviewAction.id).all()
    print_rows = db.query(PrintRequest).filter(PrintRequest.version_id.in_(version_no_by_id.keys())).all()

    user_ids = {v.submitted_by for v in versions} | {a.actor_id for a in actions}
    user_ids |= {s.claimed_by for s in stages if s.claimed_by} | {s.acted_by for s in stages if s.acted_by}
    user_ids |= {p.printed_by for p in print_rows if p.printed_by}
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}

    def ref(uid: Optional[int], role: Optional[str] = None) -> Optional[ActorRef]:
        if uid is None:
            return None
        u = users.get(uid)
        return ActorRef(id=uid, full_name=u.full_name if u else f"User #{uid}", role=role or (u.role if u else ""))

    prints = {
        p.version_id: PrintRequestInfo(status=p.status, copies=p.copies, printed_at=p.printed_at, printed_by=ref(p.printed_by))
        for p in print_rows
    }

    stages_by_version: dict[int, list[StageInfo]] = {}
    for s in stages:
        stages_by_version.setdefault(s.version_id, []).append(
            StageInfo(
                stage=s.stage, seq=s.seq, status=s.status, claimed_by=ref(s.claimed_by), acted_by=ref(s.acted_by),
                acted_at=s.acted_at, comment=s.comment, copies_confirmed=s.copies_confirmed,
            )
        )

    stage = current_stage_row(db, sub)
    program = db.get(Program, sub.program_id)
    current_version_no = version_no_by_id.get(sub.current_version_id)
    return SubmissionDetail(
        submission=SubmissionInfo(
            id=sub.id,
            status=sub.status,
            current_stage=sub.current_stage,
            current_stage_status=stage.status if stage else None,
            current_version_no=current_version_no,
            program_code=program.code if program else "",
            can_withdraw=_can_withdraw(sub, stage),
            created_at=sub.created_at,
            updated_at=sub.updated_at,
        ),
        versions=[
            VersionInfo(
                version_no=v.version_no,
                is_current=v.id == sub.current_version_id,
                submitted_at=v.submitted_at,
                submitted_by=ref(v.submitted_by),
                copies_requested=v.copies_requested,
                faculty_note=v.faculty_note,
                content_hash=v.content_hash,
                stages=stages_by_version.get(v.id, []),
                print_request=prints.get(v.id),
            )
            for v in versions
        ],
        timeline=[
            TimelineEntry(
                id=a.id,
                created_at=a.created_at,
                version_no=version_no_by_id.get(a.version_id),
                stage=a.stage,
                action=a.action,
                actor=ref(a.actor_id, a.actor_role),
                from_status=a.from_status,
                to_status=a.to_status,
                comment=a.comment,
            )
            for a in actions
        ],
    )


def get_version(db: Session, assessment_id: int, version_no: int) -> Optional[SubmissionVersion]:
    return (
        db.query(SubmissionVersion)
        .join(ExamSubmission, ExamSubmission.id == SubmissionVersion.submission_id)
        .filter(ExamSubmission.assessment_id == assessment_id, SubmissionVersion.version_no == version_no)
        .order_by(ExamSubmission.id.desc())
        .first()
    )
