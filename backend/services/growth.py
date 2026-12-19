"""成长档案聚合业务逻辑层。"""
from __future__ import annotations

import json
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import BatchReport, Dimension, ScoreRecord, Student
from backend.utils.logger import get_logger

log = get_logger(__name__)


class StudentNotFoundError(Exception):
    def __init__(self, student_id: int):
        self.student_id = student_id
        super().__init__(f"学生不存在: id={student_id}")


def _parse_json(value: str | None, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return default


async def build_growth(session: AsyncSession, student_id: int, *, eval_limit: int = 20) -> dict:
    """聚合某学生的成长档案：五维曲线 + 知识点 + 课评历史。"""
    student = await session.get(Student, student_id)
    if student is None:
        raise StudentNotFoundError(student_id)

    # 当前班级名（主班）
    class_name = None
    if student.class_id is not None:
        from backend.models import Class

        klass = await session.get(Class, student.class_id)
        if klass is not None:
            class_name = klass.name

    # 所有批量报告，按 course_date、id 升序
    all_batches = (
        await session.execute(
            select(BatchReport).order_by(
                BatchReport.course_date.asc(), BatchReport.id.asc()
            )
        )
    ).scalars().all()

    # 只保留 evaluations 中含该生 key 的 batch（证明该生在场）
    key = str(student_id)
    batches = []
    for b in all_batches:
        evals = _parse_json(b.evaluations, {})
        if isinstance(evals, dict) and key in evals:
            batches.append(b)

    # 维度（含历史停用维度——历史分数仍要显示；这里取全部，按 sort_order）
    dims = (
        await session.execute(
            select(Dimension).order_by(Dimension.sort_order.asc(), Dimension.id.asc())
        )
    ).scalars().all()
    # 名称映射（停用维度也带上，旧分数可读）
    dim_names = {str(d.id): d.name for d in dims}

    # 评分记录（该生）
    score_rows = (
        await session.execute(
            select(ScoreRecord).where(ScoreRecord.student_id == student_id)
        )
    ).scalars().all()
    scores_by_batch: dict[int, dict[str, float]] = {}
    for r in score_rows:
        scores_by_batch.setdefault(r.batch_id, {})[str(r.dimension_id)] = r.score

    series = []
    for b in batches:
        series.append(
            {
                "batch_id": b.id,
                "course_date": b.course_date or "",
                "course_topic": b.course_topic or "",
                "scores": scores_by_batch.get(b.id, {}),
            }
        )

    # 知识点聚合（出现次数）
    kp_counter: Counter[str] = Counter()
    for b in batches:
        kps = _parse_json(b.knowledge_points, [])
        if isinstance(kps, list):
            for item in kps:
                if isinstance(item, str) and item.strip():
                    kp_counter[item.strip()] += 1
                elif isinstance(item, dict):
                    name = item.get("name") or item.get("kp")
                    if name and str(name).strip():
                        kp_counter[str(name).strip()] += 1
    knowledge_points = [
        {"name": name, "count": count}
        for name, count in sorted(kp_counter.items(), key=lambda x: (-x[1], x[0]))
    ]

    # 课评历史（按时间倒序，取最近 N 条）
    evaluations = []
    for b in reversed(batches):
        evals = _parse_json(b.evaluations, {})
        entry = evals.get(key) if isinstance(evals, dict) else None
        text = ""
        if isinstance(entry, dict):
            text = entry.get("evaluation") or ""
        elif isinstance(entry, str):
            text = entry
        evaluations.append(
            {
                "batch_id": b.id,
                "course_date": b.course_date or "",
                "course_topic": b.course_topic or "",
                "evaluation": text,
            }
        )
    evaluations = evaluations[:eval_limit]

    log.info(
        "成长档案聚合: student=%s lessons=%s kps=%s",
        student_id, len(batches), len(knowledge_points),
    )
    return {
        "student": {
            "id": student.id,
            "name": student.name,
            "class_name": class_name,
        },
        "total_lessons": len(batches),
        "dimensions": [
            {"id": d.id, "name": dim_names.get(str(d.id), d.name)} for d in dims
        ],
        "series": series,
        "knowledge_points": knowledge_points,
        "evaluations": evaluations,
    }
