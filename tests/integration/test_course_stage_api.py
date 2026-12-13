"""课程阶段查询端点集成测试。

覆盖前端课程名旁芯片所需字段：阶段名、判断来源（目录/手动/历史）、
detail 文案，确保前端能如实展示"为什么判成这个阶段"。
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


async def _create_class(api_client) -> int:
    resp = await api_client.post("/api/classes", json={"name": "阶段测试班"})
    assert resp.status_code == 201
    return resp.json()["id"]


class TestCourseStageEndpoint:
    async def test_folder_source(self, api_client) -> None:
        """课程目录含 Level 2 时，来源应为 folder，阶段为 advanced。"""
        class_id = await _create_class(api_client)
        resp = await api_client.get(
            "/api/reports/course-stage",
            params={
                "class_id": class_id,
                "folder": "python/常规课/Level 2_V2/4-8.奥特曼历险记",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["stage_key"] == "advanced"
        assert data["source"] == "folder"
        assert data["source_label"] == "课程目录"
        assert "Level 2" in data["detail"]
        assert "第 4-8 课" in data["detail"]
        assert data["is_advanced"] is True

    async def test_override_source(self, api_client) -> None:
        """手动覆盖优先于目录，来源为 override。"""
        class_id = await _create_class(api_client)
        resp = await api_client.get(
            "/api/reports/course-stage",
            params={
                "class_id": class_id,
                "folder": "python/Level 1/基础课",
                "override": "comprehensive",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["stage_key"] == "comprehensive"
        assert data["source"] == "override"
        assert data["source_label"] == "手动指定"
        assert data["is_advanced"] is True

    async def test_history_source_with_no_folder(self, api_client) -> None:
        """无目录时按历史报告数兜底，来源为 history 或 fallback。"""
        class_id = await _create_class(api_client)
        resp = await api_client.get(
            "/api/reports/course-stage",
            params={"class_id": class_id, "folder": ""},
        )
        assert resp.status_code == 200
        data = resp.json()
        # 新班 0 节历史：落在 fallback；此处只断言字段完整、来源合法
        assert data["source"] in {"history", "fallback"}
        assert data["stage_name"]
        assert "history_count" in data
        assert "detail" in data

    async def test_requires_class_id(self, api_client) -> None:
        """缺少 class_id 应返回 422。"""
        resp = await api_client.get("/api/reports/course-stage")
        assert resp.status_code == 422
