from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from api.deps import enforce_edit_lock, get_assessment, get_db, is_locked, require_author
from api.repositories import assessments as assessments_repo
from api.settings import export_branding
from services.exam_snapshot import build_snapshot
from services.snapshot_export import NothingToExport, render_tqs

# Router-level: every route here (current and future) is author-only, and
# write routes are refused while the assessment is under review.
router = APIRouter(
    prefix="/api/assessments/{assessment_id}/tqs",
    tags=["assessment-export"],
    dependencies=[Depends(require_author), Depends(enforce_edit_lock)],
)


@router.get("/export")
def export_tqs(
    format: Literal["docx", "pdf", "csv"] = Query(...),
    course_name: Optional[str] = Query(None),
    exam_title: Optional[str] = Query(None),
    instructor_name: str = Query(""),
    shuffle_choices: bool = Query(False),
    generate_versions: bool = Query(False),
    num_versions: int = Query(2, ge=1, le=10),
    assessment=Depends(get_assessment),
    db: Session = Depends(get_db),
):
    """Live export: renders a snapshot of the current rows through the same
    renderer submitted versions use (services/snapshot_export.py)."""
    try:
        rendered = render_tqs(
            build_snapshot(db, assessment), format,
            course_name=course_name, exam_title=exam_title, instructor_name=instructor_name,
            shuffle_choices=shuffle_choices, generate_versions=generate_versions, num_versions=num_versions,
            branding=export_branding(db),
        )
    except NothingToExport:
        raise HTTPException(status_code=404, detail="No generated questions in this session")

    # Wizard progress marker only -- skipped while frozen under review.
    if not is_locked(db, assessment.id):
        assessments_repo.set_status(db, assessment, "exported")

    return StreamingResponse(
        rendered.buffer,
        media_type=rendered.media_type,
        headers={"Content-Disposition": f'attachment; filename="{rendered.filename}"'},
    )
