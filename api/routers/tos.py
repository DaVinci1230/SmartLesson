import io

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from core.config import MAX_TOS_UPLOAD_MB
from services.question_type_service import QuestionType, compute_question_type_totals
from services.tos_file_parser import parse_tos_file, validate_tos_for_tqs_generation
from services.tos_service import generate_tos, generate_tos_from_assigned_slots
from services.tos_slot_assignment_service import assign_question_types_to_bloom_slots
from services.tos_template_renderer import export_tos_fixed_template
from services.tos_validation import check_tos_readiness, get_tos_statistics
from api.deps import get_session_store
from api.schemas import (
    BloomWeights,
    OutcomeResponse,
    QuestionTypeResponse,
    TOSGenerateRequest,
    TOSResponse,
    TOSSlotResponse,
    TOSUploadResponse,
    TOSValidateRequest,
    TOSValidationResponse,
)

router = APIRouter(prefix="/api/tos", tags=["tos"])


def _qt_response(qt: QuestionType) -> QuestionTypeResponse:
    return QuestionTypeResponse(
        id=qt.id, type=qt.type, items=qt.items,
        points_per_item=qt.points_per_item, total_points=qt.total_points(),
    )


def _build_tos_response(tos: dict) -> TOSResponse:
    return TOSResponse(
        outcomes=[OutcomeResponse(**o) for o in tos["outcomes"]],
        slots=[
            TOSSlotResponse(
                slot_id=s["slot_id"], outcome_id=s["outcome_id"], bloom_level=s["bloom_level"],
                question_type=s["question_type"], item_count=1, points=s["points"],
            )
            for s in tos["assigned_slots"]
        ],
        bloom_totals=tos["bloom_totals"],
        question_types=[_qt_response(QuestionType.from_dict(d)) for d in tos["question_types"]],
        total_items=tos["total_items"],
        total_points=tos["total_points"],
    )


@router.post("/generate", response_model=TOSResponse)
def generate(body: TOSGenerateRequest, store: dict = Depends(get_session_store)):
    outcomes = store.get("outcomes", [])
    if not outcomes:
        raise HTTPException(status_code=400, detail="No learning outcomes configured yet")

    bloom_weights_raw = store.get("bloom_weights")
    if not bloom_weights_raw:
        raise HTTPException(status_code=400, detail="Bloom distribution not configured yet")

    question_types_raw = store.get("question_types")
    if not question_types_raw:
        raise HTTPException(status_code=400, detail="Question types not configured yet")

    # tos_template_renderer.py's Excel export indexes TOS matrix rows by 0-based
    # LIST POSITION, not by the outcome's stable CRUD id. Re-snapshot with fresh
    # sequential ids here so the eventual export renders correctly regardless of
    # what stable ids the outcomes CRUD store happens to hold (e.g. after deletes).
    snapshot_outcomes = [
        {"id": i, "text": o["text"], "hours": o["hours"]} for i, o in enumerate(outcomes)
    ]
    question_types_list = [QuestionType.from_dict(d) for d in question_types_raw]

    try:
        result = generate_tos(
            outcomes=snapshot_outcomes,
            bloom_weights=BloomWeights(**bloom_weights_raw).to_service_dict(),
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
        d["slot_id"] = f"slot-{i:04d}"
        slot_dicts.append(d)

    total_points = sum(s["points"] for s in slot_dicts)

    tos = {
        "outcomes": snapshot_outcomes,
        "tos_matrix": result["tos_matrix"],
        "bloom_totals": result["bloom_totals"],
        "question_types": [qt.to_dict() for qt in question_types_list],
        "total_items": len(slot_dicts),
        "total_points": total_points,
        "assigned_slots": slot_dicts,
    }
    store["tos"] = tos
    # A new TOS invalidates any previously generated questions -- their slot_ids
    # no longer correspond to anything in the fresh assigned_slots.
    store.pop("generated_tqs", None)
    store.pop("tqs_stats", None)

    return _build_tos_response(tos)


@router.get("", response_model=TOSResponse)
def get_tos(store: dict = Depends(get_session_store)):
    tos = store.get("tos")
    if not tos:
        raise HTTPException(status_code=404, detail="No TOS has been generated yet")
    return _build_tos_response(tos)


@router.post("/upload", response_model=TOSUploadResponse)
async def upload_tos(file: UploadFile = File(...), store: dict = Depends(get_session_store)):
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
    store["uploaded_tos"] = data

    return TOSUploadResponse(
        tos_data=data,
        is_valid=is_valid,
        errors=[] if is_valid else [message],
        warnings=[],
    )


def _adapt_generated_for_validator(tos: dict) -> dict:
    """tos_validation.py's TOSValidator expects the tos_file_parser normalized
    shape (learning_outcomes / bloom_distribution / tos_matrix). The generated-TOS
    pipeline produces different key names (outcomes / bloom_totals); adapt here
    rather than changing either service."""
    return {
        "learning_outcomes": tos["outcomes"],
        "bloom_distribution": tos["bloom_totals"],
        "tos_matrix": tos["tos_matrix"],
    }


@router.post("/validate", response_model=TOSValidationResponse)
def validate(body: TOSValidateRequest, store: dict = Depends(get_session_store)):
    if body.source == "uploaded":
        tos_data = store.get("uploaded_tos")
        if not tos_data:
            raise HTTPException(status_code=404, detail="No uploaded TOS in this session")
    else:
        tos = store.get("tos")
        if not tos:
            raise HTTPException(status_code=404, detail="No generated TOS in this session")
        tos_data = _adapt_generated_for_validator(tos)

    is_ready, issues = check_tos_readiness(tos_data)
    errors = [i[len("ERROR: "):] for i in issues if i.startswith("ERROR:")]
    warnings = [i[len("WARNING: "):] for i in issues if i.startswith("WARNING:")]
    statistics = get_tos_statistics(tos_data)

    return TOSValidationResponse(is_valid=is_ready, errors=errors, warnings=warnings, statistics=statistics)


@router.get("/export")
def export_tos(store: dict = Depends(get_session_store)):
    tos = store.get("tos")
    if not tos:
        raise HTTPException(status_code=409, detail="No TOS has been generated yet")

    assigned_slots = tos["assigned_slots"]
    tos_items_matrix, _bloom_totals, points_matrix = generate_tos_from_assigned_slots(assigned_slots)

    course_details = store.get("course_details", {})
    meta = {
        "name": course_details.get("instructor", ""),
        "subject_code": course_details.get("course_code", ""),
        "title": course_details.get("course_title", ""),
        "semester": course_details.get("semester", ""),
        "exam_term": course_details.get("exam_term", "Midterm"),
        "academic_year": course_details.get("academic_year", ""),
        "schedule": "",
        "course": "",
        "exam_date": "",
        "course_content": "",
    }

    total_items = len(assigned_slots)
    total_points = sum(s["points"] for s in assigned_slots)

    excel = export_tos_fixed_template(
        meta, tos["outcomes"], tos_items_matrix, total_items, total_points,
        points_matrix=points_matrix,
    )

    course_code = course_details.get("course_code", "TOS")
    exam_term = course_details.get("exam_term", "Midterm")
    filename = f"TOS_{course_code}_{exam_term}.xlsx"

    return StreamingResponse(
        excel,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
