"""成长档案 API 集成测试：2 个 batch → series 2 点、知识点聚合计数。"""
from __future__ import annotations

import json

import pytest

from backend.models import BatchReport, Class, Student

pytestmark = pytest.mark.asyncio


async def _seed_two_batches(db_session):
    from backend.services import dimensions as dim_svc
    await dim_svc.ensure_default_dimensions(db_session)
    k = Class(name="测试班")
    db_session.add(k)
    await db_session.flush()
    s = Student(name="小明", class_id=k.id)
    db_session.add(s)
    await db_session.flush()
    b1 = BatchReport(
        class_id=k.id, class_name="测试班",
        course_date="2026-12-01", course_topic="循环结构",
        knowledge_points=json.dumps(["for 循环", "变量"], ensure_ascii=False),
        evaluations=json.dumps({str(s.id): {"name": "小明", "evaluation": "表现很好"}}, ensure_ascii=False),
    )
    b2 = BatchReport(
        class_id=k.id, class_name="测试班",
        course_date="2026-12-08", course_topic="条件判断",
        knowledge_points=json.dumps(["for 循环", "条件判断"], ensure_ascii=False),
        evaluations=json.dumps({str(s.id): {"name": "小明", "evaluation": "进步明显"}}, ensure_ascii=False),
    )
    db_session.add_all([b1, b2])
    await db_session.commit()
    return s, b1, b2


class TestGrowthAPI:
    async def test_growth_series_and_kp(self, api_client, db_session):
        s, b1, b2 = await _seed_two_batches(db_session)
        # 给两次打分
        await api_client.put(
            f"/api/batch-reports/{b1.id}/scores",
            json={"scores": {str(s.id): {"1": 3.0, "2": 3.0}}},
        )
        await api_client.put(
            f"/api/batch-reports/{b2.id}/scores",
            json={"scores": {str(s.id): {"1": 4.0, "2": 4.5}}},
        )
        r = await api_client.get(f"/api/students/{s.id}/growth")
        assert r.status_code == 200
        data = r.json()
        assert data["student"]["name"] == "小明"
        assert data["student"]["class_name"] == "测试班"
        assert data["total_lessons"] == 2
        assert len(data["series"]) == 2
        # 按日期升序
        assert data["series"][0]["course_date"] == "2026-12-01"
        assert data["series"][1]["course_date"] == "2026-12-08"
        assert data["series"][1]["scores"]["1"] == 4.0
        # 知识点聚合：for 循环出现 2 次
        kp = {x["name"]: x["count"] for x in data["knowledge_points"]}
        assert kp["for 循环"] == 2
        assert kp["变量"] == 1
        assert kp["条件判断"] == 1
        # 课评历史：按时间倒序（最近优先）
        assert len(data["evaluations"]) == 2
        assert data["evaluations"][0]["evaluation"] == "进步明显"
        assert data["evaluations"][1]["evaluation"] == "表现很好"

    async def test_only_participated_batches(self, api_client, db_session):
        s, b1, b2 = await _seed_two_batches(db_session)
        # 把 b1 里该生移除（evaluations 改为空）
        b1.evaluations = "{}"
        await db_session.commit()
        r = await api_client.get(f"/api/students/{s.id}/growth")
        data = r.json()
        assert data["total_lessons"] == 1
        assert data["series"][0]["batch_id"] == b2.id

    async def test_missing_student_404(self, api_client, db_session):
        r = await api_client.get("/api/students/99999/growth")
        assert r.status_code == 404
