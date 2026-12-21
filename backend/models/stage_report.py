"""阶段性课程报告 ORM 模型（P5）。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base


class StageReport(Base):
    """一位学生在一个阶段的回顾报告（一页 A4，面向家长）。"""

    __tablename__ = "stage_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    class_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    period_label: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    # JSON: [{lesson_name, knowledge_points[], course_date, batch_id}]
    lessons_snapshot: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]", server_default="[]"
    )
    evaluation: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    # 阶段报告使用的模板 ID（category=stage）
    template_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default="stage_default", server_default="stage_default"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<StageReport id={self.id} class={self.class_id} "
            f"student={self.student_id} status={self.status!r}>"
        )
