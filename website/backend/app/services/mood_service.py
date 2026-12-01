"""Persistence for mood check-ins and voice analyses."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.mood_log import MoodLog, MoodSource


def label_for_scores(scores: dict[str, float]) -> str:
    """Derives a display label from a GoEmotions score distribution."""
    if not scores:
        return "Neutral"
    return max(scores, key=lambda label: scores[label]).capitalize()


class MoodService:
    async def record(
        self,
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        valence: float,
        arousal: float,
        emotion_scores: dict[str, float],
        source: MoodSource,
        raw_text: str | None = None,
    ) -> MoodLog:
        log = MoodLog(
            user_id=user_id,
            source=source,
            emotion_vector=emotion_scores,
            valence=valence,
            arousal=arousal,
            raw_text=raw_text,
        )
        db.add(log)
        await db.commit()
        await db.refresh(log)
        return log

    async def latest(self, db: AsyncSession, user_id: uuid.UUID) -> MoodLog | None:
        result = await db.execute(
            select(MoodLog)
            .where(MoodLog.user_id == user_id)
            .order_by(MoodLog.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def history(
        self, db: AsyncSession, user_id: uuid.UUID, limit: int = 50
    ) -> list[MoodLog]:
        result = await db.execute(
            select(MoodLog)
            .where(MoodLog.user_id == user_id)
            .order_by(MoodLog.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    @staticmethod
    def to_payload(log: MoodLog) -> dict[str, Any]:
        return {
            "valence": log.valence,
            "arousal": log.arousal,
            "label": label_for_scores(log.emotion_vector),
            "emotion_scores": log.emotion_vector,
        }


mood_service = MoodService()
