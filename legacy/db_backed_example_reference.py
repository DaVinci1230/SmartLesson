# Illustrative sketch only — not active code. Relocated as-is from
# services/question_api_service.py (formerly its trailing REST API /
# database example section), superseded by the live api/ package.

# ======================================================
# REST API IMPLEMENTATION EXAMPLES
# ======================================================
# ======================================================
# REST API IMPLEMENTATION EXAMPLES
# ======================================================

"""
COMPLETE REST API IMPLEMENTATION

Below are working examples for FastAPI and Flask implementations.
Copy these into your API server file when ready to deploy.

## Installation:
pip install fastapi uvicorn pydantic sqlalchemy psycopg2-binary

## Run:
uvicorn api_server:app --reload --port 8000
"""

# ======================================================
# FASTAPI IMPLEMENTATION
# ======================================================

FASTAPI_EXAMPLE = '''
"""
api_server.py - FastAPI Question Management API

Usage:
    uvicorn api_server:app --reload --port 8000

Endpoints:
    GET    /api/questions              - List all questions
    GET    /api/questions/{index}      - Get one question
    PUT    /api/questions/{index}      - Update question
    DELETE /api/questions/{index}      - Delete question
    POST   /api/questions/{index}/regenerate - Regenerate with AI
"""

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, validator, Field
from typing import List, Optional
import logging

from services.question_api_service import QuestionAPIService

# Initialize FastAPI
app = FastAPI(
    title="SmartLesson Question API",
    description="API for managing test questions",
    version="1.0.0"
)

# CORS middleware (adjust origins as needed)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize service (use 'database' when ready)
question_service = QuestionAPIService(storage_backend='session_state')

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ======================================================
# PYDANTIC MODELS (Request/Response Schemas)
# ======================================================

class QuestionUpdateRequest(BaseModel):
    """Request model for updating a question."""
    question_text: Optional[str] = Field(None, min_length=10, max_length=5000)
    choices: Optional[List[str]] = Field(None, min_items=4, max_items=4)
    correct_answer: Optional[str] = Field(None, pattern="^[A-D]$")
    bloom_level: Optional[str] = None
    points: Optional[float] = Field(None, gt=0, le=100)
    answer_key: Optional[str] = None
    sample_answer: Optional[str] = None

    @validator('bloom_level')
    def validate_bloom(cls, v):
        if v is not None:
            valid_levels = ['Remember', 'Understand', 'Apply', 'Analyze', 'Evaluate', 'Create']
            if v not in valid_levels:
                raise ValueError(f'bloom_level must be one of: {", ".join(valid_levels)}')
        return v

    class Config:
        schema_extra = {
            "example": {
                "question_text": "What is the capital of France?",
                "choices": ["London", "Paris", "Berlin", "Madrid"],
                "correct_answer": "B",
                "bloom_level": "Remember",
                "points": 2.0
            }
        }


class QuestionResponse(BaseModel):
    """Response model for a single question."""
    question_number: int
    type: str
    question_text: str
    bloom_level: str
    points: float
    outcome_text: Optional[str]
    choices: Optional[List[str]]
    correct_answer: Optional[str]
    answer_key: Optional[str]
    sample_answer: Optional[str]
    created_at: Optional[str]
    updated_at: Optional[str]


class UpdateResponse(BaseModel):
    """Response model for update operations."""
    success: bool
    message: str
    data: Optional[QuestionResponse]
    errors: List[str] = []


class RegenerateRequest(BaseModel):
    """Request model for regenerating a question."""
    api_key: str = Field(..., min_length=20)


# ======================================================
# API ROUTES
# ======================================================

@app.get("/api/questions", response_model=List[QuestionResponse])
async def get_all_questions():
    """
    Retrieve all questions.

    Returns:
        List of all questions in the system
    """
    try:
        # Note: session_state should be replaced with database session
        questions = question_service.get_all_questions(None)
        logger.info(f"Retrieved {len(questions)} questions")
        return questions
    except Exception as e:
        logger.error(f"Error retrieving questions: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving questions: {str(e)}"
        )


@app.get("/api/questions/{question_index}", response_model=QuestionResponse)
async def get_question(question_index: int):
    """
    Retrieve a single question by index.

    Args:
        question_index: Zero-based index of the question

    Returns:
        Question data

    Raises:
        404: Question not found
    """
    question = question_service.get_question_by_index(question_index, None)

    if not question:
        logger.warning(f"Question at index {question_index} not found")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Question at index {question_index} not found"
        )

    logger.info(f"Retrieved question at index {question_index}")
    return question


@app.put("/api/questions/{question_index}", response_model=UpdateResponse)
async def update_question(question_index: int, data: QuestionUpdateRequest):
    """
    Update a question with validation.

    This endpoint:
    - Validates all input fields
    - Only updates modified fields
    - Maintains question order
    - Returns the updated question

    Args:
        question_index: Zero-based index of the question
        data: Fields to update (only include fields you want to change)

    Returns:
        UpdateResponse with success status and updated question

    Example:
        PUT /api/questions/0
        {
            "question_text": "What is the capital of Germany?",
            "choices": ["Berlin", "Munich", "Hamburg", "Frankfurt"],
            "correct_answer": "A"
        }

    Raises:
        400: Validation error
        404: Question not found
    """
    logger.info(f"Updating question at index {question_index}")

    # Convert Pydantic model to dict, excluding None values
    update_data = data.dict(exclude_none=True)

    # Call validated update
    result = question_service.update_question_validated(
        question_index,
        update_data,
        None  # Replace with database session
    )

    if not result['success']:
        logger.warning(f"Update failed for question {question_index}: {result['errors']}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": result['message'],
                "errors": result['errors']
            }
        )

    logger.info(f"Successfully updated question at index {question_index}")
    return result


@app.delete("/api/questions/{question_index}")
async def delete_question(question_index: int):
    """
    Delete a question and renumber remaining questions.

    Args:
        question_index: Zero-based index of the question

    Returns:
        Success message

    Raises:
        404: Question not found
    """
    logger.info(f"Attempting to delete question at index {question_index}")

    success = question_service.delete_question(question_index, None)

    if not success:
        logger.warning(f"Failed to delete question at index {question_index}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Question at index {question_index} not found or could not be deleted"
        )

    logger.info(f"Successfully deleted question at index {question_index}")
    return {
        "success": True,
        "message": f"Question at index {question_index} deleted successfully"
    }


@app.post("/api/questions/{question_index}/regenerate", response_model=QuestionResponse)
async def regenerate_question(question_index: int, request: RegenerateRequest):
    """
    Regenerate a question using AI (Gemini API).

    This will:
    - Keep the same metadata (outcome, bloom level, type, points)
    - Generate new question text and answers
    - Preserve question number and order

    Args:
        question_index: Zero-based index of the question
        request: Contains api_key for Gemini

    Returns:
        The newly generated question

    Raises:
        400: Regeneration failed
        404: Question not found
    """
    logger.info(f"Regenerating question at index {question_index}")

    success = question_service.regenerate_question(
        question_index,
        request.api_key,
        None  # Replace with database session
    )

    if not success:
        logger.error(f"Failed to regenerate question at index {question_index}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to regenerate question. Check API key and quota."
        )

    # Get the regenerated question
    new_question = question_service.get_question_by_index(question_index, None)

    logger.info(f"Successfully regenerated question at index {question_index}")
    return new_question


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "SmartLesson Question API"}


# ======================================================
# ERROR HANDLERS
# ======================================================

@app.exception_handler(ValueError)
async def value_error_handler(request, exc):
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=str(exc)
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
'''

# ======================================================
# DATABASE IMPLEMENTATION (SQLAlchemy)
# ======================================================

DATABASE_EXAMPLE = '''
"""
database/models.py - Database models for questions

Usage with PostgreSQL:
    DATABASE_URL = "postgresql://user:pass@localhost:5432/smartlesson"

Usage with SQLite (development):
    DATABASE_URL = "sqlite:///./smartlesson.db"
"""

from sqlalchemy import Column, Integer, String, Float, Text, DateTime, JSON, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime

Base = declarative_base()


class Question(Base):
    """Database model for test questions."""
    __tablename__ = 'questions'

    # Primary key
    id = Column(Integer, primary_key=True, index=True)

    # Question metadata
    question_number = Column(Integer, nullable=False, index=True)
    question_type = Column(String(50), nullable=False, index=True)  # MCQ, Essay, etc.
    question_text = Column(Text, nullable=False)

    # MCQ specific fields
    choices = Column(JSON, nullable=True)  # ["Option A", "Option B", "Option C", "Option D"]
    correct_answer = Column(String(10), nullable=True)  # "A", "B", "C", or "D"

    # Short Answer specific
    answer_key = Column(Text, nullable=True)

    # Essay/Problem Solving/Drawing specific
    sample_answer = Column(Text, nullable=True)
    rubric = Column(JSON, nullable=True)  # Rubric structure with criteria

    # Educational metadata
    outcome_id = Column(Integer, nullable=True, index=True)
    outcome_text = Column(Text, nullable=True)
    bloom_level = Column(String(50), nullable=False, index=True)
    points = Column(Float, nullable=False)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Session/exam context
    exam_id = Column(Integer, nullable=True, index=True)  # Link to exam session

    def to_dict(self):
        """Convert model to dictionary."""
        return {
            "id": self.id,
            "question_number": self.question_number,
            "type": self.question_type,
            "question_type": self.question_type,
            "question_text": self.question_text,
            "choices": self.choices,
            "correct_answer": self.correct_answer,
            "answer_key": self.answer_key,
            "sample_answer": self.sample_answer,
            "rubric": self.rubric,
            "outcome_id": self.outcome_id,
            "outcome_text": self.outcome_text,
            "bloom": self.bloom_level,
            "bloom_level": self.bloom_level,
            "points": self.points,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "exam_id": self.exam_id
        }


# Database setup
DATABASE_URL = "postgresql://user:password@localhost:5432/smartlesson"
# or for SQLite: DATABASE_URL = "sqlite:///./smartlesson.db"

engine = create_engine(DATABASE_URL, echo=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Create tables
Base.metadata.create_all(bind=engine)


# Dependency for FastAPI routes
def get_db():
    """Get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
'''

print("API Implementation examples ready. See FASTAPI_EXAMPLE and DATABASE_EXAMPLE strings above.")
