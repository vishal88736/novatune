"""Dashboard aggregates derived from persisted mood and recommendation logs."""

import uuid
from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.recommendation import RecommendationLog
from app.db.models.track import Track
from app.services.mood_service import label_for_scores, mood_service


class AnalyticsService:
    async def overview(self, db: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
        logs = await mood_service.history(db, user_id, limit=500)
        counts = Counter(label_for_scores(log.emotion_vector) for log in logs)
        total = sum(counts.values()) or 1

        return {
            # Playback events are not reported yet, so this is genuinely 0
            # rather than an invented number.
            "total_listen_minutes": 0,
            "top_genres": await self._top_genres(db, user_id),
            "mood_distribution": {
                label: round(count / total, 3) for label, count in counts.most_common()
            },
        }

    async def mood_timeline(
        self, db: AsyncSession, user_id: uuid.UUID
    ) -> list[dict[str, Any]]:
        logs = list(reversed(await mood_service.history(db, user_id, limit=60)))
        return [
            {
                "date": log.created_at.strftime("%b %d"),
                "timestamp": log.created_at.isoformat(),
                "valence": round(log.valence, 3),
                "arousal": round(log.arousal, 3),
                "label": label_for_scores(log.emotion_vector),
            }
            for log in logs
        ]

    async def genre_radar(
        self, db: AsyncSession, user_id: uuid.UUID
    ) -> list[dict[str, Any]]:
        top = await self._top_genres(db, user_id)
        return [
            {"genre": genre.replace("_", " ").title(), "affinity": round(score * 100)}
            for genre, score in list(top.items())[:8]
        ]

    async def activity(self, db: AsyncSession, user_id: uuid.UUID) -> list[list[float]]:
        """
        A 7x24 matrix of when the user checks in. Playback telemetry does not
        exist yet, so this deliberately reflects mood check-ins rather than
        pretending to know listening habits.
        """
        matrix = [[0.0 for _ in range(24)] for _ in range(7)]
        logs = await mood_service.history(db, user_id, limit=500)
        for log in logs:
            matrix[log.created_at.weekday()][log.created_at.hour] += 1.0

        peak = max((value for row in matrix for value in row), default=0.0) or 1.0
        return [[round(value / peak, 3) for value in row] for row in matrix]

    async def _top_genres(self, db: AsyncSession, user_id: uuid.UUID) -> dict[str, float]:
        result = await db.execute(
            select(Track.genre_tags)
            .join(RecommendationLog, RecommendationLog.track_id == Track.id)
            .where(RecommendationLog.user_id == user_id)
            .limit(500)
        )
        counts: Counter[str] = Counter()
        for tags in result.scalars().all():
            counts.update(tag for tag in (tags or []) if tag)

        total = sum(counts.values()) or 1
        return {
            genre: round(count / total, 3)
            for genre, count in counts.most_common(8)
        }


analytics_service = AnalyticsService()
