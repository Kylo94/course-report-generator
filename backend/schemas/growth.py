"""成长档案 Pydantic schemas。"""
from __future__ import annotations

from pydantic import BaseModel


class GrowthStudent(BaseModel):
    id: int
    name: str
    class_name: str | None = None


class GrowthDimension(BaseModel):
    id: int
    name: str


class GrowthSeriesItem(BaseModel):
    batch_id: int
    course_date: str
    course_topic: str
    scores: dict[str, float]


class GrowthKnowledgePoint(BaseModel):
    name: str
    count: int


class GrowthEvaluation(BaseModel):
    batch_id: int
    course_date: str
    course_topic: str
    evaluation: str


class GrowthRead(BaseModel):
    student: GrowthStudent
    total_lessons: int
    dimensions: list[GrowthDimension]
    series: list[GrowthSeriesItem]
    knowledge_points: list[GrowthKnowledgePoint]
    evaluations: list[GrowthEvaluation]
