from fastapi import APIRouter, Depends

from api.deps import get_session_store
from api.schemas import BloomWeights

router = APIRouter(prefix="/api/bloom-config", tags=["bloom-config"])

_DEFAULT = {"remember": 20, "understand": 20, "apply": 20, "analyze": 20, "evaluate": 10, "create": 10}


@router.get("", response_model=BloomWeights)
def get_bloom_config(store: dict = Depends(get_session_store)):
    return BloomWeights(**store.get("bloom_weights", _DEFAULT))


@router.put("", response_model=BloomWeights)
def put_bloom_config(body: BloomWeights, store: dict = Depends(get_session_store)):
    store["bloom_weights"] = body.model_dump()
    return body
