from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.deps import enforce_edit_lock, get_assessment, get_db, require_author
from api.repositories import bloom_config as bloom_config_repo
from api.schemas import BloomWeights

# Router-level: every route here (current and future) is author-only, and
# write routes are refused while the assessment is under review.
router = APIRouter(prefix="/api/assessments/{assessment_id}/bloom-config", tags=["assessment-bloom"], dependencies=[Depends(require_author), Depends(enforce_edit_lock)])

_FIELDS = ("remember", "understand", "apply", "analyze", "evaluate", "create")


def _to_response(cfg) -> BloomWeights:
    return BloomWeights(**{f: getattr(cfg, f) for f in _FIELDS})


@router.get("", response_model=BloomWeights)
def get_bloom_config(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    cfg = bloom_config_repo.get(db, assessment.id)
    if cfg is None:
        cfg = bloom_config_repo.create_default(db, assessment.id)
        db.commit()
    return _to_response(cfg)


@router.put("", response_model=BloomWeights)
def put_bloom_config(body: BloomWeights, assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    # BloomWeights' own validator already rejects a sum != 100 before this runs.
    cfg = bloom_config_repo.upsert(db, assessment.id, body.model_dump())
    return _to_response(cfg)
