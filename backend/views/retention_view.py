from typing import Any
from fastapi import APIRouter, Depends, Query
from controllers.auth_controller import current_user
from services.retention import analyze_engagement_drops

router = APIRouter(prefix="/api/v1", tags=["Retention & Engagement"])


@router.get("/retention/alerts")
def get_retention_alerts(
    slowdown_ratio: float = Query(default=1.5, ge=1.1, le=10.0),
    min_silence_days: int = Query(default=14, ge=1, le=365),
    limit: int = Query(default=50, ge=1, le=200),
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    return analyze_engagement_drops(
        slowdown_ratio=slowdown_ratio,
        min_silence_days=min_silence_days,
        limit=limit,
    )
