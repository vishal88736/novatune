from typing import Any, cast

from fastapi import APIRouter

from app.api.v1.deps import CurrentDomainUserDep, DbDep
from app.core.exceptions import AIEngineUnavailableError
from app.schemas.memory import JourneyResponse, MemoryEntryOut
from app.services.ai_engine_client import ai_engine_client
from app.services.mood_service import label_for_scores, mood_service

router = APIRouter()


def _timeline_entry(log: Any) -> dict[str, Any]:
    return {
        "date": log.created_at.strftime("%b %d"),
        "timestamp": log.created_at.isoformat(),
        "valence": round(log.valence, 3),
        "arousal": round(log.arousal, 3),
        "label": label_for_scores(log.emotion_vector),
        "source": log.source.value,
    }


@router.get("/journey", response_model=JourneyResponse)
async def journey(domain_user: CurrentDomainUserDep, db: DbDep) -> JourneyResponse:
    """
    The user's emotional timeline, built from real mood logs.

    The Memory Agent adds a milestone read and a short narrative on top; if
    it is unavailable the raw timeline is still returned.
    """
    logs = list(reversed(await mood_service.history(db, domain_user.id, limit=60)))
    timeline = [_timeline_entry(log) for log in logs]

    try:
        result = await ai_engine_client.invoke_agent(
            "memory_agent",
            {
                "user_id": str(domain_user.id),
                "query": "journey",
                "mood_history": timeline,
            },
        )
        return JourneyResponse(**result)
    except AIEngineUnavailableError:
        return JourneyResponse(timeline=timeline, milestones=[], summary="")


@router.get("/entries", response_model=list[MemoryEntryOut])
async def entries(domain_user: CurrentDomainUserDep) -> list[dict[str, Any]]:
    result = await ai_engine_client.invoke_agent(
        "memory_agent", {"user_id": str(domain_user.id), "query": "entries"}
    )
    return cast(list[dict[str, Any]], result.get("entries", []))
