"""System settings -- branding (institution/college names, logo).

The only public surface is the branding itself (GET /api/branding and the
logo image), because the login page needs it before anyone signs in.
Everything else here is admin-only, and every change is audited.

Logo rules: PNG, JPEG or SVG, at most 500 KB, type decided by the file's
actual bytes (not its name or declared type). SVGs are rejected -- not
"cleaned" -- if they contain anything active: scripts, event handlers,
foreignObject/iframe/embed/object, external or javascript:/data: links,
DOCTYPE/ENTITY declarations, or CSS imports/external url()s.
"""
import base64
import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from api import audit
from models.system_setting import SystemSetting
from models.user import User

DEFAULT_INSTITUTION = "Holy Child Central Colleges, Inc."
DEFAULT_COLLEGE = "College of Computer Studies"
NAME_KEYS = ("institution_name", "college_name")
LOGO_KEY = "logo"
MAX_LOGO_BYTES = 500 * 1024

_PNG = b"\x89PNG\r\n\x1a\n"
_JPEG = b"\xff\xd8\xff"
_SVG_FORBIDDEN_TAGS = {"script", "foreignobject", "iframe", "embed", "object", "handler", "listener"}
_HREF_ATTRS = {"href"}  # covers xlink:href too (namespace is stripped below)
_CSS_DANGER = re.compile(r"@import|javascript:|expression\s*\(|url\(\s*['\"]?(?!#)", re.I)


def _invalid(detail: str, status_code: int = 422) -> HTTPException:
    return HTTPException(status_code=status_code, detail=detail)


# ------------------------------------------------------------------ read


def _rows(db: Session) -> dict[str, SystemSetting]:
    keys = NAME_KEYS + (LOGO_KEY,)
    return {r.key: r for r in db.query(SystemSetting).filter(SystemSetting.key.in_(keys)).all()}


def _value(rows: dict, key: str, default: Any) -> Any:
    row = rows.get(key)
    return default if row is None or row.value is None else row.value


def branding_names(db: Session) -> tuple[str, str]:
    rows = _rows(db)
    return _value(rows, "institution_name", DEFAULT_INSTITUTION), _value(rows, "college_name", DEFAULT_COLLEGE)


def export_branding(db: Session) -> dict:
    """What exported documents print in their header."""
    institution, college = branding_names(db)
    return {"institution_name": institution, "college_name": college}


def logo_url(logo: Optional[dict]) -> Optional[str]:
    # Cache-busting version so a new upload shows immediately.
    return f"/api/branding/logo?v={logo['sha256'][:12]}" if logo else None


def public_branding(db: Session) -> dict:
    rows = _rows(db)
    return {
        "institution_name": _value(rows, "institution_name", DEFAULT_INSTITUTION),
        "college_name": _value(rows, "college_name", DEFAULT_COLLEGE),
        "logo_url": logo_url(_value(rows, LOGO_KEY, None)),
    }


def admin_branding(db: Session) -> dict:
    rows = _rows(db)
    logo = _value(rows, LOGO_KEY, None)
    latest: Optional[SystemSetting] = max(
        (r for r in rows.values() if r.updated_by is not None), key=lambda r: r.updated_at, default=None
    )
    who = db.get(User, latest.updated_by) if latest else None
    return {
        **public_branding(db),
        "logo": {k: logo[k] for k in ("content_type", "size", "sha256")} if logo else None,
        "updated_at": latest.updated_at if latest else None,
        "updated_by": who.full_name if who else None,
    }


def logo_bytes(db: Session) -> Optional[tuple[bytes, str]]:
    logo = _value(_rows(db), LOGO_KEY, None)
    if not logo:
        return None
    return base64.b64decode(logo["data_b64"]), logo["content_type"]


# ------------------------------------------------------------------ write


def _set(db: Session, key: str, value: Any, user: User) -> None:
    row = db.get(SystemSetting, key)
    if row is None:
        db.add(SystemSetting(key=key, value=value, updated_by=user.id))
    else:
        row.value = value
        row.updated_by = user.id
        row.updated_at = datetime.now().astimezone()


def update_names(db: Session, user: User, institution_name: str, college_name: str, request=None) -> None:
    current = dict(zip(NAME_KEYS, branding_names(db)))
    new = {"institution_name": institution_name.strip(), "college_name": college_name.strip()}
    for k, v in new.items():
        if not v:
            raise _invalid(f"{k.replace('_', ' ').capitalize()} must not be blank.")
    changes = {k: [current[k], v] for k, v in new.items() if current[k] != v}
    if not changes:
        return
    for k in changes:
        _set(db, k, new[k], user)
    audit.record(db, audit.SETTINGS_BRANDING_UPDATED, actor_id=user.id, entity="settings", details={"changes": changes}, request=request)


def _check_svg(data: bytes) -> None:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise _invalid("The SVG must be UTF-8 text.")
    lowered = text.lower()
    if "<!doctype" in lowered or "<!entity" in lowered:
        raise _invalid("SVGs with DOCTYPE or ENTITY declarations aren't allowed.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise _invalid("That SVG couldn't be read (invalid XML).")
    if root.tag.rsplit("}", 1)[-1].lower() != "svg":
        raise _invalid("That file isn't an SVG image.")
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1].lower() if isinstance(el.tag, str) else ""
        if tag in _SVG_FORBIDDEN_TAGS:
            raise _invalid(f"SVGs containing <{tag}> aren't allowed.")
        if tag == "style" and el.text and _CSS_DANGER.search(el.text):
            raise _invalid("SVG styles may not import or load external resources.")
        for name, value in el.attrib.items():
            local = name.rsplit("}", 1)[-1].lower()
            if local.startswith("on"):
                raise _invalid("SVGs with event-handler attributes (e.g. onload) aren't allowed.")
            if local in _HREF_ATTRS and not value.strip().startswith("#"):
                raise _invalid("SVGs may only link to their own elements (#id), not external or script URLs.")
            if local == "style" and _CSS_DANGER.search(value):
                raise _invalid("SVG styles may not import or load external resources.")


def _detect_type(data: bytes) -> str:
    if data.startswith(_PNG):
        return "image/png"
    if data.startswith(_JPEG):
        return "image/jpeg"
    head = data[:512].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if head.startswith(b"<?xml") or head.startswith(b"<svg") or head.startswith(b"<!--"):
        _check_svg(data)
        return "image/svg+xml"
    raise _invalid("Logo must be a PNG, JPG or SVG image.")


def set_logo(db: Session, user: User, data: bytes, request=None) -> None:
    if not data:
        raise _invalid("The file is empty.")
    if len(data) > MAX_LOGO_BYTES:
        raise _invalid(f"Logo must be at most {MAX_LOGO_BYTES // 1024} KB.", status_code=413)
    content_type = _detect_type(data)
    sha = hashlib.sha256(data).hexdigest()
    _set(
        db, LOGO_KEY,
        {"content_type": content_type, "data_b64": base64.b64encode(data).decode("ascii"), "size": len(data), "sha256": sha},
        user,
    )
    audit.record(
        db, audit.SETTINGS_LOGO_UPLOADED, actor_id=user.id, entity="settings",
        details={"content_type": content_type, "size": len(data), "sha256": sha}, request=request,
    )


def remove_logo(db: Session, user: User, request=None) -> None:
    if _value(_rows(db), LOGO_KEY, None) is None:
        return
    _set(db, LOGO_KEY, None, user)
    audit.record(db, audit.SETTINGS_LOGO_REMOVED, actor_id=user.id, entity="settings", request=request)
