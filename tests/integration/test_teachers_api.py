"""教师 API 集成测试：教师 CRUD + 班级按教师过滤。"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


class TestTeachersAPI:
    async def test_teacher_crud(self, api_client) -> None:
        # 创建
        resp = await api_client.post("/api/teachers", json={"name": "李老师"})
        assert resp.status_code == 201
        teacher = resp.json()
        assert teacher["name"] == "李老师"
        tid = teacher["id"]

        # 列表
        resp = await api_client.get("/api/teachers")
        assert resp.status_code == 200
        assert any(t["id"] == tid for t in resp.json()["items"])

        # 更新
        resp = await api_client.patch(f"/api/teachers/{tid}", json={"name": "李 updated"})
        assert resp.status_code == 200
        assert resp.json()["name"] == "李 updated"

        # 删除
        resp = await api_client.delete(f"/api/teachers/{tid}")
        assert resp.status_code == 204
        resp = await api_client.get(f"/api/teachers/{tid}")
        assert resp.status_code == 404

    async def test_class_read_has_teacher_id(self, api_client) -> None:
        t = (await api_client.post("/api/teachers", json={"name": "王老师"})).json()
        k = (await api_client.post(
            "/api/classes", json={"name": "周三班", "teacher_id": t["id"]}
        )).json()
        assert k["teacher_id"] == t["id"]

    async def test_classes_filtered_by_teacher(self, api_client) -> None:
        t1 = (await api_client.post("/api/teachers", json={"name": "A老师"})).json()
        t2 = (await api_client.post("/api/teachers", json={"name": "B老师"})).json()
        await api_client.post(
            "/api/classes", json={"name": "A班", "teacher_id": t1["id"]}
        )
        await api_client.post(
            "/api/classes", json={"name": "B班", "teacher_id": t2["id"]}
        )
        await api_client.post("/api/classes", json={"name": "未分配班"})

        r1 = await api_client.get(f"/api/classes?teacher_id={t1['id']}")
        assert r1.status_code == 200
        assert [c["name"] for c in r1.json()["items"]] == ["A班"]

        r2 = await api_client.get(f"/api/classes?teacher_id={t2['id']}")
        assert [c["name"] for c in r2.json()["items"]] == ["B班"]

        rall = await api_client.get("/api/classes")
        assert rall.json()["total"] == 3

    async def test_delete_teacher_unassigns_classes(self, api_client) -> None:
        t = (await api_client.post("/api/teachers", json={"name": "临时老师"})).json()
        k = (await api_client.post(
            "/api/classes", json={"name": "某班", "teacher_id": t["id"]}
        )).json()
        await api_client.delete(f"/api/teachers/{t['id']}")
        resp = await api_client.get(f"/api/classes/{k['id']}")
        assert resp.status_code == 200
        assert resp.json()["teacher_id"] is None
