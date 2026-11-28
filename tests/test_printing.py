"""Phase D: custodian print queue, test paper without answer keys, Mark Printed."""
import io

import pytest
from docx import Document
from PyPDF2 import PdfReader

from core.database import SessionLocal
from models.audit_log import AuditLog
from models.submission import ExamSubmission, PrintRequest, ReviewAction, SubmissionVersion
from tests.conftest import login, make_program, make_user
from tests.test_reviews import _claim_and_approve, _setup_faculty, _submitted
from tests.test_submissions import MARKER


def _approved(client, copies=40):
    """Drive one exam through PH -> QA -> Academic Office. Returns (faculty_headers, aid, sub_id, pr_id)."""
    fac, head = _setup_faculty()
    fh, aid, sub_id = _submitted(client, fac, copies=copies)
    for h in (login(client, head.username), login(client, make_user("qa_officer").username),
              login(client, make_user("academic_office").username)):
        _claim_and_approve(client, h, sub_id)
    with SessionLocal() as db:
        sub = db.get(ExamSubmission, sub_id)
        pr_id = db.query(PrintRequest.id).filter(PrintRequest.version_id == sub.current_version_id).scalar()
    return fh, aid, sub_id, pr_id


def _job(client, h, pr_id, tab="waiting"):
    r = client.get("/api/print-queue", params={"tab": tab}, headers=h)
    assert r.status_code == 200, r.text
    return next((j for j in r.json() if j["print_request_id"] == pr_id), None)


def _snapshot(sub_id):
    with SessionLocal() as db:
        sub = db.get(ExamSubmission, sub_id)
        return db.get(SubmissionVersion, sub.current_version_id).snapshot


def _docx_text(content: bytes) -> str:
    doc = Document(io.BytesIO(content))
    return "\n".join(p.text for p in doc.paragraphs)


def _pdf_text(content: bytes) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(content)).pages)


def test_full_chain_ends_in_printed(client):
    fh, aid, sub_id, pr_id = _approved(client, copies=40)
    cust_user = make_user("custodian")
    c1, c2 = login(client, cust_user.username), login(client, make_user("custodian").username)

    job = _job(client, c1, pr_id)
    assert job is not None and job["status"] == "pending" and job["copies"] == 40
    assert job["course_code"].startswith(MARKER) and job["approved_at"] and job["version_no"] == 1
    r = client.get("/api/print-queue", params={"tab": "waiting"}, headers=c1)
    assert "Mock question" not in r.text and "answer" not in r.text.lower()

    # Download requires holding the job.
    assert client.get(f"/api/print-queue/{pr_id}/test-paper?format=pdf", headers=c1).status_code == 403

    r = client.post(f"/api/print-queue/{pr_id}/claim", headers=c1)
    assert r.status_code == 200 and r.json()["can_mark_printed"] is True
    clash = client.post(f"/api/print-queue/{pr_id}/claim", headers=c2)
    assert clash.status_code == 409 and clash.json()["detail"].startswith("Already claimed by")
    assert client.post(f"/api/print-queue/{pr_id}/printed", headers=c2).status_code == 403
    assert client.get(f"/api/print-queue/{pr_id}/test-paper?format=pdf", headers=c2).status_code == 403
    assert _job(client, c1, pr_id, "printing") is not None
    assert _job(client, c2, pr_id, "printing") is None

    r = client.post(f"/api/print-queue/{pr_id}/printed", json={"notes": "Room 3 printer"}, headers=c1)
    assert r.status_code == 200, r.text
    assert r.json()["item"]["status"] == "printed" and r.json()["item"]["printed_by"]["id"] == cust_user.id

    with SessionLocal() as db:
        sub = db.get(ExamSubmission, sub_id)
        pr = db.get(PrintRequest, pr_id)
        assert sub.status == "printed"
        assert (pr.status, pr.printed_by, pr.notes) == ("printed", cust_user.id, "Room 3 printer") and pr.printed_at
        acts = [(a.action, a.stage) for a in db.query(ReviewAction).filter(ReviewAction.submission_id == sub_id).order_by(ReviewAction.id)]
        assert acts[-2:] == [("claim", "custodian"), ("mark_printed", "custodian")]
        audit_actions = {a.action for a in db.query(AuditLog).filter(AuditLog.entity == "print_request", AuditLog.entity_id == pr_id)}
    assert audit_actions == {"print.claimed", "print.printed"}
    assert client.post(f"/api/print-queue/{pr_id}/claim", headers=c2).status_code == 409  # already printed

    # Faculty: tracker shows Printing done with date and custodian; dashboard says Printed; still locked.
    mine = client.get(f"/api/assessments/{aid}/submission", headers=fh).json()
    p = mine["versions"][0]["print_request"]
    assert p["status"] == "printed" and p["printed_at"] and p["printed_by"]["full_name"] == cust_user.full_name
    row = next(a for a in client.get("/api/assessments", headers=fh).json() if a["id"] == aid)
    assert row["review"]["status"] == "printed"
    assert client.put(f"/api/assessments/{aid}/course-details", json={"course_code": "X"}, headers=fh).status_code == 409
    assert _job(client, c2, pr_id, "done") is not None
    assert client.get("/api/print-queue/counts", headers=c1).json()["printed"] >= 1


def test_custodian_test_paper_has_no_answer_key(client):
    _fh, _aid, sub_id, pr_id = _approved(client)
    snap = _snapshot(sub_id)
    cust_user = make_user("custodian")
    c = login(client, cust_user.username)
    client.post(f"/api/print-queue/{pr_id}/claim", headers=c)

    mcq = next(q for q in snap["questions"] if q.get("choices"))
    secrets_ = {q[f] for q in snap["questions"] for f in ("answer_key", "sample_answer") if q.get(f)}

    for fmt, extract in (("docx", _docx_text), ("pdf", _pdf_text)):
        r = client.get(f"/api/print-queue/{pr_id}/test-paper", params={"format": fmt}, headers=c)
        assert r.status_code == 200, r.text
        assert "TestPaper_" in r.headers["content-disposition"] and "_v1." in r.headers["content-disposition"]
        text_ = extract(r.content)
        assert snap["questions"][0]["stem"][:20] in text_  # it IS the exam
        assert mcq["choices"][0][:15] in text_  # with MCQ choices
        assert "ANSWER KEY" not in text_.upper()
        assert "Correct Answer" not in text_ and "Sample Answer" not in text_
        for s in secrets_:
            assert s[:25] not in text_, f"{fmt} leaked an answer/rubric"

    with SessionLocal() as db:
        downloads = db.query(AuditLog).filter(
            AuditLog.action == "print.test_paper_downloaded", AuditLog.entity_id == pr_id
        ).all()
    assert sorted(d.details["format"] for d in downloads) == ["docx", "pdf"]
    assert all(d.user_id == cust_user.id for d in downloads)

    # No other route hands a custodian the answer key.
    for path in (f"/api/reviews/{pr_id}", f"/api/assessments/{snap['assessment_id']}/tqs/export?format=pdf",
                 f"/api/assessments/{snap['assessment_id']}/versions/1/tqs/export?format=pdf"):
        assert client.get(path, headers=c).status_code == 403, path


def test_teacher_exports_now_include_mcq_choices(client):
    """Regression: the renderer used to get the display label ("Multiple
    Choice (MCQ)") instead of 'MCQ', which dropped every MCQ's choices."""
    fh, aid, sub_id = _submitted(client, _setup_faculty()[0])
    snap = _snapshot(sub_id)
    mcq = next(q for q in snap["questions"] if q.get("choices"))
    r = client.get(f"/api/assessments/{aid}/tqs/export", params={"format": "docx"}, headers=fh)
    text_ = _docx_text(r.content)
    assert mcq["choices"][0][:15] in text_
    assert "ANSWER KEY" in text_.upper()  # the teacher's copy keeps its key


def test_admin_can_release_a_print_claim(client):
    _fh, _aid, sub_id, pr_id = _approved(client)
    c = login(client, make_user("custodian").username)
    client.post(f"/api/print-queue/{pr_id}/claim", headers=c)
    admin = login(client, make_user("admin").username)
    claims = client.get("/api/admin/review-claims", headers=admin).json()
    assert any(x["kind"] == "print" and x["id"] == pr_id and x["stage"] == "custodian" for x in claims)
    r = client.post(f"/api/admin/review-claims/print/{pr_id}/release", json={"comment": "Out sick"}, headers=admin)
    assert r.status_code == 200
    assert _job(client, c, pr_id)["status"] == "pending"
    assert client.post(f"/api/admin/review-claims/print/{pr_id}/release", headers=admin).status_code == 409


@pytest.mark.parametrize("role", ["admin", "faculty", "program_head", "qa_officer", "academic_office"])
def test_only_custodians_reach_the_print_queue(client, role):
    _fh, _aid, _sub, pr_id = _approved(client)
    h = login(client, make_user(role, program_id=make_program().id if role in ("faculty", "program_head") else None).username)
    for path in ("/api/print-queue", "/api/print-queue/counts", f"/api/print-queue/{pr_id}",
                 f"/api/print-queue/{pr_id}/test-paper?format=pdf"):
        assert client.get(path, headers=h).status_code == 403, f"{role} {path}"
    assert client.post(f"/api/print-queue/{pr_id}/claim", headers=h).status_code == 403
