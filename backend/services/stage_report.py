"""阶段性课程报告业务层（P5）。"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.models import BatchReport, Class, StageReport, Student, StudentClass
from backend.utils.logger import get_logger

log = get_logger(__name__)


class StageReportNotFoundError(Exception):
    def __init__(self, report_id: int):
        self.report_id = report_id
        super().__init__(f"阶段报告不存在: id={report_id}")


def _load_json(value: str | None, default):
    if not value:
        return default
    try:
        parsed = json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return default
    return parsed if isinstance(parsed, type(default)) else default


async def collect_last_lessons(
    session: AsyncSession, student_id: int, limit: int = 10
) -> list[dict[str, Any]]:
    """取该生最近 N 个有评价的 BatchReport（按日期升序返回）。"""
    rows = (
        await session.execute(
            select(BatchReport).order_by(
                BatchReport.course_date.asc(), BatchReport.id.asc()
            )
        )
    ).scalars().all()
    key = str(student_id)
    mine: list[BatchReport] = []
    for batch in rows:
        evals = _load_json(batch.evaluations, {})
        if isinstance(evals, dict) and key in evals:
            mine.append(batch)
    mine = mine[-limit:]
    return [
        {
            "lesson_name": batch.course_topic or "",
            "knowledge_points": _load_json(batch.knowledge_points, []),
            "course_date": batch.course_date or "",
            "batch_id": batch.id,
        }
        for batch in mine
    ]


async def collect_class_lessons(
    session: AsyncSession, class_id: int, limit: int = 10
) -> list[dict[str, Any]]:
    """取该班最近 N 节课作为阶段报告统一基准（按日期升序返回）。

    每条保留 evaluations 映射，供逐生判断该节是否参加/有评价。
    与 collect_last_lessons 的个人口径不同：这里先按班级取课，再逐生对齐。
    """
    rows = (
        await session.execute(
            select(BatchReport)
            .where(BatchReport.class_id == class_id)
            .order_by(BatchReport.course_date.asc(), BatchReport.id.asc())
        )
    ).scalars().all()
    base = rows[-limit:] if limit > 0 else []
    out: list[dict[str, Any]] = []
    for batch in base:
        evals = _load_json(batch.evaluations, {})
        out.append({
            "lesson_name": batch.course_topic or "",
            "knowledge_points": _load_json(batch.knowledge_points, []),
            "course_date": batch.course_date or "",
            "batch_id": batch.id,
            "evaluations": evals if isinstance(evals, dict) else {},
        })
    return out


async def list_class_students(
    session: AsyncSession, class_id: int
) -> list[Student]:
    """在班学生 = student_classes(left_at IS NULL) ∪ students.class_id，去重。"""
    active_ids = select(StudentClass.student_id).where(
        StudentClass.class_id == class_id,
        StudentClass.left_at.is_(None),
    )
    stmt = (
        select(Student)
        .where(or_(Student.class_id == class_id, Student.id.in_(active_ids)))
        .distinct()
        .order_by(Student.id.asc())
    )
    return list((await session.execute(stmt)).scalars().all())


async def _trend_summary(session: AsyncSession, student_id: int) -> str:
    """给阶段评价 prompt 用的五维趋势摘要（无评分时返回空串）。"""
    try:
        from backend.services.growth import build_growth

        growth = await build_growth(session, student_id, eval_limit=10)
        dim_names = {d["id"]: d["name"] for d in growth.get("dimensions", [])}
        parts: list[str] = []
        # 取最近一次有评分的记录，和最早一次对比
        scored = [p for p in growth.get("series", []) if p.get("scores")]
        if not scored:
            return ""
        latest = scored[-1]["scores"]
        first = scored[0]["scores"]
        for dim_id, name in dim_names.items():
            key = str(dim_id)
            if key not in latest:
                continue
            now = float(latest[key])
            before = float(first.get(key, now))
            delta = now - before
            if delta > 0.25:
                parts.append(f"{name}：{before:.1f}→{now:.1f}，明显进步")
            elif delta < -0.25:
                parts.append(f"{name}：{before:.1f}→{now:.1f}，略有回落")
            else:
                parts.append(f"{name}：保持 {now:.1f}")
        return "；".join(parts)
    except Exception as e:
        log.warning("阶段报告五维趋势读取失败: student=%s err=%s", student_id, e)
        return ""


async def _generate_evaluation(
    session: AsyncSession,
    student_id: int,
    student_name: str,
    lessons: list[dict[str, Any]],
    period_label: str,
) -> tuple[str, str | None]:
    """调用独立 prompt 生成阶段评价；失败返回空串 + error。"""
    if not lessons:
        return "", "该学生暂无课程记录，无法生成阶段评价"
    try:
        from backend.llm.base import get_provider
        from backend.services.ai_conversation import AIConversation

        provider = get_provider(get_settings().llm)
        conv = AIConversation(provider)
        trend = await _trend_summary(session, student_id)
        text = await conv.generate_stage_evaluation(
            student_name=student_name,
            lessons=lessons,
            period_label=period_label,
            trend_summary=trend,
        )
        if not text:
            return "", "AI 未返回评价内容，请手动填写"
        return text, None
    except Exception as e:
        log.exception("阶段评价生成失败: %s", e)
        return "", f"AI 生成失败: {e}"


async def generate_stage_reports(
    session: AsyncSession,
    *,
    class_id: int,
    period_label: str = "",
    limit: int = 10,
    use_ai: bool = True,
    student_ids: list[int] | None = None,
    template_id: str = "stage_default",
) -> list[dict[str, Any]]:
    """按班级逐生生成阶段报告；已存在同班同学生同阶段则更新。"""
    klass = await session.get(Class, class_id)
    if klass is None:
        raise ValueError(f"班级不存在: id={class_id}")

    students = await list_class_students(session, class_id)
    if student_ids:
        wanted = set(student_ids)
        students = [s for s in students if s.id in wanted]

    # 班级统一基准：最近 limit 节课；逐生对齐，缺席的显式占位，保证每人都是 10 行
    base_lessons = await collect_class_lessons(session, class_id, limit=limit)

    results: list[dict[str, Any]] = []
    for student in students:
        key = str(student.id)
        lessons: list[dict[str, Any]] = []
        for lesson in base_lessons:
            has_record = key in lesson["evaluations"]
            lessons.append({
                "lesson_name": lesson["lesson_name"],
                "knowledge_points": (
                    lesson["knowledge_points"] if has_record
                    else ["未参加 / 无评价记录"]
                ),
                "course_date": lesson["course_date"],
                "batch_id": lesson["batch_id"],
                "status": "attended" if has_record else "missing",
            })
        present = [item for item in lessons if item["status"] != "missing"]
        error: str | None = None
        evaluation = ""
        if use_ai:
            # 只把真实有评价的课交给 AI，避免把占位行当成知识点写进评价
            evaluation, error = await _generate_evaluation(
                session, student.id, student.name, present, period_label
            )

        existing = (
            await session.execute(
                select(StageReport).where(
                    StageReport.class_id == class_id,
                    StageReport.student_id == student.id,
                    StageReport.period_label == (period_label or ""),
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            record = StageReport(
                class_id=class_id,
                student_id=student.id,
                period_label=period_label or "",
                lessons_snapshot=json.dumps(lessons, ensure_ascii=False),
                evaluation=evaluation,
                status="draft",
                template_id=template_id or "stage_default",
            )
            session.add(record)
        else:
            record = existing
            record.lessons_snapshot = json.dumps(lessons, ensure_ascii=False)
            record.evaluation = evaluation or record.evaluation
            record.template_id = template_id or "stage_default"
            record.updated_at = datetime.now(UTC)

        await session.commit()
        await session.refresh(record)
        results.append({
            "student_id": student.id,
            "student_name": student.name,
            "stage_report_id": record.id,
            "evaluation": record.evaluation,
            "lesson_count": len(lessons),
            "attended_count": len(present),
            "missing_count": len(lessons) - len(present),
            "error": error,
        })
        log.info(
            "阶段报告生成: class=%s student=%s lessons=%s attended=%s missing=%s error=%s",
            class_id, student.id, len(lessons), len(present), len(lessons) - len(present), error,
        )
    return results


async def list_stage_reports(
    session: AsyncSession,
    *,
    class_id: int | None = None,
    student_id: int | None = None,
    period_label: str | None = None,
) -> list[dict[str, Any]]:
    stmt = select(StageReport)
    if class_id is not None:
        stmt = stmt.where(StageReport.class_id == class_id)
    if student_id is not None:
        stmt = stmt.where(StageReport.student_id == student_id)
    if period_label is not None:
        stmt = stmt.where(StageReport.period_label == period_label)
    stmt = stmt.order_by(StageReport.created_at.desc(), StageReport.id.desc())
    records = list((await session.execute(stmt)).scalars().all())

    from backend.schemas.stage_report import to_read_dict

    out: list[dict[str, Any]] = []
    for record in records:
        student = await session.get(Student, record.student_id)
        klass = await session.get(Class, record.class_id)
        out.append(to_read_dict(
            record,
            student_name=student.name if student else "",
            class_name=klass.name if klass else "",
        ))
    return out


async def get_stage_report(
    session: AsyncSession, report_id: int
) -> StageReport:
    record = await session.get(StageReport, report_id)
    if record is None:
        raise StageReportNotFoundError(report_id)
    return record


async def update_stage_report(
    session: AsyncSession, report_id: int, data: dict[str, Any]
) -> StageReport:
    record = await get_stage_report(session, report_id)
    for key in ("evaluation", "period_label", "status", "template_id"):
        if key in data and data[key] is not None:
            setattr(record, key, data[key])
    record.updated_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(record)
    return record


async def regenerate_evaluation(
    session: AsyncSession, report_id: int
) -> tuple[str, str | None]:
    record = await get_stage_report(session, report_id)
    student = await session.get(Student, record.student_id)
    if student is None:
        return "", "学生不存在，无法重生成"
    lessons = _load_json(record.lessons_snapshot, [])
    # 班级统一口径下快照含缺席占位，重生成评价时只喂真实有评价的课
    lessons = [
        item for item in lessons
        if isinstance(item, dict) and item.get("status") != "missing"
    ]
    evaluation, error = await _generate_evaluation(
        session, student.id, student.name, lessons, record.period_label or ""
    )
    if evaluation:
        await update_stage_report(session, report_id, {"evaluation": evaluation})
    return evaluation, error
