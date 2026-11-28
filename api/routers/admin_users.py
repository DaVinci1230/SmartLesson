from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api import audit
from api.admin_schemas import UserCreate, UserResponse, UserUpdate, UserWithTemporaryPassword
from api.deps import get_db, require_admin
from api.schemas import ProgramBrief
from api.security import generate_temporary_password, hash_password
from models.assessment import Assessment
from models.program import Program
from models.user import AUTHOR_ROLES, PROGRAM_ROLES, User

router = APIRouter(prefix="/api/admin/users", tags=["admin-users"], dependencies=[Depends(require_admin)])


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _invalid(detail: str) -> HTTPException:
    return HTTPException(status_code=422, detail=detail)


def to_response(user: User) -> UserResponse:
    now = datetime.now(timezone.utc)
    return UserResponse(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        program=ProgramBrief.model_validate(user.program) if user.program else None,
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        locked_until=user.locked_until if user.locked_until and user.locked_until > now else None,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def _active_program_head(db: Session, program_id: int, exclude_user_id: Optional[int] = None) -> Optional[User]:
    q = db.query(User).filter(User.program_id == program_id, User.role == "program_head", User.is_active.is_(True))
    if exclude_user_id is not None:
        q = q.filter(User.id != exclude_user_id)
    return q.first()


def _check_role_program(
    db: Session, role: str, program_id: Optional[int], *, user_id: Optional[int] = None, active: bool = True
) -> None:
    """Friendly, specific errors for the rules the DB also enforces
    (ck_users_program_by_role, uq_users_one_active_program_head)."""
    if role not in PROGRAM_ROLES:
        if program_id is not None:
            raise _invalid("Only faculty and program heads belong to a program; leave program empty for this role.")
        return
    if program_id is None:
        raise _invalid("A program is required for faculty and program heads.")
    program = db.get(Program, program_id)
    if program is None:
        raise _invalid("Program not found.")
    if not program.is_active:
        raise _conflict(f"Program {program.code} is inactive. Reactivate it first.")
    if role == "program_head" and active:
        existing = _active_program_head(db, program_id, exclude_user_id=user_id)
        if existing is not None:
            raise _conflict(
                f"{program.code} already has an active program head ({existing.full_name}). "
                "Change their role or deactivate them first."
            )


def _other_active_admins(db: Session, user_id: int) -> int:
    return (
        db.query(func.count(User.id))
        .filter(User.role == "admin", User.is_active.is_(True), User.id != user_id)
        .scalar()
    )


def _owns_assessments(db: Session, user_id: int) -> bool:
    return db.query(Assessment.id).filter(Assessment.user_id == user_id).first() is not None


def _commit(db: Session) -> None:
    """Race-safe backstop: if a concurrent request slipped past the pre-checks,
    the DB constraint fires and we still answer 409, not 500."""
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        msg = str(e.orig)
        if "uq_users_one_active_program_head" in msg:
            raise _conflict("That program already has an active program head.")
        if "uq_users_username_lower" in msg:
            raise _conflict("That username is already taken.")
        raise _conflict("The change conflicts with existing data.")


@router.get("", response_model=list[UserResponse])
def list_users(
    role: Optional[str] = None,
    program_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    q: Optional[str] = Query(None, max_length=100),
    db: Session = Depends(get_db),
):
    query = db.query(User)
    if role:
        query = query.filter(User.role == role)
    if program_id is not None:
        query = query.filter(User.program_id == program_id)
    if is_active is not None:
        query = query.filter(User.is_active.is_(is_active))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(User.username.ilike(like), User.full_name.ilike(like)))
    return [to_response(u) for u in query.order_by(User.full_name, User.id).all()]


@router.get("/{user_id}", response_model=UserResponse)
def get_user(user_id: int, db: Session = Depends(get_db)):
    return to_response(_get_user_or_404(db, user_id))


@router.post("", response_model=UserWithTemporaryPassword, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(User.id).filter(func.lower(User.username) == body.username.lower()).first():
        raise _conflict("That username is already taken.")
    _check_role_program(db, body.role, body.program_id)

    temporary_password = generate_temporary_password()
    user = User(
        username=body.username,
        full_name=body.full_name,
        role=body.role,
        program_id=body.program_id,
        password_hash=hash_password(temporary_password),
        must_change_password=True,
    )
    db.add(user)
    db.flush()
    audit.record(
        db,
        audit.USER_CREATED,
        actor_id=admin.id,
        entity="user",
        entity_id=user.id,
        details={"username": user.username, "full_name": user.full_name, "role": user.role, "program_id": user.program_id},
        request=request,
    )
    _commit(db)
    db.refresh(user)
    return UserWithTemporaryPassword(user=to_response(user), temporary_password=temporary_password)


@router.put("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    body: UserUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, user_id)
    role_changed = body.role != user.role
    program_changed = body.program_id != user.program_id

    if role_changed:
        if user.id == admin.id:
            raise _conflict("You cannot change your own role.")
        if user.role == "admin" and user.is_active and _other_active_admins(db, user.id) == 0:
            raise _conflict("This is the last active administrator; their role cannot be changed.")
        # Moving between faculty and program_head keeps authoring rights, so the
        # user's assessments stay reachable. Any other change would orphan them.
        keeps_authoring = user.role in AUTHOR_ROLES and body.role in AUTHOR_ROLES
        if not keeps_authoring and _owns_assessments(db, user.id):
            raise _conflict(
                "This user owns assessments, so their role cannot be changed to one that cannot author exams."
            )
    if role_changed or program_changed:
        _check_role_program(db, body.role, body.program_id, user_id=user.id, active=user.is_active)

    changes = {}
    for field in ("full_name", "role", "program_id"):
        old, new = getattr(user, field), getattr(body, field)
        if old != new:
            changes[field] = [old, new]
            setattr(user, field, new)
    if not changes:
        return to_response(user)

    if role_changed or program_changed:
        user.token_version += 1  # role/program is part of every authorization decision
    audit.record(
        db, audit.USER_UPDATED, actor_id=admin.id, entity="user", entity_id=user.id,
        details={"username": user.username, "changes": changes}, request=request,
    )
    _commit(db)
    db.refresh(user)
    return to_response(user)


@router.post("/{user_id}/deactivate", response_model=UserResponse)
def deactivate_user(user_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = _get_user_or_404(db, user_id)
    if not user.is_active:
        return to_response(user)
    if user.id == admin.id:
        raise _conflict("You cannot deactivate your own account.")
    if user.role == "admin" and _other_active_admins(db, user.id) == 0:
        raise _conflict("This is the last active administrator and cannot be deactivated.")
    user.is_active = False
    user.token_version += 1
    audit.record(
        db, audit.USER_DEACTIVATED, actor_id=admin.id, entity="user", entity_id=user.id,
        details={"username": user.username}, request=request,
    )
    _commit(db)
    db.refresh(user)
    return to_response(user)


@router.post("/{user_id}/reactivate", response_model=UserResponse)
def reactivate_user(user_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = _get_user_or_404(db, user_id)
    if user.is_active:
        return to_response(user)
    _check_role_program(db, user.role, user.program_id, user_id=user.id, active=True)
    user.is_active = True
    audit.record(
        db, audit.USER_REACTIVATED, actor_id=admin.id, entity="user", entity_id=user.id,
        details={"username": user.username}, request=request,
    )
    _commit(db)
    db.refresh(user)
    return to_response(user)


@router.post("/{user_id}/reset-password", response_model=UserWithTemporaryPassword)
def reset_password(user_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """New server-generated temporary password (shown once), forced change on
    next login, every existing session killed, and any login lockout cleared."""
    user = _get_user_or_404(db, user_id)
    temporary_password = generate_temporary_password()
    was_locked = bool(user.locked_until and user.locked_until > datetime.now(timezone.utc))
    user.password_hash = hash_password(temporary_password)
    user.must_change_password = True
    user.token_version += 1
    user.failed_login_count = 0
    user.locked_until = None
    audit.record(
        db, audit.USER_PASSWORD_RESET, actor_id=admin.id, entity="user", entity_id=user.id,
        details={"username": user.username, "cleared_lockout": was_locked}, request=request,
    )
    _commit(db)
    db.refresh(user)
    return UserWithTemporaryPassword(user=to_response(user), temporary_password=temporary_password)
