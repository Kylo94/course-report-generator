"""班级相关 Pydantic schemas。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


def validate_binding_pair(repo_path: str | None, branch: str | None) -> None:
    """仓库与分支必须成对出现（或同时为空）。"""
    if bool(repo_path) != bool(branch):
        raise ValueError("课程仓库和分支必须同时设置，或同时留空")


class ClassBase(BaseModel):
    """班级基础字段。"""
    name: str = Field(..., min_length=1, max_length=64, description="班级名")
    schedule_day: str | None = Field(None, max_length=16, description="上课日")
    schedule_time: str | None = Field(None, max_length=32, description="上课时间")
    repo_path: str | None = Field(None, max_length=512, description="课程 Git 仓库绝对路径")
    branch: str | None = Field(None, max_length=128, description="绑定的分支名")
    preset_template_id: str | None = Field(None, max_length=64, description="班级预设课程报告模板 ID")
    teacher_id: int | None = Field(None, description="归属教师 ID（NULL=未分配）")

    @model_validator(mode="after")
    def _validate_binding(self) -> ClassBase:
        validate_binding_pair(self.repo_path, self.branch)
        return self


class ClassCreate(ClassBase):
    """创建班级请求。"""


class ClassUpdate(BaseModel):
    """更新班级请求。"""
    name: str | None = Field(None, min_length=1, max_length=64)
    schedule_day: str | None = Field(None, max_length=16)
    schedule_time: str | None = Field(None, max_length=32)
    repo_path: str | None = Field(None, max_length=512)
    branch: str | None = Field(None, max_length=128)
    preset_template_id: str | None = Field(None, max_length=64)
    teacher_id: int | None = None


class ClassRead(ClassBase):
    """班级详情响应。"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    sort_order: int = Field(default=0, description="排序值，越小越靠前")
    student_count: int = Field(default=0, description="学生人数")
    created_at: datetime
    updated_at: datetime


class ClassReorderItem(BaseModel):
    """排序项。"""
    id: int
    sort_order: int


class ClassReorderRequest(BaseModel):
    """批量重排请求。"""
    orders: list[ClassReorderItem]


class ClassList(BaseModel):
    """班级列表响应。"""
    items: list[ClassRead]
    total: int


class WorkspaceSwitchRequest(BaseModel):
    """切换课程仓库当前检出分支的请求。"""
    repo_path: str = Field(..., min_length=1, max_length=512, description="仓库根目录绝对路径")
    branch: str = Field(..., min_length=1, max_length=128, description="目标本地分支名")
