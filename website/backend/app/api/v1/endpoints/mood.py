from typing import Any, cast

from fastapi import APIRouter

from app.api.v1.deps import CurrentDomainUserDep, DbDep
from app.core.exceptions import NotFoundError
from app.db.models.mood_log import MoodSource
from app.schemas.mood import MoodCheckinRequest, MoodCheckinResponse
from app.services.ai_engine_client import ai_engine_client
from app.services.mood_service import mood_service

router = APIRouter()


@router.post("/checkin", response_model=MoodCheckinResponse)
async def checkin(
    payload: MoodCheckinRequest,
    domain_user: CurrentDomainUserDep,
    db: DbDep,
) -> MoodCheckinResponse:
    """Routes a manual or text-derived mood signal to the Mood Agent and records it."""
    result = await ai_engine_client.invoke_agent(
        "mood_agent",
        {
            "user_id": str(domain_user.id),
            "text": payload.text,
            "mood_tap": payload.mood_tap,
        },
    )
    response = MoodCheckinResponse(**result)
    await mood_service.record(
        db,
        user_id=domain_user.id,
        valence=response.valence,
        arousal=response.arousal,
        emotion_scores=response.emotion_scores,
        source=MoodSource.manual_checkin,
        raw_text=payload.text,
    )
    return response


@router.get("/current", response_model=MoodCheckinResponse)
async def current_mood(domain_user: CurrentDomainUserDep, db: DbDep) -> MoodCheckinResponse:
    latest = await mood_service.latest(db, domain_user.id)
    if not latest:
        raise NotFoundError("No mood check-in yet.")
    return MoodCheckinResponse(**mood_service.to_payload(latest))


@router.get("/history")
async def mood_history(
    domain_user: CurrentDomainUserDep, db: DbDep, limit: int = 50
) -> list[dict[str, Any]]:
    logs = await mood_service.history(db, domain_user.id, limit=min(max(limit, 1), 200))
    return cast(
        list[dict[str, Any]],
        [
            {
                "id": str(log.id),
                "created_at": log.created_at.isoformat(),
                "source": log.source.value,
                **mood_service.to_payload(log),
            }
            for log in logs
        ],
    )
