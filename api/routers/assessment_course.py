from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.deps import get_assessment, get_db, require_author
from api.repositories import assessments as assessments_repo
from api.schemas import CourseDetails

# Router-level: every route here (current and future) is author-only.
router = APIRouter(prefix="/api/assessments/{assessment_id}", tags=["assessment-course"], dependencies=[Depends(require_author)])


@router.get("/course-details", response_model=CourseDetails)
def get_course_details(assessment=Depends(get_assessment)):
    return CourseDetails(
        course_code=assessment.course_code,
        course_title=assessment.course_title,
        semester=assessment.semester,
        academic_year=assessment.academic_year,
        instructor=assessment.instructor,
        total_hours=assessment.total_hours,
        exam_term=assessment.exam_term,
    )


@router.put("/course-details", response_model=CourseDetails)
def put_course_details(body: CourseDetails, assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    assessments_repo.update_course_details(db, assessment, body.model_dump())
    return body
