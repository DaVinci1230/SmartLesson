import io

import openpyxl
import pytest

import api.routers.assessment_questions as assessment_questions_module
import api.routers.assessment_tqs as assessment_tqs_module
from core.database import SessionLocal
from models.assessment import Assessment
from models.bloom_config import BloomConfig
from models.outcome import LearningOutcome
from models.question import Question
from models.question_type_cfg import QuestionTypeCfg
from models.tos import TosSlot
from models.user import User
from services.question_type_service import normalize_question_type


def _fake_generate_tqs(slots, api_key=None, shuffle=True, original_total_items=None):
    """Deterministic stand-in for services.tqs_service.generate_tqs -- no Gemini call,
    no real API cost. Shaped like the real function's return value."""
    questions = []
    for i, slot in enumerate(slots, start=1):
        qtype = slot["question_type"]
        canonical = normalize_question_type(qtype)
        q = {
            "slot_id": slot["slot_id"],
            "outcome_id": slot["outcome_id"],
            "outcome_text": slot["outcome_text"],
            "bloom_level": slot["bloom_level"],
            "question_type": qtype,
            "type": qtype,
            "bloom": slot["bloom_level"],
            "points": slot["points"],
            "question_text": f"Fake question for {slot['slot_id']}",
            "question_number": i,
        }
        if canonical == "mcq":
            q["choices"] = ["Option A", "Option B", "Option C", "Option D"]
            q["correct_answer"] = "A"
        elif canonical == "short_answer":
            q["answer_key"] = "fake short answer"
        else:
            q["sample_answer"] = "fake sample answer"
        questions.append(q)
    return questions


def _fake_generate_question_with_gemini(slot, api_key=None):
    qtype = slot["question_type"]
    canonical = normalize_question_type(qtype)
    q = {"question_text": "Regenerated fake question text"}
    if canonical == "mcq":
        q["choices"] = ["New A", "New B", "New C", "New D"]
        q["correct_answer"] = "B"
    elif canonical == "short_answer":
        q["answer_key"] = "regenerated fake answer"
    else:
        q["sample_answer"] = "regenerated fake sample"
    return q


@pytest.fixture(autouse=True)
def _mock_gemini(monkeypatch):
    monkeypatch.setattr(assessment_tqs_module, "generate_tqs", _fake_generate_tqs)
    monkeypatch.setattr(
        assessment_questions_module, "generate_question_with_gemini", _fake_generate_question_with_gemini
    )


def _delete_assessment_direct(assessment_id: int) -> None:
    with SessionLocal() as db:
        a = db.get(Assessment, assessment_id)
        if a is not None:
            db.delete(a)
            db.commit()


def test_full_assessment_flow(client):
    assessment_id = None
    try:
        resp = client.post("/api/assessments", json={"course_code": "CS101", "course_title": "Intro to CS"})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assessment_id = body["id"]
        assert body["status"] == "draft"
        assert body["course_code"] == "CS101"

        base = f"/api/assessments/{assessment_id}"

        # course details
        resp = client.put(
            f"{base}/course-details",
            json={"course_code": "CS101", "course_title": "Intro to CS", "exam_term": "Midterm"},
        )
        assert resp.status_code == 200, resp.text

        # outcomes
        resp = client.post(f"{base}/outcomes", json={"text": "Explain basic algorithms", "hours": 3})
        assert resp.status_code == 200, resp.text
        outcome1 = resp.json()
        resp = client.post(f"{base}/outcomes", json={"text": "Write simple programs", "hours": 4})
        assert resp.status_code == 200, resp.text

        # bloom config -- reject sum != 100
        resp = client.put(
            f"{base}/bloom-config",
            json={"remember": 50, "understand": 50, "apply": 50, "analyze": 0, "evaluate": 0, "create": 0},
        )
        assert resp.status_code == 422
        resp = client.put(
            f"{base}/bloom-config",
            json={"remember": 40, "understand": 30, "apply": 10, "analyze": 10, "evaluate": 5, "create": 5},
        )
        assert resp.status_code == 200, resp.text

        # question types -- reject non-canonical type
        resp = client.put(
            f"{base}/question-types",
            json={
                "question_types": [{"type": "Not A Real Type", "items": 10, "points_per_item": 1}],
                "total_test_items": 10,
            },
        )
        assert resp.status_code == 422

        resp = client.put(
            f"{base}/question-types",
            json={
                "question_types": [
                    {"type": "Multiple Choice (MCQ)", "items": 7, "points_per_item": 1},
                    {"type": "Short Answer", "items": 3, "points_per_item": 2},
                ],
                "total_test_items": 10,
            },
        )
        assert resp.status_code == 200, resp.text

        # TOS generate
        resp = client.post(f"{base}/tos/generate", json={"total_items": 10})
        assert resp.status_code == 200, resp.text
        tos_body = resp.json()
        assert tos_body["total_items"] == 10
        assert len(tos_body["slots"]) == 10

        # TQS generate (Gemini mocked)
        resp = client.post(f"{base}/tqs/generate", json={"shuffle": False})
        assert resp.status_code == 200, resp.text
        tqs_body = resp.json()
        assert len(tqs_body["questions"]) == 10

        # stats
        resp = client.get(f"{base}/tqs/stats")
        assert resp.status_code == 200, resp.text
        assert resp.json()["total_questions"] == 10

        # edit outcome after TOS exists -> 409
        resp = client.put(f"{base}/outcomes/{outcome1['id']}", json={"text": "Changed text"})
        assert resp.status_code == 409

        # regenerate one question -- slot_id and question_number preserved
        first = tqs_body["questions"][0]
        resp = client.post(f"{base}/questions/{first['question_number']}/regenerate")
        assert resp.status_code == 200, resp.text
        regen_body = resp.json()
        assert regen_body["slot_id"] == first["slot_id"]
        assert regen_body["question_number"] == first["question_number"]
        assert regen_body["question_text"] == "Regenerated fake question text"

        # regenerate TOS -- old questions cascade-deleted
        resp = client.post(f"{base}/tos/generate", json={"total_items": 10})
        assert resp.status_code == 200, resp.text
        resp = client.get(f"{base}/questions")
        assert resp.status_code == 200
        assert resp.json() == []

        # need questions again for export
        resp = client.post(f"{base}/tqs/generate", json={"shuffle": False})
        assert resp.status_code == 200, resp.text

        # export
        resp = client.get(f"{base}/tqs/export", params={"format": "csv"})
        assert resp.status_code == 200, resp.text
        assert resp.headers["content-type"].startswith("text/csv")

        resp = client.get(f"/api/assessments/{assessment_id}")
        assert resp.json()["status"] == "exported"

        # delete assessment -- all children gone
        resp = client.delete(base)
        assert resp.status_code == 200, resp.text

        with SessionLocal() as db:
            assert db.get(Assessment, assessment_id) is None
            assert db.query(LearningOutcome).filter(LearningOutcome.assessment_id == assessment_id).count() == 0
            assert db.query(BloomConfig).filter(BloomConfig.assessment_id == assessment_id).count() == 0
            assert db.query(QuestionTypeCfg).filter(QuestionTypeCfg.assessment_id == assessment_id).count() == 0
            assert db.query(TosSlot).filter(TosSlot.assessment_id == assessment_id).count() == 0
            assert db.query(Question).filter(Question.assessment_id == assessment_id).count() == 0

        assessment_id = None  # already deleted by the endpoint itself
    finally:
        if assessment_id is not None:
            _delete_assessment_direct(assessment_id)


def test_ownership_check_returns_404(client):
    with SessionLocal() as db:
        other_user = User(username="pytest-other-user", password_hash="x")
        db.add(other_user)
        db.commit()
        other_assessment = Assessment(
            user_id=other_user.id,
            course_code="OTHER",
            course_title="",
            semester="",
            academic_year="",
            instructor="",
            total_hours=0,
            exam_term="Midterm",
            status="draft",
        )
        db.add(other_assessment)
        db.commit()
        other_assessment_id = other_assessment.id
        other_user_id = other_user.id

    try:
        resp = client.get(f"/api/assessments/{other_assessment_id}")
        assert resp.status_code == 404
    finally:
        with SessionLocal() as db:
            a = db.get(Assessment, other_assessment_id)
            if a is not None:
                db.delete(a)
            u = db.get(User, other_user_id)
            if u is not None:
                db.delete(u)
            db.commit()


def test_persists_across_new_db_session(client):
    resp = client.post("/api/assessments", json={"course_code": "PERSIST", "course_title": "Persistence check"})
    assert resp.status_code == 200, resp.text
    assessment_id = resp.json()["id"]
    try:
        with SessionLocal() as db:
            a = db.get(Assessment, assessment_id)
            assert a is not None
            assert a.course_code == "PERSIST"
    finally:
        _delete_assessment_direct(assessment_id)


def test_tos_export_row_order_matches_outcome_sort_order(client):
    resp = client.post("/api/assessments", json={"course_code": "ORDER", "course_title": "Order check"})
    assert resp.status_code == 200, resp.text
    assessment_id = resp.json()["id"]
    try:
        base = f"/api/assessments/{assessment_id}"
        outcome_texts = ["First outcome ZZZ", "Second outcome AAA", "Third outcome MMM"]
        for text in outcome_texts:
            resp = client.post(f"{base}/outcomes", json={"text": text, "hours": 2})
            assert resp.status_code == 200, resp.text

        resp = client.put(
            f"{base}/bloom-config",
            json={"remember": 40, "understand": 30, "apply": 10, "analyze": 10, "evaluate": 5, "create": 5},
        )
        assert resp.status_code == 200, resp.text
        resp = client.put(
            f"{base}/question-types",
            json={
                "question_types": [{"type": "Multiple Choice (MCQ)", "items": 9, "points_per_item": 1}],
                "total_test_items": 9,
            },
        )
        assert resp.status_code == 200, resp.text
        resp = client.post(f"{base}/tos/generate", json={"total_items": 9})
        assert resp.status_code == 200, resp.text

        resp = client.get(f"{base}/tos/export")
        assert resp.status_code == 200, resp.text

        wb = openpyxl.load_workbook(io.BytesIO(resp.content))
        ws = wb.active
        # inject_data_rows() writes outcomes starting at row 9, column B (2),
        # one per row, in list order -- list order here is sort_order ascending.
        exported_texts = [ws.cell(row=9 + i, column=2).value for i in range(len(outcome_texts))]
        assert exported_texts == outcome_texts
    finally:
        _delete_assessment_direct(assessment_id)


def test_question_update_rejects_changed_bloom_level(client):
    resp = client.post("/api/assessments", json={"course_code": "BLOOMCHK", "course_title": ""})
    assert resp.status_code == 200, resp.text
    assessment_id = resp.json()["id"]
    try:
        base = f"/api/assessments/{assessment_id}"
        client.post(f"{base}/outcomes", json={"text": "Outcome A", "hours": 2})
        client.put(
            f"{base}/bloom-config",
            json={"remember": 100, "understand": 0, "apply": 0, "analyze": 0, "evaluate": 0, "create": 0},
        )
        client.put(
            f"{base}/question-types",
            json={
                "question_types": [{"type": "Multiple Choice (MCQ)", "items": 3, "points_per_item": 1}],
                "total_test_items": 3,
            },
        )
        client.post(f"{base}/tos/generate", json={"total_items": 3})
        resp = client.post(f"{base}/tqs/generate", json={"shuffle": False})
        assert resp.status_code == 200, resp.text
        question = resp.json()["questions"][0]
        assert question["bloom_level"] == "Remember"  # 100% Remember weighting

        # identical value -> accepted, no-op
        resp = client.put(
            f"{base}/questions/{question['question_number']}", json={"bloom_level": question["bloom_level"]}
        )
        assert resp.status_code == 200, resp.text

        # different value -> 422, TOS blueprint stays untouched
        resp = client.put(f"{base}/questions/{question['question_number']}", json={"bloom_level": "Evaluate"})
        assert resp.status_code == 422
    finally:
        _delete_assessment_direct(assessment_id)


def test_question_update_rejects_mismatched_type_fields(client):
    resp = client.post("/api/assessments", json={"course_code": "TYPECHK", "course_title": ""})
    assert resp.status_code == 200, resp.text
    assessment_id = resp.json()["id"]
    try:
        base = f"/api/assessments/{assessment_id}"
        client.post(f"{base}/outcomes", json={"text": "Outcome A", "hours": 2})
        client.put(
            f"{base}/bloom-config",
            json={"remember": 0, "understand": 0, "apply": 0, "analyze": 0, "evaluate": 100, "create": 0},
        )
        client.put(
            f"{base}/question-types",
            json={"question_types": [{"type": "Essay", "items": 2, "points_per_item": 10}], "total_test_items": 2},
        )
        client.post(f"{base}/tos/generate", json={"total_items": 2})
        resp = client.post(f"{base}/tqs/generate", json={"shuffle": False})
        assert resp.status_code == 200, resp.text
        question = resp.json()["questions"][0]
        assert question["type"] == "Essay"

        # MCQ-only fields sent to an Essay question -> 422
        resp = client.put(
            f"{base}/questions/{question['question_number']}",
            json={"choices": ["A", "B", "C", "D"], "correct_answer": "A"},
        )
        assert resp.status_code == 422
    finally:
        _delete_assessment_direct(assessment_id)
