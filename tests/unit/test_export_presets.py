"""P4 导出预设服务单元测试。"""
from __future__ import annotations

import pytest

from backend.services.export_presets import (
    ExportPresetNotFoundError,
    apply_preset_to_template_config,
    create_preset,
    delete_preset,
    ensure_default_preset,
    get_preset,
    list_presets,
    preset_logo_config,
    update_preset,
)


class TestPresetHelpers:
    def test_preset_logo_config(self):
        preset = {
            "logo_enabled": True,
            "logo_position": "bottom-left",
            "logo_size": 30,
            "logo_margin": 8,
            "logo_offset_x": 3,
            "logo_offset_y": -2,
        }
        cfg = preset_logo_config(preset)
        assert cfg["enabled"] is True
        assert cfg["position"] == "bottom-left"
        assert cfg["size"] == 30
        assert cfg["margin"] == 8
        assert cfg["offset_x"] == 3
        assert cfg["offset_y"] == -2

    def test_apply_preset_does_not_mutate_source(self):
        source = {
            "id": "classic",
            "theme": {"background_color": "#FFFFFF", "background_image": "/api/assets/bg4.png"},
            "logo_data_uri": "/api/assets/logo.png",
        }
        preset = {
            "background_color": "#F5F5F5",
            "background_image": "/api/assets/bg1.png",
            "logo_data_uri": "/api/assets/logo-presets/x.png",
        }
        result = apply_preset_to_template_config(source, preset)
        assert result["theme"]["background_color"] == "#F5F5F5"
        assert result["theme"]["background_image"] == "/api/assets/bg1.png"
        assert result["logo_data_uri"] == "/api/assets/logo-presets/x.png"
        # 原配置不变
        assert source["theme"]["background_color"] == "#FFFFFF"
        assert source["logo_data_uri"] == "/api/assets/logo.png"

    def test_apply_preset_none_returns_copy(self):
        source = {"id": "classic", "theme": {"background_color": "#FFFFFF"}}
        result = apply_preset_to_template_config(source, None)
        assert result == source
        assert result is not source


@pytest.mark.asyncio
class TestPresetCRUD:
    async def test_create_list_update_delete(self, db_session):
        created = await create_preset(db_session, {
            "name": "公开课",
            "template_id": "report_v2",
            "logo_enabled": True,
            "logo_position": "top-left",
            "is_default": True,
        })
        assert created["id"] > 0
        assert created["logo_enabled"] is True
        assert created["is_default"] is True

        items = await list_presets(db_session)
        assert len(items) == 1
        assert items[0]["name"] == "公开课"

        updated = await update_preset(db_session, created["id"], {
            "name": "公开课-蓝", "logo_position": "bottom-right"
        })
        assert updated["name"] == "公开课-蓝"
        assert updated["logo_position"] == "bottom-right"

        fetched = await get_preset(db_session, created["id"])
        assert fetched.name == "公开课-蓝"

        await delete_preset(db_session, created["id"])
        with pytest.raises(ExportPresetNotFoundError):
            await get_preset(db_session, created["id"])

    async def test_only_one_default(self, db_session):
        first = await create_preset(db_session, {"name": "A", "is_default": True})
        second = await create_preset(db_session, {"name": "B", "is_default": True})
        items = await list_presets(db_session)
        assert sum(1 for p in items if p["is_default"]) == 1
        assert next(p for p in items if p["is_default"])["id"] == second["id"]

        await update_preset(db_session, first["id"], {"is_default": True})
        items = await list_presets(db_session)
        assert [p["id"] for p in items if p["is_default"]] == [first["id"]]

    async def test_ensure_default_preset_is_idempotent(self, db_session):
        one = await ensure_default_preset(db_session)
        two = await ensure_default_preset(db_session)
        assert one["id"] == two["id"]
        assert (await list_presets(db_session))[0]["is_default"] is True
