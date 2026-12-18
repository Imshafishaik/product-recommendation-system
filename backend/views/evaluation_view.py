from typing import Any
from fastapi import APIRouter, Depends, Query
from controllers.auth_controller import current_user
from services.evaluator import evaluate_recommendation_model

router = APIRouter(prefix="/api/v1", tags=["Model Evaluation"])


@router.get("/model/evaluation")
def get_model_evaluation(
    k: int = Query(default=5, ge=1, le=20),
    train_ratio: float = Query(default=0.8, ge=0.5, le=0.95),
    exclude_seen: bool = Query(default=True),
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    return evaluate_recommendation_model(
        k=k,
        train_ratio=train_ratio,
        exclude_seen=exclude_seen,
    )
