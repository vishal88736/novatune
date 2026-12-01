"""Aggregates the previous day's listening_events into analytics_daily_rollups."""

import asyncio
import logging
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.db.models.analytics import AnalyticsDailyRollup
from app.db.models.mood_log import MoodLog
from app.db.models.session import ListeningEvent, ListeningSession
from app.db.models.track import Track
from app.services.mood_service import label_for_scores
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks_analytics.rollup_daily_analytics")
def rollup_daily_analytics() -> dict[str, Any]:
    return asyncio.run(_rollup())


async def _rollup() -> dict[str, Any]:
    target_date = datetime.now(timezone.utc).date() - timedelta(days=1)
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as db:
            rollup_count = await _rollup_date(db, target_date)
            await db.commit()
        return {"status": "rolled_up", "date": str(target_date), "users": rollup_count}
    except Exception:  # noqa: BLE001
        logger.exception("Daily analytics rollup failed for %s", target_date)
        return {"status": "failed", "date": str(target_date)}
    finally:
        await engine.dispose()


async def _rollup_date(db: Any, target_date: date) -> int:
    start = datetime(target_date.year, target_date.month, target_date.day, tzinfo=timezone.utc)
    end = start + timedelta(days=1)

    # Sessions started on the target day.
    sessions_result = await db.execute(
        select(ListeningSession).where(
            ListeningSession.started_at >= start,
            ListeningSession.started_at < end,
        )
    )
    sessions = list(sessions_result.scalars().all())
    user_ids = {s.user_id for s in sessions}
    if not user_ids:
        return 0

    # Mood distribution per user for that day.
    mood_result = await db.execute(
        select(MoodLog).where(MoodLog.created_at >= start, MoodLog.created_at < end)
    )
    moods_by_user: dict[UUID, Counter[str]] = {}
    for log in mood_result.scalars().all():
        moods_by_user.setdefault(log.user_id, Counter())[label_for_scores(log.emotion_vector)] += 1

    rollups = 0
    for user_id in user_ids:
        # Tracks played that day.
        events_result = await db.execute(
            select(ListeningEvent).join(
                ListeningSession, ListeningEvent.session_id == ListeningSession.id
            ).where(
                ListeningSession.user_id == user_id,
                ListeningEvent.created_at >= start,
                ListeningEvent.created_at < end,
            )
        )
        events = list(events_result.scalars().all())
        if not events:
            continue

        track_ids = {e.track_id for e in events}
        tracks_result = await db.execute(select(Track).where(Track.id.in_(track_ids)))
        tracks = {t.id: t for t in tracks_result.scalars().all()}

        completed_seconds = 0
        genre_counter: Counter[str] = Counter()
        for event in events:
            track = tracks.get(event.track_id)
            if track is None:
                continue
            if event.event_type.value == "complete" and event.timestamp_in_track:
                completed_seconds += event.timestamp_in_track
            elif event.event_type.value == "complete":
                completed_seconds += track.duration_seconds
            genre_counter.update(track.genre_tags or [])

        total_genres = sum(genre_counter.values()) or 1
        top_genres = {
            genre: round(count / total_genres, 3)
            for genre, count in genre_counter.most_common(8)
        }

        mood_counts = moods_by_user.get(user_id, Counter())
        total_moods = sum(mood_counts.values()) or 1
        mood_distribution = {
            label: round(count / total_moods, 3) for label, count in mood_counts.most_common()
        }

        # Upsert.
        existing = await db.get(AnalyticsDailyRollup, (user_id, target_date))
        if existing is None:
            db.add(
                AnalyticsDailyRollup(
                    user_id=user_id,
                    date=target_date,
                    total_listen_minutes=round(completed_seconds / 60),
                    top_genres=top_genres,
                    mood_distribution=mood_distribution,
                )
            )
        else:
            existing.total_listen_minutes = round(completed_seconds / 60)
            existing.top_genres = top_genres
            existing.mood_distribution = mood_distribution

        rollups += 1

    return rollups
