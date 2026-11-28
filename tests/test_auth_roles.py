"""Authentication + role-based access (Phase A)."""
import re

import pytest
from fastapi.routing import APIRoute

from api.main import app
from core.database import SessionLocal
from models.audit_log import AuditLog
from models.user import ROLES, User
from tests.conftest import TEST_PASSWORD, login, make_program, make_user

AUTHORS = {"faculty", "program_head"}


def _admin_headers(client):
    return login(client, make_user("admin").username)


def _audit_actions_for(user_id: int) -> list[str]:
    with SessionLocal() as db:
        return [a.action for a in db.query(AuditLog).filter(AuditLog.entity == "user", AuditLog.entity_id == user_id).order_by(AuditLog.id)]


# ---------------------------------------------------------------- login basics


def test_login_is_db_backed_and_case_insensitive(client):
    user = make_user("qa_officer")
    resp = client.post("/api/auth/login", json={"username": user.username.upper(), "password": TEST_PASSWORD})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["role"] == "qa_officer"
    assert body["must_change_password"] is False

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["id"] == user.id
    assert me.json()["role"] == "qa_officer"
    assert me.json()["program"] is None
    assert "auth.login" in _audit_actions_for(user.id)
    with SessionLocal() as db:
        assert db.get(User, user.id).last_login_at is not None


def test_me_includes_program_for_faculty(client):
    program = make_program()
    user = make_user("faculty", program_id=program.id)
    me = client.get("/api/auth/me", headers=login(client, user.username)).json()
    assert me["program"] == {"id": program.id, "code": program.code, "name": program.name}


def test_bad_credentials_are_generic_401_and_audited(client):
    user = make_user("faculty")
    bad = client.post("/api/auth/login", json={"username": user.username, "password": "wrong-password"})
    unknown = client.post("/api/auth/login", json={"username": "no-such-user-xyz", "password": "whatever-123"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json()["detail"] == unknown.json()["detail"]  # no username enumeration via message

    with SessionLocal() as db:
        rows = db.query(AuditLog).filter(AuditLog.action == "auth.login_failed").all()
    reasons = {(r.details.get("username"), r.details.get("reason")) for r in rows}
    assert (user.username, "bad_password") in reasons
    assert ("no-such-user-xyz", "unknown_user") in reasons
    for r in rows:
        assert "password" not in r.details  # never log the attempted password


def test_inactive_user_cannot_log_in(client):
    user = make_user("faculty", active=False)
    resp = client.post("/api/auth/login", json={"username": user.username, "password": TEST_PASSWORD})
    assert resp.status_code == 403
    assert "deactivated" in resp.json()["detail"]
    # Inactive status is only revealed to someone who knows the password.
    resp = client.post("/api/auth/login", json={"username": user.username, "password": "wrong-password"})
    assert resp.status_code == 401


def test_deactivation_kills_existing_sessions(client):
    user = make_user("faculty")
    headers = login(client, user.username)
    assert client.get("/api/assessments", headers=headers).status_code == 200
    resp = client.post(f"/api/admin/users/{user.id}/deactivate", headers=_admin_headers(client))
    assert resp.status_code == 200, resp.text
    assert client.get("/api/assessments", headers=headers).status_code == 401


def test_role_change_invalidates_old_token(client):
    program = make_program()
    user = make_user("faculty", program_id=program.id)
    headers = login(client, user.username)
    resp = client.put(
        f"/api/admin/users/{user.id}",
        json={"full_name": "Promoted", "role": "program_head", "program_id": program.id},
        headers=_admin_headers(client),
    )
    assert resp.status_code == 200, resp.text
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.get("/api/auth/me", headers=login(client, user.username)).json()["role"] == "program_head"


def test_logout_revokes_session(client):
    headers = login(client, make_user("custodian").username)
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_unauthenticated_requests_are_rejected(client):
    # Previously /question-types/defaults had no auth at all.
    for path in ("/api/assessments", "/api/assessments/1/question-types/defaults", "/api/admin/users"):
        resp = client.get(path, headers={"Authorization": ""})
        assert resp.status_code in (401, 403), path


# ---------------------------------------------------------------- lockout


def test_lockout_after_five_failures_and_admin_reset_clears_it(client):
    user = make_user("faculty")
    for i in range(4):
        r = client.post("/api/auth/login", json={"username": user.username, "password": f"wrong-{i}-xxxxx"})
        assert r.status_code == 401
    r = client.post("/api/auth/login", json={"username": user.username, "password": "wrong-5-xxxxxx"})
    assert r.status_code == 423
    # Even the correct password is refused while locked.
    r = client.post("/api/auth/login", json={"username": user.username, "password": TEST_PASSWORD})
    assert r.status_code == 423
    assert "auth.locked" in _audit_actions_for(user.id)

    admin = _admin_headers(client)
    listed = client.get(f"/api/admin/users/{user.id}", headers=admin).json()
    assert listed["locked_until"] is not None

    reset = client.post(f"/api/admin/users/{user.id}/reset-password", headers=admin)
    assert reset.status_code == 200, reset.text
    temp = reset.json()["temporary_password"]
    assert reset.json()["user"]["locked_until"] is None
    r = client.post("/api/auth/login", json={"username": user.username, "password": temp})
    assert r.status_code == 200
    assert r.json()["must_change_password"] is True


def test_successful_login_resets_failure_counter(client):
    user = make_user("faculty")
    for i in range(4):
        client.post("/api/auth/login", json={"username": user.username, "password": f"wrong-{i}-xxxxx"})
    login(client, user.username)
    for i in range(4):
        r = client.post("/api/auth/login", json={"username": user.username, "password": f"wrong-{i}-yyyyy"})
        assert r.status_code == 401  # counter restarted, so still not locked


# ---------------------------------------------------------------- forced password change


def test_forced_password_change_flow(client):
    user = make_user("faculty", must_change_password=True)
    r = client.post("/api/auth/login", json={"username": user.username, "password": TEST_PASSWORD})
    assert r.status_code == 200
    assert r.json()["must_change_password"] is True
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # Everything except /me, /change-password and /logout is blocked.
    blocked = client.get("/api/assessments", headers=headers)
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "password_change_required"
    assert client.get("/api/auth/me", headers=headers).status_code == 200

    def change(current, new):
        return client.post(
            "/api/auth/change-password", json={"current_password": current, "new_password": new}, headers=headers
        )

    assert change("wrong-current-pw", "a-brand-new-password").status_code == 400
    assert change(TEST_PASSWORD, "short").status_code == 422  # < 10 chars
    assert change(TEST_PASSWORD, "x" * 73).status_code == 422  # > 72 bytes (bcrypt limit)
    assert change(TEST_PASSWORD, TEST_PASSWORD).status_code == 422  # must differ

    ok = change(TEST_PASSWORD, "a-brand-new-password")
    assert ok.status_code == 200, ok.text
    assert ok.json()["must_change_password"] is False
    new_headers = {"Authorization": f"Bearer {ok.json()['access_token']}"}

    assert client.get("/api/auth/me", headers=headers).status_code == 401  # old token is dead
    assert client.get("/api/assessments", headers=new_headers).status_code == 200
    assert client.post("/api/auth/login", json={"username": user.username, "password": TEST_PASSWORD}).status_code == 401
    login(client, user.username, "a-brand-new-password")
    assert "auth.password_changed" in _audit_actions_for(user.id)


# ---------------------------------------------------------------- role matrix


@pytest.mark.parametrize("role", ROLES)
def test_role_access_matrix(client, role):
    headers = login(client, make_user(role).username)
    assessments = client.get("/api/assessments", headers=headers).status_code
    admin = client.get("/api/admin/users", headers=headers).status_code
    assert assessments == (200 if role in AUTHORS else 403)
    assert admin == (200 if role == "admin" else 403)
    # /me works for everyone
    assert client.get("/api/auth/me", headers=headers).status_code == 200


def _guarded_routes(prefix):
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith(prefix):
            for method in route.methods:
                yield method, re.sub(r"\{[^}]+\}", "1", route.path)


@pytest.mark.parametrize("role", [r for r in ROLES if r not in AUTHORS])
def test_every_assessment_route_rejects_non_authors(client, role):
    """Covers every /api/assessments route (including ones added later): the
    guard is router-level, and this test enumerates the app's real routes."""
    headers = login(client, make_user(role).username)
    routes = list(_guarded_routes("/api/assessments"))
    assert len(routes) > 30
    for method, path in routes:
        resp = client.request(method, path, headers=headers)
        assert resp.status_code == 403, f"{role} {method} {path} -> {resp.status_code}"


@pytest.mark.parametrize("role", [r for r in ROLES if r != "admin"])
def test_every_admin_route_rejects_non_admins(client, role):
    headers = login(client, make_user(role).username)
    routes = list(_guarded_routes("/api/admin"))
    assert len(routes) >= 12
    for method, path in routes:
        resp = client.request(method, path, headers=headers)
        assert resp.status_code == 403, f"{role} {method} {path} -> {resp.status_code}"


def test_admin_cannot_access_assessment_content(client):
    marker = "SECRET-EXAM-CONTENT-123"
    created = client.post("/api/assessments", json={"course_code": marker, "course_title": marker})
    assert created.status_code == 200
    aid = created.json()["id"]
    client.post(f"/api/assessments/{aid}/outcomes", json={"text": marker, "hours": 2})

    admin = _admin_headers(client)
    for path in (
        "/api/assessments",
        f"/api/assessments/{aid}",
        f"/api/assessments/{aid}/course-details",
        f"/api/assessments/{aid}/outcomes",
        f"/api/assessments/{aid}/tos",
        f"/api/assessments/{aid}/questions",
        f"/api/assessments/{aid}/tqs/export",
    ):
        resp = client.get(path, headers=admin)
        assert resp.status_code == 403, path
        assert marker not in resp.text

    # ...and nothing on the admin side leaks it either.
    for path in ("/api/admin/users", "/api/admin/programs", "/api/admin/audit-log?page_size=200", "/api/admin/summary"):
        resp = client.get(path, headers=admin)
        assert resp.status_code == 200, path
        assert marker not in resp.text, path


def test_program_head_authors_own_assessments_only(client):
    ph_headers = login(client, make_user("program_head").username)
    mine = client.post("/api/assessments", json={"course_code": "PH101", "course_title": "x"}, headers=ph_headers)
    assert mine.status_code == 200
    assert client.get(f"/api/assessments/{mine.json()['id']}", headers=ph_headers).status_code == 200

    faculty_owned = client.post("/api/assessments", json={"course_code": "FAC101", "course_title": "x"})
    assert client.get(f"/api/assessments/{faculty_owned.json()['id']}", headers=ph_headers).status_code == 404
