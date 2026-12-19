"""评分 API 集成测试：GET → PUT → GET，换学生/维度。"""
from __future__ import annotations

import json

import pytest

from backend.models import BatchReport, Class, Student

pytestmark = pytest.mark.asyncio


async def _seed(db_session):
    from backend.services import dimensions as dim_svc
    await dim_svc.ensure_default_dimensions(db_session)
    k = Class(name="测试班")
    db_session.add(k)
    await db_session.flush()
    s1 = Student(name="甲", class_id=k.id)
    s2 = Student(name="乙", class_id=k.id)
    db_session.add_all([s1, s2])
    await db_session.flush()
    b = BatchReport(class_id=k.id, class_name="测试班", evaluations="{}")
    db_session.add(b)
    await db_session.commit()
    return b, s1, s2


class TestScoresAPI:
    async def test_get_put_get(self, api_client, db_session):
        b, s1, s2 = await _seed(db_session)
        # 初始 GET
        r = await api_client.get(f"/api/batch-reports/{b.id}/scores")
        assert r.status_code == 200
        assert len(r.json()["dimensions"]) == 5
        assert r.json()["scores"] == {}

        # PUT
        payload = {"scores": {str(s1.id): {"1": 4.0, "2": 3.0}, str(s2.id): {"1": 5.0}}}
        r = await api_client.put(f"/api/batch-reports/{b.id}/scores", json=payload)
        assert r.status_code == 200
        assert r.json()["saved"] == 3

        # 再 GET
        r = await api_client.get(f"/api/batch-reports/{b.id}/scores")
        data = r.json()
        assert data["scores"][str(s1.id)]["1"] == 4.0
        assert data["scores"][str(s2.id)]["1"] == 5.0

    async def test_out_of_range_400(self, api_client, db_session):
        b, s1, _ = await _seed(db_session)
        r = await api_client.put(
            f"/api/batch-reports/{b.id}/scores",
            json={"scores": {str(s1.id): {"1": 6.0}}},
        )
        assert r.status_code == 400

    async def test_missing_batch_404(self, api_client, db_session):
        await _seed(db_session)
        r = await api_client.put(
            "/api/batch-reports/99999/scores", json={"scores": {}}
        )
        assert r.status_code == 404

    async def test_dimensions_api(self, api_client, db_session):
        # 首次 GET 自动种入 5 项
        r = await api_client.get("/api/dimensions")
        assert r.status_code == 200
        assert len(r.json()["items"]) == 5
        # 新增
        r = await api_client.post("/api/dimensions", json={"name": "创造力"})
        assert r.status_code == 201
        new_id = r.json()["id"]
        # 重名 400
        r2 = await api_client.post("/api/dimensions", json={"name": "创造力"})
        assert r2.status_code == 400
        # 软删
        r3 = await api_client.delete(f"/api/dimensions/{new_id}")
        assert r3.status_code == 204
        r4 = await api_client.get("/api/dimensions")
        assert all(d["id"] != new_id for d in r4.json()["items"])
