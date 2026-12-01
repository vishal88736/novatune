import uuid
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ai_engine_client import ai_engine_client
from app.services.mood_queries import arc_for, search_query_for
from app.services.mood_service import mood_service
from app.services.recommendation_service import RecommendationService
from app.services.track_service import track_service
from app.services.youtube_service import youtube_service

USER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")


def _track(title: str, video_id: str) -> Any:
    return SimpleNamespace(
        id=uuid.uuid4(),
        youtube_video_id=video_id,
        title=title,
        artist="Artist",
        duration_seconds=200,
        thumbnail_url=f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        popularity_score=0.1,
    )


def _db() -> Any:
    db = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    return db


def test_search_query_and_arc_mapping() -> None:
    assert search_query_for("Sadness") == "melancholic indie folk"
    assert search_query_for("unknown") == "unknown songs"
    assert arc_for(0.0, -0.5) == "wind_down"
    assert arc_for(0.0, 0.6) == "build"
    assert arc_for(0.0, 0.0) == "steady"


@pytest.mark.asyncio
async def test_generate_uses_real_candidates_and_agent_ranking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, second = _track("First", "aaa"), _track("Second", "bbb")

    async def fake_latest(*_: Any, **__: Any) -> Any:
        return SimpleNamespace(
            valence=-0.4,
            arousal=-0.2,
            emotion_vector={"sadness": 0.8, "neutral": 0.2},
        )

    async def fake_search(*_: Any, **__: Any) -> list[dict[str, Any]]:
        return []

    async def fake_saved(*_: Any, **__: Any) -> list[Any]:
        return [first, second]

    async def fake_invoke(*_: Any, **__: Any) -> dict[str, Any]:
        return {
            "tracks": [
                {
                    "id": str(second.id),
                    "reason_summary": "The better fit",
                },
                {
                    "id": str(first.id),
                    "reason_summary": "Also good",
                },
            ],
            "arc_label": "wind_down",
            "generated_for_mood": "Sadness",
        }

    monkeypatch.setattr(mood_service, "latest", fake_latest)
    monkeypatch.setattr(track_service, "by_mood", AsyncMock(return_value=[]))
    monkeypatch.setattr(youtube_service, "search_tracks", fake_search)
    monkeypatch.setattr(track_service, "upsert_youtube_tracks", fake_saved)
    monkeypatch.setattr(ai_engine_client, "invoke_agent", fake_invoke)

    result = await RecommendationService().generate(cast(AsyncSession, _db()), USER_ID)

    assert [track.title for track in result.tracks] == ["Second", "First"]
    assert result.tracks[0].reason_summary == "The better fit"
    assert result.generated_for_mood == "Sadness"
    assert result.arc_label == "wind_down"


@pytest.mark.asyncio
async def test_generate_falls_back_when_ranking_is_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    track = _track("Only", "aaa")

    async def fake_latest(*_: Any, **__: Any) -> Any:
        return SimpleNamespace(
            valence=0.5,
            arousal=0.4,
            emotion_vector={"joy": 0.9},
        )

    async def fake_invoke(*_: Any, **__: Any) -> dict[str, Any]:
        raise RuntimeError("ai-engine is down")

    monkeypatch.setattr(mood_service, "latest", fake_latest)
    monkeypatch.setattr(track_service, "by_mood", AsyncMock(return_value=[track]))
    monkeypatch.setattr(ai_engine_client, "invoke_agent", fake_invoke)

    result = await RecommendationService().generate(cast(AsyncSession, _db()), USER_ID)

    assert len(result.tracks) == 1
    assert result.tracks[0].id == track.id
    assert "joy" in (result.tracks[0].reason_summary or "").lower()
    assert result.arc_label == "build"


@pytest.mark.asyncio
async def test_hidden_gems_search_is_marked_as_hidden_gem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    async def fake_latest(*_: Any, **__: Any) -> None:
        return None

    async def fake_hidden(*_: Any, **__: Any) -> list[Any]:
        return []

    async def fake_search(query: str, max_results: int = 10) -> list[dict[str, Any]]:
        captured["query"] = query
        return [
            {
                "youtube_video_id": "aaa",
                "title": "Gem",
                "artist": "Nobody",
                "duration_seconds": 180,
                "thumbnail_url": "https://i.ytimg.com/vi/aaa/hqdefault.jpg",
            }
        ]

    async def fake_upsert(*_: Any, **kwargs: Any) -> list[Any]:
        captured["upsert"] = kwargs
        return [_track("Gem", "aaa")]

    async def fake_invoke(*_: Any, **__: Any) -> dict[str, Any]:
        return {"tracks": []}

    monkeypatch.setattr(mood_service, "latest", fake_latest)
    monkeypatch.setattr(track_service, "hidden_gems", fake_hidden)
    monkeypatch.setattr(youtube_service, "search_tracks", fake_search)
    monkeypatch.setattr(track_service, "upsert_youtube_tracks", fake_upsert)
    monkeypatch.setattr(ai_engine_client, "invoke_agent", fake_invoke)

    result = await RecommendationService().generate(
        cast(AsyncSession, _db()), USER_ID, mode="hidden_gems"
    )

    assert captured["query"] == "underrated neutral songs"
    assert captured["upsert"]["is_hidden_gem"] is True
    assert result.arc_label == "discovery"
    assert len(result.tracks) == 1
