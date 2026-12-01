from uuid import UUID

from fastapi import APIRouter, File, Form, UploadFile
from sqlalchemy import select

from app.api.v1.deps import CurrentDomainUserDep, DbDep
from app.core.exceptions import NotFoundError, PlaylistUploadError
from app.db.models.playlist import Playlist, PlaylistSource
from app.schemas.playlist import PlaylistStatusOut
from app.services.playlist_ingestion_service import playlist_ingestion_service

router = APIRouter()

MAX_PLAYLIST_BYTES = 2 * 1024 * 1024


@router.post("/upload", response_model=PlaylistStatusOut)
async def upload_playlist(
    domain_user: CurrentDomainUserDep,
    db: DbDep,
    file: UploadFile = File(...),
    source: PlaylistSource = Form(default=PlaylistSource.upload_csv),
) -> Playlist:
    """
    Accepts a CSV or Spotify JSON export, validates its shape, then queues
    YouTube resolution + embedding in the worker.
    """
    raw = await file.read(MAX_PLAYLIST_BYTES + 1)
    if not raw:
        raise PlaylistUploadError("That file was empty.")
    if len(raw) > MAX_PLAYLIST_BYTES:
        raise PlaylistUploadError("That playlist is too large. Keep files under 2 MB.")

    return await playlist_ingestion_service.ingest(db, domain_user.id, raw, source)


@router.get("", response_model=list[PlaylistStatusOut])
async def list_playlists(domain_user: CurrentDomainUserDep, db: DbDep) -> list[Playlist]:
    result = await db.execute(select(Playlist).where(Playlist.user_id == domain_user.id))
    return list(result.scalars().all())


@router.get("/{playlist_id}", response_model=PlaylistStatusOut)
async def get_playlist(
    playlist_id: UUID, domain_user: CurrentDomainUserDep, db: DbDep
) -> Playlist:
    result = await db.execute(
        select(Playlist).where(Playlist.id == playlist_id, Playlist.user_id == domain_user.id)
    )
    playlist = result.scalar_one_or_none()
    if not playlist:
        raise NotFoundError("Playlist not found.")
    return playlist


@router.delete("/{playlist_id}", status_code=204)
async def delete_playlist(
    playlist_id: UUID, domain_user: CurrentDomainUserDep, db: DbDep
) -> None:
    result = await db.execute(
        select(Playlist).where(Playlist.id == playlist_id, Playlist.user_id == domain_user.id)
    )
    playlist = result.scalar_one_or_none()
    if not playlist:
        raise NotFoundError("Playlist not found.")
    await db.delete(playlist)
    await db.commit()
