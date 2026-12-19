"""学生-班级关联（双写 / 转班 / 退课 / 加班）单元测试。"""
from __future__ import annotations

import pytest

from backend.models import Class, Student
from backend.models.student_class import StudentClass
from backend.schemas.student import StudentCreate
from backend.services import students as svc
from sqlalchemy import select

pytestmark = pytest.mark.asyncio


async def _seed_class(db_session, name: str) -> Class:
    klass = Class(name=name)
    db_session.add(klass)
    await db_session.flush()
    return klass


class TestStudentClasses:
    async def test_create_student_writes_primary_link(self, db_session) -> None:
        klass = await _seed_class(db_session, "A班")
        student = await svc.create_student(
            db_session, StudentCreate(name="小明", class_id=klass.id)
        )
        links = (await db_session.execute(
            select(StudentClass).where(StudentClass.student_id == student.id)
        )).scalars().all()
        assert len(links) == 1
        assert links[0].class_id == klass.id
        assert links[0].is_primary == 1
        assert links[0].left_at is None

    async def test_transfer_closes_old_link_and_opens_new(self, db_session) -> None:
        a = await _seed_class(db_session, "A班")
        b = await _seed_class(db_session, "B班")
        student = await svc.create_student(
            db_session, StudentCreate(name="小明", class_id=a.id)
        )
        await svc.transfer_student(db_session, student.id, b.id)
        links = (await db_session.execute(
            select(StudentClass).where(StudentClass.student_id == student.id)
        )).scalars().all()
        assert len(links) == 2
        old = next(x for x in links if x.class_id == a.id)
        new = next(x for x in links if x.class_id == b.id)
        assert old.left_at is not None and old.is_primary == 0
        assert new.left_at is None and new.is_primary == 1
        assert student.class_id == b.id

    async def test_unenroll_sets_class_id_none(self, db_session) -> None:
        a = await _seed_class(db_session, "A班")
        student = await svc.create_student(
            db_session, StudentCreate(name="小明", class_id=a.id)
        )
        await svc.unenroll_student(db_session, student.id)
        assert student.class_id is None
        links = await svc.list_student_classes(db_session, student.id)
        assert all(x["left_at"] is not None for x in links)

    async def test_enroll_second_class_keeps_primary(self, db_session) -> None:
        a = await _seed_class(db_session, "A班")
        b = await _seed_class(db_session, "B班")
        student = await svc.create_student(
            db_session, StudentCreate(name="小明", class_id=a.id)
        )
        await svc.enroll_student(db_session, student.id, b.id)
        assert student.class_id == a.id  # 主班未变
        links = await svc.list_student_classes(db_session, student.id)
        active = [x for x in links if x["left_at"] is None]
        assert len(active) == 2
        assert sum(1 for x in active if x["is_primary"] == 1) == 1

    async def test_transfer_is_idempotent(self, db_session) -> None:
        a = await _seed_class(db_session, "A班")
        b = await _seed_class(db_session, "B班")
        student = await svc.create_student(
            db_session, StudentCreate(name="小明", class_id=a.id)
        )
        await svc.transfer_student(db_session, student.id, b.id)
        await svc.transfer_student(db_session, student.id, b.id)  # 重复转同班
        links = (await db_session.execute(
            select(StudentClass).where(
                StudentClass.student_id == student.id,
                StudentClass.class_id == b.id,
            )
        )).scalars().all()
        assert len(links) == 1  # 唯一约束，未重复插入
        assert links[0].left_at is None
