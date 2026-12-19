"""导出模板预设业务层（P4）。"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.export_preset import ExportPreset
from backend.schemas.export_preset import to_read_dict
from backend.utils.logger import get_logger

log = get_logger(__name__)

DEFAULT_PRESET_NAME = "默认预设"


class ExportPresetNotFoundError(Exception):
    def __init__(self, preset_id: int):
        self.preset_id = preset_id
        super().__init__(f"导出预设不存在: id={preset_id}")


async def list_presets(session: AsyncSession) -> list[dict[str, Any]]:
    """列出全部预设（默认在前，其次按名称）。"""
    q = (
        select(ExportPreset)
        .order_by(ExportPreset.is_default.desc(), ExportPreset.name.asc())
    )
    result = await session.execute(q)
    return [to_read_dict(p) for p in result.scalars().all()]


async def get_preset(session: AsyncSession, preset_id: int) -> ExportPreset:
    preset = await session.get(ExportPreset, preset_id)
    if preset is None:
        raise ExportPresetNotFoundError(preset_id)
    return preset


async def create_preset(session: AsyncSession, data: dict[str, Any]) -> dict[str, Any]:
    """新建预设；若设为默认，清除其它预设的默认标记。"""
    values = dict(data)
    for key in ("logo_enabled", "is_default"):
        if key in values and isinstance(values[key], bool):
            values[key] = int(values[key])
    preset = ExportPreset(**values)
    session.add(preset)
    if values.get("is_default"):
        await _clear_other_defaults(session, None)
    await session.commit()
    await session.refresh(preset)
    log.info("导出预设已创建: %s", preset.name)
    return to_read_dict(preset)


async def update_preset(
    session: AsyncSession, preset_id: int, data: dict[str, Any]
) -> dict[str, Any]:
    preset = await get_preset(session, preset_id)
    for key, value in data.items():
        if value is None:
            continue
        if key in ("logo_enabled", "is_default") and isinstance(value, bool):
            value = int(value)
        if hasattr(preset, key):
            setattr(preset, key, value)
    if data.get("is_default"):
        await _clear_other_defaults(session, preset_id)
    preset.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(preset)
    log.info("导出预设已更新: id=%s", preset_id)
    return to_read_dict(preset)


async def delete_preset(session: AsyncSession, preset_id: int) -> None:
    preset = await get_preset(session, preset_id)
    await session.delete(preset)
    await session.commit()
    log.info("导出预设已删除: id=%s", preset_id)


async def ensure_default_preset(session: AsyncSession) -> dict[str, Any]:
    """幂等确保存在一套默认预设（首次启动时调用）。"""
    q = select(ExportPreset).where(ExportPreset.name == DEFAULT_PRESET_NAME)
    result = await session.execute(q)
    preset = result.scalar_one_or_none()
    if preset is None:
        return await create_preset(
            session,
            {
                "name": DEFAULT_PRESET_NAME,
                "template_id": "classic",
                "logo_enabled": True,
                "logo_position": "top-right",
                "logo_size": 40,
                "logo_margin": 10,
                "is_default": True,
            },
        )
    if not preset.is_default:
        preset.is_default = 1
        await _clear_other_defaults(session, preset.id)
        await session.commit()
    return to_read_dict(preset)


async def _clear_other_defaults(session: AsyncSession, keep_id: int | None) -> None:
    q = select(ExportPreset).where(ExportPreset.is_default == 1)
    result = await session.execute(q)
    for other in result.scalars().all():
        if keep_id is None or other.id != keep_id:
            other.is_default = 0


def preset_logo_config(preset: dict[str, Any] | ExportPreset | None) -> dict[str, Any]:
    """把预设转成 record.logo_config 使用的 dict。"""
    if preset is None:
        return {}
    def get(key: str, default=None):
        if isinstance(preset, dict):
            return preset.get(key, default)
        return getattr(preset, key, default)

    return {
        "enabled": bool(get("logo_enabled", True)),
        "position": get("logo_position", "top-right"),
        "size": get("logo_size", 40),
        "margin": get("logo_margin", 10),
        "offset_x": get("logo_offset_x", 0) or 0,
        "offset_y": get("logo_offset_y", 0) or 0,
        "show_on_all_pages": True,
    }


def apply_preset_to_template_config(
    template_config: dict[str, Any],
    preset: dict[str, Any] | ExportPreset | None,
) -> dict[str, Any]:
    """生成应用预设后的模板配置副本（不改动原配置）。

    - 背景色 / 背景图写入 theme，对 Word / PDF / 长图统一生效；
    - Logo 图写入 logo_data_uri，供渲染器与 Word 生成器读取。
    """
    import copy

    result = copy.deepcopy(dict(template_config or {}))
    if preset is None:
        return result

    def get(key: str, default=None):
        if isinstance(preset, dict):
            return preset.get(key, default)
        return getattr(preset, key, default)

    theme = dict(result.get("theme") or {})
    if get("background_color"):
        theme["background_color"] = get("background_color")
    if "background_image" in (preset if isinstance(preset, dict) else vars(preset)):
        theme["background_image"] = get("background_image")
    result["theme"] = theme
    if get("logo_data_uri"):
        result["logo_data_uri"] = get("logo_data_uri")
    result["logo_config"] = preset_logo_config(preset)
    return result
