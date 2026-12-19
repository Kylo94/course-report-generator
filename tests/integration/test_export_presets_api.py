"""P4 导出预设 API 集成测试。"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


class TestExportPresetsAPI:
    async def test_crud(self, api_client):
        created = await api_client.post("/api/export-presets", json={
            "name": "蓝色公开课",
            "template_id": "report_v2",
            "background_color": "#EEF6FF",
            "background_image": "/api/assets/bg1.png",
            "logo_position": "bottom-center",
            "logo_size": 35,
            "is_default": True,
        })
        assert created.status_code == 200, created.text
        data = created.json()
        pid = data["id"]
        assert data["logo_position"] == "bottom-center"
        assert data["is_default"] is True

        listed = await api_client.get("/api/export-presets")
        assert listed.status_code == 200
        assert [p["id"] for p in listed.json()["items"]] == [pid]

        default = await api_client.get("/api/export-presets/default")
        assert default.json()["id"] == pid

        updated = await api_client.put(f"/api/export-presets/{pid}", json={
            "name": "蓝色公开课-新版", "logo_offset_x": 5
        })
        assert updated.status_code == 200
        assert updated.json()["logo_offset_x"] == 5

        got = await api_client.get(f"/api/export-presets/{pid}")
        assert got.json()["name"] == "蓝色公开课-新版"

        deleted = await api_client.delete(f"/api/export-presets/{pid}")
        assert deleted.status_code == 200
        assert (await api_client.get(f"/api/export-presets/{pid}")).status_code == 404

    async def test_reject_invalid_position_and_empty_name(self, api_client):
        bad = await api_client.post("/api/export-presets", json={
            "name": "X", "logo_position": "middle"
        })
        assert bad.status_code == 422
        empty = await api_client.post("/api/export-presets", json={"name": ""})
        assert empty.status_code == 422

    async def test_upload_logo(self, api_client):
        r = await api_client.post(
            "/api/export-presets/upload-logo",
            files={"file": ("logo.png", b"fake-png-content", "image/png")},
        )
        assert r.status_code == 200, r.text
        assert r.json()["path"].startswith("/api/assets/logo-presets/")

        bad = await api_client.post(
            "/api/export-presets/upload-logo",
            files={"file": ("a.gif", b"gif", "image/gif")},
        )
        assert bad.status_code == 400

    async def test_ensure_default(self, api_client):
        r = await api_client.post("/api/export-presets/ensure-default")
        assert r.status_code == 200
        assert r.json()["is_default"] is True
        # 幂等
        again = await api_client.post("/api/export-presets/ensure-default")
        assert again.json()["id"] == r.json()["id"]
