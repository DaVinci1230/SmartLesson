from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

# ===================== Auth =====================


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


Role = Literal["admin", "faculty", "program_head", "qa_officer", "academic_office", "custodian"]


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int  # seconds
    role: Role
    must_change_password: bool


class ProgramBrief(BaseModel):
    id: int
    code: str
    name: str

    model_config = {"from_attributes": True}


class SessionInfo(BaseModel):
    """GET /api/auth/me -- who the caller is (no exam content, ever)."""

    id: int
    username: str
    full_name: str
    role: Role
    program: Optional[ProgramBrief] = None
    must_change_password: bool
    session_id: str
    issued_at: datetime
    expires_at: datetime


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    # Length/byte policy is enforced in the route (api/security.password_policy_error)
    # so the error message is the same everywhere a password is set.
    new_password: str = Field(..., min_length=1)


class MessageResponse(BaseModel):
    message: str


# ===================== Course / Syllabus =====================


class CourseDetails(BaseModel):
    course_code: str = ""
    course_title: str = ""
    semester: str = ""
    academic_year: str = ""
    instructor: str = ""
    total_hours: float = Field(0, ge=0)
    exam_term: Literal["Midterm", "Final"] = "Midterm"


class SyllabusExtractionResponse(BaseModel):
    course_code: str
    course_title: str
    semester: str
    academic_year: str
    instructor: str
    total_hours: float = Field(0, ge=0)
    learning_outcomes: List[str]
    exam_term: Literal["Midterm", "Final"]


class SyllabusOutcomesResponse(BaseModel):
    learning_outcomes: List[str] = []
    exam_term: Optional[Literal["Midterm", "Final"]] = None


# ===================== Outcomes =====================


class OutcomeCreateRequest(BaseModel):
    text: str = Field(..., min_length=1)
    hours: float = Field(..., gt=0)


class OutcomeUpdateRequest(BaseModel):
    text: Optional[str] = Field(None, min_length=1)
    hours: Optional[float] = Field(None, gt=0)


class OutcomeResponse(BaseModel):
    id: int
    text: str
    hours: float


class OutcomeBulkRequest(BaseModel):
    outcomes: List[OutcomeCreateRequest]


# ===================== Bloom config =====================


class BloomWeights(BaseModel):
    remember: int = Field(..., ge=0, le=100)
    understand: int = Field(..., ge=0, le=100)
    apply: int = Field(..., ge=0, le=100)
    analyze: int = Field(..., ge=0, le=100)
    evaluate: int = Field(..., ge=0, le=100)
    create: int = Field(..., ge=0, le=100)

    @model_validator(mode="after")
    def check_sum_is_100(self):
        total = (
            self.remember + self.understand + self.apply
            + self.analyze + self.evaluate + self.create
        )
        if total != 100:
            raise ValueError(f"Bloom weights must sum to 100, got {total}")
        return self

    def to_service_dict(self) -> Dict[str, int]:
        """generate_tos() expects title-cased Bloom level keys."""
        return {
            "Remember": self.remember,
            "Understand": self.understand,
            "Apply": self.apply,
            "Analyze": self.analyze,
            "Evaluate": self.evaluate,
            "Create": self.create,
        }


# ===================== Question types =====================


class QuestionTypeRequest(BaseModel):
    type: str = Field(..., min_length=1)
    items: int = Field(..., ge=0)
    points_per_item: float = Field(..., gt=0)


class QuestionTypeResponse(BaseModel):
    id: str
    type: str
    items: int
    points_per_item: float
    total_points: float


class QuestionTypeUpdateRequest(BaseModel):
    question_types: List[QuestionTypeRequest] = Field(..., min_length=1)
    total_test_items: int = Field(..., gt=0)


class QuestionTypeUpdateResponse(BaseModel):
    question_types: List[QuestionTypeResponse]
    total_items: int
    total_points: float


# ===================== TOS =====================


class TOSGenerateRequest(BaseModel):
    total_items: int = Field(..., gt=0)


class TOSSlotResponse(BaseModel):
    slot_id: str
    outcome_id: int
    bloom_level: str
    question_type: str
    item_count: int = 1
    points: float


class TOSResponse(BaseModel):
    outcomes: List[OutcomeResponse]
    slots: List[TOSSlotResponse]
    bloom_totals: Dict[str, int]
    question_types: List[QuestionTypeResponse]
    total_items: int
    total_points: float


class TOSUploadResponse(BaseModel):
    tos_data: dict
    is_valid: bool
    errors: List[str]
    warnings: List[str]


class TOSValidateRequest(BaseModel):
    source: Literal["generated", "uploaded"] = "generated"


class TOSValidationResponse(BaseModel):
    is_valid: bool
    errors: List[str]
    warnings: List[str]
    statistics: dict


# ===================== TQS =====================


class TQSGenerateRequest(BaseModel):
    shuffle: bool = True


class QuestionResponse(BaseModel):
    question_number: int
    slot_id: str
    type: str
    question_text: str
    bloom_level: str
    points: float
    outcome_text: Optional[str] = None
    choices: Optional[List[str]] = None
    correct_answer: Optional[str] = None
    answer_key: Optional[str] = None
    sample_answer: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class MissingSlot(BaseModel):
    slot_id: str
    outcome_id: int
    outcome_text: str
    bloom_level: str
    question_type: str
    points: float


class TQSGenerateResponse(BaseModel):
    questions: List[QuestionResponse]
    stats: dict
    missing_slots: List[MissingSlot]


class TQSStats(BaseModel):
    total_questions: int
    total_points: float
    questions_by_type: Dict[str, int]
    points_by_type: Dict[str, float]
    questions_by_bloom: Dict[str, int]
    points_by_bloom: Dict[str, float]


# ===================== Questions =====================


class QuestionUpdateRequest(BaseModel):
    question_text: Optional[str] = Field(None, min_length=10, max_length=5000)
    choices: Optional[List[str]] = Field(None, min_length=4, max_length=4)
    correct_answer: Optional[str] = Field(None, pattern="^[A-D]$")
    bloom_level: Optional[str] = None
    points: Optional[float] = Field(None, gt=0, le=100)
    answer_key: Optional[str] = None
    sample_answer: Optional[str] = None

    @field_validator("bloom_level")
    @classmethod
    def validate_bloom(cls, v):
        valid = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
        if v is not None and v not in valid:
            raise ValueError(f"bloom_level must be one of: {', '.join(valid)}")
        return v


class UpdateResponse(BaseModel):
    success: bool
    message: str
    data: Optional[QuestionResponse] = None
    errors: List[str] = []


class DeleteResponse(BaseModel):
    success: bool
    message: str


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    ai_provider: str
    ai_provider_status: str
