from sqlalchemy.orm import Session

from models.question_type_cfg import QuestionTypeCfg


def list_for_assessment(db: Session, assessment_id: int) -> list[QuestionTypeCfg]:
    return db.query(QuestionTypeCfg).filter(QuestionTypeCfg.assessment_id == assessment_id).all()


def replace_all(db: Session, assessment_id: int, rows: list[dict]) -> list[QuestionTypeCfg]:
    """rows: [{question_type (canonical id), display_label, item_count, points_per_item}]"""
    db.query(QuestionTypeCfg).filter(QuestionTypeCfg.assessment_id == assessment_id).delete()
    db.flush()
    created = []
    for r in rows:
        qt = QuestionTypeCfg(assessment_id=assessment_id, **r)
        db.add(qt)
        created.append(qt)
    db.commit()
    for qt in created:
        db.refresh(qt)
    return created


def label_for(db: Session, assessment_id: int, canonical_type: str):
    row = (
        db.query(QuestionTypeCfg)
        .filter(QuestionTypeCfg.assessment_id == assessment_id, QuestionTypeCfg.question_type == canonical_type)
        .first()
    )
    return row.display_label if row else None
