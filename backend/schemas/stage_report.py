"""阶段性课程报告 Schema（P5）。"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StageReportGenerateRequest(BaseModel):
    class_id: int
    period_label: str = ""
    limit: int = Field(default=10, ge=1, le=30)
    use_ai: bool = True
    student_ids: list[int] | None = None  # 不传则全班在班学生


class StageReportUpdate(BaseModel):
    evaluation: str | None = None
    period_label: str | None = None
    status: str | None = None


class StageReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    class_id: int
    student_id: int
    student_name: str = ""
    class_name: str = ""
    period_label: str = ""
    lessons_snapshot: list[dict[str, Any]] = Field(default_factory=list)
    evaluation: str = ""
    status: str = "draft"
    created_at: datetime | None = None
    updated_at: datetime | None = None


class StageReportGenerateResult(BaseModel):
    student_id: int
    student_name: str
    stage_report_id: int
    evaluation: str = ""
    lesson_count: int = 0
    error: str | None = None


def to_read_dict(record, *, student_name: str = "", class_name: str = "") -> dict[str, Any]:
    """ORM → 前端友好 dict（JSON 字符串反序列化）。"""
    try:
        lessons = json.loads(record.lessons_snapshot or "[]")
    except (json.JSONDecodeError, TypeError):
        lessons = []
    if not isinstance(lessons, list):
        lessons = []
    return {
        "id": record.id,
        "class_id": record.class_id,
        "student_id": record.student_id,
        "student_name": student_name,
        "class_name": class_name,
        "period_label": record.period_label or "",
        "lessons_snapshot": lessons,
        "evaluation": record.evaluation or "",
        "status": record.status,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }
