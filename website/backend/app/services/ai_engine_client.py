"""
Typed HTTP client for website/backend -> ai-engine/service.

This is the ONLY way website/backend talks to the AI/agent layer. It never
imports Groq, Qdrant, or Sentence Transformer clients directly — those live
exclusively inside ai-engine, so the "brain" can be redeployed, rescaled, or
swapped independently of the product API.
"""

from collections.abc import AsyncGenerator
from typing import Any, cast

import httpx

from app.core.config import settings
from app.core.exceptions import AIEngineUnavailableError, VoiceInputError


class AIEngineClient:
    def __init__(self, base_url: str | None = None):
        self.base_url = base_url or settings.ai_engine_base_url

    async def invoke_agent(self, agent_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.post(f"{self.base_url}/agents/{agent_name}/invoke", json=payload)
                resp.raise_for_status()
                return cast(dict[str, Any], resp.json())
            except httpx.HTTPError as exc:
                raise AIEngineUnavailableError() from exc

    async def stream_conversation(
        self, session_id: str, user_id: str, message: str
    ) -> AsyncGenerator[bytes, None]:
        """
        Proxies the Conversation Agent's SSE stream.

        If ai-engine is unreachable the failure is turned into an SSE `error`
        event so the browser sees a closed, explained stream rather than a
        connection that hangs.
        """
        async with httpx.AsyncClient(timeout=None) as client:
            try:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/agents/conversation_agent/stream",
                    json={"session_id": session_id, "user_id": user_id, "message": message},
                ) as resp:
                    async for chunk in resp.aiter_bytes():
                        yield chunk
            except httpx.HTTPError as exc:
                raise AIEngineUnavailableError() from exc

    async def run_recommendation_pipeline(
        self, user_id: str, mood_vector: dict[str, Any]
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.post(
                    f"{self.base_url}/pipeline/recommendation/run",
                    json={"user_id": user_id, "mood_vector": mood_vector},
                )
                resp.raise_for_status()
                return cast(dict[str, Any], resp.json())
            except httpx.HTTPError as exc:
                raise AIEngineUnavailableError() from exc

    async def run_embedding_pipeline(self, tracks: list[dict[str, Any]]) -> dict[str, Any]:
        """Embeds catalog tracks into Qdrant so ANN search can find them later."""
        async with httpx.AsyncClient(timeout=120.0) as client:
            try:
                resp = await client.post(
                    f"{self.base_url}/pipeline/embedding/run",
                    json={"tracks": tracks},
                )
                resp.raise_for_status()
                return cast(dict[str, Any], resp.json())
            except httpx.HTTPError as exc:
                raise AIEngineUnavailableError() from exc

    async def analyze_voice(
        self,
        *,
        user_id: str,
        session_id: str | None,
        audio_bytes: bytes,
        filename: str | None,
        content_type: str | None,
    ) -> dict[str, Any]:
        """
        Sends the recording to ai-engine's Whisper + Mood Agent pipeline.

        The multipart upload is deliberate: base64/hex makes the payload
        larger, uses more memory, and buys nothing here.
        """
        data: dict[str, str] = {"user_id": user_id}
        if session_id:
            data["session_id"] = session_id

        async with httpx.AsyncClient(timeout=90.0) as client:
            try:
                resp = await client.post(
                    f"{self.base_url}/voice/analyze",
                    data=data,
                    files={
                        "file": (
                            filename or "voice.webm",
                            audio_bytes,
                            content_type or "application/octet-stream",
                        )
                    },
                )
            except httpx.HTTPError as exc:
                raise AIEngineUnavailableError() from exc

        if resp.is_error:
            detail = _error_detail(resp)
            if 400 <= resp.status_code < 500:
                raise VoiceInputError(detail)
            raise AIEngineUnavailableError(detail)

        return cast(dict[str, Any], resp.json())


def _error_detail(response: httpx.Response) -> str | None:
    try:
        payload = response.json()
    except ValueError:
        return None
    detail = payload.get("detail") if isinstance(payload, dict) else None
    return str(detail) if detail else None


ai_engine_client = AIEngineClient()
