import uuid
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PlaylistUploadError
from app.db.models.playlist import PlaylistSource, PlaylistStatus
from app.services.playlist_ingestion_service import (
    PlaylistIngestionService,
    parse_csv,
    parse_spotify_export,
)
from app.workers import tasks_playlist

USER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")


def test_parse_csv_accepts_common_headers() -> None:
    rows = parse_csv(b"Track Name,Artist Name\nUndertow,Field Runner\nGolden Hour,Kacey Musgraves\n")

    assert rows == [
        {"title": "Undertow", "artist": "Field Runner"},
        {"title": "Golden Hour", "artist": "Kacey Musgraves"},
    ]


def test_parse_csv_ignores_blank_titles_and_caps_rows() -> None:
    body = "title,artist\n, nobody\nSong One,Artist\nSong Two,Artist\n"
    assert parse_csv(body.encode()) == [
        {"title": "Song One", "artist": "Artist"},
        {"title": "Song Two", "artist": "Artist"},
    ]


def test_parse_csv_without_title_column_returns_empty() -> None:
    assert parse_csv(b"foo,bar\n1,2\n") == []


def test_parse_spotify_export() -> None:
    payload = (
        b'{"tracks": [{"track": {"name": "Undertow", '
        b'"artists": [{"name": "Field Runner"}]}}]}'
    )
    assert parse_spotify_export(payload) == [
        {"title": "Undertow", "artist": "Field Runner"}
    ]


def test_parse_spotify_export_rejects_invalid_json() -> None:
    assert parse_spotify_export(b"not json") == []


def _db() -> Any:
    db = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.rollback = AsyncMock()
    return db


@pytest.mark.asyncio
async def test_ingest_queues_parsed_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_delay(playlist_id: str, rows: list[dict[str, str]]) -> None:
        captured["playlist_id"] = playlist_id
        captured["rows"] = rows

    monkeypatch.setattr(
        tasks_playlist, "analyze_playlist", SimpleNamespace(delay=fake_delay)
    )

    playlist = await PlaylistIngestionService().ingest(
        cast(AsyncSession, _db()),
        USER_ID,
        b"title,artist\nUndertow,Field Runner\n",
    )

    assert playlist.status == PlaylistStatus.processing
    assert captured["rows"] == [{"title": "Undertow", "artist": "Field Runner"}]


@pytest.mark.asyncio
async def test_ingest_rejects_file_without_tracks() -> None:
    with pytest.raises(PlaylistUploadError):
        await PlaylistIngestionService().ingest(
            cast(AsyncSession, _db()),
            USER_ID,
            b"foo,bar\n1,2\n",
        )


@pytest.mark.asyncio
async def test_ingest_uses_spotify_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_delay(_: str, rows: list[dict[str, str]]) -> None:
        captured["rows"] = rows

    monkeypatch.setattr(
        tasks_playlist, "analyze_playlist", SimpleNamespace(delay=fake_delay)
    )

    playlist = await PlaylistIngestionService().ingest(
        cast(AsyncSession, _db()),
        USER_ID,
        b'[{"name": "Undertow", "artists": "Field Runner"}]',
        PlaylistSource.spotify_export,
    )

    assert playlist.status == PlaylistStatus.processing
    assert captured["rows"] == [{"title": "Undertow", "artist": "Field Runner"}]
    assert playlist.source == PlaylistSource.spotify_export
