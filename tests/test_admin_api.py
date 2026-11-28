"""Admin API: programs, users, one-program-head rule, audit log, CLIs."""
import pytest
from sqlalchemy import func, text
from sqlalchemy.exc import DBAPIError, IntegrityError

import core.database as database_module
from api.security import verify_password
from core.config import ADMIN_USERNAME
from core.database import SessionLocal
from models.assessment import Assessment
from models.audit_log import AuditLog
from models.user import User
from tests.conftest import TEST_PASSWORD, login, make_program, make_user, unique


@pytest.fixture
def admin(client):
    user = make_user("admin")
    return user, login(client, user.username)


def _create_user(client, headers, **body):
    body.setdefault("username", unique("u"))
    body.setdefault("full_name", "Some Person")
    return client.post("/api/admin/users", json=body, headers=headers)


# ---------------------------------------------------------------- programs


def test_program_crud_and_case_insensitive_code(client, admin):
    _, h = admin
    code = unique("bs")[:12]
    r = client.post("/api/admin/programs", json={"code": f"  {code} ", "name": "BS Something"}, headers=h)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["code"] == code.upper()
    assert p["is_active"] is True and p["active_user_count"] == 0 and p["program_head"] is None

    dup = client.post("/api/admin/programs", json={"code": code.lower(), "name": "Dup"}, headers=h)
    assert dup.status_code == 409

    r = client.put(f"/api/admin/programs/{p['id']}", json={"code": code, "name": "Renamed"}, headers=h)
    assert r.status_code == 200 and r.json()["name"] == "Renamed"

    assert client.post("/api/admin/programs", json={"code": "bad code!", "name": "x"}, headers=h).status_code == 422


def test_cannot_deactivate_program_with_active_users(client, admin):
    _, h = admin
    program = make_program()
    member = make_user("faculty", program_id=program.id)
    r = client.post(f"/api/admin/programs/{program.id}/deactivate", headers=h)
    assert r.status_code == 409
    assert "1 active user" in r.json()["detail"]

    client.post(f"/api/admin/users/{member.id}/deactivate", headers=h)
    r = client.post(f"/api/admin/programs/{program.id}/deactivate", headers=h)
    assert r.status_code == 200 and r.json()["is_active"] is False

    # New users can't join an inactive program; the old member can't be reactivated into it.
    assert _create_user(client, h, role="faculty", program_id=program.id).status_code == 409
    assert client.post(f"/api/admin/users/{member.id}/reactivate", headers=h).status_code == 409

    assert client.post(f"/api/admin/programs/{program.id}/reactivate", headers=h).json()["is_active"] is True
    assert client.post(f"/api/admin/users/{member.id}/reactivate", headers=h).status_code == 200


# ---------------------------------------------------------------- users


def test_create_user_returns_temporary_password_once(client, admin):
    _, h = admin
    program = make_program()
    r = _create_user(client, h, role="faculty", program_id=program.id)
    assert r.status_code == 201, r.text
    body = r.json()
    temp = body["temporary_password"]
    assert len(temp) >= 10
    assert body["user"]["must_change_password"] is True
    assert body["user"]["program"]["id"] == program.id

    # Not retrievable afterwards.
    again = client.get(f"/api/admin/users/{body['user']['id']}", headers=h).json()
    assert "temporary_password" not in again

    login_resp = client.post("/api/auth/login", json={"username": body["user"]["username"], "password": temp})
    assert login_resp.status_code == 200 and login_resp.json()["must_change_password"] is True

    # The temp password never reaches the audit log.
    with SessionLocal() as db:
        rows = db.query(AuditLog).filter(AuditLog.entity == "user", AuditLog.entity_id == body["user"]["id"]).all()
    assert rows and all(temp not in str(r.details) for r in rows)


def test_user_validation_rules(client, admin):
    _, h = admin
    program = make_program()
    assert _create_user(client, h, role="faculty").status_code == 422  # program required
    assert _create_user(client, h, role="qa_officer", program_id=program.id).status_code == 422  # program forbidden
    assert _create_user(client, h, role="janitor").status_code == 422
    assert _create_user(client, h, role="qa_officer", username="no spaces").status_code == 422

    name = unique("Case")
    assert _create_user(client, h, role="custodian", username=name).status_code == 201
    assert _create_user(client, h, role="custodian", username=name.upper()).status_code == 409


def test_one_active_program_head_per_program(client, admin):
    _, h = admin
    program = make_program()
    first = _create_user(client, h, role="program_head", program_id=program.id)
    assert first.status_code == 201
    first_id = first.json()["user"]["id"]

    second = _create_user(client, h, role="program_head", program_id=program.id)
    assert second.status_code == 409
    assert "already has an active program head" in second.json()["detail"]

    # Promoting a faculty member in the same program is rejected too.
    fac = _create_user(client, h, role="faculty", program_id=program.id).json()["user"]
    promote = client.put(
        f"/api/admin/users/{fac['id']}",
        json={"full_name": fac["full_name"], "role": "program_head", "program_id": program.id},
        headers=h,
    )
    assert promote.status_code == 409

    # A different program is fine.
    assert _create_user(client, h, role="program_head", program_id=make_program().id).status_code == 201

    # After deactivating the first, the slot frees up -- and the first can't come back.
    assert client.post(f"/api/admin/users/{first_id}/deactivate", headers=h).status_code == 200
    assert _create_user(client, h, role="program_head", program_id=program.id).status_code == 201
    assert client.post(f"/api/admin/users/{first_id}/reactivate", headers=h).status_code == 409

    # The DB enforces it independently of the API (partial unique index).
    with SessionLocal() as db:
        db.add(User(username=unique("raw"), full_name="x", role="program_head", program_id=program.id, password_hash="x"))
        with pytest.raises(IntegrityError, match="uq_users_one_active_program_head"):
            db.commit()


def test_role_change_blocked_when_user_owns_assessments(client, admin):
    _, h = admin
    program = make_program()
    fac = make_user("faculty", program_id=program.id)
    fh = login(client, fac.username)
    assert client.post("/api/assessments", json={"course_code": "OWN1", "course_title": "x"}, headers=fh).status_code == 200

    to_qa = client.put(
        f"/api/admin/users/{fac.id}", json={"full_name": "x", "role": "qa_officer", "program_id": None}, headers=h
    )
    assert to_qa.status_code == 409
    assert "owns assessments" in to_qa.json()["detail"]

    # faculty -> program_head keeps authoring rights, so it's allowed.
    to_ph = client.put(
        f"/api/admin/users/{fac.id}", json={"full_name": "x", "role": "program_head", "program_id": program.id}, headers=h
    )
    assert to_ph.status_code == 200, to_ph.text


def test_admin_self_protection(client, admin):
    me, h = admin
    assert client.post(f"/api/admin/users/{me.id}/deactivate", headers=h).status_code == 409
    r = client.put(f"/api/admin/users/{me.id}", json={"full_name": "x", "role": "custodian", "program_id": None}, headers=h)
    assert r.status_code == 409
    # Renaming yourself is fine.
    r = client.put(f"/api/admin/users/{me.id}", json={"full_name": "New Name", "role": "admin", "program_id": None}, headers=h)
    assert r.status_code == 200 and r.json()["full_name"] == "New Name"


def test_user_list_filters(client, admin):
    _, h = admin
    program = make_program()
    u = make_user("faculty", program_id=program.id)
    rows = client.get(f"/api/admin/users?program_id={program.id}", headers=h).json()
    assert [r["id"] for r in rows] == [u.id]
    assert all(r["role"] == "custodian" for r in client.get("/api/admin/users?role=custodian", headers=h).json())
    assert any(r["id"] == u.id for r in client.get(f"/api/admin/users?q={u.username[-6:]}", headers=h).json())


# ---------------------------------------------------------------- audit log


def test_audit_log_listing_and_filters(client, admin):
    me, h = admin
    program = client.post("/api/admin/programs", json={"code": unique("AU")[:10], "name": "Audit"}, headers=h).json()
    page = client.get("/api/admin/audit-log?action=program", headers=h).json()
    assert page["total"] >= 1
    assert all(i["action"].startswith("program.") for i in page["items"])
    top = next(i for i in page["items"] if i["entity_id"] == program["id"])
    assert top["action"] == "program.created" and top["actor_username"] == me.username

    exact = client.get(f"/api/admin/audit-log?action=auth.login&user_id={me.id}", headers=h).json()
    assert exact["total"] >= 1 and all(i["action"] == "auth.login" for i in exact["items"])


def test_audit_log_is_immutable(client):
    with SessionLocal() as db:
        db.add(AuditLog(action="pytest.probe"))
        db.commit()
    for stmt in ("UPDATE audit_log SET action = 'x'", "DELETE FROM audit_log", "TRUNCATE audit_log"):
        with SessionLocal() as db:
            with pytest.raises(DBAPIError, match="append-only"):
                db.execute(text(stmt))
            db.rollback()


def test_summary(client, admin):
    _, h = admin
    s = client.get("/api/admin/summary", headers=h).json()
    assert set(s["users_by_role"]) == {"admin", "faculty", "program_head", "qa_officer", "academic_office", "custodian"}
    assert s["active_users"] >= 1


# ---------------------------------------------------------------- bootstrap admin + CLIs


def test_admin_seed_is_insert_only(client):
    with SessionLocal() as db:
        seeded = db.query(User).filter(func.lower(User.username) == ADMIN_USERNAME.lower()).one()
        assert seeded.role == "admin"
        seeded.password_hash = "changed-in-app"
        db.commit()
    database_module._seed_admin_user()  # e.g. on the next restart
    with SessionLocal() as db:
        assert db.query(User).filter(func.lower(User.username) == ADMIN_USERNAME.lower()).one().password_hash == "changed-in-app"
        assert db.query(func.count(User.id)).filter(func.lower(User.username) == ADMIN_USERNAME.lower()).scalar() == 1


def test_reset_admin_cli(client, capsys):
    from scripts import reset_admin

    target = make_user("admin")
    # Lock it out first; the CLI must clear that too.
    for i in range(5):
        client.post("/api/auth/login", json={"username": target.username, "password": f"wrong-{i}-zzzzz"})
    old_headers_user = make_user("faculty")  # unrelated user, untouched

    assert reset_admin.main(["--username", target.username], prompt=lambda _: "short") == 1
    answers = iter(["a-new-admin-password", "different-password"])
    assert reset_admin.main(["--username", target.username], prompt=lambda _: next(answers)) == 1
    assert reset_admin.main(["--username", old_headers_user.username], prompt=lambda _: "irrelevant-pass") == 2

    assert reset_admin.main(["--username", target.username], prompt=lambda _: "a-new-admin-password") == 0
    out = capsys.readouterr()
    assert "a-new-admin-password" not in out.out + out.err  # never echoed
    with SessionLocal() as db:
        u = db.get(User, target.id)
        assert verify_password("a-new-admin-password", u.password_hash)
        assert u.locked_until is None and u.must_change_password is False
        assert u.token_version == target.token_version + 1
        assert db.query(AuditLog).filter(
            AuditLog.action == "user.password_reset", AuditLog.entity_id == target.id
        ).count() == 1
    login(client, target.username, "a-new-admin-password")


def test_reassign_assessments_cli(client):
    from scripts import reassign_assessments

    src = make_user("faculty")
    dst = make_user("faculty")
    not_author = make_user("qa_officer")
    h = login(client, src.username)
    ids = [client.post("/api/assessments", json={"course_code": f"R{i}", "course_title": "x"}, headers=h).json()["id"] for i in range(2)]

    assert reassign_assessments.main(["--from-user", str(src.id), "--to-user", not_author.username, "--yes"]) == 2
    assert reassign_assessments.main(["--from-user", str(src.id), "--to-user", dst.username, "--dry-run"]) == 0
    with SessionLocal() as db:
        assert {a.user_id for a in db.query(Assessment).filter(Assessment.id.in_(ids))} == {src.id}

    assert reassign_assessments.main(["--from-user", src.username, "--to-user", str(dst.id), "--yes"]) == 0
    with SessionLocal() as db:
        assert {a.user_id for a in db.query(Assessment).filter(Assessment.id.in_(ids))} == {dst.id}
        assert db.query(AuditLog).filter(AuditLog.action == "assessment.reassigned", AuditLog.entity_id.in_(ids)).count() == 2
    dh = login(client, dst.username, TEST_PASSWORD)
    assert client.get(f"/api/assessments/{ids[0]}", headers=dh).status_code == 200
    assert client.get(f"/api/assessments/{ids[0]}", headers=h).status_code == 404
