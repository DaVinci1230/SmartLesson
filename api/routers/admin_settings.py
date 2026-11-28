"""Admin: Settings -> Branding. Every change is audited."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, File, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api import settings
from api.deps import get_db, require_admin
from models.user import User

router = APIRouter(prefix="/api/admin/settings", tags=["admin-settings"], dependencies=[Depends(require_admin)])


class LogoInfo(BaseModel):
    content_type: str
    size: int
    sha256: str


class BrandingAdmin(BaseModel):
    institution_name: str
    college_name: str
    logo_url: Optional[str] = None
    logo: Optional[LogoInfo] = None
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = None


class BrandingNames(BaseModel):
    institution_name: str = Field(..., min_length=1, max_length=200)
    college_name: str = Field(..., min_length=1, max_length=200)


@router.get("/branding", response_model=BrandingAdmin)
def get_branding(db: Session = Depends(get_db)):
    return settings.admin_branding(db)


@router.put("/branding", response_model=BrandingAdmin)
def update_branding(body: BrandingNames, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    settings.update_names(db, admin, body.institution_name, body.college_name, request=request)
    db.commit()
    return settings.admin_branding(db)


@router.post("/branding/logo", response_model=BrandingAdmin)
async def upload_logo(
    request: Request, file: UploadFile = File(...), admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    # Read at most one byte past the limit so an oversized upload is rejected without buffering it all.
    data = await file.read(settings.MAX_LOGO_BYTES + 1)
    settings.set_logo(db, admin, data, request=request)
    db.commit()
    return settings.admin_branding(db)


@router.delete("/branding/logo", response_model=BrandingAdmin)
def delete_logo(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    settings.remove_logo(db, admin, request=request)
    db.commit()
    return settings.admin_branding(db)
