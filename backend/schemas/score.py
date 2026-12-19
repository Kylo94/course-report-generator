"""五维评分 Pydantic schemas。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class ScoreUpsertRequest(BaseModel):
    """批量写入评分。

    scores: {student_id(str): {dimension_id(str): score(0-5)}}
    """
    scores: dict[str, dict[str, float]] = Field(
        ..., description="学生ID→维度ID→分数映射"
    )


class ScoreDimension(BaseModel):
    id: int
    name: str


class ScoresRead(BaseModel):
    """某次批量报告的评分读取结果。"""
    dimensions: list[ScoreDimension]
    scores: dict[str, dict[str, float]]


class ScoreSaved(BaseModel):
    saved: int
