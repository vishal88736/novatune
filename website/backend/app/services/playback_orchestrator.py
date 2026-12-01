"""
Coordinates the Sequencing Agent's output into a persisted ListeningSession
and keeps `queue` state in sync as the frontend reports playback events.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.db.models.session import ListeningSession


class PlaybackOrchestrator:
    async def sync_state(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        queue: list[uuid.UUID],
        target_mood: str | None,
        session_id: uuid.UUID | None = None,
    ) -> ListeningSession:
        session = None
        if session_id is not None:
            session = await db.get(ListeningSession, session_id)
            # Treat someone else's session as missing rather than confirming
            # that it exists.
            if session is not None and session.user_id != user_id:
                raise NotFoundError("Listening session not found.")

        if session is None:
            session = ListeningSession(
                user_id=user_id,
                started_at=datetime.now(timezone.utc),
                target_mood=target_mood,
                queue=[str(track_id) for track_id in queue],
            )
            db.add(session)
        else:
            session.queue = [str(track_id) for track_id in queue]
            if target_mood:
                session.target_mood = target_mood

        await db.commit()
        await db.refresh(session)
        return session

    async def latest(self, db: AsyncSession, user_id: uuid.UUID) -> ListeningSession | None:
        result = await db.execute(
            select(ListeningSession)
            .where(ListeningSession.user_id == user_id)
            .order_by(ListeningSession.started_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()


playback_orchestrator = PlaybackOrchestrator()
