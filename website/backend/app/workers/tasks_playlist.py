import asyncio
import logging
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from app.db.models.playlist import Playlist, PlaylistStatus, PlaylistTrack
from app.services.ai_engine_client import ai_engine_client
from app.services.track_service import track_service
from app.services.youtube_service import YouTubeService
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

MAX_TRACKS = 100


@celery_app.task(name="app.workers.tasks_playlist.analyze_playlist")
def analyze_playlist(playlist_id: str, rows: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """
    Resolves an uploaded playlist's title/artist pairs against YouTube,
    persists the matched tracks, then asks ai-engine to embed them.

    Celery tasks are synchronous and each invocation runs its own event loop,
    so this builds a dedicated engine and Redis client instead of reusing the
    web process's loop-bound singletons.
    """
    return asyncio.run(_analyze_playlist(playlist_id, rows or []))


async def _analyze_playlist(
    playlist_id: str, rows: list[dict[str, str]]
) -> dict[str, Any]:
    playlist_uuid = UUID(playlist_id)
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    youtube = YouTubeService()

    try:
        return await _resolve_and_embed(
            playlist_id, playlist_uuid, rows, session_factory, youtube
        )
    finally:
        await youtube.close()
        await engine.dispose()


async def _resolve_and_embed(
    playlist_id: str,
    playlist_uuid: UUID,
    rows: list[dict[str, str]],
    session_factory: async_sessionmaker[Any],
    youtube: YouTubeService,
) -> dict[str, Any]:
    async with session_factory() as db:
        playlist = await db.get(Playlist, playlist_uuid)
        if playlist is None:
            return {"playlist_id": playlist_id, "status": "missing"}
        if playlist.status == PlaylistStatus.analyzed:
            return {"playlist_id": playlist_id, "status": "analyzed", "resolved": 0}

        playlist.status = PlaylistStatus.processing
        await db.commit()

        resolved: list[dict[str, Any]] = []
        seen: set[UUID] = set()
        try:
            for position, row in enumerate(rows[:MAX_TRACKS]):
                title = str(row.get("title") or "").strip()
                artist = str(row.get("artist") or "").strip()
                if not title:
                    continue

                found = await youtube.search_tracks(
                    f"{title} {artist}".strip(), max_results=1
                )
                if not found:
                    continue

                saved = await track_service.upsert_youtube_tracks(db, found)
                if not saved:
                    continue
                track = saved[0]
                if track.id in seen:
                    continue
                seen.add(track.id)
                db.add(
                    PlaylistTrack(
                        playlist_id=playlist.id,
                        track_id=track.id,
                        position=position,
                    )
                )
                resolved.append(
                    {
                        "id": str(track.id),
                        "youtube_video_id": track.youtube_video_id,
                        "title": track.title,
                        "artist": track.artist,
                        "genre_tags": track.genre_tags,
                        "mood_tags": track.mood_tags,
                    }
                )

            playlist.status = PlaylistStatus.analyzed
            await db.commit()
        except Exception:  # noqa: BLE001 - any failure marks the playlist failed
            logger.exception("Playlist analysis failed for %s", playlist_id)
            await db.rollback()
            playlist = await db.get(Playlist, playlist_uuid)
            if playlist is not None:
                playlist.status = PlaylistStatus.failed
                await db.commit()
            return {"playlist_id": playlist_id, "status": "failed"}

    if resolved:
        try:
            await ai_engine_client.run_embedding_pipeline(resolved)
        except Exception:  # noqa: BLE001 - embedding can be retried later
            logger.warning("Embedding failed for playlist %s", playlist_id, exc_info=True)

    return {
        "playlist_id": playlist_id,
        "status": "analyzed",
        "resolved": len(resolved),
    }
