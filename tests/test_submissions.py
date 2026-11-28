"""Phase B: submit for review -- readiness, submit, routing, edit lock,
withdraw/resubmit, snapshot immutability + hash, isolation."""
import csv
import io
import re

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.main import app
from api.deps import EDIT_LOCKED_DETAIL
from core.database import SessionLocal
from models.assessment import Assessment
from models.audit_log import AuditLog
from models.submission import ExamSubmission, ReviewAction, ReviewStage, SubmissionVersion
from services.exam_snapshot import build_snapshot, content_hash
from tests.conftest import login, make_program, make_user

SUBMISSION_ROUTER_PATHS = ("/submit", "/withdraw")
MARKER = "SNAPSHOT-CONTENT-MARKER"


def _author(role="faculty"):
    """A fresh author in a fresh program (so program-head uniqueness never collides)."""
    return make_user(role, program_id=make_program().id)


def _build(client, headers, *, course_code=f"{MARKER}-CS101", course_title="Intro to CS", stop_after=None) -> int:
    """Drive the real wizard API to a submit-ready assessment (or stop early)."""
    r = client.post("/api/assessments", json={"course_code": course_code, "course_title": course_title}, headers=headers)
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    base = f"/api/assessments/{aid}"
    if stop_after == "created":
        return aid
    for text_, hours in (("Explain basic algorithms", 3), ("Write simple programs", 4)):
        assert client.post(f"{base}/outcomes", json={"text": text_, "hours": hours}, headers=headers).status_code == 200
    r = client.put(
        f"{base}/question-types",
        json={
            "question_types": [
                {"type": "Multiple Choice (MCQ)", "items": 7, "points_per_item": 1},
                {"type": "Short Answer", "items": 3, "points_per_item": 2},
            ],
            "total_test_items": 10,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    assert client.post(f"{base}/tos/generate", json={"total_items": 10}, headers=headers).status_code == 200
    if stop_after == "tos":
        return aid
    assert client.post(f"{base}/tqs/generate", json={"shuffle": False}, headers=headers).status_code == 200
    return aid


def _submit(client, headers, aid, copies=25, note=None):
    return client.post(f"/api/assessments/{aid}/submit", json={"copies_requested": copies, "faculty_note": note}, headers=headers)


def _checklist(client, headers, aid) -> dict:
    r = client.get(f"/api/assessments/{aid}/submission-readiness", headers=headers)
    assert r.status_code == 200, r.text
    return {i["key"]: i["ok"] for i in r.json()["checklist"]} | {"_ready": r.json()["ready"]}


def _rows(aid):
    with SessionLocal() as db:
        subs = db.query(ExamSubmission).filter(ExamSubmission.assessment_id == aid).all()
        sub_ids = [s.id for s in subs]
        versions = db.query(SubmissionVersion).filter(SubmissionVersion.submission_id.in_(sub_ids)).order_by(SubmissionVersion.version_no).all()
        stages = (
            db.query(ReviewStage).filter(ReviewStage.version_id.in_([v.id for v in versions])).order_by(ReviewStage.id).all()
        )
        actions = db.query(ReviewAction).filter(ReviewAction.submission_id.in_(sub_ids)).order_by(ReviewAction.id).all()
        for obj in subs + versions + stages + actions:
            db.expunge(obj)
        return subs, versions, stages, actions


# ---------------------------------------------------------------- readiness


def test_readiness_each_missing_item_blocks_submit(client):
    h = login(client, _author().username)
    aid = _build(client, h, course_code="", course_title="", stop_after="created")
    assert _checklist(client, h, aid) == {
        "course_details": False, "tos_generated": False, "questions_complete": False, "_ready": False,
    }
    r = _submit(client, h, aid)
    assert r.status_code == 422
    assert r.json()["detail"]["message"].startswith("This assessment isn't ready")
    assert {i["key"] for i in r.json()["detail"]["checklist"] if not i["ok"]} == {
        "course_details", "tos_generated", "questions_complete",
    }

    # Course details alone isn't enough.
    base = f"/api/assessments/{aid}"
    client.put(f"{base}/course-details", json={"course_code": "CS1", "course_title": "T", "exam_term": "Final"}, headers=h)
    assert _checklist(client, h, aid)["course_details"] is True
    assert _submit(client, h, aid).status_code == 422

    # TOS without questions isn't enough.
    aid2 = _build(client, h, stop_after="tos")
    c = _checklist(client, h, aid2)
    assert (c["course_details"], c["tos_generated"], c["questions_complete"]) == (True, True, False)
    assert _submit(client, h, aid2).status_code == 422

    # Everything but ONE question isn't enough.
    aid3 = _build(client, h)
    assert _checklist(client, h, aid3)["_ready"] is True
    assert client.delete(f"/api/assessments/{aid3}/questions/1", headers=h).status_code == 200
    r = client.get(f"/api/assessments/{aid3}/submission-readiness", headers=h).json()
    item = next(i for i in r["checklist"] if i["key"] == "questions_complete")
    assert item["ok"] is False and item["detail"] == "1 of 10 slots have no question yet."
    assert _submit(client, h, aid3).status_code == 422

    assert client.post(f"/api/assessments/{aid3}/tqs/generate-missing", headers=h).status_code == 200
    assert _checklist(client, h, aid3)["_ready"] is True
    assert _rows(aid3)[0] == []  # nothing was created by the rejected attempts


# ---------------------------------------------------------------- submit + routing


def test_submit_creates_one_version_and_one_pending_program_head_stage(client):
    user = _author()
    h = login(client, user.username)
    aid = _build(client, h)

    assert _submit(client, h, aid, copies=0).status_code == 422
    r = _submit(client, h, aid, copies=30, note="Please check item 4")
    assert r.status_code == 200, r.text
    detail = r.json()
    assert detail["submission"]["status"] == "in_review"
    assert detail["submission"]["current_stage"] == "program_head"
    assert detail["submission"]["current_stage_status"] == "pending"
    assert detail["submission"]["can_withdraw"] is True
    assert [v["version_no"] for v in detail["versions"]] == [1]
    assert [a["action"] for a in detail["timeline"]] == ["submit"]
    assert detail["timeline"][0]["actor"]["full_name"] == user.full_name

    subs, versions, stages, actions = _rows(aid)
    assert len(subs) == 1 and len(versions) == 1 and len(stages) == 1
    v, s = versions[0], stages[0]
    assert (v.version_no, v.copies_requested, v.faculty_note, v.submitted_by) == (1, 30, "Please check item 4", user.id)
    assert re.fullmatch(r"[0-9a-f]{64}", v.content_hash)
    assert (s.stage, s.seq, s.status, s.claimed_by) == ("program_head", 1, "pending", None)
    assert subs[0].program_id == user.program_id and subs[0].current_version_id == v.id
    assert [(a.action, a.actor_role, a.to_status) for a in actions] == [("submit", "faculty", "in_review")]
    assert set(v.snapshot) >= {"course", "outcomes", "bloom", "question_types", "tos_slots", "questions"}
    assert len(v.snapshot["questions"]) == len(v.snapshot["tos_slots"]) == 10

    # Second submit while in review -> 409, nothing new created.
    again = _submit(client, h, aid)
    assert again.status_code == 409 and "already under review" in again.json()["detail"]
    assert len(_rows(aid)[1]) == 1

    # Dashboard row carries the status.
    row = next(a for a in client.get("/api/assessments", headers=h).json() if a["id"] == aid)
    assert row["review"] == {
        "submission_id": subs[0].id, "status": "in_review", "current_stage": "program_head",
        "current_stage_status": "pending", "version_no": 1,
    }


def test_program_head_submitter_skips_to_qa(client):
    ph = _author("program_head")
    h = login(client, ph.username)
    aid = _build(client, h)
    r = _submit(client, h, aid)
    assert r.status_code == 200, r.text
    assert r.json()["submission"]["current_stage"] == "qa_officer"

    _, _, stages, actions = _rows(aid)
    assert [(s.stage, s.seq, s.status) for s in stages] == [("qa_officer", 2, "pending")]
    assert [(a.action, a.stage, a.comment) for a in actions] == [
        ("submit", None, None),
        ("skip", "program_head", "skipped: submitter is program head"),
    ]
    assert all(a.actor_id == ph.id and a.actor_role == "program_head" for a in actions)


# ---------------------------------------------------------------- edit lock


def _write_routes():
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/assessments/{assessment_id}"):
            continue
        if route.path.endswith(SUBMISSION_ROUTER_PATHS):
            continue
        for method in route.methods - {"GET", "HEAD"}:
            yield method, route.path


def test_edit_lock_on_every_write_route(client):
    h = login(client, _author().username)
    aid = _build(client, h)
    assert _submit(client, h, aid).status_code == 200

    routes = list(_write_routes())
    assert len(routes) >= 15, routes  # sanity: the enumeration really found the write routes
    for method, path in routes:
        url = path.replace("{assessment_id}", str(aid))
        url = re.sub(r"\{[^}]+\}", "1", url)
        r = client.request(method, url, headers=h)
        assert r.status_code == 409, f"{method} {url} -> {r.status_code} {r.text[:200]}"
        assert r.json()["detail"] == EDIT_LOCKED_DETAIL

    # Deleting the whole assessment is a write too.
    assert client.delete(f"/api/assessments/{aid}", headers=h).status_code == 409

    # Reads still work, including live exports.
    for path in ("", "/course-details", "/outcomes", "/bloom-config", "/question-types", "/tos", "/questions", "/tqs/stats"):
        assert client.get(f"/api/assessments/{aid}{path}", headers=h).status_code == 200, path
    assert client.get(f"/api/assessments/{aid}/tos/export", headers=h).status_code == 200
    assert client.get(f"/api/assessments/{aid}/tqs/export", params={"format": "csv"}, headers=h).status_code == 200
    with SessionLocal() as db:
        assert db.get(Assessment, aid).status != "exported"  # no progress-marker write while frozen

    # The lock doesn't leak existence to someone else: they still get 404.
    other = login(client, _author().username)
    assert client.put(f"/api/assessments/{aid}/course-details", json={"course_code": "X"}, headers=other).status_code == 404


# ---------------------------------------------------------------- withdraw / resubmit


def test_withdraw_only_while_pending_then_resubmit_creates_v2(client):
    user = _author()
    h = login(client, user.username)
    aid = _build(client, h)
    base = f"/api/assessments/{aid}"

    assert client.post(f"{base}/withdraw", headers=h).status_code == 409  # never submitted
    assert _submit(client, h, aid).status_code == 200

    r = client.post(f"{base}/withdraw", json={"comment": "Fixing a typo"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["submission"]["status"] == "withdrawn"
    assert r.json()["submission"]["can_withdraw"] is False
    assert client.post(f"{base}/withdraw", headers=h).status_code == 409  # already withdrawn

    # Editing is unlocked again.
    r = client.put(f"{base}/course-details", json={"course_code": f"{MARKER}-CS101", "course_title": "Intro to CS v2", "exam_term": "Midterm"}, headers=h)
    assert r.status_code == 200, r.text

    r = _submit(client, h, aid, copies=40)
    assert r.status_code == 200, r.text
    assert [v["version_no"] for v in r.json()["versions"]] == [2, 1]
    assert r.json()["versions"][0]["is_current"] is True

    subs, versions, stages, actions = _rows(aid)
    assert len(subs) == 1  # same workflow case reused
    assert [v.version_no for v in versions] == [1, 2]
    assert versions[0].snapshot["course"]["course_title"] == "Intro to CS"  # v1 frozen as submitted
    assert versions[1].snapshot["course"]["course_title"] == "Intro to CS v2"
    assert [a.action for a in actions] == ["submit", "withdraw", "resubmit"]
    assert actions[1].comment == "Fixing a typo" and actions[1].stage == "program_head"
    assert [(s.version_id, s.stage, s.status) for s in stages][-1] == (versions[1].id, "program_head", "pending")

    # Once a reviewer has claimed the stage, withdrawal is refused (simulates Phase C's claim).
    qa = make_user("qa_officer")
    with SessionLocal() as db:
        db.execute(
            text("UPDATE review_stages SET status = 'on_process', claimed_by = :u WHERE version_id = :v"),
            {"u": qa.id, "v": versions[1].id},
        )
        db.commit()
    r = client.post(f"{base}/withdraw", headers=h)
    assert r.status_code == 409 and "already started" in r.json()["detail"]
    assert client.get(f"{base}/submission", headers=h).json()["submission"]["can_withdraw"] is False
    assert client.put(f"{base}/course-details", json={"course_code": "X"}, headers=h).status_code == 409

    with SessionLocal() as db:
        audited = {a.action for a in db.query(AuditLog).filter(AuditLog.entity == "submission", AuditLog.entity_id == subs[0].id)}
    assert audited == {"submission.submitted", "submission.withdrawn"}


# ---------------------------------------------------------------- snapshot


def test_snapshot_is_immutable_and_hash_is_stable(client):
    h = login(client, _author().username)
    aid = _build(client, h)
    assert _submit(client, h, aid).status_code == 200
    _, versions, _, actions = _rows(aid)
    v1 = versions[0]

    # Stable: recomputing from the stored JSONB, and from the unchanged live rows, gives the same hash.
    assert content_hash(v1.snapshot) == v1.content_hash
    with SessionLocal() as db:
        assert content_hash(build_snapshot(db, db.get(Assessment, aid))) == v1.content_hash

    # Immutable at the database level.
    for stmt in (
        f"UPDATE submission_versions SET snapshot = '{{}}'::jsonb WHERE id = {v1.id}",
        f"UPDATE submission_versions SET copies_requested = 99 WHERE id = {v1.id}",
        f"DELETE FROM submission_versions WHERE id = {v1.id}",
        f"UPDATE review_actions SET comment = 'x' WHERE id = {actions[0].id}",
        f"DELETE FROM review_actions WHERE id = {actions[0].id}",
    ):
        with SessionLocal() as db:
            with pytest.raises(DBAPIError, match="is immutable"):
                db.execute(text(stmt))
            db.rollback()

    # Withdraw + resubmit with no changes -> identical content, identical hash.
    assert client.post(f"/api/assessments/{aid}/withdraw", headers=h).status_code == 200
    assert _submit(client, h, aid).status_code == 200
    _, versions, _, _ = _rows(aid)
    assert versions[1].content_hash == v1.content_hash


def test_version_exports_render_from_the_frozen_snapshot(client):
    h = login(client, _author().username)
    aid = _build(client, h)
    base = f"/api/assessments/{aid}"
    assert _submit(client, h, aid).status_code == 200
    assert client.post(f"{base}/withdraw", headers=h).status_code == 200

    new_text = "An edited question stem after withdrawal"
    r = client.put(f"{base}/questions/1", json={"question_text": new_text}, headers=h)
    assert r.status_code == 200, r.text

    def csv_text(resp):
        assert resp.status_code == 200, resp.text
        return "\n".join(",".join(row) for row in csv.reader(io.StringIO(resp.content.decode("utf-8"))))

    live = csv_text(client.get(f"{base}/tqs/export", params={"format": "csv"}, headers=h))
    frozen = csv_text(client.get(f"{base}/versions/1/tqs/export", params={"format": "csv"}, headers=h))
    assert new_text in live
    assert new_text not in frozen and "Mock question for slot-0001" in frozen

    for fmt in ("docx", "pdf"):
        r = client.get(f"{base}/versions/1/tqs/export", params={"format": fmt}, headers=h)
        assert r.status_code == 200 and "_v1." in r.headers["content-disposition"]
    r = client.get(f"{base}/versions/1/tos/export", headers=h)
    assert r.status_code == 200 and r.headers["content-disposition"].endswith('_v1.xlsx"')
    assert client.get(f"{base}/versions/9/tos/export", headers=h).status_code == 404


# ---------------------------------------------------------------- isolation


def test_faculty_cannot_submit_or_view_someone_elses_assessment(client):
    owner = login(client, _author().username)
    aid = _build(client, owner)
    intruder = login(client, _author().username)
    base = f"/api/assessments/{aid}"
    assert _submit(client, intruder, aid).status_code == 404
    assert client.get(f"{base}/submission-readiness", headers=intruder).status_code == 404
    assert _submit(client, owner, aid).status_code == 200
    assert client.post(f"{base}/withdraw", headers=intruder).status_code == 404
    assert client.get(f"{base}/submission", headers=intruder).status_code == 404
    assert client.get(f"{base}/versions/1/tqs/export", params={"format": "csv"}, headers=intruder).status_code == 404
    assert _rows(aid)[0][0].status == "in_review"  # untouched


@pytest.mark.parametrize("role", ["admin", "qa_officer", "academic_office", "custodian"])
def test_non_authors_cannot_see_snapshot_content(client, role):
    owner = login(client, _author().username)
    aid = _build(client, owner)
    assert _submit(client, owner, aid).status_code == 200
    h = login(client, make_user(role).username)
    base = f"/api/assessments/{aid}"
    for path in ("/submission", "/submission-readiness", "/versions/1/tos/export", "/versions/1/tqs/export?format=csv"):
        r = client.get(base + path, headers=h)
        assert r.status_code == 403, f"{role} {path}"
        assert MARKER not in r.text
    if role == "admin":
        for path in ("/api/admin/audit-log?page_size=200&action=submission", "/api/admin/summary", "/api/admin/users"):
            r = client.get(path, headers=h)
            assert r.status_code == 200 and MARKER not in r.text and "Mock question" not in r.text
