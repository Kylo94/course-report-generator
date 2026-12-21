"""课程库导出 / 导入（单个课程方向 + 批量）。

"课程" = 一个 course_type（如"单片机"、"python"），含其下全部阶段 › 章 › 节。

导出格式：ZIP
- manifest.json：完整三级结构 + 每节的所有字段（JSON 列表字段已解析为 list）
- images/：课程默认图片文件（works / process），文件名与 URL 中的文件名一致
- 单课程导出：只含一个 course_type
- 批量导出：含多个 course_type，manifest.json 里 course_types 为数组

导入策略：覆盖同名 course_type（先删除该 course_type 下全部阶段/章/节，再按导出数据重建），
图片写入 asset_dir/course/ 并恢复 URL 引用。幂等、可重复导入。
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.models import CourseChapter, CourseLesson, CourseStage
from backend.services.course_library import _dump_kps, natural_key
from backend.utils.logger import get_logger

log = get_logger(__name__)

FORMAT = "course-library-export"
VERSION = 1
IMAGE_URL_PREFIX = "/api/assets/course/"
MAX_IO_SIZE = 200 * 1024 * 1024  # 200MB
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


class CourseIOError(Exception):
    """课程库导入导出失败。"""


def _asset_dir() -> Path:
    return Path(get_settings().report.asset_dir) / "course"


def _image_filename(url: str | None) -> str | None:
    if not url or not url.startswith(IMAGE_URL_PREFIX):
        return None
    name = url[len(IMAGE_URL_PREFIX):]
    return name if name and "/" not in name and ".." not in name else None


def _lesson_to_dict(ls: CourseLesson) -> dict[str, Any]:
    return {
        "name": ls.name,
        "knowledge_points": _parse(ls.knowledge_points),
        "content": ls.content or "",
        "objectives": _parse(ls.objectives),
        "process": ls.process or "",
        "homework": ls.homework or "",
        "vocabulary": _parse(ls.vocabulary),
        "exercises": _parse(ls.exercises),
        "source_path": ls.source_path,
        "default_showcase_image": ls.default_showcase_image,
        "default_process_image": ls.default_process_image,
        "source": ls.source,
        "sort_order": ls.sort_order,
    }


def _parse(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        data = json.loads(value)
        return [str(x) for x in data] if isinstance(data, list) else []
    except (ValueError, TypeError):
        return []


def _course_type_to_dict(
    course_type: str,
    stages: list[CourseStage],
    chapters: list[CourseChapter],
    lessons: list[CourseLesson],
) -> dict[str, Any]:
    chapters_by_stage: dict[int, list[CourseChapter]] = {}
    for ch in chapters:
        chapters_by_stage.setdefault(ch.stage_id, []).append(ch)
    lessons_by_chapter: dict[int, list[CourseLesson]] = {}
    for ls in lessons:
        lessons_by_chapter.setdefault(ls.chapter_id, []).append(ls)

    stage_list = []
    for st in sorted(stages, key=lambda x: (natural_key(x.name), x.id)):
        ch_list = []
        for ch in sorted(chapters_by_stage.get(st.id, []), key=lambda x: (natural_key(x.name), x.id)):
            ls_list = [
                _lesson_to_dict(ls)
                for ls in sorted(lessons_by_chapter.get(ch.id, []), key=lambda x: (natural_key(x.name), x.id))
            ]
            ch_list.append({"name": ch.name, "sort_order": ch.sort_order, "lessons": ls_list})
        stage_list.append({"name": st.name, "sort_order": st.sort_order, "chapters": ch_list})
    return {"name": course_type, "stages": stage_list}


async def _collect(session: AsyncSession, course_types: list[str] | None = None) -> tuple[list[dict], set[str]]:
    """读取课程树，返回 (course_type dict 列表, 需要打包的图片文件名集合)。"""
    all_stages = (await session.execute(select(CourseStage))).scalars().all()
    if course_types is not None:
        wanted = set(course_types)
        all_stages = [s for s in all_stages if s.course_type in wanted]
    stage_ids = {s.id for s in all_stages}
    all_chapters = [c for c in (await session.execute(select(CourseChapter))).scalars().all() if c.stage_id in stage_ids]
    chapter_ids = {c.id for c in all_chapters}
    all_lessons = [l for l in (await session.execute(select(CourseLesson))).scalars().all() if l.chapter_id in chapter_ids]

    by_type: dict[str, list[CourseStage]] = {}
    for st in all_stages:
        by_type.setdefault(st.course_type, []).append(st)

    images: set[str] = set()
    for ls in all_lessons:
        for field in ("default_showcase_image", "default_process_image"):
            fn = _image_filename(getattr(ls, field))
            if fn:
                images.add(fn)

    result = [
        _course_type_to_dict(ct, sts, all_chapters, all_lessons)
        for ct, sts in sorted(by_type.items(), key=lambda x: natural_key(x[0]))
    ]
    return result, images


async def export_course(session: AsyncSession, course_type: str) -> bytes:
    """导出单个课程方向。"""
    return await _export(session, [course_type])


async def export_all_courses(session: AsyncSession) -> bytes:
    """导出全部课程方向。"""
    return await _export(session, None)


async def _export(session: AsyncSession, course_types: list[str] | None) -> bytes:
    types, images = await _collect(session, course_types)
    if not types:
        raise CourseIOError("没有可导出的课程数据")

    manifest = {
        "format": FORMAT,
        "version": VERSION,
        "course_types": types,
    }
    asset = _asset_dir()
    buf = io.BytesIO()
    try:
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            for fn in sorted(images):
                fpath = asset / fn
                if fpath.is_file():
                    zf.write(fpath, f"images/{fn}")
                else:
                    log.warning("图片文件不存在，跳过: %s", fpath)
    except Exception as e:  # noqa: BLE001
        raise CourseIOError(f"打包课程失败: {e}") from e
    return buf.getvalue()


# ---------------------------- 导入 ----------------------------

async def import_courses(session: AsyncSession, zip_bytes: bytes) -> dict[str, Any]:
    """导入课程库（单个/批量），覆盖同名 course_type。

    返回 {"imported": [{"name":..., "stages":.., "chapters":.., "lessons":..}], "count": int}
    """
    if not zip_bytes:
        raise CourseIOError("空文件")
    if len(zip_bytes) > MAX_IO_SIZE:
        raise CourseIOError(f"文件超过大小限制 (最大 {MAX_IO_SIZE // (1024 * 1024)}MB)")
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as e:
        raise CourseIOError("无效的 zip 文件") from e

    with zf:
        names = zf.namelist()
        for name in names:
            if name.startswith("/") or ".." in name:
                raise CourseIOError(f"非法的文件名: {name}")
        if "manifest.json" not in names:
            raise CourseIOError("缺少 manifest.json")
        try:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            raise CourseIOError(f"manifest.json 格式无效: {e}") from e
        if manifest.get("format") != FORMAT or not isinstance(manifest.get("course_types"), list):
            raise CourseIOError("不是有效的课程库导出文件")

        # 先把图片解包到 asset_dir/course（覆盖同名）
        image_files = {n[len("images/"):]: zf.read(n) for n in names if n.startswith("images/") and not n.endswith("/")}
        if image_files:
            asset = _asset_dir()
            asset.mkdir(parents=True, exist_ok=True)
            for fn, content in image_files.items():
                if Path(fn).suffix.lower() not in IMAGE_EXTS:
                    continue
                (asset / fn).write_bytes(content)

    imported: list[dict[str, Any]] = []
    for ct_data in manifest["course_types"]:
        if not isinstance(ct_data, dict):
            continue
        name = (ct_data.get("name") or "").strip() or "未分类"
        counts = await _replace_course_type(session, name, ct_data.get("stages") or [])
        imported.append({"name": name, **counts})
        log.info("课程导入完成: %s -> %s", name, counts)

    return {"imported": imported, "count": len(imported)}


async def _replace_course_type(session: AsyncSession, course_type: str, stages: list[dict]) -> dict[str, int]:
    """删除该 course_type 全部数据并按导出内容重建。"""
    # 删除旧数据（级联）
    old_stage_ids = (
        await session.execute(select(CourseStage.id).where(CourseStage.course_type == course_type))
    ).scalars().all()
    for sid in old_stage_ids:
        chapter_ids = (
            await session.execute(select(CourseChapter.id).where(CourseChapter.stage_id == sid))
        ).scalars().all()
        for cid in chapter_ids:
            await session.execute(delete(CourseLesson).where(CourseLesson.chapter_id == cid))
        await session.execute(delete(CourseChapter).where(CourseChapter.stage_id == sid))
    await session.execute(delete(CourseStage).where(CourseStage.course_type == course_type))

    counts = {"stages": 0, "chapters": 0, "lessons": 0}
    for st_idx, st_data in enumerate(sorted(stages, key=lambda x: natural_key(x.get("name") or ""))):
        if not isinstance(st_data, dict):
            continue
        stage = CourseStage(
            course_type=course_type,
            name=(st_data.get("name") or "未分组").strip(),
            sort_order=int(st_data.get("sort_order") or st_idx),
        )
        session.add(stage)
        await session.flush()
        counts["stages"] += 1

        for ch_idx, ch_data in enumerate(st_data.get("chapters") or []):
            if not isinstance(ch_data, dict):
                continue
            chapter = CourseChapter(
                stage_id=stage.id,
                name=(ch_data.get("name") or "未分组").strip(),
                sort_order=int(ch_data.get("sort_order") or ch_idx),
            )
            session.add(chapter)
            await session.flush()
            counts["chapters"] += 1

            for ls_idx, ls_data in enumerate(ch_data.get("lessons") or []):
                if not isinstance(ls_data, dict):
                    continue
                lesson = CourseLesson(
                    chapter_id=chapter.id,
                    name=(ls_data.get("name") or "未命名课程").strip(),
                    knowledge_points=_dump_kps(ls_data.get("knowledge_points") or []),
                    content=ls_data.get("content") or "",
                    objectives=_dump_kps(ls_data.get("objectives") or []),
                    process=ls_data.get("process") or "",
                    homework=ls_data.get("homework") or "",
                    vocabulary=_dump_kps(ls_data.get("vocabulary") or []),
                    exercises=_dump_kps(ls_data.get("exercises") or []),
                    source_path=ls_data.get("source_path"),
                    default_showcase_image=ls_data.get("default_showcase_image"),
                    default_process_image=ls_data.get("default_process_image"),
                    source=ls_data.get("source") or "manual",
                    sort_order=int(ls_data.get("sort_order") or ls_idx),
                )
                session.add(lesson)
                counts["lessons"] += 1
    await session.commit()
    return counts
