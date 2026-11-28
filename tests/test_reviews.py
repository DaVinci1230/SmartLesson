"""Phase C: reviewer queues, claim/release, approve chain, confirm & forward,
deny, resubmission routing, scoping, and isolation."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from core.database import SessionLocal
from models.audit_log import AuditLog
from models.submission import ExamSubmission, PrintRequest, ReviewAction, ReviewStage, SubmissionVersion
from tests.conftest import login, make_author, make_program, make_user
from tests.test_submissions import MARKER, _build, _submit

GOOD_DENIAL = "Item 4 has two correct answers; please fix the key."


def _setup_faculty():
    """A program with an active head and a faculty member. Returns (faculty, head)."""
    program = make_program()
    head = make_user("program_head", program_id=program.id)
    faculty = make_user("faculty", program_id=program.id)
    return faculty, head


def _submitted(client, author, copies=30):
    h = login(client, author.username)
    aid = _build(client, h)
    r = _submit(client, h, aid, copies=copies)
    assert r.status_code == 200, r.text
    return h, aid, r.json()["submission"]["id"]


def _queue(client, h, tab="waiting"):
    r = client.get("/api/reviews", params={"tab": tab}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _item(client, h, submission_id, tab="waiting"):
    return next((i for i in _queue(client, h, tab) if i["submission_id"] == submission_id), None)


def _claim(client, h, stage_id):
    return client.post(f"/api/reviews/{stage_id}/claim", headers=h)


def _approve(client, h, stage_id, comment=None):
    return client.post(f"/api/reviews/{stage_id}/approve", json={"comment": comment}, headers=h)


def _deny(client, h, stage_id, comment=GOOD_DENIAL):
    return client.post(f"/api/reviews/{stage_id}/deny", json={"comment": comment}, headers=h)


def _claim_and_approve(client, h, submission_id, comment=None):
    item = _item(client, h, submission_id)
    assert item is not None, "item not in reviewer's waiting queue"
    assert _claim(client, h, item["stage_id"]).status_code == 200
    r = _approve(client, h, item["stage_id"], comment)
    assert r.status_code == 200, r.text
    return item["stage_id"]


def _stages(submission_id):
    with SessionLocal() as db:
        rows = (
            db.query(ReviewStage, SubmissionVersion.version_no)
            .join(SubmissionVersion, SubmissionVersion.id == ReviewStage.version_id)
            .filter(SubmissionVersion.submission_id == submission_id)
            .order_by(ReviewStage.id)
            .all()
        )
        return [(v, s.stage, s.status) for s, v in rows]


def _actions(submission_id):
    with SessionLocal() as db:
        return [
            (a.action, a.stage, a.actor_role)
            for a in db.query(ReviewAction).filter(ReviewAction.submission_id == submission_id).order_by(ReviewAction.id)
        ]


# ---------------------------------------------------------------- scoping


def test_program_head_sees_only_their_programs_items(client):
    fac_a, head_a = _setup_faculty()
    _fac_b, head_b = _setup_faculty()
    _, _, sub_id = _submitted(client, fac_a)

    ha, hb = login(client, head_a.username), login(client, head_b.username)
    item = _item(client, ha, sub_id)
    assert item is not None and item["stage"] == "program_head" and item["stage_status"] == "pending"
    assert item["faculty"]["id"] == fac_a.id and item["copies_requested"] == 30
    assert item["course_code"].startswith(MARKER) and item["version_no"] == 1

    assert _item(client, hb, sub_id) is None
    assert client.get(f"/api/reviews/{item['stage_id']}", headers=hb).status_code == 404
    assert _claim(client, hb, item["stage_id"]).status_code == 404
    # Not yet a QA item either.
    assert _item(client, login(client, make_user("qa_officer").username), sub_id) is None


def test_queue_rows_carry_no_question_content_but_detail_has_the_snapshot(client):
    fac, head = _setup_faculty()
    _, _, sub_id = _submitted(client, fac)
    h = login(client, head.username)
    for tab in ("waiting", "in_progress", "done"):
        assert "Mock question" not in str(_queue(client, h, tab))

    stage_id = _item(client, h, sub_id)["stage_id"]
    d = client.get(f"/api/reviews/{stage_id}", headers=h).json()
    snap = d["snapshot"]
    assert len(snap["questions"]) == 10 and snap["questions"][0]["stem"].startswith("Mock question")
    assert {"course", "outcomes", "bloom", "question_types", "tos_slots"} <= set(snap)
    assert d["can_claim"] is True and d["can_act"] is False
    # Reviewer downloads of that version.
    assert client.get(f"/api/reviews/{stage_id}/tos/export", headers=h).status_code == 200
    for fmt in ("pdf", "docx"):
        r = client.get(f"/api/reviews/{stage_id}/tqs/export", params={"format": fmt}, headers=h)
        assert r.status_code == 200 and "_v1." in r.headers["content-disposition"]


def test_new_program_head_inherits_pending_items(client):
    fac, old_head = _setup_faculty()
    _, _, sub_id = _submitted(client, fac)
    admin = login(client, make_user("admin").username)
    assert client.post(f"/api/admin/users/{old_head.id}/deactivate", headers=admin).status_code == 200

    new_head = make_user("program_head", program_id=fac.program_id)
    h = login(client, new_head.username)
    item = _item(client, h, sub_id)
    assert item is not None and item["stage_status"] == "pending"
    assert _claim(client, h, item["stage_id"]).status_code == 200


def test_submit_blocked_without_an_active_program_head(client):
    fac = make_author(with_head=False)
    h = login(client, fac.username)
    aid = _build(client, h)
    r = _submit(client, h, aid)
    assert r.status_code == 409
    with SessionLocal() as db:
        code = db.execute(text("SELECT code FROM programs WHERE id = :p"), {"p": fac.program_id}).scalar()
    assert r.json()["detail"] == f"{code} has no active Program Head. Please contact the administrator."
    # Program heads skip that stage, so their own submission isn't blocked.
    ph_only = make_author("program_head")
    _submitted(client, ph_only)


# ---------------------------------------------------------------- claim


def test_claim_is_exclusive_and_only_the_claimer_can_act(client):
    ph_author = make_author("program_head")
    _, _, sub_id = _submitted(client, ph_author)  # goes straight to QA
    q1, q2 = (login(client, make_user("qa_officer").username) for _ in range(2))
    stage_id = _item(client, q1, sub_id)["stage_id"]

    r = _claim(client, q1, stage_id)
    assert r.status_code == 200 and r.json()["can_act"] is True
    assert r.json()["item"]["stage_status"] == "on_process"
    clash = _claim(client, q2, stage_id)
    assert clash.status_code == 409 and clash.json()["detail"].startswith("Already claimed by")
    assert _item(client, q2, sub_id) is None  # gone from everyone's Waiting
    assert _item(client, q1, sub_id, "in_progress") is not None

    for call in (lambda: _approve(client, q2, stage_id), lambda: _deny(client, q2, stage_id),
                 lambda: client.post(f"/api/reviews/{stage_id}/release", headers=q2)):
        assert call().status_code == 403
    assert client.get(f"/api/reviews/{stage_id}", headers=q2).json()["can_act"] is False

    # Claimer releases -> back to Waiting for everyone; someone else can take it.
    assert client.post(f"/api/reviews/{stage_id}/release", headers=q1).status_code == 200
    assert _item(client, q2, sub_id)["stage_status"] == "pending"
    assert _claim(client, q2, stage_id).status_code == 200
    assert client.get("/api/reviews/counts", headers=q2).json()["in_progress"] >= 1
    assert [a for a, *_ in _actions(sub_id)][-3:] == ["claim", "release", "claim"]


def test_admin_can_release_a_claim(client):
    _, _, sub_id = _submitted(client, make_author("program_head"))
    qa = login(client, make_user("qa_officer").username)
    stage_id = _item(client, qa, sub_id)["stage_id"]
    _claim(client, qa, stage_id)

    admin_user = make_user("admin")
    admin = login(client, admin_user.username)
    claims = client.get("/api/admin/review-claims", headers=admin).json()
    assert any(c["kind"] == "review" and c["id"] == stage_id for c in claims)
    assert MARKER not in str(claims)
    r = client.post(f"/api/admin/review-claims/{stage_id}/release", json={"comment": "Reviewer on leave"}, headers=admin)
    assert r.status_code == 200
    assert _item(client, qa, sub_id)["stage_status"] == "pending"
    assert _actions(sub_id)[-1] == ("release", "qa_officer", "admin")
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "review.released", AuditLog.user_id == admin_user.id).count() == 1
    assert client.post(f"/api/admin/review-claims/{stage_id}/release", headers=admin).status_code == 409
    # Non-admins can't use it.
    assert client.get("/api/admin/review-claims", headers=qa).status_code == 403


# ---------------------------------------------------------------- full chain


def test_full_approval_chain_creates_print_request(client):
    fac, head = _setup_faculty()
    fh, aid, sub_id = _submitted(client, fac, copies=45)
    ph, qa, ao = (login(client, u.username) for u in (head, make_user("qa_officer"), make_user("academic_office")))

    _claim_and_approve(client, ph, sub_id, "Looks good")
    assert _stages(sub_id) == [(1, "program_head", "approved"), (1, "qa_officer", "pending")]
    _claim_and_approve(client, qa, sub_id)
    assert _stages(sub_id)[-1] == (1, "academic_office", "pending")
    ao_stage = _claim_and_approve(client, ao, sub_id, "Forwarded to print")

    with SessionLocal() as db:
        sub = db.get(ExamSubmission, sub_id)
        assert (sub.status, sub.current_stage) == ("approved", "custodian")
        st = db.get(ReviewStage, ao_stage)
        assert (st.status, st.copies_confirmed) == ("approved", 45)
        pr = db.query(PrintRequest).filter(PrintRequest.version_id == sub.current_version_id).one()
        assert (pr.status, pr.copies, pr.claimed_by) == ("pending", 45, None)
    assert _actions(sub_id) == [
        ("submit", None, "faculty"),
        ("claim", "program_head", "program_head"), ("approve", "program_head", "program_head"),
        ("claim", "qa_officer", "qa_officer"), ("approve", "qa_officer", "qa_officer"),
        ("claim", "academic_office", "academic_office"),
        ("confirm_copies", "academic_office", "academic_office"), ("approve", "academic_office", "academic_office"),
    ]

    # Approved stays locked for the faculty; the tracker shows the print hand-off.
    assert client.put(f"/api/assessments/{aid}/course-details", json={"course_code": "X"}, headers=fh).status_code == 409
    mine = client.get(f"/api/assessments/{aid}/submission", headers=fh).json()
    assert mine["submission"]["status"] == "approved"
    assert mine["versions"][0]["print_request"] == {"status": "pending", "copies": 45, "printed_at": None, "printed_by": None}
    assert mine["versions"][0]["stages"][0]["comment"] == "Looks good"

    # Each reviewer sees it under Done; it's out of every Waiting queue.
    for h, stage in ((ph, "program_head"), (qa, "qa_officer"), (ao, "academic_office")):
        done = _item(client, h, sub_id, "done")
        assert done is not None and done["stage"] == stage and done["stage_status"] == "approved"
        assert _item(client, h, sub_id) is None
        d = client.get(f"/api/reviews/{done['stage_id']}", headers=h).json()
        assert d["can_act"] is False and d["can_claim"] is False  # history is read-only

    with SessionLocal() as db:
        details = [str(a.details) for a in db.query(AuditLog).filter(AuditLog.entity == "submission", AuditLog.entity_id == sub_id)]
    assert len(details) == 7  # submitted + 3x claimed + 3x approved
    assert all(MARKER not in d and "Mock question" not in d for d in details)


# ---------------------------------------------------------------- deny + resubmit


def test_deny_requires_comment_unlocks_editing_and_resubmit_restarts(client):
    fac, head = _setup_faculty()
    fh, aid, sub_id = _submitted(client, fac)
    ph, qa = login(client, head.username), login(client, make_user("qa_officer").username)

    _claim_and_approve(client, ph, sub_id)
    qa_stage = _item(client, qa, sub_id)["stage_id"]
    assert _claim(client, qa, qa_stage).status_code == 200
    for bad in ("", "too short", "   short   "):
        r = _deny(client, qa, qa_stage, bad)
        assert r.status_code == 422 and "at least 10 characters" in r.json()["detail"]
    assert _deny(client, qa, qa_stage).status_code == 200

    assert _stages(sub_id) == [(1, "program_head", "approved"), (1, "qa_officer", "denied")]  # no later stage
    mine = client.get(f"/api/assessments/{aid}/submission", headers=fh).json()
    assert mine["submission"]["status"] == "denied"
    denied = mine["versions"][0]["stages"][1]
    assert denied["status"] == "denied" and denied["comment"] == GOOD_DENIAL
    assert denied["acted_by"]["role"] == "qa_officer" and denied["acted_by"]["full_name"]
    assert mine["timeline"][-1]["action"] == "deny" and mine["timeline"][-1]["actor"]["role"] == "qa_officer"

    # Editing unlocked; acting again on the denied stage is refused.
    r = client.put(f"/api/assessments/{aid}/course-details", json={"course_code": f"{MARKER}-R", "course_title": "Fixed", "exam_term": "Midterm"}, headers=fh)
    assert r.status_code == 200, r.text
    assert _approve(client, qa, qa_stage).status_code == 409

    # Resubmission is v2 and restarts at the FIRST stage (program head), not QA.
    r = _submit(client, fh, aid)
    assert r.status_code == 200, r.text
    assert r.json()["submission"]["current_stage"] == "program_head"
    assert [v["version_no"] for v in r.json()["versions"]] == [2, 1]
    assert _stages(sub_id)[-1] == (2, "program_head", "pending")
    assert _item(client, ph, sub_id)["version_no"] == 2
    assert _actions(sub_id)[-1][0] == "resubmit"


def test_program_head_submitter_starts_and_restarts_at_qa(client):
    author = make_author("program_head")
    h, aid, sub_id = _submitted(client, author)
    qa = login(client, make_user("qa_officer").username)
    stage_id = _item(client, qa, sub_id)["stage_id"]
    _claim(client, qa, stage_id)
    assert _deny(client, qa, stage_id).status_code == 200

    r = _submit(client, h, aid)
    assert r.status_code == 200 and r.json()["submission"]["current_stage"] == "qa_officer"
    assert _stages(sub_id) == [(1, "qa_officer", "denied"), (2, "qa_officer", "pending")]
    assert [a for a, *_ in _actions(sub_id)] == ["submit", "skip", "claim", "deny", "resubmit", "skip"]
    # The author's own program-head queue never contains their own exam.
    assert _item(client, h, sub_id) is None


# ---------------------------------------------------------------- withdraw


def test_withdraw_cancels_pending_stage_and_is_refused_once_claimed(client):
    fac, head = _setup_faculty()
    fh, aid, sub_id = _submitted(client, fac)
    assert client.post(f"/api/assessments/{aid}/withdraw", headers=fh).status_code == 200
    assert _stages(sub_id) == [(1, "program_head", "cancelled")]
    ph = login(client, head.username)
    assert _item(client, ph, sub_id) is None

    assert _submit(client, fh, aid).status_code == 200
    stage_id = _item(client, ph, sub_id)["stage_id"]
    assert _claim(client, ph, stage_id).status_code == 200
    r = client.post(f"/api/assessments/{aid}/withdraw", headers=fh)
    assert r.status_code == 409 and "already started" in r.json()["detail"]
    assert _stages(sub_id)[-1] == (2, "program_head", "on_process")


# ---------------------------------------------------------------- isolation


@pytest.mark.parametrize("role", ["admin", "faculty", "custodian"])
def test_non_reviewers_cannot_reach_review_content(client, role):
    _, _, sub_id = _submitted(client, make_author("program_head"))
    qa = login(client, make_user("qa_officer").username)
    stage_id = _item(client, qa, sub_id)["stage_id"]
    h = login(client, make_user(role, program_id=make_program().id if role == "faculty" else None).username)
    for path in ("/api/reviews", "/api/reviews/counts", f"/api/reviews/{stage_id}",
                 f"/api/reviews/{stage_id}/tos/export", f"/api/reviews/{stage_id}/tqs/export?format=pdf"):
        r = client.get(path, headers=h)
        assert r.status_code == 403, f"{role} {path}"
        assert MARKER not in r.text
    assert _claim(client, h, stage_id).status_code == 403


def test_review_actions_remain_immutable(client):
    _, _, sub_id = _submitted(client, make_author("program_head"))
    with SessionLocal() as db:
        action_id = db.query(ReviewAction.id).filter(ReviewAction.submission_id == sub_id).first()[0]
    for stmt in (
        f"UPDATE review_actions SET action = 'approve' WHERE id = {action_id}",
        f"DELETE FROM review_actions WHERE submission_id = {sub_id}",
    ):
        with SessionLocal() as db:
            with pytest.raises(DBAPIError, match="is immutable"):
                db.execute(text(stmt))
            db.rollback()


# ---------------------------------------------------------------- pre-Phase-D checks


def test_reviewers_see_only_items_currently_at_their_stage(client):
    fac, head = _setup_faculty()
    _, _, sub_id = _submitted(client, fac)
    ph = login(client, head.username)
    qa_user, ao_user = make_user("qa_officer"), make_user("academic_office")
    qa, ao = login(client, qa_user.username), login(client, ao_user.username)
    ph_stage = _item(client, ph, sub_id)["stage_id"]

    # Still at the program_head stage: QA and Academic Office can't open it in any way.
    for h in (qa, ao):
        assert _item(client, h, sub_id) is None
        for path in (f"/api/reviews/{ph_stage}", f"/api/reviews/{ph_stage}/tos/export",
                     f"/api/reviews/{ph_stage}/tqs/export?format=pdf"):
            assert client.get(path, headers=h).status_code == 404, path
        assert _claim(client, h, ph_stage).status_code == 404

    _claim_and_approve(client, ph, sub_id)
    qa_stage = _item(client, qa, sub_id)["stage_id"]
    assert client.get(f"/api/reviews/{qa_stage}", headers=qa).status_code == 200
    # QA still can't open the (finished) program-head stage; Academic Office can't open QA's.
    assert client.get(f"/api/reviews/{ph_stage}", headers=qa).status_code == 404
    assert client.get(f"/api/reviews/{qa_stage}", headers=ao).status_code == 404
    # The program head keeps read-only access to the stage they decided.
    d = client.get(f"/api/reviews/{ph_stage}", headers=ph).json()
    assert d["can_act"] is False and d["can_claim"] is False
    # ...but not to QA's stage.
    assert client.get(f"/api/reviews/{qa_stage}", headers=ph).status_code == 404


def test_regenerate_is_refused_while_locked(client):
    from api.deps import EDIT_LOCKED_DETAIL

    fac, head = _setup_faculty()
    fh, aid, sub_id = _submitted(client, fac)
    calls = (
        ("POST", f"/api/assessments/{aid}/tqs/generate", {"shuffle": False}),
        ("POST", f"/api/assessments/{aid}/tqs/generate-missing", None),
        ("POST", f"/api/assessments/{aid}/questions/1/regenerate", None),
    )

    def assert_all_locked():
        for method, url, body in calls:
            r = client.request(method, url, json=body, headers=fh)
            assert r.status_code == 409 and r.json()["detail"] == EDIT_LOCKED_DETAIL, (url, r.status_code)

    assert_all_locked()  # in review
    ph, qa, ao = login(client, head.username), login(client, make_user("qa_officer").username), login(client, make_user("academic_office").username)
    for h in (ph, qa, ao):
        _claim_and_approve(client, h, sub_id)
    assert_all_locked()  # approved
    with SessionLocal() as db:
        assert db.query(SubmissionVersion).filter(SubmissionVersion.submission_id == sub_id).count() == 1
