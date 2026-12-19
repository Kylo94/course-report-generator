"""学生业务逻辑层。"""
from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from backend.models import Class, Student
from backend.models.student_class import StudentClass
from backend.schemas.student import StudentCreate, StudentUpdate
from backend.utils.logger import get_logger

log = get_logger(__name__)


class StudentNotFoundError(Exception):
    """学生不存在。"""

    def __init__(self, student_id: int):
        self.student_id = student_id
        super().__init__(f"学生不存在: id={student_id}")


class ClassNotFoundError(Exception):
    """班级不存在。"""

    def __init__(self, class_id: int):
        self.class_id = class_id
        super().__init__(f"班级不存在: id={class_id}")


async def _ensure_link(
    session: AsyncSession, student_id: int, class_id: int, *, primary: bool
) -> StudentClass:
    """upsert 一条在班关联（幂等）：存在则复活（left_at=None）。"""
    row = (await session.execute(
        select(StudentClass).where(
            StudentClass.student_id == student_id,
            StudentClass.class_id == class_id,
        )
    )).scalar_one_or_none()
    if row is None:
        row = StudentClass(
            student_id=student_id, class_id=class_id, is_primary=1 if primary else 0
        )
        session.add(row)
    else:
        row.left_at = None
        if primary:
            row.is_primary = 1
    return row


async def create_student(session: AsyncSession, data: StudentCreate) -> Student:
    """创建学生。"""
    if data.class_id is not None:
        klass = await session.get(Class, data.class_id)
        if klass is None:
            raise ClassNotFoundError(data.class_id)

    student = Student(**data.model_dump())
    session.add(student)
    await session.flush()  # 拿到 student.id 后再写关联
    if student.class_id is not None:
        await _ensure_link(session, student.id, student.class_id, primary=True)
    await session.commit()
    await session.refresh(student)
    log.info("学生已创建: id=%s name=%s", student.id, student.name)
    return student


async def get_student(session: AsyncSession, student_id: int) -> Student:
    """获取单个学生。"""
    student = await session.get(Student, student_id)
    if student is None:
        raise StudentNotFoundError(student_id)
    return student


async def list_students(
    session: AsyncSession,
    *,
    class_id: int | None = None,
    base_level: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[Sequence[Student], int]:
    """获取学生列表（分页 + 过滤）。"""
    stmt = select(Student)
    count_stmt = select(func.count()).select_from(Student)

    if class_id is not None:
        stmt = stmt.where(Student.class_id == class_id)
        count_stmt = count_stmt.where(Student.class_id == class_id)
    if base_level is not None:
        stmt = stmt.where(Student.base_level == base_level)
        count_stmt = count_stmt.where(Student.base_level == base_level)
    if keyword:
        kw = f"%{keyword}%"
        stmt = stmt.where(Student.name.like(kw))
        count_stmt = count_stmt.where(Student.name.like(kw))

    total = (await session.execute(count_stmt)).scalar_one()
    offset = (page - 1) * page_size
    stmt = stmt.order_by(Student.id.desc()).offset(offset).limit(page_size)
    result = await session.execute(stmt)
    items = result.scalars().all()
    return items, total


async def update_student(
    session: AsyncSession, student_id: int, data: StudentUpdate
) -> Student:
    """更新学生。class_id 变化时同步 student_classes 主班关联。"""
    student = await get_student(session, student_id)

    update_data = data.model_dump(exclude_unset=True)
    class_changed = "class_id" in update_data and update_data["class_id"] != student.class_id
    new_class_id = update_data.get("class_id")

    if class_changed and new_class_id is not None:
        klass = await session.get(Class, new_class_id)
        if klass is None:
            raise ClassNotFoundError(new_class_id)

    for key, value in update_data.items():
        setattr(student, key, value)

    if class_changed:
        # 关闭旧主班关联（软删）
        old_links = (await session.execute(
            select(StudentClass).where(
                StudentClass.student_id == student_id,
                StudentClass.left_at.is_(None),
            )
        )).scalars().all()
        now = datetime.now()
        for link in old_links:
            if link.is_primary:
                link.left_at = now
                link.is_primary = 0
        if new_class_id is not None:
            await _ensure_link(session, student_id, new_class_id, primary=True)

    await session.commit()
    await session.refresh(student)
    log.info("学生已更新: id=%s", student_id)
    return student


async def delete_student(session: AsyncSession, student_id: int) -> None:
    """删除学生（显式清理班级关联）。"""
    from sqlalchemy import delete as sa_delete

    student = await get_student(session, student_id)
    await session.execute(
        sa_delete(StudentClass).where(StudentClass.student_id == student_id)
    )
    await session.delete(student)
    await session.commit()
    log.info("学生已删除: id=%s", student_id)


async def batch_delete_students(
    session: AsyncSession, student_ids: list[int]
) -> int:
    """批量删除学生。返回实际删除的条数。"""
    from sqlalchemy import delete as sa_delete

    from backend.models.student import Student

    await session.execute(
        sa_delete(StudentClass).where(StudentClass.student_id.in_(student_ids))
    )
    result = await session.execute(
        sa_delete(Student).where(Student.id.in_(student_ids))
    )
    await session.commit()
    deleted = result.rowcount
    log.info("批量删除学生: ids=%s count=%d", student_ids, deleted)
    return deleted


async def batch_create_students(
    session: AsyncSession, data_list: list[StudentCreate]
) -> list[Student]:
    """批量创建学生（事务内）。"""
    # 预校验 class_id
    class_ids = {d.class_id for d in data_list if d.class_id is not None}
    if class_ids:
        stmt = select(Class.id).where(Class.id.in_(class_ids))
        existing = set((await session.execute(stmt)).scalars().all())
        missing = class_ids - existing
        if missing:
            raise ClassNotFoundError(next(iter(missing)))

    students = [Student(**d.model_dump()) for d in data_list]
    session.add_all(students)
    await session.flush()  # 拿到所有 id 后再写关联
    for s in students:
        if s.class_id is not None:
            await _ensure_link(session, s.id, s.class_id, primary=True)
    await session.commit()
    for s in students:
        await session.refresh(s)
    log.info("批量创建学生: %d 条", len(students))
    return students


async def transfer_student(
    session: AsyncSession, student_id: int, target_class_id: int | None
) -> Student:
    """转班：关闭全部在班关联 → 加入目标班并设为主班。

    target=None 即退课/休课（v1.5 #33：学生与班级可解绑）。
    """
    student = await get_student(session, student_id)
    if target_class_id is not None:
        if await session.get(Class, target_class_id) is None:
            raise ClassNotFoundError(target_class_id)

    active = (await session.execute(
        select(StudentClass).where(
            StudentClass.student_id == student_id,
            StudentClass.left_at.is_(None),
        )
    )).scalars().all()
    now = datetime.now()
    for link in active:
        link.left_at = now
        link.is_primary = 0

    if target_class_id is not None:
        await _ensure_link(session, student_id, target_class_id, primary=True)
        student.class_id = target_class_id
    else:
        student.class_id = None

    await session.commit()
    await session.refresh(student)
    log.info("学生转班: id=%s -> class=%s", student_id, target_class_id)
    return student


async def unenroll_student(session: AsyncSession, student_id: int) -> Student:
    """退课/休课：转班到 None，保留历史归属。"""
    return await transfer_student(session, student_id, None)


async def enroll_student(session: AsyncSession, student_id: int, class_id: int) -> Student:
    """加入第二个班（不改变主班 / students.class_id）。"""
    student = await get_student(session, student_id)
    if await session.get(Class, class_id) is None:
        raise ClassNotFoundError(class_id)
    await _ensure_link(session, student_id, class_id, primary=False)
    await session.commit()
    log.info("学生加入第二班: id=%s -> class=%s", student_id, class_id)
    return student


async def list_student_classes(session: AsyncSession, student_id: int) -> list[dict]:
    """列出学生全部班级归属（含已离开的历史记录）。"""
    await get_student(session, student_id)  # 校验存在
    rows = (await session.execute(
        select(StudentClass, Class.name)
        .join(Class, StudentClass.class_id == Class.id)
        .where(StudentClass.student_id == student_id)
        .order_by(StudentClass.is_primary.desc(), StudentClass.id.asc())
    )).all()
    return [
        {
            "class_id": link.class_id,
            "class_name": class_name,
            "is_primary": link.is_primary,
            "left_at": link.left_at,
        }
        for link, class_name in rows
    ]


async def export_students_csv(
    session: AsyncSession,
    *,
    class_id: int | None = None,
    base_level: str | None = None,
    keyword: str | None = None,
) -> str:
    """导出学生列表为 CSV（不分页，支持过滤）。

    返回 CSV 文本（UTF-8 with BOM），列名为中文。
    """
    stmt = select(Student).options(joinedload(Student.klass))

    if class_id is not None:
        stmt = stmt.where(Student.class_id == class_id)
    if base_level is not None:
        stmt = stmt.where(Student.base_level == base_level)
    if keyword:
        stmt = stmt.where(Student.name.like(f"%{keyword}%"))

    stmt = stmt.order_by(Student.id.asc())
    result = await session.execute(stmt)
    students = result.unique().scalars().all()

    output = io.StringIO()
    output.write("﻿")  # BOM for Excel compat
    writer = csv.writer(output)

    # 中文表头
    writer.writerow([
        "ID", "姓名", "年龄", "性别", "年级", "基础水平",
        "班级", "性格特点", "家长联系方式", "备注", "创建时间", "更新时间",
    ])

    now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    for s in students:
        class_name = s.klass.name if s.klass else ""
        characteristics = "、".join(s.characteristics) if s.characteristics else ""
        created = s.created_at.strftime("%Y-%m-%d %H:%M") if s.created_at else ""
        updated = s.updated_at.strftime("%Y-%m-%d %H:%M") if s.updated_at else ""

        writer.writerow([
            s.id,
            s.name,
            s.age if s.age is not None else "",
            s.gender or "",
            s.grade or "",
            s.base_level,
            class_name,
            characteristics,
            s.parent_contact or "",
            s.note or "",
            created,
            updated,
        ])

    csv_text = output.getvalue()
    log.info("导出 CSV 学生: %d 条 (class_id=%s base_level=%s keyword=%s)",
             len(students), class_id, base_level, keyword)
    return csv_text
