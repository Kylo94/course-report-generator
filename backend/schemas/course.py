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
    objectives: list[str] = Field(default_factory=list)
    process: str = ""
    homework: str = ""
    vocabulary: list[str] = Field(default_factory=list)
    exercises: list[str] = Field(default_factory=list)
    source_path: str | None = None
    default_showcase_image: str | None = None
    default_process_image: str | None = None
    source: str = "manual"
    sort_order: int | None = Field(None, ge=0)


class LessonUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    knowledge_points: list[str] | None = None
    content: str | None = None
    objectives: list[str] | None = None
    process: str | None = None
    homework: str | None = None
    vocabulary: list[str] | None = None
    exercises: list[str] | None = None
    source_path: str | None = None
    default_showcase_image: str | None = None
    default_process_image: str | None = None
    sort_order: int | None = Field(None, ge=0)


class LessonRead(LessonBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    knowledge_points: list[str] = Field(default_factory=list)
    content: str
    objectives: list[str] = Field(default_factory=list)
    process: str = ""
    homework: str = ""
    vocabulary: list[str] = Field(default_factory=list)
    exercises: list[str] = Field(default_factory=list)
    source_path: str | None = None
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


# ---------- 结构化讲义批量导入 ----------
class RefinedLesson(BaseModel):
    """一份由在线 PPT 讲义 AI 提炼后的课程。"""
    key: str
    course_type: str
    stage: str
    chapter: str
    lesson: str
    source_path: str = ""
    name: str = ""
    objectives: list[str] = Field(default_factory=list)
    knowledge_points: list[str] = Field(default_factory=list)
    process: str = ""
    homework: str = ""
    vocabulary: list[str] = Field(default_factory=list)
    exercises: list[str] = Field(default_factory=list)
    slide_count: int = 0


class RefinedImportRequest(BaseModel):
    subject: str = Field(..., min_length=1)
    lessons: list[RefinedLesson] = Field(default_factory=list)
    clear_subject: bool = False  # 导入前清空该 course_type 的旧数据


class RefinedImportResult(BaseModel):
    stages: int = 0
    chapters: int = 0
    lessons: int = 0
    skipped: int = 0


# ---------- 课程树（卡片式 UI 用） ----------
class CourseTreeLesson(BaseModel):
    id: int
    name: str
    knowledge_points: list[str] = Field(default_factory=list)
    objectives: list[str] = Field(default_factory=list)
    process: str = ""
    homework: str = ""
    vocabulary: list[str] = Field(default_factory=list)
    exercises: list[str] = Field(default_factory=list)
    source_path: str | None = None
    default_showcase_image: str | None = None
    default_process_image: str | None = None
    source: str = "manual"


class CourseTreeChapter(BaseModel):
    id: int
    name: str
    lessons: list[CourseTreeLesson] = Field(default_factory=list)


class CourseTreeStage(BaseModel):
    id: int
    name: str
    course_type: str
    chapters: list[CourseTreeChapter] = Field(default_factory=list)


class CourseTreeType(BaseModel):
    name: str
    stages: list[CourseTreeStage] = Field(default_factory=list)


class CourseTreeResponse(BaseModel):
    types: list[CourseTreeType] = Field(default_factory=list)
    total_lessons: int = 0
