"""课程库三级模型：阶段 › 章 › 节。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base


class CourseStage(Base):
    """课程阶段（如 Python › Level 1）。"""

    __tablename__ = "course_stages"
    __table_args__ = (UniqueConstraint("course_type", "name", name="uq_stage_type_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    course_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


class CourseChapter(Base):
    """章（隶属阶段）。"""

    __tablename__ = "course_chapters"
    __table_args__ = (UniqueConstraint("stage_id", "name", name="uq_chapter_stage_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    stage_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("course_stages.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


class CourseLesson(Base):
    """节（课程）：本节内容 = 知识点（同一份 JSON 数据）。"""

    __tablename__ = "course_lessons"
    __table_args__ = (UniqueConstraint("chapter_id", "name", name="uq_lesson_chapter_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chapter_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("course_chapters.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    knowledge_points: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]", server_default="[]"
    )  # JSON list[str]
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 结构化教案字段（由在线 PPT 讲义 AI 提炼而来）
    objectives: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]", server_default="[]"
    )  # JSON list[str] 学习目标
    process: Mapped[str] = mapped_column(Text, nullable=False, default="")
    homework: Mapped[str] = mapped_column(Text, nullable=False, default="")
    vocabulary: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]", server_default="[]"
    )  # JSON list[str]
    exercises: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]", server_default="[]"
    )  # JSON list[str]
    source_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    default_showcase_image: Mapped[str | None] = mapped_column(String(512), nullable=True)
    default_process_image: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="manual", server_default="manual"
    )  # manual / ai / batch / auto
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<CourseLesson id={self.id} name={self.name!r} source={self.source}>"
