"""Scheduled crawl feeding the Trend Analysis Agent's cached snapshots."""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.db.models.trend import TrendSnapshot
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

YOUTUBE_TRENDING_URL = "https://www.googleapis.com/youtube/v3/videos"


@celery_app.task(name="app.workers.tasks_trend.crawl_trends")
def crawl_trends() -> dict[str, Any]:
    return asyncio.run(_crawl())


async def _crawl() -> dict[str, Any]:
    if not settings.youtube_api_key:
        logger.warning("YOUTUBE_API_KEY not set; skipping trend crawl")
        return {"status": "skipped", "reason": "no_api_key"}

    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                YOUTUBE_TRENDING_URL,
                params={
                    "part": "snippet,contentDetails,statistics",
                    "chart": "mostPopular",
                    "videoCategoryId": "10",  # Music
                    "maxResults": 25,
                    "regionCode": "US",
                    "key": settings.youtube_api_key,
                },
            )
            resp.raise_for_status()
            payload = resp.json()
    except httpx.HTTPError as exc:
        logger.exception("Trend crawl failed")
        await engine.dispose()
        return {"status": "failed", "error": str(exc)}

    tracks: list[dict[str, Any]] = []
    for item in payload.get("items", []):
        snippet = item.get("snippet", {})
        content = item.get("contentDetails", {})
        statistics = item.get("statistics", {})
        video_id = item.get("id")
        if not video_id:
            continue
        duration = _parse_duration(content.get("duration", "PT0S"))
        tracks.append(
            {
                "youtube_video_id": video_id,
                "title": snippet.get("title", ""),
                "artist": snippet.get("channelTitle", ""),
                "thumbnail_url": (snippet.get("thumbnails") or {}).get("high", {}).get("url", ""),
                "duration_seconds": duration,
                "popularity_score": int(statistics.get("viewCount", 0)),
            }
        )

    try:
        async with session_factory() as db:
            db.add(
                TrendSnapshot(
                    mood_cluster="trending",
                    tracks=tracks,
                    captured_at=datetime.now(timezone.utc),
                )
            )
            await db.commit()
        return {"status": "crawled", "tracks": len(tracks)}
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed to persist trend snapshot")
        return {"status": "failed", "error": str(exc)}
    finally:
        await engine.dispose()


def _parse_duration(iso: str) -> int:
    """Parses an ISO-8601 duration like PT3M45S into seconds."""
    import re

    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not match:
        return 0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds
