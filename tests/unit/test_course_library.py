"""课程库服务单元测试：逐级约束 / 搜索。"""
from __future__ import annotations

import pytest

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
