"""PUBLIC branding (no auth): the login page needs it before sign-in.
Returns ONLY institution_name, college_name and the logo URL -- nothing else
in the system is public."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api import settings
from api.deps import get_db

router = APIRouter(prefix="/api/branding", tags=["branding"])


class PublicBranding(BaseModel):
    institution_name: str
    college_name: str
    logo_url: Optional[str] = None


@router.get("", response_model=PublicBranding)
def get_branding(db: Session = Depends(get_db)):
    return settings.public_branding(db)


@router.get("/logo")
def get_logo(db: Session = Depends(get_db)):
    found = settings.logo_bytes(db)
    if found is None:
        raise HTTPException(status_code=404, detail="No logo configured")
    data, content_type = found
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Cache-Control": "public, max-age=300",
            "X-Content-Type-Options": "nosniff",
            # Defense in depth for SVG: even opened directly, nothing in it can run or load.
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        },
    )
