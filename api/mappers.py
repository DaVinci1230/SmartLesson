from api.schemas import QuestionResponse


def question_to_response(q: dict) -> QuestionResponse:
    return QuestionResponse(
        question_number=q["question_number"],
        slot_id=q["slot_id"],
        type=q.get("type", q.get("question_type", "MCQ")),
        question_text=q.get("question_text", ""),
        bloom_level=q.get("bloom_level", q.get("bloom", "Remember")),
        points=q.get("points", 0),
        outcome_text=q.get("outcome_text"),
        choices=q.get("choices"),
        correct_answer=q.get("correct_answer"),
        answer_key=q.get("answer_key"),
        sample_answer=q.get("sample_answer"),
        created_at=q.get("created_at"),
        updated_at=q.get("updated_at"),
    )
