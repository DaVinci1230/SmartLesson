from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api import audit
from api.admin_schemas import ProgramResponse, ProgramWrite
from api.deps import get_db, require_admin
from models.program import Program
from models.user import User

router = APIRouter(prefix="/api/admin/programs", tags=["admin-programs"], dependencies=[Depends(require_admin)])


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _active_user_count(db: Session, program_id: int) -> int:
    return (
        db.query(func.count(User.id)).filter(User.program_id == program_id, User.is_active.is_(True)).scalar()
    )


def _to_response(db: Session, p: Program) -> ProgramResponse:
    head = (
        db.query(User.full_name)
        .filter(User.program_id == p.id, User.role == "program_head", User.is_active.is_(True))
        .scalar()
    )
    return ProgramResponse(
        id=p.id,
        code=p.code,
        name=p.name,
        is_active=p.is_active,
        active_user_count=_active_user_count(db, p.id),
        program_head=head,
        created_at=p.created_at,
        updated_at=p.updated_at,
    )


def _get_or_404(db: Session, program_id: int) -> Program:
    p = db.get(Program, program_id)
    if p is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Program not found")
    return p


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("A program with that code already exists.")


@router.get("", response_model=list[ProgramResponse])
def list_programs(db: Session = Depends(get_db)):
    return [_to_response(db, p) for p in db.query(Program).order_by(Program.code).all()]


@router.post("", response_model=ProgramResponse, status_code=status.HTTP_201_CREATED)
def create_program(body: ProgramWrite, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(Program.id).filter(Program.code == body.code).first():
        raise _conflict(f"A program with code {body.code} already exists.")
    p = Program(code=body.code, name=body.name)
    db.add(p)
    db.flush()
    audit.record(
        db, audit.PROGRAM_CREATED, actor_id=admin.id, entity="program", entity_id=p.id,
        details={"code": p.code, "name": p.name}, request=request,
    )
    _commit(db)
    db.refresh(p)
    return _to_response(db, p)


@router.put("/{program_id}", response_model=ProgramResponse)
def update_program(
    program_id: int, body: ProgramWrite, request: Request,
    admin: User = Depends(require_admin), db: Session = Depends(get_db),
):
    p = _get_or_404(db, program_id)
    if body.code != p.code and db.query(Program.id).filter(Program.code == body.code).first():
        raise _conflict(f"A program with code {body.code} already exists.")
    changes = {}
    for field in ("code", "name"):
        old, new = getattr(p, field), getattr(body, field)
        if old != new:
            changes[field] = [old, new]
            setattr(p, field, new)
    if changes:
        audit.record(
            db, audit.PROGRAM_UPDATED, actor_id=admin.id, entity="program", entity_id=p.id,
            details={"code": p.code, "changes": changes}, request=request,
        )
        _commit(db)
        db.refresh(p)
    return _to_response(db, p)


@router.post("/{program_id}/deactivate", response_model=ProgramResponse)
def deactivate_program(program_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    p = _get_or_404(db, program_id)
    if not p.is_active:
        return _to_response(db, p)
    n = _active_user_count(db, p.id)
    if n:
        raise _conflict(
            f"{n} active user(s) still belong to {p.code}. Move them to another program or deactivate them first."
        )
    p.is_active = False
    audit.record(
        db, audit.PROGRAM_DEACTIVATED, actor_id=admin.id, entity="program", entity_id=p.id,
        details={"code": p.code}, request=request,
    )
    _commit(db)
    db.refresh(p)
    return _to_response(db, p)


@router.post("/{program_id}/reactivate", response_model=ProgramResponse)
def reactivate_program(program_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    p = _get_or_404(db, program_id)
    if p.is_active:
        return _to_response(db, p)
    p.is_active = True
    audit.record(
        db, audit.PROGRAM_REACTIVATED, actor_id=admin.id, entity="program", entity_id=p.id,
        details={"code": p.code}, request=request,
    )
    _commit(db)
    db.refresh(p)
    return _to_response(db, p)
