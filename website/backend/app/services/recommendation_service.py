"""Builds real, mood-matched recommendation batches from the track catalog."""

import logging
import uuid
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, TrackSearchUnavailableError
from app.db.models.recommendation import RecommendationLog
from app.db.models.track import Track
from app.schemas.recommendation import RecommendationBatch
from app.schemas.track import TrackOut
from app.services.ai_engine_client import ai_engine_client
from app.services.mood_queries import arc_for, search_query_for
from app.services.mood_service import label_for_scores, mood_service
from app.services.track_service import track_service
from app.services.youtube_service import youtube_service

logger = logging.getLogger(__name__)

MAX_TRACKS = 10
Mode = Literal["recommendation", "hidden_gems", "trending"]


class RecommendationService:
    async def generate(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        *,
        mode: Mode = "recommendation",
        mood_filter: str | None = None,
        limit: int = MAX_TRACKS,
    ) -> RecommendationBatch:
        limit = max(1, min(limit, MAX_TRACKS))
        mood = await self._resolve_mood(db, user_id, mood_filter)
        tracks = await self._candidates(db, mood, mode, limit)
        if not tracks:
            raise NotFoundError("We couldn't find any tracks for that mood yet.")

        ranked = await self._rank(user_id, mood, tracks, mode)
        await self._log(db, user_id, ranked, mood, mode)

        return RecommendationBatch(
            tracks=[_to_out(track, reason) for track, reason in ranked],
            arc_label=_arc(mode, mood),
            generated_for_mood=mood["label"],
        )

    async def _resolve_mood(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        mood_filter: str | None,
    ) -> dict[str, Any]:
        latest = await mood_service.latest(db, user_id)
        if latest:
            mood = {
                "valence": latest.valence,
                "arousal": latest.arousal,
                "label": label_for_scores(latest.emotion_vector),
            }
        else:
            mood = {"valence": 0.0, "arousal": 0.0, "label": "Neutral"}

        if mood_filter:
            mood["label"] = mood_filter.strip().capitalize()
        return mood

    async def _candidates(
        self,
        db: AsyncSession,
        mood: dict[str, Any],
        mode: Mode,
        limit: int,
    ) -> list[Track]:
        label = str(mood["label"])
        tag = label.lower()

        if mode == "hidden_gems":
            existing = await track_service.hidden_gems(db, limit)
            query = f"underrated {tag} songs"
        elif mode == "trending":
            existing = await track_service.recent(db, limit)
            query = f"trending {tag} songs"
        else:
            existing = await track_service.by_mood(db, tag, limit)
            query = search_query_for(label)

        # Trending is a freshness feature: always ask (Redis caches for 6h).
        needs_search = mode == "trending" or len(existing) < limit
        if not needs_search:
            return existing[:limit]

        try:
            discovered = await youtube_service.search_tracks(query, max_results=limit)
        except TrackSearchUnavailableError:
            if existing:
                return existing[:limit]
            raise
        except Exception:  # noqa: BLE001 - keep serving the catalog we have
            logger.warning("YouTube search failed for %r", query, exc_info=True)
            if existing:
                return existing[:limit]
            raise TrackSearchUnavailableError()

        saved = await track_service.upsert_youtube_tracks(
            db,
            discovered,
            mood_tags=[tag],
            is_hidden_gem=mode == "hidden_gems",
        )

        merged: dict[uuid.UUID, Track] = {track.id: track for track in existing}
        for track in saved:
            merged.setdefault(track.id, track)
        return list(merged.values())[:limit]

    async def _rank(
        self,
        user_id: uuid.UUID,
        mood: dict[str, Any],
        tracks: list[Track],
        mode: Mode,
    ) -> list[tuple[Track, str]]:
        """
        Asks the Recommendation Agent to order and explain the candidates.

        Ranking is an enhancement, not a dependency: if ai-engine is down the
        catalog order is returned with a deterministic explanation.
        """
        fallback_reason = _fallback_reason(str(mood["label"]), mode)
        try:
            result = await ai_engine_client.invoke_agent(
                "recommendation_agent",
                {
                    "user_id": str(user_id),
                    "mood": mood,
                    "candidate_tracks": [
                        {
                            "id": str(track.id),
                            "title": track.title,
                            "artist": track.artist,
                            "popularity_score": track.popularity_score,
                        }
                        for track in tracks
                    ],
                    "arc_label": _arc(mode, mood),
                },
            )
        except Exception:  # noqa: BLE001 - recommendations must still render
            logger.warning("Recommendation ranking unavailable", exc_info=True)
            return [(track, fallback_reason) for track in tracks]

        by_id = {str(track.id): track for track in tracks}
        ranked: list[tuple[Track, str]] = []
        seen: set[str] = set()
        for item in result.get("tracks") or []:
            if not isinstance(item, dict):
                continue
            track_id = str(item.get("id"))
            track = by_id.get(track_id)
            if not track or track_id in seen:
                continue
            seen.add(track_id)
            reason = str(item.get("reason_summary") or fallback_reason)
            ranked.append((track, reason))

        for track in tracks:
            if str(track.id) not in seen:
                ranked.append((track, fallback_reason))
        return ranked

    async def _log(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        ranked: list[tuple[Track, str]],
        mood: dict[str, Any],
        mode: Mode,
    ) -> None:
        """Records what was shown so feedback and analytics have a trace."""
        try:
            for track, reason in ranked:
                db.add(
                    RecommendationLog(
                        user_id=user_id,
                        track_id=track.id,
                        reason_summary=reason,
                        agent_trace={"mode": mode, "mood": mood["label"]},
                    )
                )
            await db.commit()
        except Exception:  # noqa: BLE001 - logging must not break playback
            logger.warning("Failed to record recommendation log", exc_info=True)
            await db.rollback()


def _arc(mode: Mode, mood: dict[str, Any]) -> str:
    if mode == "hidden_gems":
        return "discovery"
    if mode == "trending":
        return "trending"
    return arc_for(float(mood["valence"]), float(mood["arousal"]))


def _fallback_reason(label: str, mode: Mode) -> str:
    if mode == "hidden_gems":
        return f"Under-the-radar pick for your {label.lower()} mood"
    if mode == "trending":
        return f"Trending with {label.lower()} listeners"
    return f"Picked for your {label.lower()} mood"


def _to_out(track: Track, reason: str) -> TrackOut:
    return TrackOut(
        id=track.id,
        youtube_video_id=track.youtube_video_id,
        title=track.title,
        artist=track.artist,
        duration_seconds=track.duration_seconds,
        thumbnail_url=track.thumbnail_url,
        reason_summary=reason,
    )


recommendation_service = RecommendationService()
