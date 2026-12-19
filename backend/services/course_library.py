"""课程库业务逻辑层：三级 CRUD / 搜索 / 自动登记 / 文件夹导入 / AI 识别。"""
from __future__ import annotations

import json
import re
from pathlib import Path

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import BatchReport, CourseChapter, CourseLesson, CourseStage
from backend.utils.logger import get_logger

log = get_logger(__name__)

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
SHOWCASE_RE = re.compile(r"^展示")
PROCESS_RE = re.compile(r"^过程")


class CourseNotFoundError(Exception):
    """上级不存在（跳级建章/节）。"""

    def __init__(self, what: str, id_: int):
        self.what = what
        self.id = id_
        super().__init__(f"{what}不存在: id={id_}")


class CourseNameConflict(Exception):
    def __init__(self, name: str):
        self.name = name
        super().__init__(f"名称已存在: {name}")


def _parse_kps(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        data = json.loads(value)
        return [str(x) for x in data] if isinstance(data, list) else []
    except (ValueError, TypeError):
        return []


def _dump_kps(kps: list[str]) -> str:
    return json.dumps(kps, ensure_ascii=False)


# ---------- 阶段 ----------
async def list_stages(
    session: AsyncSession, course_type: str | None = None
) -> list[CourseStage]:
    stmt = select(CourseStage)
    if course_type:
        stmt = stmt.where(CourseStage.course_type == course_type)
    stmt = stmt.order_by(CourseStage.course_type, CourseStage.sort_order, CourseStage.id)
    return list((await session.execute(stmt)).scalars().all())


async def create_stage(
    session, course_type: str, name: str, sort_order: int | None = None
) -> CourseStage:
    exists = await session.scalar(
        select(CourseStage).where(
            CourseStage.course_type == course_type, CourseStage.name == name
        )
    )
    if exists is not None:
        raise CourseNameConflict(f"{course_type}/{name}")
    if sort_order is None:
        mx = await session.scalar(
            select(func.max(CourseStage.sort_order)).where(
                CourseStage.course_type == course_type
            )
        ) or 0
        sort_order = mx + 1
    s = CourseStage(course_type=course_type, name=name, sort_order=sort_order)
    session.add(s)
    await session.commit()
    await session.refresh(s)
    return s


async def get_stage(session, stage_id: int) -> CourseStage:
    s = await session.get(CourseStage, stage_id)
    if s is None:
        raise CourseNotFoundError("阶段", stage_id)
    return s


async def update_stage(session, stage_id: int, *, name=None, sort_order=None) -> CourseStage:
    s = await get_stage(session, stage_id)
    if name is not None:
        s.name = name
    if sort_order is not None:
        s.sort_order = sort_order
    await session.commit()
    await session.refresh(s)
    return s


async def delete_stage(session, stage_id: int) -> None:
    """级联删章、节（FK 关闭时显式删除）。"""
    s = await get_stage(session, stage_id)
    chapters = (
        await session.execute(
            select(CourseChapter).where(CourseChapter.stage_id == stage_id)
        )
    ).scalars().all()
    for ch in chapters:
        await session.execute(
            sa_delete(CourseLesson).where(
                CourseLesson.chapter_id == ch.id
            )
        )
    await session.execute(
        sa_delete(CourseChapter).where(
            CourseChapter.stage_id == stage_id
        )
    )
    await session.delete(s)
    await session.commit()
    log.info("阶段已删除: id=%s（含 %d 章）", stage_id, len(chapters))


# ---------- 章 ----------
async def list_chapters(session, stage_id: int) -> list[CourseChapter]:
    return list(
        (
            await session.execute(
                select(CourseChapter)
                .where(CourseChapter.stage_id == stage_id)
                .order_by(CourseChapter.sort_order, CourseChapter.id)
            )
        ).scalars().all()
    )


async def create_chapter(
    session, stage_id: int, name: str, sort_order: int | None = None
) -> CourseChapter:
    await get_stage(session, stage_id)  # 必须逐级
    exists = await session.scalar(
        select(CourseChapter).where(
            CourseChapter.stage_id == stage_id, CourseChapter.name == name
        )
    )
    if exists is not None:
        raise CourseNameConflict(name)
    if sort_order is None:
        mx = await session.scalar(
            select(func.max(CourseChapter.sort_order)).where(
                CourseChapter.stage_id == stage_id
            )
        ) or 0
        sort_order = mx + 1
    ch = CourseChapter(stage_id=stage_id, name=name, sort_order=sort_order)
    session.add(ch)
    await session.commit()
    await session.refresh(ch)
    return ch


async def get_chapter(session, chapter_id: int) -> CourseChapter:
    ch = await session.get(CourseChapter, chapter_id)
    if ch is None:
        raise CourseNotFoundError("章", chapter_id)
    return ch


async def update_chapter(session, chapter_id: int, *, name=None, sort_order=None) -> CourseChapter:
    ch = await get_chapter(session, chapter_id)
    if name is not None:
        ch.name = name
    if sort_order is not None:
        ch.sort_order = sort_order
    await session.commit()
    await session.refresh(ch)
    return ch


async def delete_chapter(session, chapter_id: int) -> None:
    ch = await get_chapter(session, chapter_id)
    await session.execute(
        sa_delete(CourseLesson).where(
            CourseLesson.chapter_id == chapter_id
        )
    )
    await session.delete(ch)
    await session.commit()


# ---------- 节 ----------
async def list_lessons(session, chapter_id: int) -> list[CourseLesson]:
    return list(
        (
            await session.execute(
                select(CourseLesson)
                .where(CourseLesson.chapter_id == chapter_id)
                .order_by(CourseLesson.sort_order, CourseLesson.id)
            )
        ).scalars().all()
    )


async def get_lesson(session, lesson_id: int) -> CourseLesson:
    ls = await session.get(CourseLesson, lesson_id)
    if ls is None:
        raise CourseNotFoundError("节", lesson_id)
    return ls


async def create_lesson(
    session,
    *,
    chapter_id: int,
    name: str,
    knowledge_points: list[str] | None = None,
    content: str = "",
    default_showcase_image: str | None = None,
    default_process_image: str | None = None,
    source: str = "manual",
    sort_order: int | None = None,
) -> CourseLesson:
    await get_chapter(session, chapter_id)  # 必须逐级
    exists = await session.scalar(
        select(CourseLesson).where(
            CourseLesson.chapter_id == chapter_id, CourseLesson.name == name
        )
    )
    if exists is not None:
        raise CourseNameConflict(name)
    if sort_order is None:
        mx = await session.scalar(
            select(func.max(CourseLesson.sort_order)).where(
                CourseLesson.chapter_id == chapter_id
            )
        ) or 0
        sort_order = mx + 1
    ls = CourseLesson(
        chapter_id=chapter_id,
        name=name,
        knowledge_points=_dump_kps(knowledge_points or []),
        content=content,
        default_showcase_image=default_showcase_image,
        default_process_image=default_process_image,
        source=source,
        sort_order=sort_order,
    )
    session.add(ls)
    await session.commit()
    await session.refresh(ls)
    return ls


async def update_lesson(session, lesson_id: int, payload: dict) -> CourseLesson:
    ls = await get_lesson(session, lesson_id)
    if "knowledge_points" in payload and isinstance(payload["knowledge_points"], list):
        payload["knowledge_points"] = _dump_kps(payload["knowledge_points"])
    for key, value in payload.items():
        if value is not None:
            setattr(ls, key, value)
    await session.commit()
    await session.refresh(ls)
    return ls


async def delete_lesson(session, lesson_id: int) -> None:
    ls = await get_lesson(session, lesson_id)
    await session.delete(ls)
    await session.commit()


# ---------- 搜索 ----------
async def search_lessons(session, q: str, limit: int = 20) -> list[dict]:
    """按名称 / 知识点搜索，返回带三级路径的结果。"""
    if not q or not q.strip():
        # 空查询返回最近更新的若干节
        stmt = select(CourseLesson).order_by(CourseLesson.updated_at.desc()).limit(limit)
    else:
        like = f"%{q.strip()}%"
        stmt = (
            select(CourseLesson)
            .where(
                (CourseLesson.name.like(like)) | (CourseLesson.knowledge_points.like(like))
            )
            .limit(limit)
        )
    lessons = (await session.execute(stmt)).scalars().all()
    result = []
    for ls in lessons:
        ch = await session.get(CourseChapter, ls.chapter_id)
        if ch is None:
            continue
        st = await session.get(CourseStage, ch.stage_id)
        if st is None:
            continue
        result.append(
            {
                "id": ls.id,
                "name": ls.name,
                "path": {
                    "course_type": st.course_type,
                    "stage": st.name,
                    "chapter": ch.name,
                },
                "knowledge_points": _parse_kps(ls.knowledge_points),
                "default_showcase_image": ls.default_showcase_image,
                "default_process_image": ls.default_process_image,
            }
        )
    return result


# ---------- 自动登记 + 整合 ----------
async def auto_register_from_batch(session, batch: BatchReport) -> dict:
    """报告生成后把 (课程名, 知识点) 沉淀成 lesson；有变化则整合。best-effort。"""
    topic = (batch.course_topic or "").strip() or "未命名课程"
    incoming = _parse_kps(batch.knowledge_points)

    # 1) 定位 lesson：精确同名
    ls = await session.scalar(select(CourseLesson).where(CourseLesson.name == topic))
    created = False
    if ls is None:
        # 兜底桶：未分类 / 未分类 / topic
        st = await session.scalar(
            select(CourseStage).where(
                CourseStage.course_type == "未分类", CourseStage.name == "未分类"
            )
        )
        if st is None:
            st = CourseStage(course_type="未分类", name="未分类", sort_order=0)
            session.add(st)
            await session.flush()
        ch = await session.scalar(
            select(CourseChapter).where(
                CourseChapter.stage_id == st.id, CourseChapter.name == "未分类"
            )
        )
        if ch is None:
            ch = CourseChapter(stage_id=st.id, name="未分类", sort_order=0)
            session.add(ch)
            await session.flush()
        ls = CourseLesson(
            chapter_id=ch.id,
            name=topic,
            knowledge_points=_dump_kps(incoming),
            content="",
            source="auto",
            sort_order=0,
        )
        session.add(ls)
        await session.flush()
        created = True
        await session.commit()
        return {
            "lesson_id": ls.id, "created": True, "added": incoming,
            "removed_pending": [], "needs_confirm": False,
        }

    # 2) 默认图回填（lesson 为空且 batch 有）
    changed = False
    for attr in ("default_showcase_image", "default_process_image"):
        if not getattr(ls, attr) and getattr(batch, attr, None):
            setattr(ls, attr, getattr(batch, attr))
            changed = True

    # 3) 知识点整合
    existing = _parse_kps(ls.knowledge_points)
    existing_set = set(existing)
    added = [k for k in incoming if k not in existing_set]
    incoming_set = set(incoming)
    removed = [k for k in existing if k not in incoming_set]
    if added:
        merged = existing + added
        ls.knowledge_points = _dump_kps(merged)
        changed = True
    if changed:
        await session.commit()
    log.info(
        "课程库自动登记: lesson=%s created=%s added=%s removed_pending=%s",
        ls.id, created, len(added), len(removed),
    )
    return {
        "lesson_id": ls.id,
        "created": False,
        "added": added,
        "removed_pending": removed,
        "needs_confirm": bool(removed),
    }


# ---------- 文件夹批量导入 ----------
async def import_from_folder(session, folder: str) -> dict:
    """约定目录：stage(课程类型来源)/chapter/lesson/，识别 展示.* / 过程.* 图。"""
    root = Path(folder)
    if not root.exists() or not root.is_dir():
        raise ValueError(f"目录不存在: {folder}")

    counts = {"stages": 0, "chapters": 0, "lessons": 0}
    skipped: list[str] = []

    for stage_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        course_type = "未分类"
        m = re.match(r"^(Python|C\+\+|Scratch|单片机|搭建)", stage_dir.name, re.I)
        if m:
            course_type = m.group(1)
        st = await session.scalar(
            select(CourseStage).where(
                CourseStage.course_type == course_type, CourseStage.name == stage_dir.name
            )
        )
        if st is None:
            st = await create_stage(session, course_type, stage_dir.name)
            counts["stages"] += 1

        for ch_dir in sorted(p for p in stage_dir.iterdir() if p.is_dir()):
            ch = await session.scalar(
                select(CourseChapter).where(
                    CourseChapter.stage_id == st.id, CourseChapter.name == ch_dir.name
                )
            )
            if ch is None:
                ch = await create_chapter(session, st.id, ch_dir.name)
                counts["chapters"] += 1

            for lesson_dir in sorted(p for p in ch_dir.iterdir() if p.is_dir()):
                kps: list[str] = []
                showcase = process = None
                for f in lesson_dir.iterdir():
                    if not f.is_file() or f.suffix.lower() not in IMAGE_EXTS:
                        continue
                    if SHOWCASE_RE.match(f.name):
                        showcase = f"/api/assets/course/{f.name}"
                    elif PROCESS_RE.match(f.name):
                        process = f"/api/assets/course/{f.name}"
                exists = await session.scalar(
                    select(CourseLesson).where(
                        CourseLesson.chapter_id == ch.id, CourseLesson.name == lesson_dir.name
                    )
                )
                if exists is not None:
                    skipped.append(lesson_dir.name)
                    continue
                await create_lesson(
                    session,
                    chapter_id=ch.id,
                    name=lesson_dir.name,
                    knowledge_points=kps,
                    default_showcase_image=showcase,
                    default_process_image=process,
                    source="batch",
                )
                counts["lessons"] += 1
                # 图片复制到 data/assets/course/ 供 /api/assets 访问
                await _copy_course_images(lesson_dir, showcase, process)

    return {**counts, "skipped": skipped}


async def _copy_course_images(lesson_dir: Path, showcase: str | None, process: str | None) -> None:
    """把识别到的展示/过程图复制到 data/assets/course/。"""
    from backend.config import get_settings

    asset_dir = Path(get_settings().report.asset_dir) / "course"
    asset_dir.mkdir(parents=True, exist_ok=True)
    import shutil

    for url in (showcase, process):
        if not url:
            continue
        name = url.rsplit("/", 1)[-1]
        src = lesson_dir / name
        if src.exists():
            dst = asset_dir / name
            if not dst.exists():
                shutil.copy2(src, dst)


# ---------- AI 识别 ----------
async def ai_parse_lesson(folder: str | None = None, text: str | None = None) -> dict:
    """复用现有代码分析；失败兜底用文件夹名 + 空知识点。"""
    name = "未命名课程"
    kps: list[str] = []
    try:
        if folder:
            from backend.services.code_analyzer import analyze_project

            meta = analyze_project(folder)
            name = Path(folder).name
            # ProjectMeta 的字段可能是 tech_points / functions 等，尽力提取
            data = meta.model_dump() if hasattr(meta, "model_dump") else {}
            for key in ("tech_points", "key_functions", "knowledge_points"):
                val = data.get(key)
                if isinstance(val, list):
                    kps.extend(str(x) for x in val[:10])
            if not kps and text:
                kps = [line.strip() for line in text.splitlines() if line.strip()][:10]
        elif text:
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            name = lines[0][:128] if lines else "未命名课程"
            kps = lines[1:11]
    except Exception as e:
        log.warning("AI 识别失败，使用兜底: %s", e)
        if folder:
            name = Path(folder).name
    return {"name": name, "knowledge_points": kps[:10]}
