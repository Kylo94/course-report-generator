"""学生图片 API 集成测试：works/process 上传 + 写入 + 读回 + 删除。"""
from __future__ import annotations

import pytest

from backend.models import BatchReport, Class

pytestmark = pytest.mark.asyncio


async def _seed_batch(db_session):
    from backend.services import batch_reports as batch_svc
    k = Class(name="测试班")
    db_session.add(k)
    await db_session.flush()
    b = await batch_svc.create_batch_report(db_session, {
        "class_id": k.id, "class_name": "测试班", "course_topic": "测试",
        "course_date": "2026-12-19", "project_folder": "",
    })
    return b


class TestStudentImages:
    @pytest.mark.parametrize("kind,expected_prefix", [
        ("works", "/api/assets/showcase/"),
        ("process", "/api/assets/process/"),
    ])
    async def test_upload_and_read(self, api_client, db_session, kind, expected_prefix):
        b = await _seed_batch(db_session)
        # 上传
        up = await api_client.post(
            f"/api/assets/showcase/upload?batch_id={b.id}&student_id=7&kind={kind}",
            files={"file": ("test.png", b"fake-png", "image/png")},
        )
        assert up.status_code == 200
        path = up.json()["path"]
        assert path.startswith(expected_prefix)
        assert up.json()["kind"] == kind
        # 写入
        r = await api_client.post(
            f"/api/batch-reports/{b.id}/showcase",
            json={"student_id": 7, "path": path, "kind": kind},
        )
        assert r.status_code == 200
        # 读回
        got = (await api_client.get(f"/api/batch-reports/{b.id}")).json()
        field = "student_process_images" if kind == "process" else "student_showcase_photos"
        assert got[field]["7"] == path
        # 删除
        d = await api_client.delete(f"/api/batch-reports/{b.id}/showcase/7?kind={kind}")
        assert d.status_code == 200
        got2 = (await api_client.get(f"/api/batch-reports/{b.id}")).json()
        assert "7" not in got2[field]

    async def test_works_default_unchanged(self, api_client, db_session):
        """不传 kind 时仍走 works（向后兼容 PR3）。"""
        b = await _seed_batch(db_session)
        up = await api_client.post(
            f"/api/assets/showcase/upload?batch_id={b.id}&student_id=8",
            files={"file": ("a.jpg", b"fake", "image/jpeg")},
        )
        assert up.status_code == 200
        assert up.json()["path"].startswith("/api/assets/showcase/")
        assert up.json()["kind"] == "works"
