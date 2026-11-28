from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.admin_schemas import AdminSummary, AuditLogEntry, AuditLogPage
from api.deps import get_db, require_admin
from models.audit_log import AuditLog
from models.program import Program
from models.user import ROLES, User

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/audit-log", response_model=AuditLogPage)
def list_audit_log(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    action: Optional[str] = None,
    user_id: Optional[int] = None,
    entity: Optional[str] = None,
    entity_id: Optional[int] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog, User.username).outerjoin(User, User.id == AuditLog.user_id)
    if action:
        # "auth" matches every auth.* action; "auth.login" matches exactly.
        q = q.filter(AuditLog.action == action if "." in action else AuditLog.action.like(f"{action}.%"))
    if user_id is not None:
        q = q.filter(AuditLog.user_id == user_id)
    if entity:
        q = q.filter(AuditLog.entity == entity)
    if entity_id is not None:
        q = q.filter(AuditLog.entity_id == entity_id)
    if date_from is not None:
        q = q.filter(AuditLog.created_at >= date_from)
    if date_to is not None:
        q = q.filter(AuditLog.created_at <= date_to)

    total = q.with_entities(func.count(AuditLog.id)).scalar()
    rows = q.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    items = [
        AuditLogEntry(
            id=a.id,
            created_at=a.created_at,
            action=a.action,
            actor_id=a.user_id,
            actor_username=username,
            entity=a.entity,
            entity_id=a.entity_id,
            details=a.details or {},
            ip_address=str(a.ip_address) if a.ip_address else None,
        )
        for a, username in rows
    ]
    return AuditLogPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/summary", response_model=AdminSummary)
def summary(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    by_role = dict(
        db.query(User.role, func.count(User.id)).filter(User.is_active.is_(True)).group_by(User.role).all()
    )
    active = db.query(func.count(User.id)).filter(User.is_active.is_(True)).scalar()
    inactive = db.query(func.count(User.id)).filter(User.is_active.is_(False)).scalar()
    locked = db.query(func.count(User.id)).filter(User.locked_until > now).scalar()
    pending = (
        db.query(func.count(User.id))
        .filter(User.is_active.is_(True), User.must_change_password.is_(True))
        .scalar()
    )
    programs = db.query(Program).all()
    heads = {
        pid
        for (pid,) in db.query(User.program_id)
        .filter(User.role == "program_head", User.is_active.is_(True))
        .all()
    }
    return AdminSummary(
        users_by_role={r: by_role.get(r, 0) for r in ROLES},
        active_users=active,
        inactive_users=inactive,
        locked_users=locked,
        pending_password_change=pending,
        programs_active=sum(1 for p in programs if p.is_active),
        programs_inactive=sum(1 for p in programs if not p.is_active),
        programs_without_head=sorted(p.code for p in programs if p.is_active and p.id not in heads),
    )
