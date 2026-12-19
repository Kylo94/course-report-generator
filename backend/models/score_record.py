"""五维评分记录 ORM 模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base


class ScoreRecord(Base):
    """某学生在某次批量报告中的单维度评分（0–5，默认 3）。"""

    __tablename__ = "score_records"
    __table_args__ = (
        UniqueConstraint(
            "batch_id", "student_id", "dimension_id", name="uq_score_batch_student_dim"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("batch_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dimension_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("dimensions.id"), nullable=False
    )
    score: Mapped[float] = mapped_column(Float, nullable=False, default=3.0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<ScoreRecord batch={self.batch_id} student={self.student_id} "
            f"dim={self.dimension_id} score={self.score}>"
        )
