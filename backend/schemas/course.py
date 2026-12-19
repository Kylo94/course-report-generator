"""课程库三级层级的 Pydantic schemas。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# ---------- 阶段 ----------
class StageBase(BaseModel):
    course_type: str = Field(..., min_length=1, max_length=32)
    name: str = Field(..., min_length=1, max_length=64)


class StageCreate(StageBase):
    sort_order: int | None = Field(None, ge=0)


class StageUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=64)
    sort_order: int | None = Field(None, ge=0)


class StageRead(StageBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sort_order: int
    created_at: datetime


class StageList(BaseModel):
    items: list[StageRead]
    total: int


# ---------- 章 ----------
class ChapterBase(BaseModel):
    stage_id: int = Field(..., gt=0)
    name: str = Field(..., min_length=1, max_length=128)


class ChapterCreate(ChapterBase):
    sort_order: int | None = Field(None, ge=0)


class ChapterUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    sort_order: int | None = Field(None, ge=0)


class ChapterRead(ChapterBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sort_order: int
    created_at: datetime


class ChapterList(BaseModel):
    items: list[ChapterRead]
    total: int


# ---------- 节 ----------
class LessonBase(BaseModel):
    chapter_id: int = Field(..., gt=0)
    name: str = Field(..., min_length=1, max_length=128)


class LessonCreate(LessonBase):
    knowledge_points: list[str] = Field(default_factory=list)
    content: str = ""
    default_showcase_image: str | None = None
    default_process_image: str | None = None
    source: str = "manual"
    sort_order: int | None = Field(None, ge=0)


class LessonUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    knowledge_points: list[str] | None = None
    content: str | None = None
    default_showcase_image: str | None = None
    default_process_image: str | None = None
    sort_order: int | None = Field(None, ge=0)


class LessonRead(LessonBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    knowledge_points: list[str] = Field(default_factory=list)
    content: str
    default_showcase_image: str | None
    default_process_image: str | None
    source: str
    sort_order: int
    created_at: datetime
    updated_at: datetime


class LessonList(BaseModel):
    items: list[LessonRead]
    total: int


class LessonImportRequest(BaseModel):
    folder: str = Field(..., min_length=1)


class LessonAIParseRequest(BaseModel):
    folder: str | None = None
    text: str | None = None


class LessonAIParseResult(BaseModel):
    name: str
    knowledge_points: list[str]


class AutoRegisterRequest(BaseModel):
    batch_id: int = Field(..., gt=0)


class AutoRegisterResult(BaseModel):
    lesson_id: int
    created: bool
    added: list[str] = Field(default_factory=list)
    removed_pending: list[str] = Field(default_factory=list)
    needs_confirm: bool = False


class ImportResult(BaseModel):
    stages: int = 0
    chapters: int = 0
    lessons: int = 0
    skipped: list[str] = Field(default_factory=list)


class LessonPath(BaseModel):
    course_type: str
    stage: str
    chapter: str


class LessonSearchItem(BaseModel):
    id: int
    name: str
    path: LessonPath
    knowledge_points: list[str]
    default_showcase_image: str | None
    default_process_image: str | None
