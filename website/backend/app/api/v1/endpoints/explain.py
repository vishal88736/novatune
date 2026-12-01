from typing import Any
from uuid import UUID

from fastapi import APIRouter

from app.api.v1.deps import CurrentDomainUserDep, DbDep
from app.core.exceptions import NotFoundError
from app.db.models.track import Track
from app.services.ai_engine_client import ai_engine_client
from app.services.mood_service import mood_service

router = APIRouter()


@router.get("/{track_id}")
async def explain_track(
    track_id: UUID, domain_user: CurrentDomainUserDep, db: DbDep
) -> dict[str, Any]:
    """
    Returns the "why this track, why now" narrative for a real catalog track,
    grounded in the user's latest mood instead of sample data.
    """
    track = await db.get(Track, track_id)
    if track is None:
        raise NotFoundError("Track not found.")

    latest = await mood_service.latest(db, domain_user.id)
    mood: dict[str, Any] = (
        mood_service.to_payload(latest)
        if latest
        else {"label": "Neutral", "valence": 0.0, "arousal": 0.0}
    )

    signals: list[dict[str, Any]] = []
    if track.mood_tags:
        matches = mood["label"].lower() in track.mood_tags
        signals.append(
            {
                "label": "Mood match" if matches else "Different mood",
                "weight": 1.0 if matches else 0.25,
            }
        )
    if track.is_hidden_gem:
        signals.append({"label": "Hidden gem", "weight": 0.8})

    return await ai_engine_client.invoke_agent(
        "explainability_agent",
        {
            "user_id": str(domain_user.id),
            "track_id": str(track.id),
            "track": {
                "title": track.title,
                "artist": track.artist,
                "mood_tags": track.mood_tags,
            },
            "mood": mood,
            "signals": signals,
        },
    )
