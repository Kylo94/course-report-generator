"""维度服务单元测试：种子幂等、重名、软删、最后一条保护。"""
from __future__ import annotations

import pytest

from backend.services import dimensions as dim_svc
from backend.services.dimensions import (
    DimensionNameConflict,
    LastActiveDimensionError,
)
from backend.schemas.dimension import DimensionCreate, DimensionUpdate

pytestmark = pytest.mark.asyncio


class TestDimensions:
    async def test_seed_idempotent(self, db_session):
        await dim_svc.ensure_default_dimensions(db_session)
        first = await dim_svc.list_dimensions(db_session)
        assert len(first) == 5
        assert [d.name for d in first] == [
            "课堂专注力", "动手能力", "知识点掌握", "调试能力", "协作表达"
        ]
        # 再次种入不应重复
        await dim_svc.ensure_default_dimensions(db_session)
        again = await dim_svc.list_dimensions(db_session)
        assert len(again) == 5

    async def test_create_duplicate_name(self, db_session):
        await dim_svc.ensure_default_dimensions(db_session)
        with pytest.raises(DimensionNameConflict):
            await dim_svc.create_dimension(db_session, DimensionCreate(name="动手能力"))

    async def test_create_and_sort(self, db_session):
        await dim_svc.ensure_default_dimensions(db_session)
        d = await dim_svc.create_dimension(db_session, DimensionCreate(name="创造力"))
        assert d.sort_order == 6
        assert d.is_default == 0
        items = await dim_svc.list_dimensions(db_session)
        assert len(items) == 6
        assert items[-1].name == "创造力"

    async def test_soft_delete_keeps_row(self, db_session):
        await dim_svc.ensure_default_dimensions(db_session)
        items = await dim_svc.list_dimensions(db_session)
        target = items[0]
        await dim_svc.delete_dimension(db_session, target.id)
        active = await dim_svc.list_dimensions(db_session)
        assert len(active) == 4
        assert target.id not in [d.id for d in active]
        # 软删行仍在库（含 is_active=0）
        all_items = await dim_svc.list_dimensions(db_session, include_inactive=True)
        assert len(all_items) == 5
        assert any(d.id == target.id and d.is_active == 0 for d in all_items)

    async def test_cannot_delete_last_active(self, db_session):
        d = await dim_svc.create_dimension(db_session, DimensionCreate(name="唯一维度"))
        with pytest.raises(LastActiveDimensionError):
            await dim_svc.delete_dimension(db_session, d.id)

    async def test_update_name(self, db_session):
        await dim_svc.ensure_default_dimensions(db_session)
        items = await dim_svc.list_dimensions(db_session)
        d = await dim_svc.update_dimension(
            db_session, items[0].id, DimensionUpdate(name="专注力")
        )
        assert d.name == "专注力"
