"""P5 阶段报告取数单元测试。"""
from __future__ import annotations

import json
from datetime import datetime

import pytest

from backend.models import BatchReport, Class, Student, StudentClass
from backend.services.stage_report import (
    collect_class_lessons,
    collect_last_lessons,
    generate_stage_reports,
    list_class_students,
    list_stage_reports,
)

pytestmark = pytest.mark.asyncio


async def _seed(db_session, dates: list[str], *, student_id: int = 1):
    klass = Class(name="测试班")
    db_session.add(klass)
    await db_session.flush()
    for date in dates:
        batch = BatchReport(
            class_id=klass.id,
            class_name="测试班",
            course_date=date,
            course_topic=f"课程{date}",
            project_folder="",
            knowledge_points=json.dumps([f"知识点{date}"], ensure_ascii=False),
            evaluations=json.dumps({str(student_id): {"name": "小明", "evaluation": "好"}}),
        )
        db_session.add(batch)
    await db_session.commit()
    return klass


class TestCollectLastLessons:
    async def test_returns_ascending_and_limits(self, db_session):
        await _seed(db_session, ["2026-01-01", "2026-02-01", "2026-03-01"])
        lessons = await collect_last_lessons(db_session, 1, limit=2)
        assert [row["course_date"] for row in lessons] == ["2026-02-01", "2026-03-01"]
        assert lessons[0]["knowledge_points"] == ["知识点2026-02-01"]

    async def test_only_batches_with_student_evaluation(self, db_session):
        await _seed(db_session, ["2026-01-01", "2026-03-01"])
        # 另一学生的课不应被算进来
        db_session.add(BatchReport(
            class_id=1, class_name="测试班", course_date="2026-02-01",
            course_topic="其他学生", project_folder="",
            evaluations=json.dumps({"999": {"name": "别人", "evaluation": "好"}}),
        ))
        await db_session.commit()
        lessons = await collect_last_lessons(db_session, 1)
        assert len(lessons) == 2
        assert all("其他学生" not in row["lesson_name"] for row in lessons)

    async def test_fewer_than_limit_returns_actual(self, db_session):
        await _seed(db_session, ["2026-01-01"])
        lessons = await collect_last_lessons(db_session, 1, limit=10)
        assert len(lessons) == 1


class TestCollectClassLessons:
    async def test_baseline_is_last_n_class_batches(self, db_session):
        klass = await _seed(db_session, ["2026-01-01", "2026-02-01", "2026-03-01"])
        rows = await collect_class_lessons(db_session, klass.id, limit=2)
        assert [r["course_date"] for r in rows] == ["2026-02-01", "2026-03-01"]
        assert "1" in rows[0]["evaluations"]

    async def test_generate_fills_missing_rows_to_limit(self, db_session):
        klass = Class(name="测试班")
        db_session.add(klass)
        await db_session.flush()
        student = Student(name="小明", class_id=klass.id)
        db_session.add(student)
        await db_session.flush()
        sid = str(student.id)
        dates = ["2026-01-01", "2026-02-01", "2026-03-01"]
        for date in dates:
            evals = {sid: {"name": "小明", "evaluation": "好"}} if date != dates[0] else {}
            db_session.add(BatchReport(
                class_id=klass.id, class_name="测试班", course_date=date,
                course_topic=f"课程{date}", project_folder="",
                knowledge_points=json.dumps([f"知识点{date}"], ensure_ascii=False),
                evaluations=json.dumps(evals, ensure_ascii=False),
            ))
        await db_session.commit()

        items = await generate_stage_reports(
            db_session, class_id=klass.id, period_label="P", limit=3, use_ai=False
        )
        assert len(items) == 1
        assert items[0]["lesson_count"] == 3
        assert items[0]["attended_count"] == 2
        assert items[0]["missing_count"] == 1

        rows = await list_stage_reports(db_session, class_id=klass.id)
        snapshot = rows[0]["lessons_snapshot"]
        assert [r["status"] for r in snapshot] == ["missing", "attended", "attended"]
        assert snapshot[0]["knowledge_points"] == ["未参加 / 无评价记录"]
        assert rows[0]["missing_count"] == 1


class TestClassRoster:
    async def test_union_of_primary_and_active_membership(self, db_session):
        klass = Class(name="测试班")
        db_session.add(klass)
        await db_session.flush()
        primary = Student(name="主班学生", class_id=klass.id)
        extra = Student(name="加班学生")
        left = Student(name="已退课学生")
        db_session.add_all([primary, extra, left])
        await db_session.flush()
        db_session.add_all([
            StudentClass(student_id=extra.id, class_id=klass.id),
            StudentClass(
                student_id=left.id, class_id=klass.id,
                left_at=datetime(2026, 1, 1, 0, 0, 0),
            ),
        ])
        await db_session.commit()

        names = [s.name for s in await list_class_students(db_session, klass.id)]
        assert "主班学生" in names
        assert "加班学生" in names
        assert "已退课学生" not in names
        assert names.count("主班学生") == 1  # 去重
