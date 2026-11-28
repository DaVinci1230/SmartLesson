"""Request/response models for reviewer queues and actions (/api/reviews)."""
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from api.submission_schemas import ActorRef, PrintRequestInfo, StageInfo, StageName, StageStatus, SubmissionStatus, TimelineEntry

ReviewTab = Literal["waiting", "in_progress", "done"]


class ReviewQueueItem(BaseModel):
    """One row of a reviewer queue. Course code/title come from the frozen
    snapshot; no question content is ever included in a list row."""

    stage_id: int
    stage: StageName
    stage_status: StageStatus
    submission_id: int
    submission_status: SubmissionStatus
    version_no: int
    course_code: str
    course_title: str
    exam_term: str
    faculty: ActorRef
    program_code: str
    copies_requested: int
    submitted_at: datetime
    claimed_by: Optional[ActorRef] = None
    claimed_at: Optional[datetime] = None
    acted_at: Optional[datetime] = None
    comment: Optional[str] = None  # the stage's decision comment (Done tab)


class ReviewCounts(BaseModel):
    waiting: int
    in_progress: int
    done_this_week: int  # decided by me in the last 7 days


class ReviewDetail(BaseModel):
    item: ReviewQueueItem
    faculty_note: Optional[str] = None
    content_hash: str
    snapshot: dict[str, Any]  # the frozen exam, exactly as submitted
    version_stages: list[StageInfo]  # this version's stages so far (previous comments)
    print_request: Optional[PrintRequestInfo] = None
    history: list[TimelineEntry]  # whole submission, all versions, oldest first
    can_claim: bool
    can_act: bool  # only the claimer, while on_process
    can_release: bool


class ApproveRequest(BaseModel):
    comment: Optional[str] = Field(None, max_length=4000)


class DenyRequest(BaseModel):
    # Min length (10 after trimming) is enforced in api/reviews.deny so the
    # message is precise; this only bounds the size.
    comment: str = Field(..., max_length=4000)


class ReleaseRequest(BaseModel):
    comment: Optional[str] = Field(None, max_length=1000)


class AdminClaim(BaseModel):
    """Admin view of a held claim -- ids and people only, no exam content.
    kind="review": id is a review_stages id; kind="print": a print_requests id."""

    kind: Literal["review", "print"]
    id: int
    stage: StageName
    submission_id: int
    version_no: int
    program_code: str
    claimed_by: ActorRef
    claimed_at: Optional[datetime] = None
