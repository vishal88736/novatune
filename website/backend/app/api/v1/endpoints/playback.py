from fastapi import APIRouter

from app.api.v1.deps import CurrentDomainUserDep, DbDep
from app.schemas.playback import PlaybackStateIn, PlaybackStateOut
from app.services.playback_orchestrator import playback_orchestrator

router = APIRouter()


@router.post("/state", response_model=PlaybackStateOut)
async def sync_state(
    payload: PlaybackStateIn, domain_user: CurrentDomainUserDep, db: DbDep
) -> PlaybackStateOut:
    """
    Creates or updates the user's current listening session.

    Passing `session_id` updates that session; omitting it starts a new one.
    Previously every heartbeat created another session row.
    """
    session = await playback_orchestrator.sync_state(
        db,
        domain_user.id,
        payload.queue,
        payload.target_mood,
        payload.session_id,
    )
    return PlaybackStateOut(
        session_id=session.id,
        queue=session.queue,
        target_mood=session.target_mood,
    )


@router.get("/queue", response_model=PlaybackStateOut | None)
async def get_queue(domain_user: CurrentDomainUserDep, db: DbDep) -> PlaybackStateOut | None:
    session = await playback_orchestrator.latest(db, domain_user.id)
    if session is None:
        return None
    return PlaybackStateOut(
        session_id=session.id,
        queue=session.queue,
        target_mood=session.target_mood,
    )
