"""评分服务单元测试：幂等 upsert、越界校验、默认值。"""
from __future__ import annotations

import pytest

from backend.models import BatchReport, Class, Student
from backend.services import dimensions as dim_svc
from backend.services import scores as score_svc
from backend.services.scores import ScoreValidationError

pytestmark = pytest.mark.asyncio


async def _make_batch(session):
    k = Class(name="测试班")
    session.add(k)
    await session.flush()
    s = Student(name="学生甲", class_id=k.id)
    session.add(s)
    await session.flush()
    b = BatchReport(class_id=k.id, class_name="测试班")
    session.add(b)
    await session.flush()
    return b, s


class TestScores:
    async def test_upsert_idempotent(self, db_session):
        await dim_svc.ensure_default_dimensions(db_session)
        b, s = await _make_batch(db_session)
        payload = {str(s.id): {"1": 4.0, "2": 3.5}}
        n1 = await score_svc.upsert_scores(db_session, b.id, payload)
        assert n1 == 2
        n2 = await score_svc.upsert_scores(db_session, b.id, payload)
        assert n2 == 2  # 重复写入仍是 2 条（更新而非新增）
        result = await score_svc.get_scores(db_session, b.id)
        assert result["scores"][str(s.id)]["1"] == 4.0
        # 库里只有 2 条
        from sqlalchemy import select, func
        from backend.models import ScoreRecord
        cnt = (await db_session.execute(
            select(func.count()).select_from(ScoreRecord).where(ScoreRecord.batch_id == b.id)
        )).scalar_one()
        assert cnt == 2

    async def test_update_existing(self, db_session):
        await dim_svc.ensure_default_dimensions(db_session)
        b, s = await _make_batch(db_session)
        await score_svc.upsert_scores(db_session, b.id, {str(s.id): {"1": 4.0}})
        await score_svc.upsert_scores(db_session, b.id, {str(s.id): {"1": 2.5}})
        result = await score_svc.get_scores(db_session, b.id)
        assert result["scores"][str(s.id)]["1"] == 2.5

    @pytest.mark.parametrize("bad", [-0.1, 5.1, 99])
    async def test_out_of_range(self, db_session, bad):
        await dim_svc.ensure_default_dimensions(db_session)
        b, s = await _make_batch(db_session)
        with pytest.raises(ScoreValidationError):
            await score_svc.upsert_scores(db_session, b.id, {str(s.id): {"1": bad}})

    async def test_invalid_dimension(self, db_session):
        await dim_svc.ensure_default_dimensions(db_session)
        b, s = await _make_batch(db_session)
        with pytest.raises(ScoreValidationError):
            await score_svc.upsert_scores(db_session, b.id, {str(s.id): {"999": 3.0}})

    async def test_default_dimensions_present(self, db_session):
        await dim_svc.ensure_default_dimensions(db_session)
        b, s = await _make_batch(db_session)
        result = await score_svc.get_scores(db_session, b.id)
        assert len(result["dimensions"]) == 5
        # 未打分的维度不应出现在 scores 映射里
        assert result["scores"] == {}
