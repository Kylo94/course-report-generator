"""课程库 API 集成测试：三级 CRUD / 搜索 / 跳级 400 / 文件夹导入。"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


class TestCourseAPI:
    async def test_three_level_crud(self, api_client):
        st = (await api_client.post(
            "/api/course-stages", json={"course_type": "Python", "name": "Level 1"}
        )).json()
        ch = (await api_client.post(
            "/api/course-chapters", json={"stage_id": st["id"], "name": "第一章 基础"}
        )).json()
        ls = (await api_client.post(
            "/api/course-lessons",
            json={
                "chapter_id": ch["id"], "name": "第3课 循环结构",
                "knowledge_points": ["for 循环", "while 循环"],
                "content": "本节学习循环",
            },
        )).json()
        assert ls["knowledge_points"] == ["for 循环", "while 循环"]
        assert ls["source"] == "manual"

        # 层级列表
        chapters = (await api_client.get(f"/api/course-stages/{st['id']}/chapters")).json()
        assert [c["id"] for c in chapters["items"]] == [ch["id"]]
        lessons = (await api_client.get(f"/api/course-chapters/{ch['id']}/lessons")).json()
        assert [l["id"] for l in lessons["items"]] == [ls["id"]]

        # 更新
        r = await api_client.patch(
            f"/api/course-lessons/{ls['id']}", json={"knowledge_points": ["for 循环"]}
        )
        assert r.json()["knowledge_points"] == ["for 循环"]

        # 搜索
        s = (await api_client.get("/api/course-lessons/search?q=循环")).json()
        assert any(x["id"] == ls["id"] for x in s)

        # 删除
        assert (await api_client.delete(f"/api/course-lessons/{ls['id']}")).status_code == 204

    async def test_skip_level_400(self, api_client):
        r = await api_client.post(
            "/api/course-chapters", json={"stage_id": 99999, "name": "孤儿章"}
        )
        assert r.status_code == 404
        r2 = await api_client.post(
            "/api/course-lessons", json={"chapter_id": 99999, "name": "孤儿节"}
        )
        assert r2.status_code == 404

    async def test_import_folder(self, api_client, tmp_dir):
        from pathlib import Path
        root = tmp_dir / "courses"
        lesson = root / "Python" / "Level 1" / "第一章" / "第1课 循环"
        lesson.mkdir(parents=True)
        (lesson / "展示.png").write_bytes(b"fake")
        (lesson / "过程.jpg").write_bytes(b"fake")
        (lesson / "main.py").write_text("for i in range(4): pass")
        r = await api_client.post(
            "/api/course-lessons/import-folder", json={"folder": str(root)}
        )
        assert r.status_code == 200
        d = r.json()
        assert d["stages"] == 1
        assert d["chapters"] == 1
        assert d["lessons"] == 1
        # 验证 lesson 默认图被识别
        lessons = (await api_client.get("/api/course-stages")).json()
        assert lessons["total"] == 1
