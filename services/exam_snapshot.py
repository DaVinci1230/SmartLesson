"""Frozen exam snapshots.

A snapshot is a plain, JSON-serializable dict holding everything needed to
review and render an exam -- course details, outcomes, Bloom weights,
question-type config, TOS slots, and questions -- with no references back to
live rows. It is what gets stored in submission_versions.snapshot, and it is
also what live exports render from (build_snapshot on the current rows), so
live and submitted exports go through exactly one code path
(services/snapshot_export.py).

Deliberately excluded: timestamps (so identical content hashes identically),
syllabus staging data (extracted_syllabus_outcomes / uploaded_tos_raw).

content_hash = SHA-256 of canonical_json(snapshot): keys sorted, compact
separators, UTF-8, and integral floats normalized to ints so a value reads
back from JSONB exactly as it was hashed.
"""
import hashlib
import json
from typing import Any

from sqlalchemy.orm import Session

from models.assessment import Assessment
from models.bloom_config import BloomConfig
from models.outcome import LearningOutcome
from models.question import Question
from models.question_type_cfg import QuestionTypeCfg
from models.tos import TosSlot

SNAPSHOT_SCHEMA_VERSION = 1
BLOOM_FIELDS = ("remember", "understand", "apply", "analyze", "evaluate", "create")
COURSE_FIELDS = ("course_code", "course_title", "semester", "academic_year", "instructor", "total_hours", "exam_term")


def _normalize(value: Any) -> Any:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: _normalize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(v) for v in value]
    return value


def canonical_json(snapshot: dict) -> str:
    return json.dumps(_normalize(snapshot), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def content_hash(snapshot: dict) -> str:
    return hashlib.sha256(canonical_json(snapshot).encode("utf-8")).hexdigest()


def build_snapshot(db: Session, assessment: Assessment) -> dict:
    """Snapshot of the assessment's current rows. Deterministic ordering
    throughout, so the same content always produces the same hash."""
    aid = assessment.id
    outcomes = (
        db.query(LearningOutcome).filter(LearningOutcome.assessment_id == aid).order_by(LearningOutcome.sort_order).all()
    )
    bloom = db.get(BloomConfig, aid)
    qtypes = (
        db.query(QuestionTypeCfg).filter(QuestionTypeCfg.assessment_id == aid).order_by(QuestionTypeCfg.question_type).all()
    )
    labels = {qt.question_type: qt.display_label for qt in qtypes}
    slots = db.query(TosSlot).filter(TosSlot.assessment_id == aid).order_by(TosSlot.slot_id).all()
    questions = db.query(Question).filter(Question.assessment_id == aid).order_by(Question.question_number).all()

    snapshot = {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "assessment_id": aid,
        "course": {f: getattr(assessment, f) for f in COURSE_FIELDS},
        "outcomes": [
            {"id": o.id, "code": o.code, "description": o.description, "hours": o.hours, "sort_order": o.sort_order}
            for o in outcomes
        ],
        "bloom": {f: getattr(bloom, f) for f in BLOOM_FIELDS} if bloom else None,
        "question_types": [
            {
                "question_type": qt.question_type,
                "display_label": qt.display_label,
                "item_count": qt.item_count,
                "points_per_item": qt.points_per_item,
            }
            for qt in qtypes
        ],
        "tos_slots": [
            {
                "slot_id": s.slot_id,
                "outcome_id": s.outcome_id,
                "outcome_text": s.outcome_text,
                "bloom_level": s.bloom_level,
                "question_type": s.question_type,
                "display_label": labels.get(s.question_type, s.question_type),
                "points": s.points,
            }
            for s in slots
        ],
        "questions": [
            {
                "question_number": q.question_number,
                "slot_id": q.slot_id,
                "stem": q.stem,
                "choices": q.choices,
                "correct_answer": q.correct_answer,
                "answer_key": q.answer_key,
                "sample_answer": q.sample_answer,
            }
            for q in questions
        ],
    }
    return _normalize(snapshot)
