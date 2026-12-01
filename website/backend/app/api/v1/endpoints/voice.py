from fastapi import APIRouter, File, Form, UploadFile

from app.api.v1.deps import CurrentDomainUserDep, DbDep
from app.schemas.voice import VoiceAnalysisResponse
from app.services.voice_service import MAX_AUDIO_BYTES, voice_service

router = APIRouter()


@router.post("/analyze", response_model=VoiceAnalysisResponse)
async def analyze_voice(
    domain_user: CurrentDomainUserDep,
    db: DbDep,
    file: UploadFile = File(...),
    session_id: str | None = Form(default=None),
) -> VoiceAnalysisResponse:
    """
    Voice-first mood check-in.

    Transcribes the note and reads its tone in ai-engine, searches YouTube for
    a mood-matched set, persists the tracks, and returns a ready-to-play
    queue. The frontend only needs to send the recording and update its
    stores from the response.
    """
    audio = await file.read(MAX_AUDIO_BYTES + 1)
    return await voice_service.analyze(
        db,
        user_id=str(domain_user.id),
        session_id=session_id,
        audio=audio,
        filename=file.filename,
        content_type=file.content_type,
    )
