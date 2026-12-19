"""班级业务逻辑层。"""
from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import Class
from backend.schemas.klass import ClassCreate, ClassUpdate, validate_binding_pair
from backend.utils.logger import get_logger

log = get_logger(__name__)


class ClassNotFoundError(Exception):
    """班级不存在。"""

    def __init__(self, class_id: int):
        self.class_id = class_id
        super().__init__(f"班级不存在: id={class_id}")


async def create_class(session: AsyncSession, data: ClassCreate) -> Class:
    """创建班级。"""
    klass = Class(**data.model_dump())
    session.add(klass)
    await session.commit()
    await session.refresh(klass)
    log.info("班级已创建: id=%s name=%s", klass.id, klass.name)
    return klass


async def get_class(session: AsyncSession, class_id: int) -> Class:
    """获取单个班级。"""
    klass = await session.get(Class, class_id)
    if klass is None:
        raise ClassNotFoundError(class_id)
    return klass


async def list_classes(
    session: AsyncSession, teacher_id: int | None = None
) -> tuple[Sequence[Class], int]:
    """获取班级列表（按 sort_order ASC, id ASC 排序）。

    teacher_id 传入时按归属教师过滤；不传返回全部（旧行为不变）。
    """
    stmt = select(Class).order_by(Class.sort_order.asc(), Class.id.asc())
    count_stmt = select(func.count()).select_from(Class)
    if teacher_id is not None:
        stmt = stmt.where(Class.teacher_id == teacher_id)
        count_stmt = count_stmt.where(Class.teacher_id == teacher_id)
    items = (await session.execute(stmt)).scalars().all()
    total = (await session.execute(count_stmt)).scalar_one()
    return items, total


async def update_class(
    session: AsyncSession, class_id: int, data: ClassUpdate
) -> Class:
    """更新班级。"""
    klass = await get_class(session, class_id)
    update_data = data.model_dump(exclude_unset=True)
    # 局部更新时按合并后的值校验，允许只改分支或只清空绑定
    validate_binding_pair(
        update_data.get("repo_path", klass.repo_path),
        update_data.get("branch", klass.branch),
    )
    for key, value in update_data.items():
        setattr(klass, key, value)
    await session.commit()
    await session.refresh(klass)
    log.info("班级已更新: id=%s", class_id)
    return klass


async def delete_class(session: AsyncSession, class_id: int) -> None:
    """删除班级（显式清理 student_classes 关联）。

    SQLite 外键默认关闭，级联不生效，故手动删除关联行（保留学生本体）。
    学生主班 students.class_id 的置空沿用既有行为。
    """
    from sqlalchemy import delete as sa_delete
    from backend.models.student_class import StudentClass

    klass = await get_class(session, class_id)
    await session.execute(
        sa_delete(StudentClass).where(StudentClass.class_id == class_id)
    )
    await session.delete(klass)
    await session.commit()
    log.info("班级已删除: id=%s", class_id)


async def reorder_classes(session: AsyncSession, orders: list[dict]) -> None:
    """批量更新班级排序。orders: [{"id": 1, "sort_order": 0}, ...]"""
    for item in orders:
        klass = await session.get(Class, item["id"])
        if klass:
            klass.sort_order = item["sort_order"]
    await session.commit()
    log.info("班级排序已更新: %d 条", len(orders))
