import uuid
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import UnauthorizedError
from app.core import security
from app.services.analytics_service import AnalyticsService
from app.services.mood_service import mood_service

USER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")


@pytest.mark.asyncio
async def test_secure_cookie_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_verify(token: str) -> dict[str, Any]:
        assert token == "secure-token"
        return {"user": {"id": str(USER_ID), "email": "v@example.com", "name": "V"}}

    monkeypatch.setattr(security, "_verify_session", fake_verify)

    user = await security.get_current_user(None, "secure-token")

    assert user.id == str(USER_ID)
    assert user.uuid_id == USER_ID


@pytest.mark.asyncio
async def test_missing_session_is_rejected() -> None:
    with pytest.raises(UnauthorizedError):
        await security.get_current_user(None, None)


@pytest.mark.asyncio
async def test_session_without_user_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_verify(_: str) -> dict[str, Any]:
        return {}

    monkeypatch.setattr(security, "_verify_session", fake_verify)

    with pytest.raises(UnauthorizedError):
        await security.get_current_user("token", None)


def _db_with_no_genres() -> Any:
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    db = MagicMock()
    db.execute = AsyncMock(return_value=result)
    return db


@pytest.mark.asyncio
async def test_overview_builds_mood_distribution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logs = [
        SimpleNamespace(emotion_vector={"joy": 0.9, "neutral": 0.1}, valence=0.7, arousal=0.5),
        SimpleNamespace(emotion_vector={"joy": 0.8}, valence=0.6, arousal=0.4),
        SimpleNamespace(emotion_vector={"sadness": 0.7}, valence=-0.5, arousal=-0.2),
    ]

    async def fake_history(*_: Any, **__: Any) -> list[Any]:
        return logs

    monkeypatch.setattr(mood_service, "history", fake_history)

    overview = await AnalyticsService().overview(cast(AsyncSession, _db_with_no_genres()), USER_ID)

    assert overview["mood_distribution"]["Joy"] == pytest.approx(0.667, abs=0.001)
    assert overview["mood_distribution"]["Sadness"] == pytest.approx(0.333, abs=0.001)
    assert overview["top_genres"] == {}


@pytest.mark.asyncio
async def test_activity_normalizes_to_peak(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import datetime, timezone

    logs = [
        SimpleNamespace(
            created_at=datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
            emotion_vector={},
            valence=0.0,
            arousal=0.0,
        ),
        SimpleNamespace(
            created_at=datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc),
            emotion_vector={},
            valence=0.0,
            arousal=0.0,
        ),
        SimpleNamespace(
            created_at=datetime(2026, 12, 1, 10, 30, tzinfo=timezone.utc),
            emotion_vector={},
            valence=0.0,
            arousal=0.0,
        ),
    ]

    async def fake_history(*_: Any, **__: Any) -> list[Any]:
        return logs

    monkeypatch.setattr(mood_service, "history", fake_history)

    matrix = await AnalyticsService().activity(cast(AsyncSession, _db_with_no_genres()), USER_ID)

    assert len(matrix) == 7
    assert all(len(row) == 24 for row in matrix)
    assert matrix[1][9] == 1.0  # 2026-12-01 is a Tuesday
    assert matrix[1][10] == 0.5
    assert sum(sum(row) for row in matrix) == 1.5
