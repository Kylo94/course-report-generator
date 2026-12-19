"""课程库服务单元测试：逐级约束 / 知识点整合 / 自动登记。"""
from __future__ import annotations

import json

import pytest

from backend.models import BatchReport, Class
from backend.services import course_library as svc
from backend.services.course_library import CourseNameConflict, CourseNotFoundError

pytestmark = pytest.mark.asyncio


async def _tree(session):
    st = await svc.create_stage(session, "Python", "Level 1")
    ch = await svc.create_chapter(session, st.id, "第一章 基础")
    return st, ch


class TestCourseLibrary:
    async def test_hierarchy_required(self, db_session):
        with pytest.raises(CourseNotFoundError):
            await svc.create_chapter(db_session, 99999, "孤儿章")
        with pytest.raises(CourseNotFoundError):
            await svc.create_lesson(db_session, chapter_id=99999, name="孤儿节")

    async def test_duplicate_name(self, db_session):
        st, ch = await _tree(db_session)
        with pytest.raises(CourseNameConflict):
            await svc.create_chapter(db_session, st.id, "第一章 基础")
        await svc.create_lesson(db_session, chapter_id=ch.id, name="第1课")
        with pytest.raises(CourseNameConflict):
            await svc.create_lesson(db_session, chapter_id=ch.id, name="第1课")

    async def test_auto_register_creates_lesson(self, db_session):
        k = Class(name="测试班")
        db_session.add(k)
        await db_session.flush()
        b = BatchReport(
            class_id=k.id, class_name="测试班",
            course_topic="循环结构",
            knowledge_points=json.dumps(["for 循环", "while 循环"], ensure_ascii=False),
        )
        db_session.add(b)
        await db_session.flush()
        r = await svc.auto_register_from_batch(db_session, b)
        assert r["created"] is True
        assert r["lesson_id"] > 0
        ls = await svc.get_lesson(db_session, r["lesson_id"])
        assert ls.name == "循环结构"
        assert ls.source == "auto"
        assert json.loads(ls.knowledge_points) == ["for 循环", "while 循环"]

    async def test_auto_register_merges_kp(self, db_session):
        st, ch = await _tree(db_session)
        ls = await svc.create_lesson(
            db_session, chapter_id=ch.id, name="循环结构",
            knowledge_points=["for 循环"],
        )
        k = Class(name="测试班")
        db_session.add(k)
        await db_session.flush()
        b = BatchReport(
            class_id=k.id, class_name="测试班", course_topic="循环结构",
            knowledge_points=json.dumps(["for 循环", "while 循环"], ensure_ascii=False),
        )
        db_session.add(b)
        await db_session.flush()
        r = await svc.auto_register_from_batch(db_session, b)
        assert r["created"] is False
        assert r["added"] == ["while 循环"]
        assert json.loads((await svc.get_lesson(db_session, ls.id)).knowledge_points) == [
            "for 循环", "while 循环"
        ]

    async def test_auto_register_idempotent(self, db_session):
        st, ch = await _tree(db_session)
        ls = await svc.create_lesson(
            db_session, chapter_id=ch.id, name="循环结构",
            knowledge_points=["for 循环"],
        )
        k = Class(name="测试班")
        db_session.add(k)
        await db_session.flush()
        b = BatchReport(
            class_id=k.id, class_name="测试班", course_topic="循环结构",
            knowledge_points=json.dumps(["for 循环"], ensure_ascii=False),
        )
        db_session.add(b)
        await db_session.flush()
        r = await svc.auto_register_from_batch(db_session, b)
        assert r["added"] == []
        assert r["removed_pending"] == []
        assert r["needs_confirm"] is False

    async def test_auto_register_removed_pending(self, db_session):
        st, ch = await _tree(db_session)
        await svc.create_lesson(
            db_session, chapter_id=ch.id, name="循环结构",
            knowledge_points=["for 循环", "循环嵌套"],
        )
        k = Class(name="测试班")
        db_session.add(k)
        await db_session.flush()
        b = BatchReport(
            class_id=k.id, class_name="测试班", course_topic="循环结构",
            knowledge_points=json.dumps(["for 循环"], ensure_ascii=False),
        )
        db_session.add(b)
        await db_session.flush()
        r = await svc.auto_register_from_batch(db_session, b)
        assert r["removed_pending"] == ["循环嵌套"]
        assert r["needs_confirm"] is True

    async def test_search(self, db_session):
        st, ch = await _tree(db_session)
        await svc.create_lesson(
            db_session, chapter_id=ch.id, name="第3课 循环结构",
            knowledge_points=["for 循环", "while 循环"],
        )
        r = await svc.search_lessons(db_session, "循环")
        assert len(r) == 1
        assert r[0]["path"]["course_type"] == "Python"
        assert r[0]["path"]["stage"] == "Level 1"
        assert "for 循环" in r[0]["knowledge_points"]
