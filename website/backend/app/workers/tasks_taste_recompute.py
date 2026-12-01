"""Nightly recompute of every user's taste embedding centroid via ai-engine."""

import asyncio
import logging
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.db.models.session import ListeningEvent, ListeningSession
from app.db.models.taste_profile import TasteProfile
from app.db.models.track import Track
from app.db.models.user import User
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks_taste_recompute.recompute_all_taste_profiles")
def recompute_all_taste_profiles() -> dict[str, Any]:
    return asyncio.run(_recompute())


async def _recompute() -> dict[str, Any]:
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as db:
            users_result = await db.execute(select(User))
            users = list(users_result.scalars().all())
            updated = 0
            for user in users:
                await _recompute_user(db, user.id)
                updated += 1
            await db.commit()
        return {"status": "recomputed", "users": updated}
    except Exception:  # noqa: BLE001
        logger.exception("Taste profile recompute failed")
        return {"status": "failed"}
    finally:
        await engine.dispose()


async def _recompute_user(db: Any, user_id: Any) -> None:
    sessions_result = await db.execute(
        select(ListeningSession).where(ListeningSession.user_id == user_id)
    )
    sessions = list(sessions_result.scalars().all())
    session_ids = [s.id for s in sessions]
    if not session_ids:
        return

    events_result = await db.execute(
        select(ListeningEvent).where(ListeningEvent.session_id.in_(session_ids))
    )
    events = list(events_result.scalars().all())
    if not events:
        return

    track_ids = {e.track_id for e in events}
    tracks_result = await db.execute(select(Track).where(Track.id.in_(track_ids)))
    tracks = {t.id: t for t in tracks_result.scalars().all()}

    genre_counter: Counter[str] = Counter()
    artist_counter: Counter[str] = Counter()
    for event in events:
        if event.event_type.value not in {"play", "complete", "like", "replay"}:
            continue
        track = tracks.get(event.track_id)
        if track is None:
            continue
        genre_counter.update(track.genre_tags or [])
        artist_counter[track.artist] += 1

    total_genres = sum(genre_counter.values()) or 1
    total_artists = sum(artist_counter.values()) or 1
    genre_affinity = {g: round(c / total_genres, 3) for g, c in genre_counter.most_common(20)}
    artist_affinity = {a: round(c / total_artists, 3) for a, c in artist_counter.most_common(20)}

    existing = await db.get(TasteProfile, user_id)
    if existing is None:
        db.add(
            TasteProfile(
                user_id=user_id,
                genre_affinity=genre_affinity,
                artist_affinity=artist_affinity,
                last_computed_at=datetime.now(timezone.utc),
            )
        )
    else:
        existing.genre_affinity = genre_affinity
        existing.artist_affinity = artist_affinity
        existing.last_computed_at = datetime.now(timezone.utc)
