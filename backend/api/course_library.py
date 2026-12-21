"""课程库 API 路由：三级层级 + 搜索 + 导入 + 自动登记。"""
from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import get_session
from backend.schemas.course import (
    ChapterCreate,
    ChapterList,
    ChapterRead,
    ChapterUpdate,
    CourseTreeResponse,
    ImportResult,
    LessonAIParseRequest,
    LessonAIParseResult,
    LessonCreate,
    LessonImportRequest,
    LessonList,
    LessonRead,
    LessonSearchItem,
    LessonUpdate,
    RefinedImportRequest,
    RefinedImportResult,
    StageCreate,
    StageList,
    StageRead,
    StageUpdate,
)
from backend.services import course_library as course_svc
from backend.services.course_library import CourseNameConflict, CourseNotFoundError

router = APIRouter(tags=["course-library"])


def _err(e: Exception):
    if isinstance(e, CourseNotFoundError):
        return HTTPException(status_code=404, detail=str(e))
    return HTTPException(status_code=400, detail=str(e))


def _stage_read(s) -> StageRead:
    return StageRead.model_validate(s)


def _chapter_read(ch) -> ChapterRead:
    return ChapterRead.model_validate(ch)


def _loads(value, default):
    import json

    if default is list:
        try:
            data = json.loads(value or "[]")
            return [str(x) for x in data] if isinstance(data, list) else []
        except (ValueError, TypeError):
            return []
    return value or ""


def _lesson_read(ls) -> LessonRead:
    return LessonRead(
        id=ls.id,
        chapter_id=ls.chapter_id,
        name=ls.name,
        knowledge_points=_loads(ls.knowledge_points, list),
        content=ls.content or "",
        objectives=_loads(getattr(ls, "objectives", None), list),
        process=getattr(ls, "process", "") or "",
        homework=getattr(ls, "homework", "") or "",
        vocabulary=_loads(getattr(ls, "vocabulary", None), list),
        exercises=_loads(getattr(ls, "exercises", None), list),
        source_path=getattr(ls, "source_path", None),
        default_showcase_image=ls.default_showcase_image,
        default_process_image=ls.default_process_image,
        source=ls.source,
        sort_order=ls.sort_order,
        created_at=ls.created_at,
        updated_at=ls.updated_at,
    )


# ==================== 完整课程树 ====================
@router.get("/api/course-tree", response_model=CourseTreeResponse, summary="完整课程树（卡片式 UI）")
async def get_course_tree(session: AsyncSession = Depends(get_session)) -> CourseTreeResponse:
    return CourseTreeResponse.model_validate(await course_svc.get_course_tree(session))


# ==================== 阶段 ====================
@router.get("/api/course-stages", response_model=StageList, summary="阶段列表")
async def list_stages(
    course_type: str | None = None, session: AsyncSession = Depends(get_session)
) -> StageList:
    items = await course_svc.list_stages(session, course_type)
    return StageList(items=[_stage_read(s) for s in items], total=len(items))


@router.post(
    "/api/course-stages",
    response_model=StageRead,
    status_code=status.HTTP_201_CREATED,
    summary="新建阶段",
)
async def create_stage(
    data: StageCreate, session: AsyncSession = Depends(get_session)
) -> StageRead:
    try:
        return _stage_read(
            await course_svc.create_stage(
                session, data.course_type, data.name, data.sort_order
            )
        )
    except CourseNameConflict as e:
        raise _err(e)


@router.get(
    "/api/course-stages/{stage_id}/chapters", response_model=ChapterList, summary="阶段下的章"
)
async def list_chapters(
    stage_id: int, session: AsyncSession = Depends(get_session)
) -> ChapterList:
    try:
        items = await course_svc.list_chapters(session, stage_id)
    except CourseNotFoundError as e:
        raise _err(e)
    return ChapterList(items=[_chapter_read(ch) for ch in items], total=len(items))


@router.patch("/api/course-stages/{stage_id}", response_model=StageRead, summary="更新阶段")
async def update_stage(
    stage_id: int, data: StageUpdate, session: AsyncSession = Depends(get_session)
) -> StageRead:
    try:
        return _stage_read(
            await course_svc.update_stage(
                session, stage_id, name=data.name, sort_order=data.sort_order
            )
        )
    except CourseNotFoundError as e:
        raise _err(e)


@router.delete("/api/course-stages/{stage_id}", status_code=204, summary="删除阶段（级联）")
async def delete_stage(
    stage_id: int, session: AsyncSession = Depends(get_session)
) -> Response:
    try:
        await course_svc.delete_stage(session, stage_id)
    except CourseNotFoundError as e:
        raise _err(e)
    return Response(status_code=204)


# ==================== 章 ====================
@router.post(
    "/api/course-chapters",
    response_model=ChapterRead,
    status_code=status.HTTP_201_CREATED,
    summary="新建章（必须已有阶段）",
)
async def create_chapter(
    data: ChapterCreate, session: AsyncSession = Depends(get_session)
) -> ChapterRead:
    try:
        return _chapter_read(
            await course_svc.create_chapter(
                session, data.stage_id, data.name, data.sort_order
            )
        )
    except (CourseNotFoundError, CourseNameConflict) as e:
        raise _err(e)


@router.get(
    "/api/course-chapters/{chapter_id}/lessons", response_model=LessonList, summary="章下的节"
)
async def list_lessons(
    chapter_id: int, session: AsyncSession = Depends(get_session)
) -> LessonList:
    try:
        items = await course_svc.list_lessons(session, chapter_id)
    except CourseNotFoundError as e:
        raise _err(e)
    return LessonList(items=[_lesson_read(ls) for ls in items], total=len(items))


@router.patch("/api/course-chapters/{chapter_id}", response_model=ChapterRead, summary="更新章")
async def update_chapter(
    chapter_id: int, data: ChapterUpdate, session: AsyncSession = Depends(get_session)
) -> ChapterRead:
    try:
        return _chapter_read(
            await course_svc.update_chapter(
                session, chapter_id, name=data.name, sort_order=data.sort_order
            )
        )
    except CourseNotFoundError as e:
        raise _err(e)


@router.delete("/api/course-chapters/{chapter_id}", status_code=204, summary="删除章（级联节）")
async def delete_chapter(
    chapter_id: int, session: AsyncSession = Depends(get_session)
) -> Response:
    try:
        await course_svc.delete_chapter(session, chapter_id)
    except CourseNotFoundError as e:
        raise _err(e)
    return Response(status_code=204)


# ==================== 节（特殊路径必须在 /{lesson_id} 之前） ====================
@router.get("/api/course-lessons/search", response_model=list[LessonSearchItem], summary="搜索课程")
async def search_lessons(
    q: str = "", limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
) -> list[LessonSearchItem]:
    items = await course_svc.search_lessons(session, q, limit)
    return [LessonSearchItem.model_validate(x) for x in items]


@router.post(
    "/api/course-lessons/import-folder", response_model=ImportResult, summary="文件夹批量导入"
)
async def import_folder(
    data: LessonImportRequest, session: AsyncSession = Depends(get_session)
) -> ImportResult:
    try:
        return ImportResult.model_validate(
            await course_svc.import_from_folder(session, data.folder)
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    "/api/course-lessons/import-refined",
    response_model=RefinedImportResult,
    summary="批量导入 AI 提炼的结构化讲义",
)
async def import_refined(
    data: RefinedImportRequest, session: AsyncSession = Depends(get_session)
) -> RefinedImportResult:
    lessons = [x.model_dump() for x in data.lessons]
    result = await course_svc.import_refined_lessons(
        session, data.subject, lessons, data.clear_subject
    )
    return RefinedImportResult.model_validate(result)


@router.post(
    "/api/course-lessons/ai-parse", response_model=LessonAIParseResult, summary="AI 识别录入"
)
async def ai_parse(data: LessonAIParseRequest) -> LessonAIParseResult:
    return LessonAIParseResult.model_validate(
        await course_svc.ai_parse_lesson(data.folder, data.text)
    )


@router.post(
    "/api/course-lessons",
    response_model=LessonRead,
    status_code=status.HTTP_201_CREATED,
    summary="新建节（必须已有章）",
)
async def create_lesson(
    data: LessonCreate, session: AsyncSession = Depends(get_session)
) -> LessonRead:
    try:
        ls = await course_svc.create_lesson(
            session,
            chapter_id=data.chapter_id,
            name=data.name,
            knowledge_points=data.knowledge_points,
            content=data.content,
            objectives=data.objectives,
            process=data.process,
            homework=data.homework,
            vocabulary=data.vocabulary,
            exercises=data.exercises,
            source_path=data.source_path,
            default_showcase_image=data.default_showcase_image,
            default_process_image=data.default_process_image,
            source=data.source,
            sort_order=data.sort_order,
        )
    except (CourseNotFoundError, CourseNameConflict) as e:
        raise _err(e)
    return _lesson_read(ls)


@router.post(
    "/api/course-lessons/{lesson_id}/default-image",
    summary="上传课程默认图（works/process）",
)
async def upload_default_image(
    lesson_id: int,
    kind: str = Query("works", pattern="^(works|process)$"),
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        ls = await course_svc.get_lesson(session, lesson_id)
    except CourseNotFoundError as e:
        raise _err(e)
    ext = Path(file.filename or "img.png").suffix.lower() or ".png"
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail="仅支持 png/jpg/jpeg/webp 图片")
    from backend.config import get_settings
    asset_dir = Path(get_settings().report.asset_dir) / "course"
    asset_dir.mkdir(parents=True, exist_ok=True)
    name = f"lesson{lesson_id}_{kind}_{uuid.uuid4().hex[:8]}{ext}"
    dest = asset_dir / name
    content = await file.read()
    dest.write_bytes(content)
    url = f"/api/assets/course/{name}"
    if kind == "works":
        ls.default_showcase_image = url
    else:
        ls.default_process_image = url
    await session.commit()
    return {"url": url, "kind": kind}


@router.get("/api/course-lessons/{lesson_id}", response_model=LessonRead, summary="课程详情")
async def get_lesson(
    lesson_id: int, session: AsyncSession = Depends(get_session)
) -> LessonRead:
    try:
        return _lesson_read(await course_svc.get_lesson(session, lesson_id))
    except CourseNotFoundError as e:
        raise _err(e)


@router.patch("/api/course-lessons/{lesson_id}", response_model=LessonRead, summary="更新课程")
async def update_lesson(
    lesson_id: int, data: LessonUpdate, session: AsyncSession = Depends(get_session)
) -> LessonRead:
    try:
        return _lesson_read(
            await course_svc.update_lesson(session, lesson_id, data.model_dump(exclude_unset=True))
        )
    except CourseNotFoundError as e:
        raise _err(e)


@router.delete("/api/course-lessons/{lesson_id}", status_code=204, summary="删除课程")
async def delete_lesson(
    lesson_id: int, session: AsyncSession = Depends(get_session)
) -> Response:
    try:
        await course_svc.delete_lesson(session, lesson_id)
    except CourseNotFoundError as e:
        raise _err(e)
    return Response(status_code=204)


# ==================== 课程库导入 / 导出 ====================
def _zip_download(data: bytes, filename: str) -> StreamingResponse:
    from urllib.parse import quote
    return StreamingResponse(
        iter([data]),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/api/course-library/export", summary="导出单个课程方向 (ZIP，含图片)")
async def export_course(
    course_type: str = Query(..., description="课程方向名称，如 单片机 / python"),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    from backend.services.course_io import CourseIOError, export_course as _export
    try:
        data = await _export(session, course_type)
    except CourseIOError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return _zip_download(data, f"course_{course_type}.zip")


@router.get("/api/course-library/export-all", summary="批量导出全部课程 (ZIP，含图片)")
async def export_all_courses(
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    from backend.services.course_io import CourseIOError, export_all_courses as _export
    try:
        data = await _export(session)
    except CourseIOError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return _zip_download(data, "courses_all.zip")


@router.post("/api/course-library/import", summary="导入课程库（单个/批量 ZIP，覆盖同名）")
async def import_courses(
    file: UploadFile = File(...), session: AsyncSession = Depends(get_session)
) -> dict:
    from backend.services.course_io import CourseIOError, import_courses as _import
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="仅支持 .zip 文件")
    try:
        content = await file.read()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"读取文件失败: {e}")
    try:
        return await _import(session, content)
    except CourseIOError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"课程导入失败: {e}")
