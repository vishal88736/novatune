import uuid
from typing import Any

import httpx
from fastapi import Cookie, Depends

from app.core.config import settings
from app.core.exceptions import UnauthorizedError


class CurrentUser:
    """
    The authenticated caller.

    `id` is the raw Better Auth user id and is JSON-safe — it is what gets
    forwarded to ai-engine as an opaque `user_id`. `uuid_id` is the same value
    parsed into a UUID, which is what the domain tables key on (see
    `db/models/user.py`). Better Auth is configured to generate UUID ids so
    the two always agree.
    """

    def __init__(self, id: str, email: str, name: str | None = None):
        self.id = id
        self.email = email
        self.name = name

    @property
    def uuid_id(self) -> uuid.UUID:
        return uuid.UUID(self.id)


async def _verify_session(token: str) -> dict[str, Any] | None:
    """Asks Better Auth who owns this session token."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"{settings.better_auth_base_url}/api/auth/get-session",
                cookies={"better-auth.session_token": token},
            )
    except httpx.HTTPError as exc:
        raise UnauthorizedError("Couldn't verify your session.") from exc

    if resp.status_code != 200:
        return None

    try:
        payload = resp.json()
    except ValueError as exc:
        raise UnauthorizedError("Couldn't verify your session.") from exc

    return payload if isinstance(payload, dict) else None


async def get_current_user(
    better_auth_session_token: str | None = Cookie(
        default=None, alias="better-auth.session_token"
    ),
    secure_session_token: str | None = Cookie(
        default=None, alias="__Secure-better-auth.session_token"
    ),
) -> CurrentUser:
    """
    Verifies the Better Auth session cookie issued by website/frontend by
    calling its session-verification endpoint. website/backend never issues
    or stores sessions itself — Better Auth (Next.js side) remains the
    single source of truth for authentication state.

    Both the plain and `__Secure-` cookie names are accepted because Better
    Auth switches to the prefixed name when the app is served over HTTPS.
    """
    token = better_auth_session_token or secure_session_token
    if not token:
        raise UnauthorizedError()

    payload = await _verify_session(token)
    if not payload:
        raise UnauthorizedError()

    user = payload.get("user")
    if not isinstance(user, dict) or not user.get("id"):
        raise UnauthorizedError()

    return CurrentUser(
        id=str(user["id"]),
        email=str(user.get("email") or ""),
        name=user.get("name"),
    )


CurrentUserDep = Depends(get_current_user)
