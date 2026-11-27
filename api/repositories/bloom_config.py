from typing import Optional

from sqlalchemy.orm import Session

from models.bloom_config import BloomConfig

BLOOM_FIELDS = ("remember", "understand", "apply", "analyze", "evaluate", "create")

# Matches api/routers/bloom.py's in-memory `_DEFAULT` exactly -- sums to 100.
DEFAULT_WEIGHTS = {"remember": 20, "understand": 20, "apply": 20, "analyze": 20, "evaluate": 10, "create": 10}


def create_default(db: Session, assessment_id: int) -> BloomConfig:
    cfg = BloomConfig(assessment_id=assessment_id, **DEFAULT_WEIGHTS)
    db.add(cfg)
    db.flush()
    return cfg


def get(db: Session, assessment_id: int) -> Optional[BloomConfig]:
    return db.get(BloomConfig, assessment_id)


def upsert(db: Session, assessment_id: int, weights: dict) -> BloomConfig:
    cfg = db.get(BloomConfig, assessment_id)
    if cfg is None:
        cfg = BloomConfig(assessment_id=assessment_id, **{f: weights[f] for f in BLOOM_FIELDS})
        db.add(cfg)
    else:
        for f in BLOOM_FIELDS:
            setattr(cfg, f, weights[f])
    db.commit()
    db.refresh(cfg)
    return cfg
