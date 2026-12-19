"""五维评分 API 路由。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import get_session
from backend.schemas.score import ScoreSaved, ScoresRead, ScoreUpsertRequest
from backend.services import scores as score_svc
from backend.services.scores import BatchNotFoundError, ScoreValidationError

router = APIRouter(tags=["scores"])


@router.get(
    "/api/batch-reports/{batch_id}/scores",
    response_model=ScoresRead,
    summary="读取某次报告的五维评分",
)
async def get_scores(
    batch_id: int, session: AsyncSession = Depends(get_session)
) -> ScoresRead:
    return ScoresRead.model_validate(await score_svc.get_scores(session, batch_id))


@router.put(
    "/api/batch-reports/{batch_id}/scores",
    response_model=ScoreSaved,
    summary="写入/更新五维评分（幂等）",
)
async def put_scores(
    batch_id: int,
    data: ScoreUpsertRequest,
    session: AsyncSession = Depends(get_session),
) -> ScoreSaved:
    try:
        saved = await score_svc.upsert_scores(session, batch_id, data.scores)
    except BatchNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ScoreValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return ScoreSaved(saved=saved)
