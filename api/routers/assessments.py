from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from api.db_schemas import AssessmentCreateRequest, AssessmentResponse
from api.deps import enforce_edit_lock, get_assessment, get_db, require_author
from api.repositories import assessments as assessments_repo
from api.repositories import bloom_config as bloom_config_repo
from api.submissions import latest_submission, review_summaries

# Router-level: every route here (current and future) is author-only, and
# write routes are refused while the assessment is under review.
router = APIRouter(prefix="/api/assessments", tags=["assessments"], dependencies=[Depends(require_author), Depends(enforce_edit_lock)])


@router.post("", response_model=AssessmentResponse)
def create_assessment(
    body: AssessmentCreateRequest,
    user=Depends(require_author),
    db: Session = Depends(get_db),
):
    assessment = assessments_repo.create(db, user.id, body.model_dump())
    bloom_config_repo.create_default(db, assessment.id)
    db.commit()
    return AssessmentResponse.model_validate(assessment)


@router.get("", response_model=list[AssessmentResponse])
def list_assessments(user=Depends(require_author), db: Session = Depends(get_db)):
    rows = assessments_repo.list_for_user(db, user.id)
    reviews = review_summaries(db, [a.id for a in rows])
    return [AssessmentResponse.model_validate(a).model_copy(update={"review": reviews.get(a.id)}) for a in rows]


@router.get("/{assessment_id}", response_model=AssessmentResponse)
def get_assessment_detail(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    review = review_summaries(db, [assessment.id]).get(assessment.id)
    return AssessmentResponse.model_validate(assessment).model_copy(update={"review": review})


@router.delete("/{assessment_id}")
def delete_assessment(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    # Submitted versions and the review record are permanent (FK RESTRICT +
    # immutability triggers), so an assessment that was ever submitted stays.
    if latest_submission(db, assessment.id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This assessment has review history and can't be deleted.",
        )
    assessments_repo.delete(db, assessment)
    return {"success": True, "message": f"Assessment {assessment.id} deleted"}
