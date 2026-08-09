from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from services.question_api_service import QuestionAPIService
from api.deps import get_gemini_key, get_session_store
from api.mappers import question_to_response
from api.schemas import DeleteResponse, QuestionResponse, QuestionUpdateRequest, UpdateResponse

router = APIRouter(prefix="/api/questions", tags=["questions"])

_service = QuestionAPIService(storage_backend="session_state")


def _find_index(store: dict, question_id: int) -> Optional[int]:
    questions = _service.get_all_questions(store)
    for i, q in enumerate(questions):
        if q.get("question_number") == question_id:
            return i
    return None


@router.get("", response_model=list[QuestionResponse])
def list_questions(store: dict = Depends(get_session_store)):
    return [question_to_response(q) for q in _service.get_all_questions(store)]


@router.get("/{question_id}", response_model=QuestionResponse)
def get_question(question_id: int, store: dict = Depends(get_session_store)):
    index = _find_index(store, question_id)
    if index is None:
        raise HTTPException(status_code=404, detail=f"Question {question_id} not found")
    return question_to_response(_service.get_question_by_index(index, store))


@router.put("/{question_id}", response_model=UpdateResponse)
def update_question(question_id: int, body: QuestionUpdateRequest, store: dict = Depends(get_session_store)):
    index = _find_index(store, question_id)
    if index is None:
        raise HTTPException(status_code=404, detail=f"Question {question_id} not found")

    update_data = body.model_dump(exclude_unset=True)
    result = _service.update_question_validated(index, update_data, store)

    if not result["success"]:
        raise HTTPException(status_code=422, detail=result["errors"] or result["message"])

    return UpdateResponse(
        success=True,
        message=result["message"],
        data=question_to_response(result["data"]),
        errors=[],
    )


@router.delete("/{question_id}", response_model=DeleteResponse)
def delete_question(question_id: int, store: dict = Depends(get_session_store)):
    index = _find_index(store, question_id)
    if index is None:
        raise HTTPException(status_code=404, detail=f"Question {question_id} not found")

    ok = _service.delete_question(index, store)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to delete question")
    return DeleteResponse(success=True, message=f"Question {question_id} deleted")


@router.post("/{question_id}/regenerate", response_model=QuestionResponse)
def regenerate_question(
    question_id: int,
    store: dict = Depends(get_session_store),
    api_key: str = Depends(get_gemini_key),
):
    index = _find_index(store, question_id)
    if index is None:
        raise HTTPException(status_code=404, detail=f"Question {question_id} not found")

    try:
        ok = _service.regenerate_question(index, api_key, store)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Regeneration failed: {e}")

    if not ok:
        raise HTTPException(status_code=502, detail="Regeneration failed: AI did not return a usable question")

    return question_to_response(_service.get_question_by_index(index, store))
