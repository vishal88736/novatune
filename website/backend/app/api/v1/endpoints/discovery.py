from fastapi import APIRouter, Query

from app.api.v1.deps import CurrentDomainUserDep, DbDep
from app.schemas.recommendation import RecommendationBatch
from app.services.recommendation_service import recommendation_service

router = APIRouter()


@router.get("/hidden-gems", response_model=RecommendationBatch)
async def hidden_gems(domain_user: CurrentDomainUserDep, db: DbDep) -> RecommendationBatch:
    return await recommendation_service.generate(
        db, domain_user.id, mode="hidden_gems"
    )


@router.get("/trending", response_model=RecommendationBatch)
async def trending(
    domain_user: CurrentDomainUserDep,
    db: DbDep,
    mood: str | None = Query(default=None, max_length=50),
) -> RecommendationBatch:
    return await recommendation_service.generate(
        db, domain_user.id, mode="trending", mood_filter=mood
    )
