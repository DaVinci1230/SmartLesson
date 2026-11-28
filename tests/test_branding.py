"""Configurable branding: public endpoint shape, admin-only changes, logo
validation (size/type/SVG safety), audit, and the name in exported headers."""
import io

import openpyxl
import pytest
from docx import Document
from PIL import Image

from core.database import SessionLocal
from models.audit_log import AuditLog
from tests.conftest import login, make_program, make_user
from tests.test_reviews import _setup_faculty, _submitted

DEFAULTS = {"institution_name": "Holy Child Central Colleges, Inc.", "college_name": "College of Computer Studies"}
CLEAN_SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4" fill="#123"/></svg>'


def _image(fmt: str, size=(8, 8)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (20, 40, 90)).save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture
def admin(client):
    user = make_user("admin")
    h = login(client, user.username)
    yield user, h
    # Leave branding as the defaults for every other test.
    client.put("/api/admin/settings/branding", json=DEFAULTS, headers=h)
    client.delete("/api/admin/settings/branding/logo", headers=h)


def _upload(client, h, data: bytes, name="logo.png", ctype="image/png"):
    return client.post("/api/admin/settings/branding/logo", files={"file": (name, data, ctype)}, headers=h)


def _audit(action):
    with SessionLocal() as db:
        return db.query(AuditLog).filter(AuditLog.action == action).order_by(AuditLog.id.desc()).all()


def test_branding_is_public_and_returns_only_branding(client):
    r = client.get("/api/branding", headers={"Authorization": ""})
    assert r.status_code == 200
    assert r.json() == {**DEFAULTS, "logo_url": None}
    assert client.get("/api/branding/logo", headers={"Authorization": ""}).status_code == 404
    # Nothing else became public.
    for path in ("/api/admin/settings/branding", "/api/assessments", "/api/reviews", "/api/notifications"):
        assert client.get(path, headers={"Authorization": ""}).status_code in (401, 403), path


@pytest.mark.parametrize("role", ["faculty", "program_head", "qa_officer", "academic_office", "custodian"])
def test_only_admin_can_change_settings(client, role):
    h = login(client, make_user(role, program_id=make_program().id if role in ("faculty", "program_head") else None).username)
    assert client.get("/api/admin/settings/branding", headers=h).status_code == 403
    assert client.put("/api/admin/settings/branding", json={"institution_name": "X", "college_name": "Y"}, headers=h).status_code == 403
    assert _upload(client, h, _image("PNG")).status_code == 403
    assert client.delete("/api/admin/settings/branding/logo", headers=h).status_code == 403
    assert client.get("/api/branding").json()["institution_name"] == DEFAULTS["institution_name"]


def test_admin_updates_names_audited_and_used_in_exports(client, admin):
    user, h = admin
    r = client.put("/api/admin/settings/branding", json={"institution_name": "  Test University  ", "college_name": "College of Testing"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["institution_name"] == "Test University" and r.json()["updated_by"] == user.full_name
    assert client.get("/api/branding").json()["institution_name"] == "Test University"

    entry = _audit("settings.branding_updated")[0]
    assert entry.user_id == user.id
    assert entry.details["changes"]["institution_name"] == [DEFAULTS["institution_name"], "Test University"]

    assert client.put("/api/admin/settings/branding", json={"institution_name": "   ", "college_name": "x"}, headers=h).status_code == 422

    # Exported headers carry the names.
    fh, aid, _ = _submitted(client, _setup_faculty()[0])
    tos = openpyxl.load_workbook(io.BytesIO(client.get(f"/api/assessments/{aid}/tos/export", headers=fh).content)).active
    assert tos["A1"].value.splitlines() == ["TEST UNIVERSITY", "College of Testing"]
    assert tos["A2"].value == "TABLE OF SPECIFICATIONS (TOS)"
    docx = client.get(f"/api/assessments/{aid}/versions/1/tqs/export", params={"format": "docx"}, headers=fh)
    text_ = "\n".join(p.text for p in Document(io.BytesIO(docx.content)).paragraphs)
    assert "TEST UNIVERSITY" in text_ and "College of Testing" in text_


def test_logo_upload_validation_and_audit(client, admin):
    user, h = admin
    png = _image("PNG")
    r = _upload(client, h, png)
    assert r.status_code == 200, r.text
    assert r.json()["logo"]["content_type"] == "image/png" and r.json()["logo"]["size"] == len(png)
    url = client.get("/api/branding").json()["logo_url"]
    assert url.startswith("/api/branding/logo?v=")
    served = client.get(url, headers={"Authorization": ""})
    assert served.status_code == 200 and served.content == png and served.headers["content-type"] == "image/png"
    assert served.headers["x-content-type-options"] == "nosniff"

    assert _upload(client, h, _image("JPEG"), "logo.jpg", "image/jpeg").json()["logo"]["content_type"] == "image/jpeg"
    assert _upload(client, h, CLEAN_SVG, "logo.svg", "image/svg+xml").json()["logo"]["content_type"] == "image/svg+xml"

    # Type is decided by content, not by the name or declared type.
    assert _upload(client, h, _image("GIF"), "logo.png", "image/png").status_code == 422
    assert _upload(client, h, b"hello, not an image", "logo.png", "image/png").status_code == 422
    assert _upload(client, h, b"", "logo.png", "image/png").status_code == 422
    # Size limit: 500 KB.
    big = b"\x89PNG\r\n\x1a\n" + b"0" * (500 * 1024)
    assert _upload(client, h, big).status_code == 413

    with SessionLocal() as db:
        uploads = [a for a in _audit("settings.logo_uploaded") if a.user_id == user.id]
    assert [a.details["content_type"] for a in uploads][:3] == ["image/svg+xml", "image/jpeg", "image/png"]
    assert all("data_b64" not in a.details for a in uploads)  # the image itself is never in the audit log

    assert client.delete("/api/admin/settings/branding/logo", headers=h).json()["logo_url"] is None
    assert client.get("/api/branding").json()["logo_url"] is None
    assert _audit("settings.logo_removed")[0].user_id == user.id


@pytest.mark.parametrize(
    "svg",
    [
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><rect/></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg"><a href="javascript:alert(1)"><rect/></a></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><image xlink:href="https://evil.example/x.png"/></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg"><foreignObject><div>hi</div></foreignObject></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg"><style>@import url(https://evil.example/x.css);</style></svg>',
        b'<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY x "y">]><svg xmlns="http://www.w3.org/2000/svg">&x;</svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg"><rect style="fill:url(https://evil.example/p)"/></svg>',
    ],
)
def test_unsafe_svgs_are_rejected(client, admin, svg):
    _user, h = admin
    r = _upload(client, h, svg, "logo.svg", "image/svg+xml")
    assert r.status_code == 422, r.text
    assert client.get("/api/branding").json()["logo_url"] is None
