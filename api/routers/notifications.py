"""The signed-in user's own notifications (any role). Nobody can read or mark
anyone else's: other people's ids answer 404."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api import notifications
from api.deps import get_current_user, get_db
from models.user import User

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


class NotificationItem(BaseModel):
    id: int
    type: str
    title: str
    body: str
    link: str
    created_at: datetime
    read_at: Optional[datetime] = None


class NotificationList(BaseModel):
    items: list[NotificationItem]
    unread: int


class UnreadCount(BaseModel):
    unread: int


def _list(db: Session, user: User, limit: int) -> NotificationList:
    return NotificationList(
        items=[
            NotificationItem(
                id=n.id, type=n.type, title=n.title, body=n.body, link=link, created_at=n.created_at, read_at=n.read_at
            )
            for n, link in notifications.list_for(db, user, limit)
        ],
        unread=notifications.unread_count(db, user),
    )


@router.get("", response_model=NotificationList)
def list_notifications(
    limit: int = Query(20, ge=1, le=100), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return _list(db, user, limit)


@router.get("/unread-count", response_model=UnreadCount)
def unread(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return UnreadCount(unread=notifications.unread_count(db, user))


@router.post("/{notification_id}/read", response_model=UnreadCount)
def mark_read(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notifications.mark_read(db, user, notification_id)
    db.commit()
    return UnreadCount(unread=notifications.unread_count(db, user))


@router.post("/read-all", response_model=UnreadCount)
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notifications.mark_all_read(db, user)
    db.commit()
    return UnreadCount(unread=0)
