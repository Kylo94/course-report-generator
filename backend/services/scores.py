"""五维评分业务逻辑层。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import BatchReport, Dimension, ScoreRecord, Student
from backend.utils.logger import get_logger

log = get_logger(__name__)


class ScoreValidationError(Exception):
    """评分数据非法（越界 / 维度或学生不存在）。"""


class BatchNotFoundError(Exception):
    def __init__(self, batch_id: int):
        self.batch_id = batch_id
        super().__init__(f"批量报告不存在: id={batch_id}")


async def get_scores(session: AsyncSession, batch_id: int) -> dict:
    """读取某次批量报告的评分：{dimensions:[...], scores:{sid:{did:score}}}。"""
    dims = (
        await session.execute(
            select(Dimension)
            .where(Dimension.is_active == 1)
            .order_by(Dimension.sort_order.asc(), Dimension.id.asc())
        )
    ).scalars().all()
    rows = (
        await session.execute(
            select(ScoreRecord).where(ScoreRecord.batch_id == batch_id)
        )
    ).scalars().all()
    scores: dict[str, dict[str, float]] = {}
    for r in rows:
        scores.setdefault(str(r.student_id), {})[str(r.dimension_id)] = r.score
    return {
        "dimensions": [{"id": d.id, "name": d.name} for d in dims],
        "scores": scores,
    }


async def upsert_scores(
    session: AsyncSession, batch_id: int, scores_map: dict[str, dict[str, float]]
) -> int:
    """幂等写入评分，返回写入条数。"""
    batch = await session.get(BatchReport, batch_id)
    if batch is None:
        raise BatchNotFoundError(batch_id)

    # 预载合法维度与学生
    valid_dims = set(
        (await session.execute(select(Dimension.id))).scalars().all()
    )
    valid_students = set(
        (await session.execute(select(Student.id))).scalars().all()
    )

    parsed: list[tuple[int, int, float]] = []
    for sid_str, dim_map in scores_map.items():
        try:
            sid = int(sid_str)
        except (TypeError, ValueError):
            raise ScoreValidationError(f"非法学生ID: {sid_str}")
        if sid not in valid_students:
            raise ScoreValidationError(f"学生不存在: id={sid}")
        for did_str, val in dim_map.items():
            try:
                did = int(did_str)
            except (TypeError, ValueError):
                raise ScoreValidationError(f"非法维度ID: {did_str}")
            if did not in valid_dims:
                raise ScoreValidationError(f"维度不存在: id={did}")
            score = float(val)
            if score < 0 or score > 5:
                raise ScoreValidationError(
                    f"分数越界（须 0–5）: student={sid} dim={did} score={score}"
                )
            parsed.append((sid, did, score))

    saved = 0
    for sid, did, score in parsed:
        row = await session.scalar(
            select(ScoreRecord).where(
                ScoreRecord.batch_id == batch_id,
                ScoreRecord.student_id == sid,
                ScoreRecord.dimension_id == did,
            )
        )
        if row is None:
            session.add(
                ScoreRecord(
                    batch_id=batch_id, student_id=sid, dimension_id=did, score=score
                )
            )
        else:
            row.score = score
        saved += 1
    await session.commit()
    log.info("评分已写入: batch=%s 条数=%s", batch_id, saved)
    return saved
