"""Custodian print queue models. Nothing here ever carries question content,
answers or rubrics."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from api.submission_schemas import ActorRef, PrintStatus, SubmissionStatus

PrintTab = Literal["waiting", "printing", "done"]


class PrintQueueItem(BaseModel):
    print_request_id: int
    status: PrintStatus
    submission_id: int
    submission_status: SubmissionStatus
    version_no: int
    course_code: str
    course_title: str
    exam_term: str
    faculty: ActorRef
    program_code: str
    copies: int  # as confirmed by the Academic Office
    approved_at: Optional[datetime] = None
    claimed_by: Optional[ActorRef] = None
    claimed_at: Optional[datetime] = None
    printed_by: Optional[ActorRef] = None
    printed_at: Optional[datetime] = None
    notes: Optional[str] = None


class PrintCounts(BaseModel):
    waiting: int
    printing: int  # claimed by me
    printed: int


class PrintDetail(BaseModel):
    item: PrintQueueItem
    can_claim: bool
    can_release: bool
    can_mark_printed: bool
    can_download: bool  # test paper only -- never the answer key


class MarkPrintedRequest(BaseModel):
    notes: Optional[str] = Field(None, max_length=2000)
