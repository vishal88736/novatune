"""Persistence for tracks discovered through YouTube search."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.track import Track


class TrackService:
    async def upsert_youtube_tracks(
        self,
        db: AsyncSession,
        tracks: list[dict[str, Any]],
        *,
        mood_tags: list[str] | None = None,
        is_hidden_gem: bool = False,
    ) -> list[Track]:
        """
        Creates missing tracks and refreshes metadata on existing ones.

        Uses Postgres `ON CONFLICT` so two simultaneous voice requests that
        surface the same YouTube video don't race on the unique video id.
        Input order is preserved in the returned list.
        """
        unique: dict[str, dict[str, Any]] = {}
        for track in tracks:
            video_id = str(track.get("youtube_video_id") or "").strip()
            title = str(track.get("title") or "").strip()
            artist = str(track.get("artist") or "").strip()
            thumbnail = str(track.get("thumbnail_url") or "").strip()
            if not video_id or not title or not artist or not thumbnail:
                continue
            unique[video_id] = {
                "id": uuid.uuid4(),
                "youtube_video_id": video_id,
                "title": title[:300],
                "artist": artist[:300],
                "duration_seconds": max(0, int(track.get("duration_seconds") or 0)),
                "thumbnail_url": thumbnail[:500],
                "mood_tags": mood_tags or [],
                "is_hidden_gem": is_hidden_gem,
            }

        if not unique:
            return []

        values = list(unique.values())
        statement = (
            insert(Track)
            .values(values)
            .on_conflict_do_update(
                index_elements=[Track.youtube_video_id],
                set_={
                    "title": insert(Track).excluded.title,
                    "artist": insert(Track).excluded.artist,
                    "duration_seconds": insert(Track).excluded.duration_seconds,
                    "thumbnail_url": insert(Track).excluded.thumbnail_url,
                },
            )
            .returning(Track)
        )
        result = await db.execute(statement)
        await db.commit()

        saved = {track.youtube_video_id: track for track in result.scalars().all()}
        return [saved[video_id] for video_id in unique if video_id in saved]

    async def by_mood(self, db: AsyncSession, mood: str, limit: int = 10) -> list[Track]:
        result = await db.execute(
            select(Track)
            .where(Track.mood_tags.contains([mood]))
            .order_by(Track.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def hidden_gems(self, db: AsyncSession, limit: int = 10) -> list[Track]:
        result = await db.execute(
            select(Track)
            .where(Track.is_hidden_gem.is_(True))
            .order_by(Track.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def recent(self, db: AsyncSession, limit: int = 10) -> list[Track]:
        result = await db.execute(
            select(Track).order_by(Track.created_at.desc()).limit(limit)
        )
        return list(result.scalars().all())


track_service = TrackService()
