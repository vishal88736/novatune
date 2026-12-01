"""YouTube Data API wrapper with Redis-cached search results and quota tracking."""

import json
import re
from typing import Any, cast

import httpx
from redis.asyncio import Redis

from app.core.config import settings
from app.core.exceptions import TrackSearchUnavailableError

YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
CACHE_TTL_SECONDS = 6 * 60 * 60

_ISO8601_DURATION = re.compile(
    r"^P(?:(?P<days>\d+)D)?T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?$"
)


def parse_iso8601_duration(value: str | None) -> int:
    """Converts YouTube's `PT3M33S` duration format into seconds."""
    if not value:
        return 0
    match = _ISO8601_DURATION.match(value)
    if not match:
        return 0
    parts = {name: int(raw or 0) for name, raw in match.groupdict().items()}
    return (
        parts["days"] * 86_400
        + parts["hours"] * 3_600
        + parts["minutes"] * 60
        + parts["seconds"]
    )


class YouTubeService:
    def __init__(self) -> None:
        self._redis = Redis.from_url(settings.redis_url, decode_responses=True)

    async def close(self) -> None:
        """Releases the Redis connection pool (used by short-lived workers)."""
        await self._redis.aclose()

    async def search(self, query: str, max_results: int = 10) -> list[dict[str, Any]]:
        """Search results without durations. Prefer `search_tracks` for playback."""
        cache_key = f"cache:youtube:search:{query}:{max_results}"
        cached = await self._redis.get(cache_key)
        if cached:
            return cast(list[dict[str, Any]], json.loads(cached))

        if not settings.youtube_api_key:
            raise TrackSearchUnavailableError()

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                YOUTUBE_SEARCH_URL,
                params={
                    "part": "snippet",
                    "q": query,
                    "type": "video",
                    "videoCategoryId": "10",  # Music
                    "maxResults": max_results,
                    "key": settings.youtube_api_key,
                },
                timeout=10.0,
            )
            resp.raise_for_status()
            items = cast(list[dict[str, Any]], resp.json().get("items", []))

        results = [
            {
                "youtube_video_id": item["id"]["videoId"],
                "title": item["snippet"]["title"],
                "artist": item["snippet"]["channelTitle"],
                "thumbnail_url": item["snippet"]["thumbnails"]["high"]["url"],
            }
            for item in items
        ]

        await self._redis.set(cache_key, json.dumps(results), ex=CACHE_TTL_SECONDS)
        return results

    async def search_tracks(self, query: str, max_results: int = 10) -> list[dict[str, Any]]:
        """
        Search plus a single `videos.list` call for real durations, which the
        player needs to render a progress bar that means anything.
        """
        cache_key = f"cache:youtube:tracks:{query}:{max_results}"
        cached = await self._redis.get(cache_key)
        if cached:
            return cast(list[dict[str, Any]], json.loads(cached))

        results = await self.search(query, max_results=max_results)
        video_ids = [item["youtube_video_id"] for item in results]
        if not video_ids:
            return []

        durations: dict[str, int] = {}
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                YOUTUBE_VIDEOS_URL,
                params={
                    "part": "contentDetails",
                    "id": ",".join(video_ids),
                    "key": settings.youtube_api_key,
                },
                timeout=10.0,
            )
            resp.raise_for_status()
            for item in cast(list[dict[str, Any]], resp.json().get("items", [])):
                durations[item["id"]] = parse_iso8601_duration(
                    item.get("contentDetails", {}).get("duration")
                )

        tracks = [
            {
                **item,
                "duration_seconds": durations.get(item["youtube_video_id"], 0),
            }
            for item in results
        ]
        await self._redis.set(cache_key, json.dumps(tracks), ex=CACHE_TTL_SECONDS)
        return tracks


youtube_service = YouTubeService()
