"""教师业务逻辑层。"""
from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import Teacher
from backend.schemas.teacher import TeacherCreate, TeacherUpdate
from backend.utils.logger import get_logger

log = get_logger(__name__)


class TeacherNotFoundError(Exception):
    """教师不存在。"""

    def __init__(self, teacher_id: int):
        self.teacher_id = teacher_id
        super().__init__(f"教师不存在: id={teacher_id}")


async def create_teacher(session: AsyncSession, data: TeacherCreate) -> Teacher:
    """创建教师。"""
    teacher = Teacher(**data.model_dump())
    session.add(teacher)
    await session.commit()
    await session.refresh(teacher)
    log.info("教师已创建: id=%s name=%s", teacher.id, teacher.name)
    return teacher


async def get_teacher(session: AsyncSession, teacher_id: int) -> Teacher:
    """获取单个教师。"""
    teacher = await session.get(Teacher, teacher_id)
    if teacher is None:
        raise TeacherNotFoundError(teacher_id)
    return teacher


async def list_teachers(session: AsyncSession) -> tuple[Sequence[Teacher], int]:
    """教师列表（按姓名排序）。"""
    items = (await session.execute(select(Teacher).order_by(Teacher.name.asc()))).scalars().all()
    total = (await session.execute(select(func.count()).select_from(Teacher))).scalar_one()
    return items, total


async def update_teacher(
    session: AsyncSession, teacher_id: int, data: TeacherUpdate
) -> Teacher:
    """更新教师。"""
    teacher = await get_teacher(session, teacher_id)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(teacher, key, value)
    await session.commit()
    await session.refresh(teacher)
    log.info("教师已更新: id=%s", teacher_id)
    return teacher


async def delete_teacher(session: AsyncSession, teacher_id: int) -> None:
    """删除教师：其班级 teacher_id 置 NULL（不删班级）。"""
    from sqlalchemy import update as sa_update

    from backend.models import Class

    teacher = await get_teacher(session, teacher_id)
    await session.execute(
        sa_update(Class).where(Class.teacher_id == teacher_id).values(teacher_id=None)
    )
    await session.delete(teacher)
    await session.commit()
    log.info("教师已删除: id=%s，名下班级已置为未分配", teacher_id)
