from typing import Optional

from sqlalchemy.orm import Session

from models.user import User


def get_by_username(db: Session, username: str) -> Optional[User]:
    return db.query(User).filter(User.username == username).first()
