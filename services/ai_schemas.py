"""Expected-shape schemas for every AI provider call in the app (syllabus
extraction + the 6 question types, single and batch). One Pydantic model per
shape -- these are what services/ai_provider.py's generate_json() validates
provider output against, and the single source of truth for what "valid
output" means regardless of which provider produced it.

Rubric note: the model is asked for descriptors ONLY, never points -- the
caller always computes points in code (evenly split, remainder to the first
criterion). Never trust model arithmetic for anything that must sum exactly.
"""
from typing import List, Optional

from pydantic import BaseModel, Field


class SyllabusExtractionSchema(BaseModel):
    course_code: str = ""
    course_title: str = ""
    semester: str = ""
    academic_year: str = ""
    instructor: str = ""
    total_hours: float = 0
    learning_outcomes: List[str] = Field(default_factory=list)


class MCQItemSchema(BaseModel):
    """MCQ, single or batch (shape is identical either way)."""

    question_text: str
    choices: List[str] = Field(min_length=4, max_length=4)
    correct_answer: str


class AnswerKeyItemSchema(BaseModel):
    """short_answer (batch, or single with no rubric) / identification (always)."""

    question_text: str
    answer_key: str


class RubricDescriptorsSchema(BaseModel):
    """What the model actually returns for a rubric -- descriptors only."""

    criteria: List[str] = Field(min_length=2, max_length=4)


class ShortAnswerSingleSchema(BaseModel):
    """short_answer, single-question path -- rubric present only if points > 3."""

    question_text: str
    answer_key: str
    rubric: Optional[RubricDescriptorsSchema] = None


class ConstructedResponseBatchItemSchema(BaseModel):
    """essay / problem_solving / drawing_diagram, batch path -- no rubric requested."""

    question_text: str
    sample_answer: str


class ConstructedResponseSingleSchema(BaseModel):
    """essay / problem_solving / drawing_diagram, single-question path -- rubric required."""

    question_text: str
    sample_answer: str
    rubric: RubricDescriptorsSchema
