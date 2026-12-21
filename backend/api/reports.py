"""报告编辑 + 资产管理 API 路由。"""
from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import PROJECT_ROOT, get_settings
from backend.db import get_session, get_session_factory
from backend.schemas.course_record import (
    CourseRecordCreate,
    CourseRecordList,
    CourseRecordListItem,
    CourseRecordRead,
    CourseRecordUpdate,
    LogoConfigSchema,
    StatusUpdate,
)
from backend.schemas.template import TemplateListItem
from backend.schemas.batch import BatchGenerateRequest, BatchGenerateResponse, BatchStudentResult
from backend.services import course_records as record_svc
from backend.services.course_records import RecordNotFoundError, _load_json
from backend.services.pdf_generator import PDFGenerationError, PDFGenerator
from backend.services.report_renderer import (
    ReportRenderer,
    TemplateNotFoundError,
    get_template_config,
    list_templates,
    merge_layout_with_theme,
    wrap_preview_html,
)
from backend.services.pdf_to_image import pdf_to_long_image
from backend.services.generation_tasks import (
    GenerationCancelled,
    check_cancelled,
    create_task,
    current_task,
    fail_task,
    finish_task,
    get_task,
    report_progress,
    request_cancel,
)
from backend.utils.logger import get_logger

log = get_logger(__name__)
settings = get_settings()

router = APIRouter(tags=["reports"])
assets_router = APIRouter(prefix="/api/assets", tags=["assets"])


# =========================
# 辅助：ORM → Read Schema
# =========================

def _apply_word_screenshot_overrides(record, body: dict) -> None:
    """把请求体中的分类截图挂到 record 上，供 Word 生成器使用。"""
    for body_key, attr in (
        ("run_screenshots", "_run_screenshots"),
        ("code_screenshots", "_code_screenshots"),
        ("homework_screenshots", "_homework_screenshots"),
    ):
        if body_key in body:
            value = body.get(body_key)
            setattr(record, attr, list(value) if isinstance(value, list) else [])
    if "showcase_photo" in body:
        value = body.get("showcase_photo")
        setattr(record, "_showcase_photo", value if isinstance(value, str) and value else None)


def _apply_overrides_to_record(record, overrides: dict) -> None:
    """将 overrides（来自前端预览/导出请求）应用到 record 对象上。

    CourseRecord 的共享字段以 JSON 字符串存储（如 homework、knowledge_points），
    前端传来的 dict/list 需要先序列化再 setattr，否则 _load_json 会报 TypeError。
    """
    json_fields = {"knowledge_points", "content_items", "homework", "vocabulary", "evaluations", "observations"}
    for key, value in overrides.items():
        if hasattr(record, key):
            if key in json_fields and isinstance(value, (dict, list)):
                setattr(record, key, json.dumps(value, ensure_ascii=False))
            else:
                setattr(record, key, value)


def _record_to_read(record) -> CourseRecordRead:
    """将 ORM 记录转为 Read schema（反序列化 JSON 字段）。"""
    from backend.services.course_records import _deserialize_from_record
    data = _deserialize_from_record(record, include_content=True)
    return CourseRecordRead(**data)


def _record_to_list_item(record) -> CourseRecordListItem:
    """将 ORM 记录转为 List schema（不含大字段内容）。"""
    from backend.services.course_records import _deserialize_from_record
    data = _deserialize_from_record(record, include_content=False)
    return CourseRecordListItem(**data)


# =========================
# 辅助：输出路径构建
# =========================

def _sanitize_filename(name: str) -> str:
    """清理文件名中的非法字符。"""
    # 替换 Windows 和通用非法字符
    return re.sub(r'[<>:"/\\|?*]', '_', name).strip(' .') or '未命名'


def _sanitize_date_dir(course_date: str) -> str:
    """将上课日期格式化为安全的目录名（YYYY-MM-DD）。"""
    # 尝试解析常见格式
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日", "%Y.%m.%d"):
        try:
            return datetime.strptime(course_date.strip(), fmt).strftime("%Y-%m-%d")
        except (ValueError, AttributeError):
            continue
    # 回退：只保留数字和横线
    safe = re.sub(r"[^\d-]", "", course_date.strip())
    return safe[:10] if safe else "未设置日期"


def _resolve_logo_config(template_id: str) -> dict:
    """优先从模板 config.json 读 logo_config，没有则用默认 LogoConfigSchema 兜底。

    解决批量生成时 logo_config 被默认值覆盖导致 Logo 丢失的问题。
    """
    try:
        tpl_cfg = get_template_config(template_id)
        if isinstance(tpl_cfg, dict) and tpl_cfg.get("logo_config"):
            return dict(tpl_cfg["logo_config"])
    except Exception:
        pass
    return LogoConfigSchema().model_dump()


PDF_SUBDIR = "PDF(用于打印)"
IMG_SUBDIR = "IMG(用于发送)"


def _resolve_class_name_sync(record) -> str:
    """同步版：从 record.student.class_id 取班级名（前提是关系已加载）。"""
    student_id = getattr(record, "student_id", None)
    if not student_id:
        return "未分班"
    try:
        student = getattr(record, "student", None)
        if not student:
            return "未分班"
        klass = getattr(student, "klass", None)
        if not klass or not getattr(klass, "name", None):
            return "未分班"
        return klass.name
    except Exception:
        return "未分班"


async def _aresolve_class_name(record, session) -> str:
    """异步版：从 record.student → student.klass.name 取班级名。"""
    student_id = getattr(record, "student_id", None)
    if not student_id or session is None:
        return "未分班"
    try:
        from backend.models import Student as _StuM, Class as _ClsM
        student = await session.get(_StuM, student_id)
        if not student or not student.class_id:
            return "未分班"
        klass = await session.get(_ClsM, student.class_id)
        return klass.name if klass else "未分班"
    except Exception:
        return "未分班"


async def _build_output_dir(
    record,
    output_dir_override: str | None = None,
    project_folder: str | None = None,
    session=None,
) -> Path:
    """构建输出父目录 = `{上课日期}_{班级名}`。

    行为：
    1. 指定了 output_dir → {output_dir}/{上课日期_班级名}
    2. 未指定 output_dir 但有项目目录 → {项目目录}/{上课日期_班级名}
    3. 两者都无 → {custom 或 默认 output_dir}/{上课日期_班级名}
    """
    course_date = getattr(record, "course_date", None) or ""
    date_part = _sanitize_date_dir(course_date) if course_date else "未设置日期"
    class_name = await _aresolve_class_name(record, session)
    session_part = f"{date_part}_{_sanitize_filename(class_name)}"

    if output_dir_override:
        base_str = output_dir_override
    elif project_folder:
        base_str = project_folder
    else:
        base_str = settings.report.custom_output_dir or settings.report.output_dir

    base_dir = Path(base_str)
    if not base_dir.is_absolute():
        base_dir = PROJECT_ROOT / base_str

    return base_dir / session_part


async def _export_paths(
    record,
    student_name: str,
    output_dir_override: str | None = None,
    project_folder: str | None = None,
    session=None,
) -> tuple[Path, Path]:
    """构建 PDF 和 IMG 输出路径。

    父目录 = `{上课日期}_{班级名}`，子目录：
    - PDF(用于打印)/{name}_{topic}.pdf
    - IMG(用于发送)/{name}_{topic}.jpg

    Returns:
        (pdf_path, img_path)
    """
    base_dir = await _build_output_dir(record, output_dir_override, project_folder, session)
    base_dir.mkdir(parents=True, exist_ok=True)

    pdf_dir = base_dir / PDF_SUBDIR
    img_dir = base_dir / IMG_SUBDIR
    pdf_dir.mkdir(parents=True, exist_ok=True)
    img_dir.mkdir(parents=True, exist_ok=True)

    safe_name = _sanitize_filename(student_name or "学生")
    safe_topic = _sanitize_filename(getattr(record, "course_topic", None) or "课程")
    basename = f"{safe_name}_{safe_topic}"

    pdf_path = pdf_dir / f"{basename}.pdf"
    img_path = img_dir / f"{basename}.jpg"

    # 文件名冲突时追加时间戳
    now_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    if pdf_path.exists():
        pdf_path = pdf_dir / f"{basename}_{now_ts}.pdf"
    if img_path.exists():
        img_path = img_dir / f"{basename}_{now_ts}.jpg"

    return pdf_path, img_path


def _date_subdir_name(course_date: str | None) -> str:
    """（已废弃）原 YYYY年MM月 子目录名生成器，保留以免导入错误。"""
    if not course_date:
        return datetime.now().strftime("%Y年%m月")
    try:
        dt = datetime.strptime(course_date, "%Y-%m-%d")
        return dt.strftime("%Y年%m月")
    except (ValueError, TypeError):
        return datetime.now().strftime("%Y年%m月")


# =========================
# 报告 CRUD
# =========================

@router.post(
    "/api/reports",
    response_model=CourseRecordRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建课程记录（草稿）",
)
async def create_record(
    data: CourseRecordCreate, session: AsyncSession = Depends(get_session)
) -> CourseRecordRead:
    try:
        record = await record_svc.create_record(session, data)
    except Exception as e:
        log.exception("创建课程记录失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
    return _record_to_read(record)


@router.get(
    "/api/reports",
    response_model=CourseRecordList,
    summary="课程记录列表（分页 + 过滤）",
)
async def list_records(
    student_id: int | None = Query(None, description="按学生过滤"),
    class_id: int | None = Query(None, description="按班级过滤（通过学生关联）"),
    status: str | None = Query(None, description="按状态过滤"),
    keyword: str | None = Query(None, description="按课程名模糊搜索"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(50, ge=1, le=200, description="每页数量"),
    session: AsyncSession = Depends(get_session),
) -> CourseRecordList:
    items, total = await record_svc.list_records(
        session,
        student_id=student_id,
        class_id=class_id,
        status=status,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )
    return CourseRecordList(
        items=[_record_to_list_item(r) for r in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/api/reports/course-stage",
    summary="推断课程阶段（课程名旁芯片显示，供前端展示判断来源）",
)
async def get_course_stage(
    class_id: int = Query(..., description="班级 ID，用于按历史报告数兜底推断"),
    folder: str = Query("", description="课程目录路径，优先据此推断 Level"),
    override: str = Query("auto", description="手动覆盖：beginner/basic/advanced/comprehensive/auto"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """返回当前课程阶段及判断来源，前端在课程名旁显示芯片与来源提示。

    优先级与生成时保持一致：手动覆盖 > 课程目录(Level N) > 该班历史报告数。
    注意：此路由必须声明在 /api/reports/{record_id} 之前，否则会被当作 record_id 解析。
    """
    from backend.models.batch_report import BatchReport
    from backend.services.course_stage import resolve_course_stage

    hist = await session.execute(
        select(func.count(BatchReport.id)).where(BatchReport.class_id == class_id)
    )
    history_count = int(hist.scalar() or 0)
    stage = resolve_course_stage(folder, history_count, override)

    source_label = {
        "override": "手动指定",
        "folder": "课程目录",
        "history": "历史课程数",
        "fallback": "默认",
    }.get(stage.source, stage.source)

    detail = ""
    if stage.level_label:
        detail = stage.level_label
        if stage.lesson_range:
            detail += f" · {stage.lesson_range}"
    elif stage.lesson_range:
        detail = stage.lesson_range

    return {
        "stage_key": stage.stage_key,
        "stage_name": stage.stage_name,
        "source": stage.source,
        "source_label": source_label,
        "detail": detail,
        "history_count": history_count,
        "is_advanced": stage.is_advanced,
    }


@router.get(
    "/api/reports/{record_id}",
    response_model=CourseRecordRead,
    summary="加载单个课程记录",
)
async def get_record(
    record_id: int, session: AsyncSession = Depends(get_session)
) -> CourseRecordRead:
    try:
        record = await record_svc.get_record(session, record_id)
    except RecordNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return _record_to_read(record)


@router.put(
    "/api/reports/{record_id}",
    response_model=CourseRecordRead,
    summary="全量更新课程记录",
)
async def update_record(
    record_id: int,
    data: CourseRecordUpdate,
    session: AsyncSession = Depends(get_session),
) -> CourseRecordRead:
    try:
        record = await record_svc.update_record(session, record_id, data)
    except RecordNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        log.exception("更新课程记录失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
    return _record_to_read(record)


@router.patch(
    "/api/reports/{record_id}",
    response_model=CourseRecordRead,
    summary="局部更新课程记录（含自动保存）",
)
async def patch_record(
    record_id: int,
    data: CourseRecordUpdate,
    session: AsyncSession = Depends(get_session),
) -> CourseRecordRead:
    try:
        record = await record_svc.update_record(session, record_id, data)
        # 标记自动保存时间
        await record_svc.update_auto_save_timestamp(session, record_id)
    except RecordNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        log.exception("自动保存失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
    return _record_to_read(record)


@router.patch(
    "/api/reports/{record_id}/status",
    response_model=CourseRecordRead,
    summary="变更课程记录状态",
)
async def update_record_status(
    record_id: int,
    data: StatusUpdate,
    session: AsyncSession = Depends(get_session),
) -> CourseRecordRead:
    try:
        record = await record_svc.update_record_status(
            session, record_id, data.status
        )
    except RecordNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return _record_to_read(record)


@router.delete(
    "/api/reports/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除课程记录",
)
async def delete_record(
    record_id: int, session: AsyncSession = Depends(get_session)
) -> None:
    try:
        await record_svc.delete_record(session, record_id)
    except RecordNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post(
    "/api/reports/batch-delete",
    status_code=status.HTTP_200_OK,
    summary="批量删除课程记录",
)
async def batch_delete_records(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """批量删除课程记录。

    POST body:
      {"ids": [1, 2, 3]}
    """
    ids = body.get("ids", [])
    if not ids or not isinstance(ids, list):
        raise HTTPException(status_code=400, detail="ids 必须是非空数组")
    try:
        deleted = await record_svc.batch_delete_records(session, ids)
        return {"deleted": deleted, "total": len(ids)}
    except Exception as e:
        log.exception("批量删除失败: %s", e)
        raise HTTPException(status_code=500, detail=f"批量删除失败: {e}")


# =========================
# PDF 导出
# =========================

@router.post(
    "/api/reports/{record_id}/export",
    response_model=dict,
    summary="导出课程报告为 PDF",
)
async def export_report(
    record_id: int,
    body: dict = Body(default={"template_id": "minimal"}),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """导出指定报告为 PDF 文件。

    - 加载报告和学生信息
    - 用指定模板渲染 HTML
    - Playwright（Chromium）渲染 PDF
    - 保存到 data/reports/ 并返回下载路径
    - 同时将报告状态更新为 finalized
    """
    template_id = body.get("template_id", "minimal")
    layout_config = body.get("layout_config")
    output_dir = body.get("output_dir")

    # 1. 加载报告
    try:
        record = await record_svc.get_record(session, record_id)
    except RecordNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    # 应用临时 overrides（不写库，仅本次导出生效）
    overrides = body.get("overrides") or {}
    if overrides:
        _apply_overrides_to_record(record, overrides)
        log.info("PDF导出: 应用 overrides 字段: %s", list(overrides.keys()))

    # 如果没有传 layout_config，尝试从数据库记录加载
    if layout_config is None:
        layout_config = _load_json(getattr(record, "layout_config", None))

    # 如果请求中传了截图路径，覆盖数据库中的（与预览接口一致）
    body_screenshots = body.get("screenshot_paths")
    if body_screenshots is not None:
        import json as _json
        log.info("PDF导出: 收到截图路径 %d 条: %s", len(body_screenshots), body_screenshots[:3])
        record.screenshot_paths = _json.dumps(body_screenshots, ensure_ascii=False)
    else:
        log.info("PDF导出: 请求体中没有 screenshot_paths，使用 DB 中的原始值 (type=%s)", type(record.screenshot_paths).__name__)

    # 提取分类截图（单独传递给模板，用于图片展示）
    body_run_screenshots = body.get("run_screenshots")
    body_code_screenshots = body.get("code_screenshots")
    body_homework_screenshots = body.get("homework_screenshots")

    # 如果请求中没有传入分类截图，尝试从 project_meta 中恢复
    if not body_run_screenshots and not body_code_screenshots and not body_homework_screenshots:
        _pm = _load_json(getattr(record, "project_meta", None), {})
        _extra = _pm.get("_extra_screenshots", {})
        if not body_run_screenshots:
            body_run_screenshots = _extra.get("run", [])
        if not body_code_screenshots:
            body_code_screenshots = _extra.get("code", [])
        if not body_homework_screenshots:
            body_homework_screenshots = _extra.get("homework", [])

    # 2. 获取学生名
    student_name = ""
    if record.student_id:
        try:
            from backend.models import Student as StudentModel
            student = await session.get(
                StudentModel,
                record.student_id,
            )
            if student:
                student_name = student.name
        except Exception:
            pass

    # 3. 渲染 HTML
    try:
        renderer = ReportRenderer(template_id)
    except TemplateNotFoundError as e:
        raise HTTPException(status_code=400, detail=str(e))

    html = renderer.render(
        record,
        student_name=student_name,
        layout_config=layout_config,
        run_screenshots=body_run_screenshots,
        code_screenshots=body_code_screenshots,
        homework_screenshots=body_homework_screenshots,
    )

    # 4. 生成 PDF（先保存到默认目录用于下载链接）
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    default_output_dir = Path(settings.report.output_dir)
    default_output_dir.mkdir(parents=True, exist_ok=True)
    filename = f"report_{record_id}_{timestamp}.pdf"
    output_path = default_output_dir / filename

    # 从模板 + 布局配置计算页边距
    template_config = get_template_config(template_id)
    merged = merge_layout_with_theme(template_config, layout_config)
    pdf_margin = {
        "top": f"{merged['page_margin_top']}mm",
        "right": f"{merged['page_margin_right']}mm",
        "bottom": f"{merged['page_margin_bottom']}mm",
        "left": f"{merged['page_margin_left']}mm",
    }

    try:
        pdf_gen = PDFGenerator()
        await pdf_gen.generate(html, str(output_path), margin=pdf_margin)
    except PDFGenerationError as e:
        log.exception("PDF 生成失败: %s", e)
        raise HTTPException(status_code=500, detail=str(e))

    # 5. 若有自定义输出路径，额外保存一份到指定目录，同时生成 JPG 长图
    custom_path = None
    jpg_path = None
    has_custom_dir = bool(output_dir or settings.report.custom_output_dir)
    if has_custom_dir:
        try:
            pdf_out, img_out = await _export_paths(record, student_name, output_dir, getattr(record, "project_folder", None), session)
            await pdf_gen.generate(html, str(pdf_out), margin=pdf_margin)
            custom_path = pdf_out
            log.info("PDF 已同步到自定义路径: %s", pdf_out)

            # 从自定义 PDF 生成 JPG 到 IMG 子目录
            if settings.image.enabled:
                img_out_dir = img_out.parent
                img_out_dir.mkdir(parents=True, exist_ok=True)
                jpg_path = pdf_to_long_image(
                    str(pdf_out),
                    output_path=str(img_out),
                    dpi=settings.image.dpi,
                    quality=settings.image.quality,
                )
                log.info("JPG 已生成到: %s", jpg_path or img_out)
        except Exception as e:
            log.warning("自定义路径导出失败: %s", e)

    # 6. 将默认 PDF 也转为 JPG（当没有自定义路径时）
    if not jpg_path and settings.image.enabled:
        try:
            jpg_path = pdf_to_long_image(
                str(output_path),
                dpi=settings.image.dpi,
                quality=settings.image.quality,
            )
        except Exception as e:
            log.warning("默认 PDF 转长图失败: %s", e)

    # 7. 更新状态为 finalized
    if record.status == "draft":
        await record_svc.update_record_status(session, record_id, "finalized")

    log.info("报告导出成功: record_id=%s template=%s pdf=%s", record_id, template_id, filename)
    resp = {
        "pdf_path": f"/api/reports/pdf/{filename}",
        "filename": filename,
        "template_id": template_id,
        "page_size": renderer.config.get("page_size", "A4"),
    }
    if custom_path:
        resp["custom_path"] = str(custom_path)
    if jpg_path:
        resp["jpg_path"] = jpg_path
    return resp


# =========================
# Word 导出
# =========================

@router.post(
    "/api/reports/{record_id}/export-word",
    response_model=dict,
    summary="导出课程报告为 Word 格式",
)
async def export_report_word(
    record_id: int,
    body: dict = Body(default={"template_id": "minimal"}),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """导出指定课程报告为 .docx 文件。"""
    try:
        record = await record_svc.get_record(session, record_id)
    except RecordNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    # 应用临时 overrides（不写库，仅本次导出生效）
    overrides = body.get("overrides") or {}
    if overrides:
        _apply_overrides_to_record(record, overrides)
        log.info("Word导出: 应用 overrides 字段: %s", list(overrides.keys()))

    # 获取学生姓名
    student_name = ""
    if record.student_id:
        from backend.models import Student as StudentModel
        student = await session.get(StudentModel, record.student_id)
        if student:
            student_name = student.name

    # 获取模板配置
    template_id = body.get("template_id", "minimal")
    layout_config = body.get("layout_config")
    output_dir = body.get("output_dir")

    # 如果请求中传了截图路径，覆盖数据库中的（与 PDF 导出一致）
    body_screenshots = body.get("screenshot_paths")
    if body_screenshots is not None:
        import json as _json
        log.info("Word导出: 收到截图路径 %d 条", len(body_screenshots))
        record.screenshot_paths = _json.dumps(body_screenshots, ensure_ascii=False)
    else:
        log.info("Word导出: 使用 DB 中的截图路径 (type=%s)", type(record.screenshot_paths).__name__)

    # 分类截图（运行/代码/作业/展示图）覆盖，与 PDF 导出一致
    _apply_word_screenshot_overrides(record, body)

    template_config = None
    try:
        template_config = get_template_config(template_id)
    except (TemplateNotFoundError, FileNotFoundError):
        pass

    from backend.services.docx_generator import DocxGenerationError, generate as generate_docx

    try:
        docx_bytes = generate_docx(record, student_name, template_config, layout_config)
    except DocxGenerationError as e:
        raise HTTPException(status_code=500, detail=str(e))

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"report_{record_id}_{timestamp}.docx"
    output_path = Path(settings.report.output_dir) / filename
    output_path.write_bytes(docx_bytes)

    # 若有自定义输出路径，额外保存一份
    custom_path = None
    if output_dir or settings.report.custom_output_dir:
        try:
            pdf_out, _ = await _export_paths(record, student_name, output_dir, getattr(record, "project_folder", None), session)
            docx_path = pdf_out.with_suffix(".docx")
            docx_path.parent.mkdir(parents=True, exist_ok=True)
            docx_path.write_bytes(docx_bytes)
            custom_path = docx_path
            log.info("Word 已同步到自定义路径: %s", docx_path)
        except Exception as e:
            log.warning("自定义输出路径保存失败: %s", e)

    log.info("Word 导出成功: record_id=%s template=%s", record_id, template_id)
    resp = {
        "docx_path": f"/api/reports/pdf/{filename}",
        "filename": filename,
    }
    if custom_path:
        resp["custom_path"] = str(custom_path)
    return resp


@router.post(
    "/api/reports/{record_id}/export-word-stream",
    summary="导出课程报告为 Word 格式（流式下载）",
)
async def export_report_word_stream(
    record_id: int,
    body: dict = Body(default={"template_id": "minimal"}),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    """导出指定课程报告为 .docx 文件（流式下载）。"""
    from io import BytesIO

    try:
        record = await record_svc.get_record(session, record_id)
    except RecordNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    student_name = ""
    if record.student_id:
        from backend.models import Student as StudentModel
        student = await session.get(StudentModel, record.student_id)
        if student:
            student_name = student.name

    template_id = body.get("template_id", "minimal")
    layout_config = body.get("layout_config")
    template_config = None
    try:
        template_config = get_template_config(template_id)
    except (TemplateNotFoundError, FileNotFoundError):
        pass

    # 分类截图（运行/代码/作业/展示图）覆盖，与 PDF 导出一致
    _apply_word_screenshot_overrides(record, body)

    from backend.services.docx_generator import DocxGenerationError, generate as generate_docx

    try:
        docx_bytes = generate_docx(record, student_name, template_config, layout_config)
    except DocxGenerationError as e:
        raise HTTPException(status_code=500, detail=str(e))

    filename = f"report_{record_id}_{record.course_date or 'unknown'}.docx"
    return StreamingResponse(
        BytesIO(docx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# =========================
# 批量报告生成（以班级为单位）
# =========================

@router.post(
    "/api/reports/batch",
    response_model=BatchGenerateResponse,
    summary="批量生成班级报告",
)
async def batch_generate_reports(
    body: BatchGenerateRequest,
    session: AsyncSession = Depends(get_session),
) -> BatchGenerateResponse:
    """为班级内所有学生批量生成报告。

    流程：
    1. 验证班级存在，获取学生列表
    2. 若有 project_folder 则扫描项目
    3. 执行 AI 共享内容生成（Steps 1-3）
    4. 为每个学生生成个性评价（Step 4）
    5. 为每个学生创建 CourseRecord
    6. 若 auto_export 则导出 PDF
    """
    from datetime import date

    from backend.models import Class as ClassModel, Dimension as DimensionModel, Student as StudentModel
    from backend.schemas.project import ProjectMetaSchema
    from backend.schemas.student import StudentRead
    from backend.services.ai_orchestrator import AIOrchestrator
    from backend.services.git_binding import GitBindingError, resolve_class_folder
    from backend.services.scores import upsert_scores

    report_progress("validate", "正在校验班级与学生…", 3)
    check_cancelled()

    # 1. 获取班级
    klass = await session.get(ClassModel, body.class_id)
    if klass is None:
        raise HTTPException(status_code=404, detail="班级不存在")

    # 2. 获取班级所有学生
    stmt = select(StudentModel).where(StudentModel.class_id == body.class_id)
    result = await session.execute(stmt)
    all_students = list(result.scalars().all())
    if not all_students:
        raise HTTPException(status_code=400, detail="该班级没有学生")

    # 过滤未到课学生（不生成报告）
    excluded = set(body.excluded_student_ids or [])
    students = [s for s in all_students if s.id not in excluded]

    # 五维评分：把 {student_id: {dim_id: score}} 映射为 {student_id: {维度名: score}}
    # 供课评生成做委婉鼓励导向；生成成功后回写 score_records。
    scores_by_student: dict[int, dict[str, float]] = {}
    if body.scores:
        dim_rows = (await session.execute(select(DimensionModel))).scalars().all()
        dim_names = {d.id: d.name for d in dim_rows}
        for sid, dim_map in body.scores.items():
            named = {dim_names[int(did)]: float(v) for did, v in dim_map.items() if int(did) in dim_names}
            if named:
                scores_by_student[int(sid)] = named
    if not students:
        raise HTTPException(status_code=400, detail="没有可生成报告的学生（全部被排除）")
    if excluded:
        log.info("已排除 %d 名未到课学生: %s", len(excluded), excluded)

    # 2.5 推断课程阶段：手动覆盖 > 课程目录(Level N) > 该班历史报告数。
    # 阶段用于让 AI 的评价/内容概述按当前进度措辞，避免学到后期还写"打基础"。
    from backend.models.batch_report import BatchReport
    from backend.services.course_stage import resolve_course_stage

    _hist = await session.execute(
        select(func.count(BatchReport.id)).where(BatchReport.class_id == body.class_id)
    )
    history_count = int(_hist.scalar() or 0)
    course_stage = resolve_course_stage(body.project_folder, history_count, body.course_stage)
    log.info(
        "课程阶段推断: stage=%s level=%s lesson=%s source=%s history=%d",
        course_stage.stage_key, course_stage.level_label,
        course_stage.lesson_range, course_stage.source, history_count,
    )

    # 3. 构建 ProjectMeta（班级绑定仓库+分支时，从只读快照读取）
    project_meta: ProjectMetaSchema | None = None
    scan_error: str | None = None
    resolved_folder = body.project_folder
    source_branch: str | None = None
    if body.project_folder and klass.repo_path and klass.branch:
        try:
            resolved = resolve_class_folder(klass, body.project_folder)
            resolved_folder = resolved.folder
            source_branch = resolved.branch
        except GitBindingError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    report_progress("scan", "正在分析课程代码…", 12)
    check_cancelled()

    if body.is_no_code:
        log.info("纯图文模式: 使用 stub project meta")
        project_meta = ProjectMetaSchema.no_code_stub(body.course_topic)
    elif body.project_folder:
        from backend.schemas.project import FileInfoSchema, PyStructureSchema
        from backend.services import code_analyzer
        try:
            meta = code_analyzer.analyze_project(resolved_folder)
            project_meta = ProjectMetaSchema(
                folder=body.project_folder,
                entry_file=meta.entry_file,
                project_type=meta.project_type,
                language=meta.language,
                course_title=meta.course_title,
                all_files=[FileInfoSchema(**vars(f)) for f in meta.all_files],
                py_files=[
                    PyStructureSchema(
                        path=s.path,
                        language=s.language,
                        imports=s.imports,
                        from_imports=[{"module": m, "name": n} for m, n in s.from_imports],
                        function_names=s.function_names,
                        class_names=s.class_names,
                        decorators=s.decorators,
                        top_comment=s.top_comment,
                        course_title=s.course_title,
                        line_count=s.line_count,
                        has_main_function=s.has_main_function,
                    )
                    for s in meta.py_files
                ],
                all_imports=meta.all_imports,
                total_lines=meta.total_lines,
                warnings=meta.warnings,
            )
        except Exception as e:
            log.warning("项目扫描失败: %s", e)
            scan_error = str(e)

    # 补充 course_topic（优先前端传入 → 项目元信息 → 文件夹名 → 默认）
    _folder_name = ""
    if body.project_folder and not body.course_topic:
        import re as _re
        _name = body.project_folder.rstrip("/").rsplit("/", 1)[-1] or ""
        # 去掉前导序号 "28." 和括号序号 "(1)"
        _name = _re.sub(r"^\d+(-?\d+)?[.、]\s*", "", _name)
        _name = _re.sub(r"\s*\(\d+\)\s*$", "", _name)
        if _name:
            _folder_name = _name
    course_topic = (
        body.course_topic
        or (project_meta.course_title if project_meta else None)
        or _folder_name
        or "课程报告"
    )
    course_date = body.course_date or date.today().isoformat()

    # 3.8 P3: 课程库来源兜底——若用户未手填知识点且选了课程库节，
    #     用该节的知识点与默认图作为基础；用户手填优先。
    lesson_works_image = None
    lesson_process_image = None
    if body.course_lesson_id:
        try:
            from backend.models import CourseLesson as _Lesson
            import json as _json

            lesson = await session.get(_Lesson, body.course_lesson_id)
            if lesson is not None:
                try:
                    lesson_kps = _json.loads(lesson.knowledge_points or "[]")
                except (ValueError, TypeError):
                    lesson_kps = []
                user_kps = (body.existing_content or {}).get("knowledge_points")
                if not user_kps and lesson_kps:
                    ec = dict(body.existing_content or {})
                    ec["knowledge_points"] = lesson_kps
                    body.existing_content = ec
                lesson_works_image = lesson.default_showcase_image
                lesson_process_image = lesson.default_process_image
                log.info("课程库来源: lesson=%s kps=%s", lesson.id, len(lesson_kps))
        except Exception as e:  # noqa: BLE001
            log.warning("课程库兜底读取失败（不影响生成）: %s", e)

    # 4. 生成共享内容（Steps 1-3）
    report_progress("shared", "正在生成课程内容（知识点 / 概述 / 作业）…", 22)
    check_cancelled()

    orchestrator = AIOrchestrator()
    shared = {}
    shared_error = None
    # 使用第一个学生作为"默认学生"（仅用于生成参数参考）
    default_student_read = StudentRead(
        id=students[0].id,
        name=students[0].name,
        gender=students[0].gender or "",
        grade=students[0].grade or "",
        base_level=students[0].base_level,
        characteristics=students[0].characteristics or [],
        parent_contact=students[0].parent_contact or "",
        note=students[0].note or "",
        class_id=students[0].class_id,
        created_at=students[0].created_at,
        updated_at=students[0].updated_at,
    )

    # 模板驱动生成：模板自带 generation.items 时，按模板提示词生成各项内容。
    # 评价仍走下方 Step 5 的原逻辑（五维分数 + 课堂内容），不受模板提示词影响。
    from backend.services.template_generation import is_template_driven
    template_driven = is_template_driven(body.template_id)
    if template_driven:
        try:
            shared = await orchestrator.generate_template_shared(
                template_id=body.template_id,
                project=None if body.is_no_code else project_meta,
                default_student=default_student_read,
                course_topic=course_topic,
                course_description=body.course_description if body.is_no_code else "",
                teacher_observation=body.teacher_observation,
                course_stage=course_stage,
                skip_code_analysis=bool(body.code_screenshots),
                code_screenshots=body.code_screenshots,
                existing_fields=(body.existing_content or {}).get("generated_fields") or {},
            )
        except Exception as e:
            log.exception("模板驱动生成失败: %s", e)
            shared_error = str(e)

    if not template_driven and project_meta:
        try:
            if body.is_no_code:
                shared = await orchestrator._generate_no_code_shared(
                    course_topic=course_topic,
                    course_description=body.course_description,
                    default_student=default_student_read,
                    code_screenshots=body.code_screenshots,
                    homework_screenshots=body.homework_screenshots,
                    create_vocabulary=body.create_vocabulary,
                    skip_homework_gen=bool(body.homework_screenshots),
                    existing_content=body.existing_content,
                    homework_type=body.homework_type,
                    course_stage=course_stage,
                )
            else:
                shared = await orchestrator.generate_shared(
                    project_meta,
                    default_student_read,
                    teacher_observation=body.teacher_observation,
                    code_screenshots=body.code_screenshots,
                    homework_screenshots=body.homework_screenshots,
                    create_vocabulary=body.create_vocabulary,
                    skip_code_analysis=bool(body.code_screenshots),
                    skip_homework_gen=bool(body.homework_screenshots),
                    existing_content=body.existing_content,
                    homework_type=body.homework_type,
                    course_stage=course_stage,
                )
        except Exception as e:
            log.exception("共享内容生成失败: %s", e)
            shared_error = str(e)

    # 5. 为每个学生生成评价
    student_reads = [
        StudentRead(
            id=s.id, name=s.name, gender=s.gender or "", grade=s.grade or "",
            base_level=s.base_level, characteristics=s.characteristics or [],
            parent_contact=s.parent_contact or "", note=s.note or "",
            class_id=s.class_id,
            created_at=s.created_at, updated_at=s.updated_at,
        )
        for s in students
    ]

    # 批量生成评价（利用共享会话的记忆，不重复调用 LLM 读代码）
    evaluations: list[str | Exception] = []
    _eval_total = len(students)

    def _eval_progress(done: int, total: int) -> None:
        # 评价阶段占 45%~88%
        pct = 45 + int(43 * done / max(total, 1))
        report_progress(
            "evaluation",
            f"正在生成学生评价（{done}/{total}）…",
            pct,
            students_done=done,
        )

    def _is_cancelled() -> bool:
        t = current_task.get()
        return bool(t and t.cancel_requested)

    if project_meta and shared and not shared_error:
        try:
            evaluations = await orchestrator.generate_evaluations(
                project_meta, student_reads, shared,
                teacher_observation=body.teacher_observation,
                observations=body.observations,
                course_description=body.course_description,
                course_stage=course_stage,
                scores_by_student=scores_by_student,
                progress_cb=_eval_progress,
                cancel_cb=_is_cancelled,
            )
        except Exception as e:
            log.exception("批量评价生成失败: %s", e)
            evaluations = [e] * len(students)
    elif scan_error:
        evaluations = [f"项目扫描失败: {scan_error}"] * len(students)
    elif not body.project_folder and not body.is_no_code:
        evaluations = [""] * len(students)
    elif shared_error:
        evaluations = [f"AI 内容生成失败: {shared_error}"] * len(students)
    else:
        evaluations = [""] * len(students)

    # 6. 构建批量报告（1 条 BatchReport，替代 N 条 CourseRecord）
    report_progress("saving", "正在保存报告草稿…", 90)
    check_cancelled()

    from backend.services import batch_reports as batch_svc

    results: list[BatchStudentResult] = []
    evaluations_dict: dict[str, dict] = {}

    for i, student in enumerate(students):
        evaluation_text = ""
        error_text = None

        eval_result = evaluations[i] if i < len(evaluations) else None
        if isinstance(eval_result, Exception):
            error_text = str(eval_result)
        elif isinstance(eval_result, str):
            evaluation_text = eval_result
        elif eval_result is None:
            error_text = "评价生成为空"

        evaluations_dict[str(student.id)] = {
            "name": student.name,
            "evaluation": evaluation_text,
        }

        results.append(BatchStudentResult(
            student_id=student.id,
            student_name=student.name,
            evaluation=evaluation_text[:300] if evaluation_text else "",
            error=error_text,
        ))

    # 创建 BatchReport
    batch_id = None
    ai_meta_payload = shared.get("code_analysis")
    if source_branch:
        if isinstance(ai_meta_payload, dict):
            ai_meta_payload = {
                **ai_meta_payload,
                "source_repo": klass.repo_path,
                "source_branch": source_branch,
            }
        else:
            ai_meta_payload = {
                "source_repo": klass.repo_path,
                "source_branch": source_branch,
                "code_analysis": ai_meta_payload,
            }
    try:
        batch_data = {
            "class_id": body.class_id,
            "class_name": klass.name,
            "course_date": course_date,
            "course_topic": course_topic,
            "course_description": body.course_description or "",
            "project_folder": body.project_folder or "",
            "template_id": body.template_id,
            "knowledge_points": json.dumps(shared.get("knowledge_points", []), ensure_ascii=False),
            "ability_improvement": shared.get("ability_improvement", ""),
            "content_items": json.dumps(shared.get("content_items", []), ensure_ascii=False),
            "homework": json.dumps(shared.get("homework", {}), ensure_ascii=False),
            "vocabulary": json.dumps(shared.get("vocabulary", {}), ensure_ascii=False),
            "generated_fields": json.dumps(shared.get("generated_fields", {}), ensure_ascii=False)
                if template_driven else None,
            "evaluations": json.dumps(evaluations_dict, ensure_ascii=False),
            "screenshot_paths": json.dumps(list(body.screenshot_paths), ensure_ascii=False),
            "run_screenshots": json.dumps(list(body.run_screenshots), ensure_ascii=False),
            "code_screenshots": json.dumps(list(body.code_screenshots), ensure_ascii=False),
            "homework_screenshots": json.dumps(list(body.homework_screenshots), ensure_ascii=False),
            "logo_config": json.dumps(_resolve_logo_config(body.template_id), ensure_ascii=False),
            "teacher_observation": body.teacher_observation or "",
            "observations": json.dumps(body.observations or {}, ensure_ascii=False),
            "ai_meta": json.dumps(ai_meta_payload, ensure_ascii=False) if ai_meta_payload else None,
            # P3: 默认图（用户手填 > 课程库默认）
            "works_image": body.works_image or lesson_works_image,
            "process_image": body.process_image or lesson_process_image,
            "status": "draft",
        }
        batch = await batch_svc.create_batch_report(session, batch_data)
        batch_id = batch.id
        log.info("批量报告创建成功: id=%s class=%s", batch_id, klass.name)
        # 第2步录入的五维评分回写到 score_records（用原始 dim_id→score 形式）
        if body.scores:
            try:
                await upsert_scores(session, batch_id, body.scores)
            except Exception as e:
                log.warning("五维评分回写失败（不影响报告生成）: %s", e)
    except Exception as e:
        log.exception("创建批量报告失败: %s", e)

    # 7. 若 auto_export 则导出 PDF
    if body.auto_export and not shared_error and batch_id:
        report_progress("exporting", "正在导出 PDF…", 94)
        from types import SimpleNamespace as _NS

        # 构造伪 record 供渲染（共享内容 + 当前学生评价）
        def _make_record(student_id: int, eval_text: str) -> _NS:
            return _NS(
                id=batch_id,
                student_id=student_id,
                evaluation=eval_text,
                course_topic=course_topic,
                course_date=course_date,
                ability_improvement=shared.get("ability_improvement", ""),
                knowledge_points=json.dumps(shared.get("knowledge_points", []), ensure_ascii=False),
                content_items=json.dumps(shared.get("content_items", []), ensure_ascii=False),
                vocabulary=json.dumps(shared.get("vocabulary", {}), ensure_ascii=False),
                homework=json.dumps(shared.get("homework", {}), ensure_ascii=False),
                generated_fields=json.dumps(shared.get("generated_fields", {}), ensure_ascii=False),
                logo_config=json.dumps(_resolve_logo_config(body.template_id), ensure_ascii=False),
                teacher_observation=body.teacher_observation or "",
                observations=json.dumps(body.observations or {}, ensure_ascii=False),
                project_folder=body.project_folder or "",
                project_meta=None,
                ai_meta=None,
                screenshot_paths=json.dumps(list(body.screenshot_paths), ensure_ascii=False),
            )

        tpl_cfg = get_template_config(body.template_id)
        tpl_merged = merge_layout_with_theme(tpl_cfg, None)
        batch_margin = {
            "top": f"{tpl_merged['page_margin_top']}mm",
            "right": f"{tpl_merged['page_margin_right']}mm",
            "bottom": f"{tpl_merged['page_margin_bottom']}mm",
            "left": f"{tpl_merged['page_margin_left']}mm",
        }
        pdf_gen = PDFGenerator()
        for i, result in enumerate(results):
            try:
                student_name = result.student_name or "学生"
                template_id = body.template_id
                rec = _make_record(result.student_id, result.evaluation or "")
                renderer = ReportRenderer(template_id)
                html = renderer.render(
                    rec, student_name=student_name,
                    run_screenshots=body.run_screenshots,
                    code_screenshots=body.code_screenshots,
                    homework_screenshots=body.homework_screenshots,
                )

                has_custom_dir = bool(body.output_dir or settings.report.custom_output_dir or body.project_folder)
                if has_custom_dir:
                    pdf_out, img_out = await _export_paths(rec, student_name, body.output_dir, body.project_folder, session)
                    output_path = pdf_out
                else:
                    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                    output_path = Path(settings.report.output_dir) / f"batch_{batch_id}_{result.student_id}_{timestamp}.pdf"

                await pdf_gen.generate(html, str(output_path), margin=batch_margin)
                log.info("批量导出 PDF 成功: student_id=%s path=%s", result.student_id, output_path)

                # 自动将 PDF 转为 JPG 长图
                if has_custom_dir and settings.image.enabled:
                    try:
                        img_out.parent.mkdir(parents=True, exist_ok=True)
                        pdf_to_long_image(
                            str(output_path),
                            output_path=str(img_out),
                            dpi=settings.image.dpi,
                            quality=settings.image.quality,
                        )
                        log.info("批量 JPG 已生成: %s", img_out)
                    except Exception as e:
                        log.warning("批量 PDF 转长图失败 student_id=%s: %s", result.student_id, e)
                elif output_path.exists() and settings.image.enabled:
                    try:
                        pdf_to_long_image(str(output_path))
                    except Exception as e:
                        log.warning("批量 PDF 转长图失败 student_id=%s: %s", result.student_id, e)
            except Exception as e:
                log.warning("批量导出 PDF 失败 student_id=%s: %s", result.student_id, e)

    success_count = sum(1 for r in results if r.error is None)
    return BatchGenerateResponse(
        class_name=klass.name,
        total=len(results),
        success=success_count,
        failed=len(results) - success_count,
        results=results,
        batch_id=batch_id,
    )


# =========================
# 批量生成：后台任务（真实进度 / 可取消）
# =========================

async def _run_batch_task(task, body: BatchGenerateRequest) -> None:
    """在后台执行批量生成，通过 ContextVar 向任务写入阶段进度。"""
    token = current_task.set(task)
    factory = get_session_factory()
    try:
        check_cancelled(task)
        async with factory() as session:
            # 复用同步生成逻辑；它内部通过 current_task 上报进度
            response: BatchGenerateResponse = await batch_generate_reports(body, session)
        finish_task(task, {
            "batch_id": response.batch_id,
            "class_name": response.class_name,
            "total": response.total,
            "success": response.success,
            "failed": response.failed,
            "results": [r.model_dump() for r in response.results],
        })
        log.info("后台批量生成完成: task=%s batch=%s", task.task_id, response.batch_id)
    except GenerationCancelled:
        fail_task(task, "已取消", cancelled=True)
        log.info("后台批量生成已取消: task=%s", task.task_id)
    except asyncio.CancelledError:
        fail_task(task, "已取消", cancelled=True)
        log.info("后台批量生成被中断: task=%s", task.task_id)
    except Exception as e:  # noqa: BLE001 - 后台任务必须兜底，否则状态永远 running
        log.exception("后台批量生成失败: task=%s", task.task_id)
        fail_task(task, str(e))
    finally:
        current_task.reset(token)


@router.post(
    "/api/reports/batch/async",
    summary="启动后台批量生成任务（返回 task_id，用 /batch/task/{id} 查询进度）",
)
async def start_batch_generate_async(body: BatchGenerateRequest) -> dict:
    """启动批量生成后台任务，立即返回任务 ID。"""
    # 先快速校验班级与学生，避免无意义的后台任务
    from backend.models import Class as ClassModel, Student as StudentModel

    factory = get_session_factory()
    async with factory() as session:
        klass = await session.get(ClassModel, body.class_id)
        if klass is None:
            raise HTTPException(status_code=404, detail="班级不存在")
        excluded = set(body.excluded_student_ids or [])
        stmt = select(func.count(StudentModel.id)).where(
            StudentModel.class_id == body.class_id,
            StudentModel.id.notin_(excluded) if excluded else True,
        )
        student_count = int((await session.execute(stmt)).scalar() or 0)
    if student_count == 0:
        raise HTTPException(status_code=400, detail="没有可生成报告的学生")

    task = create_task(students_total=student_count)
    report_progress("queued", "任务已排队…", 1)
    handle = asyncio.create_task(_run_batch_task(task, body))
    task.handle = handle
    return {"task_id": task.task_id, "students_total": student_count}


@router.get(
    "/api/reports/batch/task/{task_id}",
    summary="查询后台批量生成任务的进度与结果",
)
async def get_batch_generate_task(task_id: str) -> dict:
    task = get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在或已过期")
    return task.snapshot()


@router.post(
    "/api/reports/batch/task/{task_id}/cancel",
    summary="取消后台批量生成任务",
)
async def cancel_batch_generate_task(task_id: str) -> dict:
    ok = request_cancel(task_id)
    if not ok:
        raise HTTPException(status_code=409, detail="任务不存在或已结束，无法取消")
    return {"task_id": task_id, "cancel_requested": True}


# =========================
# 报告预览
# =========================

@router.post(
    "/api/reports/{record_id}/preview",
    response_class=Response,
    summary="预览报告 HTML（可带布局覆盖）",
)
async def preview_report(
    record_id: int,
    body: dict = Body(default={}),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """预览报告 HTML，支持传递 layout_config 即时生效。

    POST body 可选字段:
      - template_id (str): 默认 "minimal"
      - layout_config (dict): 布局覆盖（与 LayoutConfigSchema 一致）
      - screenshot_paths (list[str]): 覆盖截图路径（不传则使用数据库记录中的截图）

    返回 Content-Type: text/html，可直接在 iframe 中展示。
    """
    import json as _json

    template_id = body.get("template_id", "minimal")
    layout_config = body.get("layout_config")
    body_screenshots = body.get("screenshot_paths")

    try:
        record = await record_svc.get_record(session, record_id)
    except RecordNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    # 应用临时 overrides（不写库，仅本次预览/导出生效）
    overrides = body.get("overrides") or {}
    if overrides:
        _apply_overrides_to_record(record, overrides)
        log.info("预览: 应用 overrides 字段: %s", list(overrides.keys()))

    # 如果请求中传了截图路径，覆盖数据库中的
    if body_screenshots is not None:
        log.info("预览: 收到截图路径 %d 条: %s", len(body_screenshots), body_screenshots[:3])
        record.screenshot_paths = _json.dumps(body_screenshots, ensure_ascii=False)
    else:
        log.info("预览: 请求体中没有 screenshot_paths，使用 DB 原始值 (type=%s)", type(record.screenshot_paths).__name__)

    # 提取分类截图
    body_run_screenshots = body.get("run_screenshots")
    body_code_screenshots = body.get("code_screenshots")
    body_homework_screenshots = body.get("homework_screenshots")

    # 如果请求中没有传入分类截图，尝试从 project_meta 中恢复
    if not body_run_screenshots and not body_code_screenshots and not body_homework_screenshots:
        _pm = _load_json(getattr(record, "project_meta", None), {})
        _extra = _pm.get("_extra_screenshots", {})
        if not body_run_screenshots:
            body_run_screenshots = _extra.get("run", [])
        if not body_code_screenshots:
            body_code_screenshots = _extra.get("code", [])
        if not body_homework_screenshots:
            body_homework_screenshots = _extra.get("homework", [])

    student_name = ""
    if record.student_id:
        try:
            from backend.models import Student as StudentModel
            student = await session.get(StudentModel, record.student_id)
            if student:
                student_name = student.name
        except Exception:
            pass

    try:
        renderer = ReportRenderer(template_id)
    except TemplateNotFoundError as e:
        raise HTTPException(status_code=400, detail=str(e))

    html = renderer.render(record, student_name=student_name, layout_config=layout_config, run_screenshots=body_run_screenshots, code_screenshots=body_code_screenshots, homework_screenshots=body_homework_screenshots)
    html = wrap_preview_html(html)
    return Response(content=html, media_type="text/html; charset=utf-8")


# =========================
# 模板管理
# =========================

@router.get(
    "/api/templates",
    response_model=list[TemplateListItem],
    summary="获取可用内置模板列表",
)
async def templates_list() -> list[TemplateListItem]:
    """返回所有可用模板及其元信息。"""
    templates = list_templates()
    return [TemplateListItem(**t) for t in templates]


@router.get(
    "/api/templates/{template_id}/config",
    response_model=dict,
    summary="获取单个模板完整配置（含主题默认值）",
)
async def template_config(
    template_id: str,
) -> dict:
    """返回指定模板的完整 config.json。

    前端可用此接口初始化布局设置面板的默认值。
    """
    try:
        config = get_template_config(template_id)
        return config
    except TemplateNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# =========================
# 资产管理（截图上传）
# =========================

SUPPORTED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


@assets_router.post(
    "/screenshot",
    response_model=dict,
    summary="上传课程截图",
)
async def upload_screenshot(
    file: UploadFile,
) -> dict:
    """上传截图，保存到 data/screenshots/，返回访问路径。"""
    if file.content_type not in SUPPORTED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的图片格式: {file.content_type}，支持: {SUPPORTED_IMAGE_TYPES}",
        )

    ext = _guess_extension(file.content_type)
    filename = f"{uuid.uuid4().hex}{ext}"
    save_dir = Path(settings.report.screenshot_dir)
    save_dir.mkdir(parents=True, exist_ok=True)
    save_path = save_dir / filename

    try:
        content = await file.read()
        save_path.write_bytes(content)
    except Exception as e:
        log.exception("截图上传写入失败: %s", e)
        raise HTTPException(status_code=500, detail="截图保存失败")

    log.info("截图已上传: %s (%d bytes)", filename, len(content))
    return {
        "filename": filename,
        "path": f"/api/assets/screenshots/{filename}",
        "size_bytes": len(content),
        "mime_type": file.content_type,
    }


@assets_router.post(
    "/logo",
    response_model=dict,
    summary="上传 Logo",
)
async def upload_logo(
    file: UploadFile,
) -> dict:
    """上传机构 Logo，保存到 data/assets/，覆盖旧文件。"""
    if file.content_type not in SUPPORTED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的图片格式: {file.content_type}，支持: {SUPPORTED_IMAGE_TYPES}",
        )

    ext = _guess_extension(file.content_type)
    filename = f"logo{ext}"
    save_dir = Path(settings.report.asset_dir)
    save_dir.mkdir(parents=True, exist_ok=True)
    save_path = save_dir / filename

    try:
        content = await file.read()
        save_path.write_bytes(content)
    except Exception as e:
        log.exception("Logo 上传写入失败: %s", e)
        raise HTTPException(status_code=500, detail="Logo 保存失败")

    log.info("Logo 已上传: %s (%d bytes)", filename, len(content))
    return {
        "filename": filename,
        "path": f"/api/assets/logo{ext}",
        "size_bytes": len(content),
        "mime_type": file.content_type,
    }


@assets_router.get(
    "/logo",
    response_model=dict,
    summary="获取当前 Logo 信息",
)
async def get_logo_info() -> dict:
    """返回当前 Logo 是否存在、路径、尺寸等信息。"""
    from PIL import Image, UnidentifiedImageError

    asset_dir = Path(settings.report.asset_dir)
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        logo_path = asset_dir / f"logo{ext}"
        if logo_path.exists():
            try:
                img = Image.open(logo_path)
                width, height = img.size
                return {
                    "exists": True,
                    "path": f"/api/assets/logo{ext}",
                    "filename": f"logo{ext}",
                    "width": width,
                    "height": height,
                    "format": img.format,
                    "mime_type": f"image/{img.format.lower()}" if img.format else "image/png",
                }
            except (UnidentifiedImageError, OSError):
                # 文件存在但无法识别为图片，视为不存在
                continue
    return {"exists": False, "path": None}


# =========================
# 静态文件挂载（截图/Logo 访问）
# =========================
def _guess_extension(mime_type: str) -> str:
    """从 MIME 类型推断文件扩展名。"""
    return {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }.get(mime_type, ".bin")


# =========================
# 草稿管理统一列表（合并 CourseRecord + BatchReport，全局分页）
# =========================

@router.get(
    "/api/drafts",
    response_model=dict,
    summary="草稿列表（合并个人报告 + 批量报告，统一分页）",
)
async def list_drafts(
    class_id: int | None = Query(None, description="按班级过滤"),
    status: str | None = Query(None, description="按状态过滤"),
    keyword: str | None = Query(None, description="按课程名搜索"),
    template_id: str | None = Query(None, description="按模板过滤"),
    report_type: str | None = Query(None, description="报告类型: course=课程报告 / stage=阶段报告"),
    date_from: str | None = Query(None, description="上课日期起 YYYY-MM-DD"),
    date_to: str | None = Query(None, description="上课日期止 YYYY-MM-DD"),
    sort_by: str = Query("updated_at", description="排序字段: updated_at/created_at/course_date/student_count"),
    sort_dir: str = Query("desc", description="排序方向: asc/desc"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=200, description="每页数量"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """合并批量报告与个人报告，全局筛选+排序+分页。

    解决前端双重分页问题：之前前端同时调两个接口（各自分页）再本地合并，
    导致第 2 页起没有数据。此接口在服务端统一排序分页。
    """
    from backend.models import BatchReport, CourseRecord, Student as StudentModel
    from backend.models.stage_report import StageReport
    from backend.services import batch_reports as _batch_svc

    _want_course = report_type in (None, "", "course")
    _want_stage = report_type in (None, "", "stage")

    # ---- 1. 查询 BatchReport（课程报告）----
    bq = select(BatchReport)
    if class_id is not None:
        bq = bq.where(BatchReport.class_id == class_id)
    if status:
        bq = bq.where(BatchReport.status == status)
    if keyword:
        kw = f"%{keyword}%"
        bq = bq.where(
            BatchReport.course_topic.ilike(kw)
            | BatchReport.class_name.ilike(kw)
        )
    if template_id:
        bq = bq.where(BatchReport.template_id == template_id)
    if date_from:
        bq = bq.where(BatchReport.course_date >= date_from)
    if date_to:
        bq = bq.where(BatchReport.course_date <= date_to)

    batch_result = await session.execute(bq) if _want_course else None
    batches = list(batch_result.scalars().all()) if batch_result else []

    # ---- 2. 查询 CourseRecord ----
    rq = select(CourseRecord)
    if class_id is not None:
        rq = rq.join(StudentModel, CourseRecord.student_id == StudentModel.id)
        rq = rq.where(StudentModel.class_id == class_id)
    if status:
        rq = rq.where(CourseRecord.status == status)
    if keyword:
        kw = f"%{keyword}%"
        rq = rq.where(CourseRecord.course_topic.ilike(kw))
    if template_id:
        rq = rq.where(CourseRecord.template_id == template_id)
    if date_from:
        rq = rq.where(CourseRecord.course_date >= date_from)
    if date_to:
        rq = rq.where(CourseRecord.course_date <= date_to)

    record_result = await session.execute(rq) if _want_course else None
    records = list(record_result.scalars().all()) if record_result else []

    batch_dicts = [_batch_svc.to_list_dict(b) for b in batches]
    for d in batch_dicts:
        d["rowKey"] = "batch_" + str(d["id"])

    record_dicts = [_record_to_list_item(r).model_dump() for r in records]
    for d in record_dicts:
        d["_type"] = "record"
        d["rowKey"] = "record_" + str(d["id"])
        d["class_name"] = "-"
        # 个人报告固定 1 个学生（与批量报告的 student_count 对齐以便统一排序）
        d["student_count"] = 1

    # 个人报告补充班级名（通过 student → klass）
    if records:
        student_ids = {r.student_id for r in records}
        students = (await session.execute(
            select(StudentModel).where(StudentModel.id.in_(student_ids))
        )).scalars().all()
        from backend.models import Class as ClassModel
        class_ids = {s.class_id for s in students if s.class_id}
        classes = (await session.execute(
            select(ClassModel).where(ClassModel.id.in_(class_ids))
        )).scalars().all()
        class_map = {c.id: c.name for c in classes}
        stu_map = {s.id: s.class_id for s in students}
        for d, r in zip(record_dicts, records):
            cid = stu_map.get(r.student_id)
            if cid:
                d["class_name"] = class_map.get(cid, "-")

    # ---- 2.5 查询 StageReport（阶段报告）→ 按「班级 + 阶段」聚合为班级批次 ----
    # 与课程报告的 batch_reports 对齐：报告记录里一条 = 一个班级一个阶段，
    # 能看到班里每个人（students 明细），并能整批导出。底层仍是 stage_reports
    # 一人一条存储，这里只做展示层聚合，不改数据结构、无需数据迁移。
    stage_dicts: list[dict] = []
    if _want_stage:
        sq = select(StageReport)
        if class_id is not None:
            sq = sq.where(StageReport.class_id == class_id)
        if status:
            sq = sq.where(StageReport.status == status)
        if template_id:
            sq = sq.where(StageReport.template_id == template_id)
        if keyword:
            kw = f"%{keyword}%"
            sq = sq.where(StageReport.period_label.ilike(kw))
        if date_from:
            sq = sq.where(StageReport.updated_at >= date_from)
        if date_to:
            sq = sq.where(StageReport.updated_at <= date_to + " 23:59:59")
        stage_result = await session.execute(sq)
        stage_records = list(stage_result.scalars().all())

        # 批量取学生/班级名
        stu_ids = {r.student_id for r in stage_records}
        cls_ids = {r.class_id for r in stage_records}
        stu_map: dict[int, str] = {}
        cls_map: dict[int, str] = {}
        if stu_ids:
            for s in (await session.execute(
                select(StudentModel).where(StudentModel.id.in_(stu_ids))
            )).scalars().all():
                stu_map[s.id] = s.name
        if cls_ids:
            from backend.models import Class as ClassModel
            for c in (await session.execute(
                select(ClassModel).where(ClassModel.id.in_(cls_ids))
            )).scalars().all():
                cls_map[c.id] = c.name

        # 按 (class_id, period_label) 分组
        groups: dict[tuple[int, str], list] = {}
        for sr in stage_records:
            key = (sr.class_id, (sr.period_label or "").strip())
            groups.setdefault(key, []).append(sr)

        for (cid, period), group in groups.items():
            period_text = period or "阶段报告"
            class_name = cls_map.get(cid, "")
            # 明细：班里每个人（供「查看」与批量导出勾选）
            students: list[dict] = []
            for sr in group:
                try:
                    lessons = json.loads(sr.lessons_snapshot or "[]")
                except (ValueError, TypeError):
                    lessons = []
                students.append({
                    "id": sr.student_id,
                    "name": stu_map.get(sr.student_id, ""),
                    "report_id": sr.id,
                    "lesson_count": len(lessons),
                    "evaluation": (sr.evaluation or "")[:220],
                    "status": sr.status,
                })
            students.sort(key=lambda s: s["name"])
            # 批次状态：全部已导出才算 finalized，否则 draft
            statuses = {sr.status for sr in group}
            batch_status = "finalized" if statuses == {"finalized"} else "draft"
            latest = max((sr.updated_at for sr in group if sr.updated_at), default=None)
            created = min((sr.created_at for sr in group if sr.created_at), default=None)
            sd = {
                "id": min(sr.id for sr in group),          # 稳定代表 id（用于排序兜底）
                "class_id": cid,
                "class_name": class_name,
                "period_label": period,
                "course_topic": f"【阶段报告】{period_text} · {class_name}",
                "course_date": latest.strftime("%Y-%m-%d") if latest else "",
                "student_count": len(group),
                "showcase_count": 0,
                "lesson_count": max((s["lesson_count"] for s in students), default=0),
                "template_id": next((sr.template_id for sr in group if sr.template_id), "stage_default"),
                "status": batch_status,
                "created_at": created,
                "updated_at": latest,
                "report_ids": [sr.id for sr in group],
                "students": students,
                "_type": "stage",
                # 复合 key：一班一阶段唯一，避免与 batch_/record_ 撞键
                "rowKey": f"stage_{cid}_{period}",
            }
            stage_dicts.append(sd)

    # ---- 3. 合并 + 全局排序 + 分页 ----
    merged = batch_dicts + record_dicts + stage_dicts

    # 排序字段映射：记录里没有的字段（student_count for record）按 -1/"" 兜底，
    # 让两类报告在同一排序下都给出稳定结果
    sort_field = sort_by if sort_by in ("updated_at", "created_at", "course_date", "student_count") else "updated_at"
    reverse = (sort_dir or "desc").lower() == "desc"

    def _sort_key(x: dict):
        val = x.get(sort_field)
        if sort_field in ("updated_at", "created_at"):
            # 缺值用 0 兜底
            return val or 0
        if sort_field == "course_date":
            # 个人报告没 course_date 用空串，批量报告有，混排时空串始终排到一边
            return val or ""
        if sort_field == "student_count":
            # 个人报告 student_count=1，批量报告=实际人数，混排自然可比
            return val if isinstance(val, (int, float)) else 0
        return val or 0

    # 稳定排序：单次排序，key=(主字段, id) 元组，避免二次 sort 覆盖主排序
    merged.sort(key=lambda x: (_sort_key(x), x.get("id") or 0), reverse=reverse)

    total = len(merged)
    offset = (page - 1) * page_size
    items = merged[offset:offset + page_size]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# =========================
# PR3: 学生展示图（每学生独有）
# =========================
#
# 设计：
# - 上传：POST /api/assets/showcase/upload (form: batch_id, student_id, file)
#   → 保存到 data/showcase/batch{batch_id}_stu{student_id}_{hash}.{ext}
#   → 返回 {"path": "/api/assets/showcase/xxx.jpg", "url": "..."}
# - 写库：POST /api/batch-reports/{batch_id}/showcase  body: {student_id, path}
#   → 更新 batch_reports.student_showcase_photos JSON
# - 删除：DELETE /api/batch-reports/{batch_id}/showcase/{student_id}
#   → 从 JSON 移除并删除磁盘文件


_ALLOWED_SHOWCASE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_MAX_SHOWCASE_BYTES = 10 * 1024 * 1024  # 10MB


@router.post(
    "/api/assets/showcase/upload",
    summary="上传学生展示图（PR3）",
)
async def upload_showcase(
    batch_id: int,
    student_id: int,
    file: UploadFile = ...,
    kind: str = "works",
    session: AsyncSession = Depends(get_session),
) -> dict:
    """上传某学生在某批量报告中的图片。

    - kind=works（作品图①，默认）：保存到 data/showcase/，URL /api/assets/showcase/
    - kind=process（过程图②）：保存到 data/assets/process/，URL /api/assets/process/
    - 接受 jpg/png/webp，最大 10MB；不写库，调用方再用 /showcase 接口写入
    """
    settings = get_settings()
    if kind == "process":
        save_dir = Path(settings.report.asset_dir) / "process"
        url_prefix = "/api/assets/process/"
    else:
        screenshot_dir = Path(settings.report.screenshot_dir)
        save_dir = screenshot_dir.parent / "showcase"
        url_prefix = "/api/assets/showcase/"
    save_dir.mkdir(parents=True, exist_ok=True)

    # 校验扩展名
    ext = Path(file.filename or "").suffix.lower()
    if ext not in _ALLOWED_SHOWCASE_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的图片格式: {ext}（仅允许 jpg/png/webp）",
        )

    # 校验大小
    content = await file.read()
    if len(content) > _MAX_SHOWCASE_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"图片过大: {len(content)} bytes（最大 {_MAX_SHOWCASE_BYTES // 1024 // 1024}MB）",
        )

    fname = f"batch{batch_id}_stu{student_id}_{kind}_{uuid.uuid4().hex[:8]}{ext}"
    out = save_dir / fname
    out.write_bytes(content)
    log.info("图片已保存: %s (%d bytes)", out, len(content))

    return {
        "path": f"{url_prefix}{fname}",
        "filename": fname,
        "size": len(content),
        "kind": kind,
    }


@router.post(
    "/api/batch-reports/{batch_id}/showcase",
    summary="把展示图路径写入批量报告（PR3）",
)
async def set_student_showcase(
    batch_id: int,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """设置某学生在某批量报告中的展示图路径。"""
    from backend.services import batch_reports as batch_svc
    from backend.models import BatchReport

    student_id = body.get("student_id")
    path = body.get("path")
    kind = body.get("kind", "works")
    if student_id is None or not path:
        raise HTTPException(status_code=400, detail="student_id 和 path 必填")

    try:
        batch = await batch_svc.get_batch_report(session, batch_id)
    except batch_svc.BatchReportNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    # P3: 按 kind 写对应字段（works 沿用 PR3 的 student_showcase_photos）
    import json as _json
    if kind == "process":
        field_name = "student_process_images"
    else:
        field_name = "student_showcase_photos"
    photos: dict[str, str] = {}
    raw = getattr(batch, field_name, None)
    if raw:
        try:
            photos = _json.loads(raw)
        except (_json.JSONDecodeError, TypeError):
            photos = {}

    sid_str = str(student_id)
    old_path = photos.get(sid_str)
    photos[sid_str] = path
    setattr(batch, field_name, _json.dumps(photos, ensure_ascii=False))
    batch.updated_at = datetime.now(timezone.utc)
    await session.commit()
    log.info("批量报告 %d 学生 %d %s 图已更新: %s", batch_id, student_id, kind, path)

    # 清理旧文件（如果旧路径在 showcase/ 目录内）
    if old_path and old_path != path and old_path.startswith("/api/assets/showcase/"):
        try:
            settings = get_settings()
            screenshot_dir = Path(settings.report.screenshot_dir)
            showcase_dir = screenshot_dir.parent / "showcase"
            old_filename = old_path[len("/api/assets/showcase/"):]
            old_file = showcase_dir / old_filename
            if old_file.exists():
                old_file.unlink()
                log.info("已删除旧展示图: %s", old_file)
        except Exception as e:
            log.warning("删除旧展示图失败: %s", e)

    return {"batch_id": batch_id, "student_id": student_id, "path": path, "total": len(photos)}


@router.delete(
    "/api/batch-reports/{batch_id}/showcase/{student_id}",
    summary="删除某学生的展示图（PR3）",
)
async def delete_student_showcase(
    batch_id: int,
    student_id: int,
    kind: str = "works",
    session: AsyncSession = Depends(get_session),
) -> dict:
    """从批量报告中删除某学生的图片（同时删除磁盘文件）。"""
    from backend.services import batch_reports as batch_svc
    import json as _json

    try:
        batch = await batch_svc.get_batch_report(session, batch_id)
    except batch_svc.BatchReportNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    field_name = "student_process_images" if kind == "process" else "student_showcase_photos"
    raw = getattr(batch, field_name, None)
    if not raw:
        return {"batch_id": batch_id, "student_id": student_id, "removed": False}

    photos: dict[str, str] = {}
    try:
        photos = _json.loads(raw)
    except (_json.JSONDecodeError, TypeError):
        photos = {}

    sid_str = str(student_id)
    old_path = photos.pop(sid_str, None)
    setattr(batch, field_name, _json.dumps(photos, ensure_ascii=False) if photos else None)
    batch.updated_at = datetime.now(timezone.utc)
    await session.commit()

    if old_path and old_path.startswith("/api/assets/showcase/"):
        try:
            settings = get_settings()
            screenshot_dir = Path(settings.report.screenshot_dir)
            showcase_dir = screenshot_dir.parent / "showcase"
            old_filename = old_path[len("/api/assets/showcase/"):]
            old_file = showcase_dir / old_filename
            if old_file.exists():
                old_file.unlink()
        except Exception as e:
            log.warning("删除展示图文件失败: %s", e)

    return {"batch_id": batch_id, "student_id": student_id, "removed": bool(old_path)}
