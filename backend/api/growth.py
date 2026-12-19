"""成长档案 API 路由。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import get_session
from backend.schemas.growth import GrowthRead
from backend.services import growth as growth_svc
from backend.services.growth import StudentNotFoundError

router = APIRouter(tags=["growth"])


@router.get(
    "/api/students/{student_id}/growth",
    response_model=GrowthRead,
    summary="学生成长档案（五维曲线/知识点/课评）",
)
async def get_growth(
    student_id: int,
    session: AsyncSession = Depends(get_session),
) -> GrowthRead:
    try:
        return GrowthRead.model_validate(
            await growth_svc.build_growth(session, student_id)
        )
    except StudentNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
