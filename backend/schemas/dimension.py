"""五维评价维度 Pydantic schemas。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DimensionBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=32, description="维度名称")


class DimensionCreate(DimensionBase):
    """创建维度。"""
    sort_order: int | None = Field(None, ge=0, description="排序（缺省自动排末尾）")


class DimensionUpdate(BaseModel):
    """更新维度（部分字段）。"""
    name: str | None = Field(None, min_length=1, max_length=32)
    sort_order: int | None = Field(None, ge=0)


class DimensionRead(DimensionBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sort_order: int
    is_default: int
    is_active: int
    created_at: datetime


class DimensionList(BaseModel):
    items: list[DimensionRead]
    total: int
