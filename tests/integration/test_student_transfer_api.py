"""学生转班 API 端到端测试。"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


async def _mk_class(api_client, name: str) -> int:
    resp = await api_client.post("/api/classes", json={"name": name})
    assert resp.status_code == 201
    return resp.json()["id"]


async def _mk_student(api_client, name: str, class_id: int) -> int:
    resp = await api_client.post(
        "/api/students", json={"name": name, "class_id": class_id}
    )
    assert resp.status_code == 201
    return resp.json()["id"]


class TestStudentTransferAPI:
    async def test_transfer_then_list_by_class(self, api_client) -> None:
        a = await _mk_class(api_client, "A班")
        b = await _mk_class(api_client, "B班")
        sid = await _mk_student(api_client, "小明", a)

        # 转班前：A 班查得到、B 班查不到
        ra = await api_client.get(f"/api/students?class_id={a}")
        assert any(s["id"] == sid for s in ra.json()["items"])
        rb = await api_client.get(f"/api/students?class_id={b}")
        assert not any(s["id"] == sid for s in rb.json()["items"])

        # 转班
        resp = await api_client.post(
            f"/api/students/{sid}/transfer", json={"class_id": b}
        )
        assert resp.status_code == 200
        assert resp.json()["class_id"] == b

        # 转班后：A 班查不到、B 班查得到
        ra = await api_client.get(f"/api/students?class_id={a}")
        assert not any(s["id"] == sid for s in ra.json()["items"])
        rb = await api_client.get(f"/api/students?class_id={b}")
        assert any(s["id"] == sid for s in rb.json()["items"])

    async def test_transfer_keeps_history(self, api_client) -> None:
        a = await _mk_class(api_client, "A班")
        b = await _mk_class(api_client, "B班")
        sid = await _mk_student(api_client, "小明", a)
        await api_client.post(f"/api/students/{sid}/transfer", json={"class_id": b})

        resp = await api_client.get(f"/api/students/{sid}/classes")
        assert resp.status_code == 200
        items = resp.json()["items"]
        assert len(items) == 2
        a_rec = next(x for x in items if x["class_id"] == a)
        b_rec = next(x for x in items if x["class_id"] == b)
        assert a_rec["left_at"] is not None  # A 班已离开
        assert b_rec["left_at"] is None and b_rec["is_primary"] == 1  # B 班在班

    async def test_unenroll_then_student_still_exists(self, api_client) -> None:
        a = await _mk_class(api_client, "A班")
        sid = await _mk_student(api_client, "小明", a)

        resp = await api_client.post(f"/api/students/{sid}/unenroll")
        assert resp.status_code == 200
        assert resp.json()["class_id"] is None

        # 学生档案还在，历史归属可查
        detail = await api_client.get(f"/api/students/{sid}")
        assert detail.status_code == 200
        assert detail.json()["id"] == sid
        classes = await api_client.get(f"/api/students/{sid}/classes")
        assert len(classes.json()["items"]) == 1

    async def test_enroll_second_class(self, api_client) -> None:
        a = await _mk_class(api_client, "A班")
        b = await _mk_class(api_client, "B班")
        sid = await _mk_student(api_client, "小明", a)

        resp = await api_client.post(
            f"/api/students/{sid}/enroll", json={"class_id": b}
        )
        assert resp.status_code == 200
        assert resp.json()["class_id"] == a  # 主班不变
        classes = await api_client.get(f"/api/students/{sid}/classes")
        active = [x for x in classes.json()["items"] if x["left_at"] is None]
        assert len(active) == 2
