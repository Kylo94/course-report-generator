"""五维评价维度业务逻辑层。"""
from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import Dimension
from backend.schemas.dimension import DimensionCreate, DimensionUpdate
from backend.utils.logger import get_logger

log = get_logger(__name__)

DEFAULT_DIMENSIONS = [
    ("课堂专注力", 1),
    ("动手能力", 2),
    ("知识点掌握", 3),
    ("调试能力", 4),
    ("协作表达", 5),
]


class DimensionNotFoundError(Exception):
    def __init__(self, dimension_id: int):
        self.dimension_id = dimension_id
        super().__init__(f"维度不存在: id={dimension_id}")


class DimensionNameConflict(Exception):
    def __init__(self, name: str):
        self.name = name
        super().__init__(f"维度名称已存在: {name}")


class LastActiveDimensionError(Exception):
    """不能删除最后一个启用的维度。"""


async def ensure_default_dimensions(session: AsyncSession) -> None:
    """幂等：库中无任何维度时种入默认五项。"""
    total = (await session.execute(select(func.count()).select_from(Dimension))).scalar_one()
    if total > 0:
        return
    for name, order in DEFAULT_DIMENSIONS:
        session.add(
            Dimension(name=name, sort_order=order, is_default=1, is_active=1)
        )
    await session.commit()
    log.info("已种入 %d 个默认维度", len(DEFAULT_DIMENSIONS))


async def list_dimensions(
    session: AsyncSession, *, include_inactive: bool = False
) -> Sequence[Dimension]:
    """维度列表：默认仅启用项，按 sort_order、id 排序。"""
    await ensure_default_dimensions(session)
    stmt = select(Dimension)
    if not include_inactive:
        stmt = stmt.where(Dimension.is_active == 1)
    stmt = stmt.order_by(Dimension.sort_order.asc(), Dimension.id.asc())
    return (await session.execute(stmt)).scalars().all()


async def get_dimension(session: AsyncSession, dimension_id: int) -> Dimension:
    d = await session.get(Dimension, dimension_id)
    if d is None:
        raise DimensionNotFoundError(dimension_id)
    return d


async def create_dimension(session: AsyncSession, data: DimensionCreate) -> Dimension:
    exists = await session.scalar(select(Dimension).where(Dimension.name == data.name))
    if exists is not None:
        raise DimensionNameConflict(data.name)
    sort_order = data.sort_order
    if sort_order is None:
        max_order = await session.scalar(select(func.max(Dimension.sort_order))) or 0
        sort_order = max_order + 1
    d = Dimension(
        name=data.name, sort_order=sort_order, is_default=0, is_active=1
    )
    session.add(d)
    await session.commit()
    await session.refresh(d)
    log.info("维度已创建: id=%s name=%s", d.id, d.name)
    return d


async def update_dimension(
    session: AsyncSession, dimension_id: int, data: DimensionUpdate
) -> Dimension:
    d = await get_dimension(session, dimension_id)
    payload = data.model_dump(exclude_unset=True)
    if "name" in payload and payload["name"] != d.name:
        exists = await session.scalar(
            select(Dimension).where(Dimension.name == payload["name"])
        )
        if exists is not None:
            raise DimensionNameConflict(payload["name"])
    for key, value in payload.items():
        setattr(d, key, value)
    await session.commit()
    await session.refresh(d)
    log.info("维度已更新: id=%s", dimension_id)
    return d


async def delete_dimension(session: AsyncSession, dimension_id: int) -> None:
    """软删：is_active=0；不允许删除最后一个启用维度。"""
    d = await get_dimension(session, dimension_id)
    if d.is_active == 1:
        active_count = (
            await session.execute(
                select(func.count())
                .select_from(Dimension)
                .where(Dimension.is_active == 1)
            )
        ).scalar_one()
        if active_count <= 1:
            raise LastActiveDimensionError("不能删除最后一个启用的维度")
    d.is_active = 0
    await session.commit()
    log.info("维度已软删: id=%s", dimension_id)
