"""导出模板预设 ORM 模型（P4）。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base


class ExportPreset(Base):
    """可复用的导出模板预设：背景 + Logo + 位置。

    一套设置对 Word / PDF / 长图三种格式通用。
    """

    __tablename__ = "export_presets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    template_id: Mapped[str] = mapped_column(
        String(64), nullable=False, default="minimal"
    )
    # 背景：纯色 / 预设背景图 URL（/api/assets/...）或 data URI
    background_color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    background_image: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Logo
    logo_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    logo_data_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    logo_position: Mapped[str] = mapped_column(
        String(32), nullable=False, default="top-right"
    )
    logo_size: Mapped[int] = mapped_column(Integer, nullable=False, default=40)
    logo_margin: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    # 固定方位后的微调拖拽（mm，向右/向下为正）
    logo_offset_x: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    logo_offset_y: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_default: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<ExportPreset id={self.id} name={self.name!r} default={self.is_default}>"
