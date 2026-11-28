from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.db_schemas import AssessmentCreateRequest, AssessmentResponse
from api.deps import get_assessment, get_db, require_author
from api.repositories import assessments as assessments_repo
from api.repositories import bloom_config as bloom_config_repo

# Router-level: every route here (current and future) is author-only.
router = APIRouter(prefix="/api/assessments", tags=["assessments"], dependencies=[Depends(require_author)])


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
    return [AssessmentResponse.model_validate(a) for a in rows]


@router.get("/{assessment_id}", response_model=AssessmentResponse)
def get_assessment_detail(assessment=Depends(get_assessment)):
    return AssessmentResponse.model_validate(assessment)


@router.delete("/{assessment_id}")
def delete_assessment(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    assessments_repo.delete(db, assessment)
    return {"success": True, "message": f"Assessment {assessment.id} deleted"}
