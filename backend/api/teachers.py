"""教师管理 API 路由。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import get_session
from backend.schemas.teacher import (
    TeacherCreate,
    TeacherList,
    TeacherRead,
    TeacherUpdate,
)
from backend.services import teachers as teacher_svc
from backend.services.teachers import TeacherNotFoundError

router = APIRouter(prefix="/api/teachers", tags=["teachers"])


@router.post(
    "",
    response_model=TeacherRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建教师",
)
async def create_teacher(
    data: TeacherCreate, session: AsyncSession = Depends(get_session)
) -> TeacherRead:
    teacher = await teacher_svc.create_teacher(session, data)
    return TeacherRead.model_validate(teacher)


@router.get("", response_model=TeacherList, summary="教师列表")
async def list_teachers(session: AsyncSession = Depends(get_session)) -> TeacherList:
    items, total = await teacher_svc.list_teachers(session)
    return TeacherList(
        items=[TeacherRead.model_validate(t) for t in items], total=total
    )


@router.get("/{teacher_id}", response_model=TeacherRead, summary="教师详情")
async def get_teacher(
    teacher_id: int, session: AsyncSession = Depends(get_session)
) -> TeacherRead:
    try:
        teacher = await teacher_svc.get_teacher(session, teacher_id)
    except TeacherNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return TeacherRead.model_validate(teacher)


@router.patch("/{teacher_id}", response_model=TeacherRead, summary="更新教师")
async def update_teacher(
    teacher_id: int,
    data: TeacherUpdate,
    session: AsyncSession = Depends(get_session),
) -> TeacherRead:
    try:
        teacher = await teacher_svc.update_teacher(session, teacher_id, data)
    except TeacherNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return TeacherRead.model_validate(teacher)


@router.delete(
    "/{teacher_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除教师（其班级置为未分配）",
)
async def delete_teacher(
    teacher_id: int, session: AsyncSession = Depends(get_session)
) -> None:
    try:
        await teacher_svc.delete_teacher(session, teacher_id)
    except TeacherNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
