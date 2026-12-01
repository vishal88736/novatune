"""Turns a voice note into a mood-aware, real-song queue."""

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AIEngineUnavailableError,
    NotFoundError,
    TrackSearchUnavailableError,
    VoiceInputError,
)
from app.db.models.mood_log import MoodSource
from app.schemas.track import TrackOut
from app.schemas.voice import VoiceAnalysisPayload, VoiceAnalysisResponse
from app.services.ai_engine_client import ai_engine_client
from app.services.mood_service import mood_service
from app.services.track_service import track_service
from app.services.youtube_service import youtube_service

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_TRACKS = 10
ALLOWED_CONTENT_TYPES = {
    "audio/webm",
    "audio/ogg",
    "audio/mp4",
    "audio/mpeg",
    "audio/wav",
    "audio/x-wav",
    "video/webm",
}


def _clean_content_type(content_type: str | None) -> str:
    return (content_type or "").split(";", 1)[0].strip().lower()


class VoiceService:
    async def analyze(
        self,
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        session_id: str | None,
        audio: bytes,
        filename: str | None,
        content_type: str | None,
        retain_transcript: bool = False,
    ) -> VoiceAnalysisResponse:
        if not audio:
            raise VoiceInputError("The recording was empty.")
        if len(audio) > MAX_AUDIO_BYTES:
            raise VoiceInputError("That recording is too large. Keep voice notes under 10 MB.")
        if _clean_content_type(content_type) not in ALLOWED_CONTENT_TYPES:
            raise VoiceInputError("Unsupported audio format. Send webm, ogg, mp4, mpeg or wav.")

        try:
            payload = VoiceAnalysisPayload.model_validate(
                await ai_engine_client.analyze_voice(
                    user_id=str(user_id),
                    session_id=session_id,
                    audio_bytes=audio,
                    filename=filename,
                    content_type=content_type,
                )
            )
        except ValueError as exc:
            raise AIEngineUnavailableError(
                "The reasoning engine returned an unexpected response."
            ) from exc

        try:
            discovered = await youtube_service.search_tracks(
                payload.search_query, max_results=MAX_TRACKS
            )
        except TrackSearchUnavailableError:
            raise
        except Exception as exc:  # noqa: BLE001 - upstream search failure
            raise AIEngineUnavailableError(
                "Track search is temporarily unavailable."
            ) from exc

        if not discovered:
            raise NotFoundError("We couldn't find tracks for that mood yet.")

        saved = await track_service.upsert_youtube_tracks(
            db, discovered, mood_tags=[payload.mood.label.lower()]
        )
        if not saved:
            raise NotFoundError("We couldn't save the tracks for that mood.")

        # Raw audio is never stored: it is transcribed in memory and dropped.
        # The transcript is only kept when the caller explicitly opts in.
        # A mood-log write failure must not cost the user their queue.
        try:
            await mood_service.record(
                db,
                user_id=user_id,
                valence=payload.mood.valence,
                arousal=payload.mood.arousal,
                emotion_scores=payload.mood.emotion_scores,
                source=MoodSource.voice_inferred,
                raw_text=payload.transcript if retain_transcript else None,
            )
        except Exception:  # noqa: BLE001 - playback still works
            logger.exception("Failed to persist voice mood for user %s", user_id)
            await db.rollback()

        reason = f"Matched to your {payload.mood.label.lower()} mood"
        tracks = [
            TrackOut(
                id=track.id,
                youtube_video_id=track.youtube_video_id,
                title=track.title,
                artist=track.artist,
                duration_seconds=track.duration_seconds,
                thumbnail_url=track.thumbnail_url,
                reason_summary=reason,
            )
            for track in saved[:MAX_TRACKS]
        ]

        return VoiceAnalysisResponse(
            transcript=payload.transcript,
            mood=payload.mood,
            tracks=tracks,
            arc_label=payload.arc_label,
            generated_for_mood=payload.mood.label,
        )


voice_service = VoiceService()
