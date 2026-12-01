from fastapi import APIRouter, Query

from app.api.v1.deps import CurrentDomainUserDep, DbDep
from app.schemas.recommendation import RecommendationBatch, RecommendationFeedback
from app.services.ai_engine_client import ai_engine_client
from app.services.recommendation_service import recommendation_service

router = APIRouter()


@router.get("", response_model=RecommendationBatch)
async def get_recommendations(
    domain_user: CurrentDomainUserDep,
    db: DbDep,
    mood: str | None = Query(default=None, max_length=50),
) -> RecommendationBatch:
    """
    Builds a mood-and-taste-aware batch from the real track catalog.

    Candidate generation happens here (the backend owns the YouTube key and
    the `tracks` table); the Recommendation Agent ranks and explains them.
    """
    return await recommendation_service.generate(
        db, domain_user.id, mood_filter=mood
    )


@router.post("/feedback", status_code=204)
async def submit_feedback(payload: RecommendationFeedback, domain_user: CurrentDomainUserDep) -> None:
    """Feeds like/dislike/skip signals back into the Recommendation + Taste Profiling agents."""
    await ai_engine_client.invoke_agent(
        "recommendation_agent",
        {"user_id": str(domain_user.id), "feedback": payload.model_dump()},
    )
