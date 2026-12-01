from typing import Any

from fastapi import APIRouter

from app.api.v1.deps import CurrentDomainUserDep, DbDep
from app.schemas.analytics import AnalyticsOverview
from app.services.analytics_service import analytics_service

router = APIRouter()


@router.get("/overview", response_model=AnalyticsOverview)
async def overview(domain_user: CurrentDomainUserDep, db: DbDep) -> AnalyticsOverview:
    return AnalyticsOverview(
        **await analytics_service.overview(db, domain_user.id)
    )


@router.get("/mood-timeline")
async def mood_timeline(
    domain_user: CurrentDomainUserDep, db: DbDep
) -> list[dict[str, Any]]:
    return await analytics_service.mood_timeline(db, domain_user.id)


@router.get("/genre-radar")
async def genre_radar(
    domain_user: CurrentDomainUserDep, db: DbDep
) -> list[dict[str, Any]]:
    return await analytics_service.genre_radar(db, domain_user.id)


@router.get("/activity")
async def activity(
    domain_user: CurrentDomainUserDep, db: DbDep
) -> list[list[float]]:
    return await analytics_service.activity(db, domain_user.id)
