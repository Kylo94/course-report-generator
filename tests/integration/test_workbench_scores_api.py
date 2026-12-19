"""工作台评分 API 集成测试：真实 batch 对象打分可读回 + 维度列表。"""
from __future__ import annotations

import pytest

from backend.models import BatchReport, Class, Student

pytestmark = pytest.mark.asyncio


async def _seed_batch(db_session):
    from backend.services import dimensions as dim_svc
    await dim_svc.ensure_default_dimensions(db_session)
    k = Class(name="测试班")
    db_session.add(k)
    await db_session.flush()
    s = Student(name="学生甲", class_id=k.id)
    db_session.add(s)
    await db_session.flush()
    b = BatchReport(
        class_id=k.id, class_name="测试班", course_topic="循环结构",
        course_date="2026-12-19", evaluations="{}", status="draft",
    )
    db_session.add(b)
    await db_session.commit()
    return b, s


class TestWorkbenchScores:
    async def test_dimensions_list(self, api_client, db_session):
        r = await api_client.get("/api/dimensions")
        assert r.status_code == 200
        assert len(r.json()["items"]) == 5

    async def test_scores_roundtrip(self, api_client, db_session):
        b, s = await _seed_batch(db_session)
        payload = {"scores": {str(s.id): {"1": 4.0, "2": 3.5, "3": 4.5, "4": 3.0, "5": 5.0}}}
        r = await api_client.put(f"/api/batch-reports/{b.id}/scores", json=payload)
        assert r.status_code == 200
        assert r.json()["saved"] == 5
        got = (await api_client.get(f"/api/batch-reports/{b.id}/scores")).json()
        assert got["scores"][str(s.id)]["3"] == 4.5
        assert len(got["dimensions"]) == 5

    async def test_defaults_to_three(self, api_client, db_session):
        """前端未打分的维度默认 3（后端返回空 dict，前端 ScorePanel 用 3 兜底）。"""
        b, s = await _seed_batch(db_session)
        got = (await api_client.get(f"/api/batch-reports/{b.id}/scores")).json()
        assert got["scores"] == {}
