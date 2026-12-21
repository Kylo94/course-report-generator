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

_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _cn_to_digits(text: str) -> str:
    """把名称中的中文数字（一~九十九）替换为阿拉伯数字，便于自然排序。"""

    def repl(m: re.Match) -> str:
        s = m.group(0)
        if s == "十":
            return "10"
        if "十" in s:
            a, _, b = s.partition("十")
            return str(_CN_DIGITS.get(a, 1) * 10 + _CN_DIGITS.get(b, 0))
        return str(_CN_DIGITS.get(s, 0))

    return re.sub(r"[零一二三四五六七八九十]+", repl, text)


def natural_key(name: str | None) -> tuple:
    """课程名自然排序键：第3课 < 第10课；Level 1 < Level 2；一单元 < 二单元。"""
    text = _cn_to_digits(name or "")
    return tuple(
        (1, int(p)) if p.isdigit() else (0, p)
        for p in re.split(r"(\d+)", text)
        if p != ""
    )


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


# 课程节里以 JSON 数组存储的字段
_LIST_FIELDS = ("knowledge_points", "objectives", "vocabulary", "exercises")


async def create_lesson(
    session,
    *,
    chapter_id: int,
    name: str,
    knowledge_points: list[str] | None = None,
    content: str = "",
    objectives: list[str] | None = None,
    process: str = "",
    homework: str = "",
    vocabulary: list[str] | None = None,
    exercises: list[str] | None = None,
    source_path: str | None = None,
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
        objectives=_dump_kps(objectives or []),
        process=process,
        homework=homework,
        vocabulary=_dump_kps(vocabulary or []),
        exercises=_dump_kps(exercises or []),
        source_path=source_path,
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
    payload = dict(payload)
    for key in _LIST_FIELDS:
        if key in payload and isinstance(payload[key], list):
            payload[key] = _dump_kps(payload[key])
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


# ---------- 结构化讲义批量导入 ----------
async def import_refined_lessons(
    session, course_type: str, lessons: list[dict], clear_subject: bool = False
) -> dict:
    """把 AI 提炼后的讲义批量导入课程库。

    层级映射：stage(课程体系) › chapter(单元/主题) › lesson(课)。
    按 (course_type, stage, chapter) 幂等复用已有的阶段/章；节按 chapter+name 去重。
    clear_subject=True 时先清空该 course_type 的所有数据。
    """
    counts = {"stages": 0, "chapters": 0, "lessons": 0, "skipped": 0}

    def _stage(x: dict) -> str:
        return (x.get("stage") or "").strip() or "未分组"

    def _chapter(x: dict) -> str:
        return (x.get("chapter") or "").strip() or "未分组"

    def _item_key(x: dict) -> tuple:
        return (
            natural_key(_stage(x)),
            natural_key(_chapter(x)),
            natural_key(x.get("name") or x.get("lesson") or ""),
        )

    ordered = sorted(lessons, key=_item_key)
    stage_order = {s: i for i, s in
                   enumerate(sorted({_stage(x) for x in ordered}, key=natural_key))}
    chapter_names = sorted(
        {(_stage(x), _chapter(x)) for x in ordered},
        key=lambda p: (natural_key(p[0]), natural_key(p[1])),
    )
    chapter_order = {p: i for i, p in enumerate(chapter_names)}
    lesson_index: dict[tuple[str, str], int] = {}

    if clear_subject:
        # 找到该 course_type 的阶段，级联删章、节
        stage_ids = (
            await session.execute(
                select(CourseStage.id).where(CourseStage.course_type == course_type)
            )
        ).scalars().all()
        for sid in stage_ids:
            chapter_ids = (
                await session.execute(
                    select(CourseChapter.id).where(CourseChapter.stage_id == sid)
                )
            ).scalars().all()
            for cid in chapter_ids:
                await session.execute(
                    sa_delete(CourseLesson).where(CourseLesson.chapter_id == cid)
                )
            await session.execute(
                sa_delete(CourseChapter).where(CourseChapter.stage_id == sid)
            )
        await session.execute(
            sa_delete(CourseStage).where(CourseStage.course_type == course_type)
        )
        await session.commit()
        log.info("导入前已清空课程类型: %s", course_type)

    # 缓存 stage/chapter
    stage_cache: dict[str, CourseStage] = {}
    chapter_cache: dict[tuple[int, str], CourseChapter] = {}

    for item in ordered:
        stage_name = (item.get("stage") or "未分组").strip() or "未分组"
        chapter_name = (item.get("chapter") or "未分组").strip() or "未分组"
        name = (item.get("name") or item.get("lesson") or "未命名课程").strip()
        if not name:
            counts["skipped"] += 1
            continue

        # 阶段
        st = stage_cache.get(stage_name)
        if st is None:
            st = await session.scalar(
                select(CourseStage).where(
                    CourseStage.course_type == course_type, CourseStage.name == stage_name
                )
            )
            if st is None:
                st = CourseStage(
                    course_type=course_type, name=stage_name,
                    sort_order=stage_order.get(stage_name, 0),
                )
                session.add(st)
                await session.flush()
                counts["stages"] += 1
            st.sort_order = stage_order.get(stage_name, st.sort_order)
            stage_cache[stage_name] = st

        # 章
        ckey = (st.id, chapter_name)
        ch = chapter_cache.get(ckey)
        if ch is None:
            ch = await session.scalar(
                select(CourseChapter).where(
                    CourseChapter.stage_id == st.id, CourseChapter.name == chapter_name
                )
            )
            if ch is None:
                ch = CourseChapter(
                    stage_id=st.id, name=chapter_name,
                    sort_order=chapter_order.get((stage_name, chapter_name), 0),
                )
                session.add(ch)
                await session.flush()
                counts["chapters"] += 1
            ch.sort_order = chapter_order.get((stage_name, chapter_name), ch.sort_order)
            chapter_cache[ckey] = ch

        # 节去重
        exists = await session.scalar(
            select(CourseLesson).where(
                CourseLesson.chapter_id == ch.id, CourseLesson.name == name
            )
        )
        if exists is not None:
            counts["skipped"] += 1
            continue

        ls = CourseLesson(
            chapter_id=ch.id,
            name=name,
            knowledge_points=_dump_kps(item.get("knowledge_points") or []),
            objectives=_dump_kps(item.get("objectives") or []),
            process=item.get("process") or "",
            homework=item.get("homework") or "",
            vocabulary=_dump_kps(item.get("vocabulary") or []),
            exercises=_dump_kps(item.get("exercises") or []),
            source_path=item.get("source_path") or None,
            content=item.get("content") or "",
            source="ai",
            sort_order=lesson_index.get((stage_name, chapter_name), 0),
        )
        session.add(ls)
        lesson_index[(stage_name, chapter_name)] = lesson_index.get((stage_name, chapter_name), 0) + 1
        counts["lessons"] += 1

    await session.commit()
    log.info("结构化讲义导入完成: %s -> %s", course_type, counts)
    return counts


# ---------- 完整课程树（卡片式 UI） ----------
async def get_course_tree(session) -> dict:
    """一次性返回全部阶段/章/节，供卡片式 UI 无需逐层请求。"""
    stages = (
        await session.execute(
            select(CourseStage).order_by(CourseStage.course_type, CourseStage.sort_order, CourseStage.id)
        )
    ).scalars().all()
    chapters = (
        await session.execute(
            select(CourseChapter).order_by(CourseChapter.sort_order, CourseChapter.id)
        )
    ).scalars().all()
    lessons = (
        await session.execute(
            select(CourseLesson).order_by(CourseLesson.sort_order, CourseLesson.id)
        )
    ).scalars().all()

    # 按课程序号自然排序（第3课 < 第10课），不依赖入库顺序
    stages = sorted(stages, key=lambda x: (x.course_type, natural_key(x.name), x.id))
    chapters = sorted(chapters, key=lambda x: (natural_key(x.name), x.id))
    lessons = sorted(lessons, key=lambda x: (natural_key(x.name), x.id))

    chapters_by_stage: dict[int, list] = {}
    for ch in chapters:
        chapters_by_stage.setdefault(ch.stage_id, []).append(ch)
    lessons_by_chapter: dict[int, list] = {}
    for ls in lessons:
        lessons_by_chapter.setdefault(ls.chapter_id, []).append(ls)

    types: dict[str, list] = {}
    total = 0
    for st in stages:
        st_chapters = []
        for ch in chapters_by_stage.get(st.id, []):
            ch_lessons = []
            for ls in lessons_by_chapter.get(ch.id, []):
                ch_lessons.append({
                    "id": ls.id,
                    "name": ls.name,
                    "knowledge_points": _parse_kps(ls.knowledge_points),
                    "objectives": _parse_kps(getattr(ls, "objectives", None)),
                    "process": getattr(ls, "process", "") or "",
                    "homework": getattr(ls, "homework", "") or "",
                    "vocabulary": _parse_kps(getattr(ls, "vocabulary", None)),
                    "exercises": _parse_kps(getattr(ls, "exercises", None)),
                    "source_path": getattr(ls, "source_path", None),
                    "default_showcase_image": ls.default_showcase_image,
                    "default_process_image": ls.default_process_image,
                    "source": ls.source,
                })
                total += 1
            st_chapters.append({"id": ch.id, "name": ch.name, "lessons": ch_lessons})
        types.setdefault(st.course_type, []).append({
            "id": st.id,
            "name": st.name,
            "course_type": st.course_type,
            "chapters": st_chapters,
        })

    return {
        "types": [{"name": name, "stages": sts} for name, sts in types.items()],
        "total_lessons": total,
    }
