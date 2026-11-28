from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from api.schemas import CourseDetails
from api.submission_schemas import ReviewSummary


class AssessmentCreateRequest(CourseDetails):
    """Same shape as CourseDetails -- an assessment starts as a course-details shell."""


class AssessmentResponse(BaseModel):
    id: int
    course_code: str
    course_title: str
    semester: str
    academic_year: str
    instructor: str
    total_hours: float
    exam_term: str
    syllabus_filename: Optional[str] = None
    status: str
    created_at: datetime
    updated_at: datetime
    # Latest submission's status (None = never submitted). Filled by the routes.
    review: Optional[ReviewSummary] = None

    model_config = {"from_attributes": True}
