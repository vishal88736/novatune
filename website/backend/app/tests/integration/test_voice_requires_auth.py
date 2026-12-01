import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_voice_analyze_requires_auth(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/voice/analyze",
        files={"file": ("note.webm", b"fake-audio", "audio/webm")},
    )
    assert resp.status_code == 401
