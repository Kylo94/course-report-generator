"""教师相关 Pydantic schemas。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TeacherBase(BaseModel):
    """教师基础字段。"""
    name: str = Field(..., min_length=1, max_length=64, description="教师姓名")


class TeacherCreate(TeacherBase):
    """创建教师请求。"""


class TeacherUpdate(BaseModel):
    """更新教师请求。"""
    name: str | None = Field(None, min_length=1, max_length=64)


class TeacherRead(TeacherBase):
    """教师详情响应。"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class TeacherList(BaseModel):
    """教师列表响应。"""
    items: list[TeacherRead]
    total: int
