"""班级管理 API 路由。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import get_session
from backend.models import Class, Student
from backend.schemas.klass import (
    ClassCreate,
    ClassList,
    ClassRead,
    ClassReorderRequest,
    ClassUpdate,
    WorkspaceSwitchRequest,
)
from backend.services import classes as class_svc
from backend.services.classes import ClassNotFoundError
from backend.services.git_binding import (
    GitBindingError,
    discover_repos,
    list_branches,
    switch_branch,
    workspace_status,
)

router = APIRouter(prefix="/api/classes", tags=["classes"])


@router.post(
    "",
    response_model=ClassRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建班级",
)
async def create_class(
    data: ClassCreate, session: AsyncSession = Depends(get_session)
) -> ClassRead:
    klass = await class_svc.create_class(session, data)
    return await _to_read(session, klass)


@router.get("", response_model=ClassList, summary="班级列表（可按教师过滤）")
async def list_classes(
    teacher_id: int | None = None,
    session: AsyncSession = Depends(get_session),
) -> ClassList:
    items, total = await class_svc.list_classes(session, teacher_id=teacher_id)
    reads = []
    for k in items:
        reads.append(await _to_read(session, k))
    return ClassList(items=reads, total=total)


@router.get("/repos", summary="发现可绑定的课程仓库及其分支")
async def list_repos() -> dict:
    """扫描配置的课程目录，返回 Git 仓库列表和各自分支。

    班级绑定的是「仓库 + 分支」，Python / C++ 项目里同名分支不会混淆。
    """
    items = discover_repos()
    return {"items": [repo.__dict__ for repo in items], "total": len(items)}


@router.get("/repo-branches", summary="列出指定仓库的分支")
async def list_repo_branches(path: str) -> dict:
    """给前端在选择仓库后刷新分支下拉框。"""
    try:
        return {"branches": list_branches(path)}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/workspace", summary="查看课程仓库当前检出的分支与未提交改动")
async def get_workspace_status(path: str) -> dict:
    """给工作台展示「绑定分支 vs 实际工作区分支」。"""
    try:
        return workspace_status(path).__dict__
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post("/workspace/switch", summary="切换课程仓库当前检出的分支")
async def switch_workspace(data: WorkspaceSwitchRequest) -> dict:
    """切换真实工作区分支，用于把注释写到绑定分支上。

    工作区有未提交改动、目标分支不存在时拒绝切换。
    """
    try:
        before = workspace_status(data.repo_path)
        after = switch_branch(data.repo_path, data.branch)
    except GitBindingError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {
        **after.__dict__,
        "previous_branch": before.current_branch,
        "switched": before.current_branch != after.current_branch,
    }


@router.get("/{class_id}", response_model=ClassRead, summary="班级详情")
async def get_class(
    class_id: int, session: AsyncSession = Depends(get_session)
) -> ClassRead:
    try:
        klass = await class_svc.get_class(session, class_id)
    except ClassNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return await _to_read(session, klass)


@router.patch(
    "/reorder",
    status_code=status.HTTP_200_OK,
    summary="批量重排班级顺序",
)
async def reorder_classes(
    data: ClassReorderRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """更新班级排序。请求体: {"orders": [{"id": 1, "sort_order": 0}, ...]}"""
    await class_svc.reorder_classes(session, [item.model_dump() for item in data.orders])
    return {"success": True, "updated": len(data.orders)}


@router.patch("/{class_id}", response_model=ClassRead, summary="更新班级")
async def update_class(
    class_id: int,
    data: ClassUpdate,
    session: AsyncSession = Depends(get_session),
) -> ClassRead:
    try:
        klass = await class_svc.update_class(session, class_id, data)
    except ClassNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return await _to_read(session, klass)


@router.delete(
    "/{class_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除班级",
)
async def delete_class(
    class_id: int, session: AsyncSession = Depends(get_session)
) -> None:
    try:
        await class_svc.delete_class(session, class_id)
    except ClassNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


async def _to_read(session: AsyncSession, klass: Class) -> ClassRead:
    """将 ORM 转为 Read schema 并附带学生人数。"""
    count_stmt = select(func.count()).select_from(Student).where(
        Student.class_id == klass.id
    )
    student_count = (await session.execute(count_stmt)).scalar_one()
    return ClassRead(
        id=klass.id,
        name=klass.name,
        sort_order=klass.sort_order,
        schedule_day=klass.schedule_day,
        schedule_time=klass.schedule_time,
        repo_path=klass.repo_path,
        branch=klass.branch,
        preset_template_id=klass.preset_template_id,
        teacher_id=klass.teacher_id,
        student_count=student_count,
        created_at=klass.created_at,
        updated_at=klass.updated_at,
    )
