"""五维评价维度 API 路由。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import get_session
from backend.schemas.dimension import (
    DimensionCreate,
    DimensionList,
    DimensionRead,
    DimensionUpdate,
)
from backend.services import dimensions as dim_svc
from backend.services.dimensions import (
    DimensionNameConflict,
    DimensionNotFoundError,
    LastActiveDimensionError,
)

router = APIRouter(prefix="/api/dimensions", tags=["dimensions"])


@router.get("", response_model=DimensionList, summary="维度列表（首次自动种入默认五项）")
async def list_dimensions(
    include_inactive: bool = False,
    session: AsyncSession = Depends(get_session),
) -> DimensionList:
    items = await dim_svc.list_dimensions(session, include_inactive=include_inactive)
    return DimensionList(
        items=[DimensionRead.model_validate(d) for d in items], total=len(items)
    )


@router.post(
    "",
    response_model=DimensionRead,
    status_code=status.HTTP_201_CREATED,
    summary="新增维度",
)
async def create_dimension(
    data: DimensionCreate, session: AsyncSession = Depends(get_session)
) -> DimensionRead:
    try:
        d = await dim_svc.create_dimension(session, data)
    except DimensionNameConflict as e:
        raise HTTPException(status_code=400, detail=str(e))
    return DimensionRead.model_validate(d)


@router.patch("/{dimension_id}", response_model=DimensionRead, summary="更新维度")
async def update_dimension(
    dimension_id: int,
    data: DimensionUpdate,
    session: AsyncSession = Depends(get_session),
) -> DimensionRead:
    try:
        d = await dim_svc.update_dimension(session, dimension_id, data)
    except DimensionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except DimensionNameConflict as e:
        raise HTTPException(status_code=400, detail=str(e))
    return DimensionRead.model_validate(d)


@router.delete(
    "/{dimension_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除维度（软删，保留历史分数）",
)
async def delete_dimension(
    dimension_id: int, session: AsyncSession = Depends(get_session)
) -> None:
    try:
        await dim_svc.delete_dimension(session, dimension_id)
    except DimensionNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except LastActiveDimensionError as e:
        raise HTTPException(status_code=400, detail=str(e))
