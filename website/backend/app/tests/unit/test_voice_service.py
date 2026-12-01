import uuid
from types import SimpleNamespace
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, VoiceInputError
from app.services.ai_engine_client import ai_engine_client
from app.services.mood_service import mood_service
from app.services.track_service import track_service
from app.services.voice_service import VoiceService
from app.services.youtube_service import parse_iso8601_duration, youtube_service

USER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")


def test_parse_iso8601_duration() -> None:
    assert parse_iso8601_duration("PT3M33S") == 213
    assert parse_iso8601_duration("PT1H2M3S") == 3723
    assert parse_iso8601_duration("PT0S") == 0
    assert parse_iso8601_duration("P1DT1S") == 86401
    assert parse_iso8601_duration(None) == 0
    assert parse_iso8601_duration("not-a-duration") == 0


@pytest.mark.asyncio
async def test_voice_service_returns_saved_tracks(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_analyze(**_: Any) -> dict[str, Any]:
        return {
            "transcript": "I feel low today",
            "mood": {
                "valence": -0.5,
                "arousal": -0.2,
                "label": "Sadness",
                "confidence": 0.82,
                "emotion_scores": {"sadness": 0.82, "neutral": 0.18},
            },
            "search_query": "melancholic indie folk",
            "arc_label": "wind_down",
        }

    async def fake_search(query: str, max_results: int = 10) -> list[dict[str, Any]]:
        assert query == "melancholic indie folk"
        return [
            {
                "youtube_video_id": "abc123",
                "title": "Undertow",
                "artist": "Field Runner",
                "duration_seconds": 214,
                "thumbnail_url": "https://i.ytimg.com/vi/abc123/hqdefault.jpg",
            }
        ]

    track = SimpleNamespace(
        id=uuid.uuid4(),
        youtube_video_id="abc123",
        title="Undertow",
        artist="Field Runner",
        duration_seconds=214,
        thumbnail_url="https://i.ytimg.com/vi/abc123/hqdefault.jpg",
    )
    recorded: dict[str, Any] = {}

    async def fake_upsert(*_: Any, **__: Any) -> list[Any]:
        return [track]

    async def fake_record(*_: Any, **kwargs: Any) -> None:
        recorded.update(kwargs)

    monkeypatch.setattr(ai_engine_client, "analyze_voice", fake_analyze)
    monkeypatch.setattr(youtube_service, "search_tracks", fake_search)
    monkeypatch.setattr(track_service, "upsert_youtube_tracks", fake_upsert)
    monkeypatch.setattr(mood_service, "record", fake_record)

    result = await VoiceService().analyze(
        cast(AsyncSession, object()),
        user_id=USER_ID,
        session_id=None,
        audio=b"audio",
        filename="note.webm",
        content_type="audio/webm",
    )

    assert result.transcript == "I feel low today"
    assert result.mood.label == "Sadness"
    assert result.generated_for_mood == "Sadness"
    assert result.arc_label == "wind_down"
    assert len(result.tracks) == 1
    assert result.tracks[0].youtube_video_id == "abc123"
    assert "sadness" in (result.tracks[0].reason_summary or "").lower()
    assert recorded["user_id"] == USER_ID
    assert recorded["emotion_scores"]["sadness"] == 0.82
    # Transcript retention is opt-in.
    assert recorded["raw_text"] is None


@pytest.mark.asyncio
async def test_voice_service_can_retain_transcript(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_analyze(**_: Any) -> dict[str, Any]:
        return {
            "transcript": "I feel low today",
            "mood": {
                "valence": -0.5,
                "arousal": -0.2,
                "label": "Sadness",
                "confidence": 0.82,
                "emotion_scores": {"sadness": 0.82},
            },
            "search_query": "melancholic indie folk",
            "arc_label": "wind_down",
        }

    async def fake_search(*_: Any, **__: Any) -> list[dict[str, Any]]:
        return [
            {
                "youtube_video_id": "abc123",
                "title": "Undertow",
                "artist": "Field Runner",
                "duration_seconds": 214,
                "thumbnail_url": "https://i.ytimg.com/vi/abc123/hqdefault.jpg",
            }
        ]

    async def fake_upsert(*_: Any, **__: Any) -> list[Any]:
        return [
            SimpleNamespace(
                id=uuid.uuid4(),
                youtube_video_id="abc123",
                title="Undertow",
                artist="Field Runner",
                duration_seconds=214,
                thumbnail_url="https://i.ytimg.com/vi/abc123/hqdefault.jpg",
            )
        ]

    recorded: dict[str, Any] = {}

    async def fake_record(*_: Any, **kwargs: Any) -> None:
        recorded.update(kwargs)

    monkeypatch.setattr(ai_engine_client, "analyze_voice", fake_analyze)
    monkeypatch.setattr(youtube_service, "search_tracks", fake_search)
    monkeypatch.setattr(track_service, "upsert_youtube_tracks", fake_upsert)
    monkeypatch.setattr(mood_service, "record", fake_record)

    await VoiceService().analyze(
        cast(AsyncSession, object()),
        user_id=USER_ID,
        session_id=None,
        audio=b"audio",
        filename="note.webm",
        content_type="audio/webm",
        retain_transcript=True,
    )

    assert recorded["raw_text"] == "I feel low today"


@pytest.mark.asyncio
async def test_voice_service_raises_when_no_tracks(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_analyze(**_: Any) -> dict[str, Any]:
        return {
            "transcript": "",
            "mood": {
                "valence": 0.0,
                "arousal": 0.0,
                "label": "Neutral",
                "confidence": 0.4,
                "emotion_scores": {"neutral": 0.4},
            },
            "search_query": "chill indie songs",
            "arc_label": "steady",
        }

    async def fake_search(*_: Any, **__: Any) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr(ai_engine_client, "analyze_voice", fake_analyze)
    monkeypatch.setattr(youtube_service, "search_tracks", fake_search)

    with pytest.raises(NotFoundError):
        await VoiceService().analyze(
            cast(AsyncSession, object()),
            user_id=USER_ID,
            session_id=None,
            audio=b"audio",
            filename="note.webm",
            content_type="audio/webm",
        )


@pytest.mark.asyncio
async def test_voice_service_rejects_oversized_audio() -> None:
    with pytest.raises(VoiceInputError):
        await VoiceService().analyze(
            cast(AsyncSession, object()),
            user_id=USER_ID,
            session_id=None,
            audio=b"x" * (10 * 1024 * 1024 + 1),
            filename="note.webm",
            content_type="audio/webm",
        )


def test_label_for_scores() -> None:
    from app.services.mood_service import label_for_scores

    assert label_for_scores({"sadness": 0.8, "neutral": 0.2}) == "Sadness"
    assert label_for_scores({}) == "Neutral"
