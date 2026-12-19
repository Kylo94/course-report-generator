"""报告自动登记 API 集成测试：造 batch → auto-from-report → 幂等/追加。"""
from __future__ import annotations

import json

import pytest

from backend.models import BatchReport, Class

pytestmark = pytest.mark.asyncio


async def _batch(db_session, topic, kps):
    k = Class(name="测试班")
    db_session.add(k)
    await db_session.flush()
    b = BatchReport(
        class_id=k.id, class_name="测试班",
        course_topic=topic,
        knowledge_points=json.dumps(kps, ensure_ascii=False),
    )
    db_session.add(b)
    await db_session.commit()
    return b


class TestAutoRegisterAPI:
    async def test_auto_from_report(self, api_client, db_session):
        b = await _batch(db_session, "奥特曼历险记", ["for 循环", "函数"])
        r = await api_client.post(
            "/api/course-lessons/auto-from-report", json={"batch_id": b.id}
        )
        assert r.status_code == 200
        d = r.json()
        assert d["created"] is True
        ls_id = d["lesson_id"]
        # 再调用一次 → 幂等
        r2 = await api_client.post(
            "/api/course-lessons/auto-from-report", json={"batch_id": b.id}
        )
        assert r2.json()["created"] is False
        assert r2.json()["added"] == []
        assert r2.json()["lesson_id"] == ls_id
        # 课程库里能看到
        ls = (await api_client.get(f"/api/course-lessons/{ls_id}")).json()
        assert ls["name"] == "奥特曼历险记"
        assert ls["source"] == "auto"
        assert set(ls["knowledge_points"]) == {"for 循环", "函数"}

    async def test_missing_batch_404(self, api_client, db_session):
        r = await api_client.post(
            "/api/course-lessons/auto-from-report", json={"batch_id": 99999}
        )
        assert r.status_code == 404

    async def test_default_image_upload(self, api_client, db_session):
        from backend.services import course_library as svc
        st = await svc.create_stage(db_session, "Python", "Level 1")
        ch = await svc.create_chapter(db_session, st.id, "第一章")
        ls = await svc.create_lesson(db_session, chapter_id=ch.id, name="第1课")
        r = await api_client.post(
            f"/api/course-lessons/{ls.id}/default-image?kind=works",
            files={"file": ("show.png", b"fake-png", "image/png")},
        )
        assert r.status_code == 200
        assert r.json()["url"].startswith("/api/assets/course/lesson")
        # 回读确认写入
        got = (await api_client.get(f"/api/course-lessons/{ls.id}")).json()
        assert got["default_showcase_image"] == r.json()["url"]
