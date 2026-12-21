"""导出模板预设 Schema（P4）。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

_ALLOWED_POSITIONS = {
    "top-left", "top-center", "top-right",
    "bottom-left", "bottom-center", "bottom-right",
}


class ExportPresetBase(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    template_id: str = "minimal"
    background_color: str | None = None
    background_image: str | None = None
    logo_enabled: bool = True
    logo_data_uri: str | None = None
    logo_position: str = "top-right"
    logo_size: int = Field(default=40, ge=5, le=120)
    logo_margin: int = Field(default=10, ge=0, le=50)
    logo_offset_x: int = Field(default=0, ge=-50, le=50)
    logo_offset_y: int = Field(default=0, ge=-50, le=50)
    is_default: bool = False

    @field_validator("logo_position")
    @classmethod
    def _check_position(cls, value: str) -> str:
        if value not in _ALLOWED_POSITIONS:
            raise ValueError(f"不支持的 Logo 位置: {value}")
        return value


class ExportPresetCreate(ExportPresetBase):
    pass


class ExportPresetUpdate(BaseModel):
    """部分更新，未传字段保持不变。"""

    name: str | None = Field(default=None, min_length=1, max_length=64)
    template_id: str | None = None
    background_color: str | None = None
    background_image: str | None = None
    logo_enabled: bool | None = None
    logo_data_uri: str | None = None
    logo_position: str | None = None
    logo_size: int | None = Field(default=None, ge=5, le=120)
    logo_margin: int | None = Field(default=None, ge=0, le=50)
    logo_offset_x: int | None = Field(default=None, ge=-50, le=50)
    logo_offset_y: int | None = Field(default=None, ge=-50, le=50)
    is_default: bool | None = None

    @field_validator("logo_position")
    @classmethod
    def _check_position(cls, value: str | None) -> str | None:
        if value is not None and value not in _ALLOWED_POSITIONS:
            raise ValueError(f"不支持的 Logo 位置: {value}")
        return value


class ExportPresetRead(ExportPresetBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None


def to_read_dict(preset) -> dict:
    """把 ORM 预设转成前端友好的 dict（int 布尔字段转 bool）。"""
    return {
        "id": preset.id,
        "name": preset.name,
        "template_id": preset.template_id,
        "background_color": preset.background_color,
        "background_image": preset.background_image,
        "logo_enabled": bool(preset.logo_enabled),
        "logo_data_uri": preset.logo_data_uri,
        "logo_position": preset.logo_position,
        "logo_size": preset.logo_size,
        "logo_margin": preset.logo_margin,
        "logo_offset_x": preset.logo_offset_x,
        "logo_offset_y": preset.logo_offset_y,
        "is_default": bool(preset.is_default),
        "created_at": preset.created_at,
        "updated_at": preset.updated_at,
    }
