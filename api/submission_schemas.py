"""Request/response models for the submit-for-review workflow (author side)."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

SubmissionStatus = Literal["in_review", "denied", "approved", "printed", "withdrawn"]
StageName = Literal["program_head", "qa_officer", "academic_office", "custodian"]
StageStatus = Literal["pending", "on_process", "approved", "denied", "cancelled"]
PrintStatus = Literal["pending", "on_process", "printed"]


class ChecklistItem(BaseModel):
    key: Literal["course_details", "tos_generated", "questions_complete"]
    label: str
    ok: bool
    detail: Optional[str] = None


class ReadinessResponse(BaseModel):
    ready: bool  # content is complete
    can_submit: bool  # ready AND not already in review / approved / printed
    submission_status: Optional[SubmissionStatus] = None
    checklist: list[ChecklistItem]


class SubmitRequest(BaseModel):
    copies_requested: int = Field(..., gt=0, le=10000)
    faculty_note: Optional[str] = Field(None, max_length=2000)

    @field_validator("faculty_note")
    @classmethod
    def _blank_to_none(cls, v: Optional[str]) -> Optional[str]:
        v = (v or "").strip()
        return v or None


class WithdrawRequest(BaseModel):
    comment: Optional[str] = Field(None, max_length=2000)


class ReviewSummary(BaseModel):
    """Compact status for list views, e.g. 'Under review — Program Head: Pending'."""

    submission_id: int
    status: SubmissionStatus
    current_stage: Optional[StageName] = None
    current_stage_status: Optional[StageStatus] = None
    version_no: Optional[int] = None


class ActorRef(BaseModel):
    id: int
    full_name: str
    role: str


class StageInfo(BaseModel):
    stage: StageName
    seq: int
    status: StageStatus
    claimed_by: Optional[ActorRef] = None
    acted_by: Optional[ActorRef] = None
    acted_at: Optional[datetime] = None
    comment: Optional[str] = None
    copies_confirmed: Optional[int] = None


class PrintRequestInfo(BaseModel):
    status: PrintStatus
    copies: int
    printed_at: Optional[datetime] = None
    printed_by: Optional["ActorRef"] = None


class VersionInfo(BaseModel):
    version_no: int
    is_current: bool
    submitted_at: datetime
    submitted_by: ActorRef
    copies_requested: int
    faculty_note: Optional[str] = None
    content_hash: str
    stages: list[StageInfo]
    print_request: Optional[PrintRequestInfo] = None


class TimelineEntry(BaseModel):
    id: int
    created_at: datetime
    version_no: Optional[int] = None
    stage: Optional[StageName] = None
    action: str
    actor: ActorRef  # role here is the role AT THE TIME of the action
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    comment: Optional[str] = None


class SubmissionInfo(BaseModel):
    id: int
    status: SubmissionStatus
    current_stage: Optional[StageName] = None
    current_stage_status: Optional[StageStatus] = None
    current_version_no: Optional[int] = None
    program_code: str
    can_withdraw: bool
    created_at: datetime
    updated_at: datetime


class SubmissionDetail(BaseModel):
    submission: Optional[SubmissionInfo] = None
    versions: list[VersionInfo] = []  # newest first
    timeline: list[TimelineEntry] = []  # oldest first
