from fastapi import APIRouter

from app.api.v1.deps import CurrentDomainUserDep, DbDep
from app.schemas.user import UserProfileOut, UserProfileUpdate

router = APIRouter()


@router.post("/session/sync", response_model=UserProfileOut)
async def sync_session(domain_user: CurrentDomainUserDep) -> UserProfileOut:
    """
    Bridges the Better Auth session into the product's domain user profile.

    Better Auth owns credentials; website/backend owns the `users` profile
    row. This endpoint makes sure the two agree, and is safe to call on
    every sign-in — it provisions the row the first time and is a no-op
    afterwards.
    """
    return UserProfileOut.model_validate(domain_user)


@router.patch("/profile", response_model=UserProfileOut)
async def update_profile(
    payload: UserProfileUpdate, domain_user: CurrentDomainUserDep, db: DbDep
) -> UserProfileOut:
    if payload.display_name is not None:
        name = payload.display_name.strip()
        if not name:
            from app.core.exceptions import ValidationError

            raise ValidationError("Display name can't be empty.")
        domain_user.display_name = name[:120]
    await db.commit()
    await db.refresh(domain_user)
    return UserProfileOut.model_validate(domain_user)
