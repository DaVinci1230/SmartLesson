"""Phase E: notifications -- recipients per event, no exam content, unread
counts, ownership of mark-as-read."""
from core.database import SessionLocal
from models.notification import Notification
from models.submission import ExamSubmission, PrintRequest, SubmissionVersion
from tests.conftest import login, make_author, make_program, make_user
from tests.test_reviews import GOOD_DENIAL, _claim, _deny, _item
from tests.test_submissions import _build, _submit

FACULTY_NOTE = "Faculty note: please print double-sided"


def _notes(sub_id):
    """{recipient_id: [type, ...]} for one submission, in creation order."""
    with SessionLocal() as db:
        rows = db.query(Notification).filter(Notification.submission_id == sub_id).order_by(Notification.id).all()
    out: dict[int, list[str]] = {}
    for n in rows:
        out.setdefault(n.recipient_id, []).append(n.type)
    return out


def _all_notes(sub_id):
    with SessionLocal() as db:
        return db.query(Notification).filter(Notification.submission_id == sub_id).order_by(Notification.id).all()


def _since(before: dict, after: dict) -> dict:
    return {uid: types[len(before.get(uid, [])):] for uid, types in after.items() if types[len(before.get(uid, [])):]}


def test_recipients_for_every_event_and_no_exam_content(client):
    program = make_program()
    head = make_user("program_head", program_id=program.id)
    fac = make_user("faculty", program_id=program.id)
    other_head = make_user("program_head", program_id=make_program().id)  # different program
    qas = [make_user("qa_officer") for _ in range(2)]
    inactive_qa = make_user("qa_officer", active=False)
    aos = [make_user("academic_office") for _ in range(2)]
    custs = [make_user("custodian") for _ in range(2)]

    fh = login(client, fac.username)
    aid = _build(client, fh)
    r = client.post(f"/api/assessments/{aid}/submit", json={"copies_requested": 25, "faculty_note": FACULTY_NOTE}, headers=fh)
    assert r.status_code == 200, r.text
    sub_id = r.json()["submission"]["id"]

    # submitted -> the program's head only
    snap = _notes(sub_id)
    assert snap == {head.id: ["review_waiting"]}
    assert other_head.id not in snap

    # claimed -> faculty ("being reviewed by the Program Head")
    ph = login(client, head.username)
    stage_id = _item(client, ph, sub_id)["stage_id"]
    before = _notes(sub_id)
    _claim(client, ph, stage_id)
    assert _since(before, _notes(sub_id)) == {fac.id: ["claimed"]}
    assert "being reviewed by the Program Head" in _all_notes(sub_id)[-1].body

    # approved -> faculty + every ACTIVE QA officer (not the inactive one)
    before = _notes(sub_id)
    assert client.post(f"/api/reviews/{stage_id}/approve", json={"comment": "PH-COMMENT-SECRET"}, headers=ph).status_code == 200
    delta = _since(before, _notes(sub_id))
    assert delta[fac.id] == ["approved"]
    assert all(delta.get(q.id) == ["review_waiting"] for q in qas)
    assert inactive_qa.id not in delta and head.id not in delta

    # QA claim -> faculty; QA deny -> faculty with stage + role, NOT the comment
    qa = login(client, qas[0].username)
    qa_stage = _item(client, qa, sub_id)["stage_id"]
    _claim(client, qa, qa_stage)
    before = _notes(sub_id)
    assert _deny(client, qa, qa_stage).status_code == 200
    assert _since(before, _notes(sub_id)) == {fac.id: ["denied"]}
    denied = _all_notes(sub_id)[-1]
    assert "QA Officer" in denied.body and GOOD_DENIAL not in denied.body + denied.title

    # resubmitted -> back to the program head
    before = _notes(sub_id)
    assert _submit(client, fh, aid, copies=25).status_code == 200
    assert _since(before, _notes(sub_id)) == {head.id: ["review_waiting"]}

    # through to Academic Office: forward -> faculty + all custodians
    stage_id = _item(client, ph, sub_id)["stage_id"]
    _claim(client, ph, stage_id)
    client.post(f"/api/reviews/{stage_id}/approve", headers=ph)
    qa_stage = _item(client, qa, sub_id)["stage_id"]
    _claim(client, qa, qa_stage)
    before = _notes(sub_id)
    client.post(f"/api/reviews/{qa_stage}/approve", headers=qa)
    delta = _since(before, _notes(sub_id))
    assert all(delta.get(a.id) == ["review_waiting"] for a in aos)

    ao = login(client, aos[0].username)
    ao_stage = _item(client, ao, sub_id)["stage_id"]
    _claim(client, ao, ao_stage)
    before = _notes(sub_id)
    assert client.post(f"/api/reviews/{ao_stage}/approve", headers=ao).status_code == 200
    delta = _since(before, _notes(sub_id))
    assert delta[fac.id] == ["forwarded_to_print"]
    assert all(delta.get(c.id) == ["print_waiting"] for c in custs)

    # printed -> faculty
    with SessionLocal() as db:
        sub = db.get(ExamSubmission, sub_id)
        pr_id = db.query(PrintRequest.id).filter(PrintRequest.version_id == sub.current_version_id).scalar()
    ch = login(client, custs[0].username)
    client.post(f"/api/print-queue/{pr_id}/claim", headers=ch)
    before = _notes(sub_id)
    assert client.post(f"/api/print-queue/{pr_id}/printed", headers=ch).status_code == 200
    assert _since(before, _notes(sub_id)) == {fac.id: ["printed"]}

    # No notification anywhere in the chain carries exam content.
    with SessionLocal() as db:
        snapshot = db.get(SubmissionVersion, db.get(ExamSubmission, sub_id).current_version_id).snapshot
    forbidden = [q["stem"] for q in snapshot["questions"]] + [o["description"] for o in snapshot["outcomes"]]
    forbidden += ["Mock answer key", "Mock sample answer", "Mock A", GOOD_DENIAL, "PH-COMMENT-SECRET", FACULTY_NOTE]
    notes = _all_notes(sub_id)
    assert len(notes) >= 12
    for n in notes:
        text_ = n.title + " " + n.body
        for f in forbidden:
            assert f not in text_, (n.type, f)


def test_program_head_submitter_notifies_qa_and_admin_release_notifies_stage(client):
    author = make_author("program_head")
    h = login(client, author.username)
    aid = _build(client, h)
    sub_id = _submit(client, h, aid).json()["submission"]["id"]
    qa_users = [make_user("qa_officer") for _ in range(2)]
    received = _notes(sub_id)
    assert author.id not in received  # never notified of your own action
    # Every active QA officer at submit time got it (users created later didn't).
    assert received and all(types == ["review_waiting"] for types in received.values())

    qa = login(client, qa_users[0].username)
    stage_id = _item(client, qa, sub_id)["stage_id"]
    _claim(client, qa, stage_id)
    admin = login(client, make_user("admin").username)
    before = _notes(sub_id)
    assert client.post(f"/api/admin/review-claims/{stage_id}/release", headers=admin).status_code == 200
    delta = _since(before, _notes(sub_id))
    assert all(delta.get(q.id) == ["claim_released"] for q in qa_users)


def test_unread_counts_links_and_mark_read_is_owner_only(client):
    fac = make_author("faculty")
    with SessionLocal() as db:
        from models.user import User

        head = db.query(User).filter(User.program_id == fac.program_id, User.role == "program_head").one()
        db.expunge(head)
    fh = login(client, fac.username)
    aid = _build(client, fh)
    sub_id = _submit(client, fh, aid).json()["submission"]["id"]
    ph = login(client, head.username)

    r = client.get("/api/notifications", headers=ph).json()
    mine = [n for n in r["items"] if n["type"] == "review_waiting"]
    assert r["unread"] >= 1 and mine and mine[0]["read_at"] is None
    stage_id = _item(client, ph, sub_id)["stage_id"]
    assert mine[0]["link"] == f"/reviews/{stage_id}"
    assert client.get("/api/notifications/unread-count", headers=ph).json()["unread"] == r["unread"]

    # Someone else can't mark it read (looks like it doesn't exist).
    assert client.post(f"/api/notifications/{mine[0]['id']}/read", headers=fh).status_code == 404
    with SessionLocal() as db:
        assert db.get(Notification, mine[0]["id"]).read_at is None

    left = client.post(f"/api/notifications/{mine[0]['id']}/read", headers=ph).json()["unread"]
    assert left == r["unread"] - 1

    # The faculty's link goes to their own tracker.
    _claim(client, ph, stage_id)
    fr = client.get("/api/notifications", headers=fh).json()
    claimed = next(n for n in fr["items"] if n["type"] == "claimed")
    assert claimed["link"] == f"/wizard/{aid}/questions"
    assert fr["unread"] >= 1

    # Mark all read touches only my own.
    assert client.post("/api/notifications/read-all", headers=fh).json()["unread"] == 0
    assert client.get("/api/notifications/unread-count", headers=fh).json()["unread"] == 0
    with SessionLocal() as db:
        others_unread = (
            db.query(Notification)
            .filter(Notification.recipient_id != fac.id, Notification.read_at.is_(None))
            .count()
        )
    assert others_unread > 0
