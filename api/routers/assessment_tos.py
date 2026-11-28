from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from core.config import MAX_TOS_UPLOAD_MB
from services.question_type_service import QuestionType, normalize_question_type
from services.tos_file_parser import parse_tos_file, validate_tos_for_tqs_generation
from services.tos_service import generate_tos, generate_tos_from_assigned_slots
from services.tos_slot_assignment_service import assign_question_types_to_bloom_slots
from services.tos_template_renderer import export_tos_fixed_template
from services.tos_validation import check_tos_readiness, get_tos_statistics
from api.db_mappers import outcome_to_response, question_type_cfg_to_response, tos_slot_to_response
from api.deps import get_assessment, get_db, require_author
from api.repositories import assessments as assessments_repo
from api.repositories import bloom_config as bloom_config_repo
from api.repositories import outcomes as outcomes_repo
from api.repositories import question_types as question_types_repo
from api.repositories import tos_slots as tos_slots_repo
from api.schemas import (
    BloomWeights,
    TOSGenerateRequest,
    TOSResponse,
    TOSUploadResponse,
    TOSValidateRequest,
    TOSValidationResponse,
)

# Router-level: every route here (current and future) is author-only.
router = APIRouter(prefix="/api/assessments/{assessment_id}/tos", tags=["assessment-tos"], dependencies=[Depends(require_author)])

_BLOOM_FIELDS = ("remember", "understand", "apply", "analyze", "evaluate", "create")


def _build_tos_response(outcomes_rows, slots_with_labels, qt_rows) -> TOSResponse:
    bloom_totals: dict = {}
    for slot, _label in slots_with_labels:
        bloom_totals[slot.bloom_level] = bloom_totals.get(slot.bloom_level, 0) + 1
    total_points = sum(slot.points for slot, _label in slots_with_labels)
    return TOSResponse(
        outcomes=[outcome_to_response(o) for o in outcomes_rows],
        slots=[tos_slot_to_response(slot, label) for slot, label in slots_with_labels],
        bloom_totals=bloom_totals,
        question_types=[question_type_cfg_to_response(qt) for qt in qt_rows],
        total_items=len(slots_with_labels),
        total_points=total_points,
    )


def _build_tos_matrix(slots_with_labels) -> dict:
    matrix: dict = {}
    for slot, _label in slots_with_labels:
        row = matrix.setdefault(slot.bloom_level, {})
        row[slot.outcome_id] = row.get(slot.outcome_id, 0) + 1
    return matrix


@router.post("/generate", response_model=TOSResponse)
def generate(body: TOSGenerateRequest, assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    ordered_outcomes = outcomes_repo.list_for_assessment(db, assessment.id)
    if not ordered_outcomes:
        raise HTTPException(status_code=400, detail="No learning outcomes configured yet")

    bloom_cfg = bloom_config_repo.get(db, assessment.id)
    if bloom_cfg is None:
        raise HTTPException(status_code=400, detail="Bloom distribution not configured yet")

    qt_rows = question_types_repo.list_for_assessment(db, assessment.id)
    if not qt_rows:
        raise HTTPException(status_code=400, detail="Question types not configured yet")

    # generate_tos()/assign_question_types_to_bloom_slots() both key their internal
    # matrices by list POSITION, not by a stable row id -- mirrors the in-memory
    # version's own snapshot_outcomes (tos.py), for the same documented reason: the
    # TOS matrix / Excel export are built around positions. Map back to the real
    # learning_outcomes.id afterward so tos_slots.outcome_id satisfies its FK.
    snapshot_outcomes = [{"id": i, "text": o.description, "hours": o.hours} for i, o in enumerate(ordered_outcomes)]
    position_to_real_id = {i: o.id for i, o in enumerate(ordered_outcomes)}

    bloom_weights = BloomWeights(**{f: getattr(bloom_cfg, f) for f in _BLOOM_FIELDS})
    question_types_list = [
        QuestionType(type=qt.display_label, items=qt.item_count, points_per_item=qt.points_per_item)
        for qt in qt_rows
    ]

    try:
        result = generate_tos(
            outcomes=snapshot_outcomes,
            bloom_weights=bloom_weights.to_service_dict(),
            total_items=body.total_items,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        assigned_slots, _summary = assign_question_types_to_bloom_slots(
            tos_matrix=result["tos_matrix"],
            outcomes=snapshot_outcomes,
            question_types_list=question_types_list,
            shuffle=True,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    slot_dicts = []
    for i, slot in enumerate(assigned_slots, start=1):
        d = slot.to_dict()
        canonical = normalize_question_type(d["question_type"])
        if canonical is None:
            raise HTTPException(
                status_code=500,
                detail=f"Unrecognized question type from assignment: {d['question_type']!r}",
            )
        slot_dicts.append(
            {
                "slot_id": f"slot-{i:04d}",
                "outcome_id": position_to_real_id[d["outcome_id"]],
                "outcome_text": d["outcome_text"],
                "bloom_level": d["bloom_level"],
                "question_type": canonical,
                "points": d["points"],
            }
        )

    # Deleting the old slots cascades (ON DELETE CASCADE) to their questions --
    # no separate questions delete needed. One commit covers delete+insert+status.
    tos_slots_repo.replace_all(db, assessment.id, slot_dicts)
    assessment.status = "tos_generated"
    db.commit()

    slots_with_labels = tos_slots_repo.list_for_assessment_with_labels(db, assessment.id)
    return _build_tos_response(ordered_outcomes, slots_with_labels, qt_rows)


@router.get("", response_model=TOSResponse)
def get_tos(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    slots_with_labels = tos_slots_repo.list_for_assessment_with_labels(db, assessment.id)
    if not slots_with_labels:
        raise HTTPException(status_code=404, detail="No TOS has been generated yet")
    outcomes_rows = outcomes_repo.list_for_assessment(db, assessment.id)
    qt_rows = question_types_repo.list_for_assessment(db, assessment.id)
    return _build_tos_response(outcomes_rows, slots_with_labels, qt_rows)


@router.post("/upload", response_model=TOSUploadResponse)
async def upload_tos(file: UploadFile = File(...), assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    filename = file.filename or ""
    if filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=415,
            detail="PDF TOS upload is not supported (the underlying parser does not extract "
            "tables from PDF). Please upload .docx, .xlsx, or .json instead.",
        )

    content = await file.read()
    max_bytes = MAX_TOS_UPLOAD_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {MAX_TOS_UPLOAD_MB}MB limit")

    success, data = parse_tos_file(content, filename)
    if not success:
        raise HTTPException(status_code=422, detail=data.get("error", "Failed to parse TOS file"))

    is_valid, message = validate_tos_for_tqs_generation(data)
    assessments_repo.set_uploaded_tos_raw(db, assessment, data)

    return TOSUploadResponse(tos_data=data, is_valid=is_valid, errors=[] if is_valid else [message], warnings=[])


@router.post("/validate", response_model=TOSValidationResponse)
def validate(body: TOSValidateRequest, assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    if body.source == "uploaded":
        tos_data = assessment.uploaded_tos_raw
        if not tos_data:
            raise HTTPException(status_code=404, detail="No uploaded TOS in this session")
    else:
        slots_with_labels = tos_slots_repo.list_for_assessment_with_labels(db, assessment.id)
        if not slots_with_labels:
            raise HTTPException(status_code=404, detail="No generated TOS in this session")
        outcomes_rows = outcomes_repo.list_for_assessment(db, assessment.id)
        bloom_dist: dict = {}
        for slot, _label in slots_with_labels:
            bloom_dist[slot.bloom_level] = bloom_dist.get(slot.bloom_level, 0) + 1
        tos_data = {
            "learning_outcomes": [{"id": o.id, "text": o.description, "hours": o.hours} for o in outcomes_rows],
            "bloom_distribution": bloom_dist,
            "tos_matrix": _build_tos_matrix(slots_with_labels),
        }

    is_ready, issues = check_tos_readiness(tos_data)
    errors = [i[len("ERROR: ") :] for i in issues if i.startswith("ERROR:")]
    warnings = [i[len("WARNING: ") :] for i in issues if i.startswith("WARNING:")]
    statistics = get_tos_statistics(tos_data)

    return TOSValidationResponse(is_valid=is_ready, errors=errors, warnings=warnings, statistics=statistics)


@router.get("/export")
def export_tos(assessment=Depends(get_assessment), db: Session = Depends(get_db)):
    slots_with_labels = tos_slots_repo.list_for_assessment_with_labels(db, assessment.id)
    if not slots_with_labels:
        raise HTTPException(status_code=409, detail="No TOS has been generated yet")

    # export_tos_fixed_template()/generate_tos_from_assigned_slots() expect positional
    # outcome ids (see generate() above) -- translate the real FK ids back for this
    # export-only call; nothing persisted here uses these positions.
    ordered_outcomes = outcomes_repo.list_for_assessment(db, assessment.id)
    real_id_to_position = {o.id: i for i, o in enumerate(ordered_outcomes)}
    outcomes_for_export = [{"id": i, "text": o.description, "hours": o.hours} for i, o in enumerate(ordered_outcomes)]

    assigned_slots_for_export = [
        {
            "outcome_id": real_id_to_position[slot.outcome_id],
            "outcome_text": slot.outcome_text,
            "bloom_level": slot.bloom_level,
            "question_type": label,
            "points": slot.points,
        }
        for slot, label in slots_with_labels
    ]

    tos_items_matrix, _bloom_totals, points_matrix = generate_tos_from_assigned_slots(assigned_slots_for_export)

    meta = {
        "name": assessment.instructor,
        "subject_code": assessment.course_code,
        "title": assessment.course_title,
        "semester": assessment.semester,
        "exam_term": assessment.exam_term or "Midterm",
        "academic_year": assessment.academic_year,
        "schedule": "",
        "course": "",
        "exam_date": "",
        "course_content": "",
    }

    total_items = len(assigned_slots_for_export)
    total_points = sum(s["points"] for s in assigned_slots_for_export)

    excel = export_tos_fixed_template(
        meta, outcomes_for_export, tos_items_matrix, total_items, total_points, points_matrix=points_matrix
    )

    course_code = assessment.course_code or "TOS"
    exam_term = assessment.exam_term or "Midterm"
    filename = f"TOS_{course_code}_{exam_term}.xlsx"

    return StreamingResponse(
        excel,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
