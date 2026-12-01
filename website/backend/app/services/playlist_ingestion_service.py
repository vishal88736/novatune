"""
Parses uploaded playlist files (CSV / Spotify export JSON) into normalized
track rows, persists a Playlist, and hands the rows to the Celery task that
resolves them against YouTube and triggers embedding.

Parsing is deliberately separate from resolution: it is cheap, synchronous,
and unit-testable, while resolution needs network calls and runs in a worker.
"""

import csv
import io
import json
import logging
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PlaylistUploadError
from app.db.models.playlist import Playlist, PlaylistSource, PlaylistStatus

logger = logging.getLogger(__name__)

MAX_TRACKS = 100

_TITLE_KEYS = ("title", "track", "name", "song", "track_name")
_ARTIST_KEYS = ("artist", "artists", "artist_name", "artist_names", "channel")


def _first(row: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = row.get(key)
        if isinstance(value, list):
            parts: list[str] = []
            for part in value:
                if isinstance(part, dict):
                    part = part.get("name") or part.get("artist") or ""
                if part:
                    parts.append(str(part))
            value = ", ".join(parts)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def parse_csv(raw_bytes: bytes) -> list[dict[str, str]]:
    """Reads title/artist pairs from a CSV export with common header names."""
    text = raw_bytes.decode("utf-8-sig", errors="ignore")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return []

    normalized = {
        name.strip().lower().replace(" ", "_"): name
        for name in reader.fieldnames
        if name
    }
    title_key = next((normalized[k] for k in _TITLE_KEYS if k in normalized), None)
    artist_key = next((normalized[k] for k in _ARTIST_KEYS if k in normalized), None)
    if not title_key:
        return []

    rows: list[dict[str, str]] = []
    for record in reader:
        title = _first(record, (title_key,))
        artist = _first(record, (artist_key,)) if artist_key else ""
        if title:
            rows.append({"title": title, "artist": artist})
        if len(rows) >= MAX_TRACKS:
            break
    return rows


def parse_spotify_export(raw_bytes: bytes) -> list[dict[str, str]]:
    """Reads Spotify's 'Export to JSON' / account-data track list shape."""
    try:
        payload = json.loads(raw_bytes.decode("utf-8-sig", errors="ignore"))
    except (ValueError, UnicodeDecodeError):
        return []

    if isinstance(payload, dict):
        candidates = payload.get("tracks") or payload.get("items") or []
    elif isinstance(payload, list):
        candidates = payload
    else:
        return []

    rows: list[dict[str, str]] = []
    for item in candidates:
        if not isinstance(item, dict):
            continue
        # Spotify nests the song under `track` in some exports.
        nested = item.get("track")
        track: dict[str, Any] = nested if isinstance(nested, dict) else item
        title = _first(track, _TITLE_KEYS)
        artist = _first(track, _ARTIST_KEYS)
        if title:
            rows.append({"title": title, "artist": artist})
        if len(rows) >= MAX_TRACKS:
            break
    return rows


class PlaylistIngestionService:
    async def ingest(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        raw_bytes: bytes,
        source: PlaylistSource = PlaylistSource.upload_csv,
    ) -> Playlist:
        if source is PlaylistSource.spotify_export:
            rows = parse_spotify_export(raw_bytes)
        else:
            rows = parse_csv(raw_bytes)

        if not rows:
            raise PlaylistUploadError(
                "We couldn't find any tracks in that file. Expected title/artist columns."
            )

        playlist = Playlist(user_id=user_id, source=source, status=PlaylistStatus.pending)
        db.add(playlist)
        await db.flush()

        # Enqueue only after the row list is valid. A broker outage must not
        # lose the uploaded playlist; leaving it `pending` makes that
        # recoverable.
        try:
            from app.workers.tasks_playlist import analyze_playlist

            analyze_playlist.delay(str(playlist.id), rows)
            playlist.status = PlaylistStatus.processing
        except Exception:  # noqa: BLE001 - upload should still succeed
            logger.exception("Could not enqueue playlist analysis for %s", playlist.id)

        await db.commit()
        await db.refresh(playlist)
        return playlist


playlist_ingestion_service = PlaylistIngestionService()
