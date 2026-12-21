"""阶段性课程报告 API（P5）。"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.db import get_session
from backend.models import Class, Student
from backend.schemas.stage_report import (
    StageReportGenerateRequest,
    StageReportRead,
    StageReportUpdate,
    to_read_dict,
)
from backend.services import stage_report as stage_svc
from backend.services.pdf_generator import PDFGenerationError, PDFGenerator
from backend.services.stage_report_renderer import render_stage_report
from backend.utils.logger import get_logger

log = get_logger(__name__)

router = APIRouter(prefix="/api/stage-reports", tags=["stage-reports"])


def _safe_name(value: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", value or "").strip(" .") or "未命名"


async def _render_one(session: AsyncSession, report_id: int) -> tuple[dict, str]:
    record = await stage_svc.get_stage_report(session, report_id)
    student = await session.get(Student, record.student_id)
    klass = await session.get(Class, record.class_id)
    data = to_read_dict(
        record,
        student_name=student.name if student else "",
        class_name=klass.name if klass else "",
    )
    return data, render_stage_report(data, data.get("template_id"))


@router.post("/generate", response_model=dict, summary="按班级生成阶段性报告")
async def generate_stage_reports(
    body: StageReportGenerateRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        items = await stage_svc.generate_stage_reports(
            session,
            class_id=body.class_id,
            period_label=body.period_label,
            limit=body.limit,
            use_ai=body.use_ai,
            student_ids=body.student_ids,
            template_id=body.template_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return {"items": items, "total": len(items)}


@router.get("/templates/list", response_model=dict, summary="列出阶段报告可用模板")
async def list_stage_templates() -> dict:
    from backend.services.stage_report_renderer import list_stage_templates as _list

    items = _list()
    return {"items": items, "total": len(items)}


@router.get("", response_model=dict, summary="列出阶段性报告")
async def list_stage_reports(
    class_id: int | None = Query(None),
    student_id: int | None = Query(None),
    period_label: str | None = Query(None),
    session: AsyncSession = Depends(get_session),
) -> dict:
    items = await stage_svc.list_stage_reports(
        session, class_id=class_id, student_id=student_id, period_label=period_label
    )
    return {"items": items, "total": len(items)}


@router.get("/{report_id}", response_model=StageReportRead, summary="获取单条阶段性报告")
async def get_stage_report(
    report_id: int, session: AsyncSession = Depends(get_session)
) -> StageReportRead:
    try:
        await stage_svc.get_stage_report(session, report_id)
    except stage_svc.StageReportNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    data = await _render_one(session, report_id)
    return StageReportRead(**data[0])


@router.patch("/{report_id}", response_model=StageReportRead, summary="编辑阶段性报告")
async def update_stage_report(
    report_id: int,
    body: StageReportUpdate,
    session: AsyncSession = Depends(get_session),
) -> StageReportRead:
    try:
        await stage_svc.update_stage_report(
            session, report_id, body.model_dump(exclude_unset=True)
        )
    except stage_svc.StageReportNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    data = await _render_one(session, report_id)
    return StageReportRead(**data[0])


@router.delete("/{report_id}", response_model=dict, summary="删除阶段性报告")
async def delete_stage_report(
    report_id: int, session: AsyncSession = Depends(get_session)
) -> dict:
    try:
        record = await stage_svc.get_stage_report(session, report_id)
    except stage_svc.StageReportNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    await session.delete(record)
    await session.commit()
    return {"deleted": 1}


@router.post("/{report_id}/regenerate-evaluation", response_model=dict, summary="重生成阶段评价")
async def regenerate_evaluation(
    report_id: int, session: AsyncSession = Depends(get_session)
) -> dict:
    try:
        evaluation, error = await stage_svc.regenerate_evaluation(session, report_id)
    except stage_svc.StageReportNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return {"evaluation": evaluation, "error": error}


@router.post("/{report_id}/preview", response_class=Response, summary="预览阶段性报告 HTML")
async def preview_stage_report(
    report_id: int, session: AsyncSession = Depends(get_session)
) -> Response:
    _, html = await _render_one(session, report_id)
    return Response(content=html, media_type="text/html; charset=utf-8")


@router.post("/{report_id}/export", response_model=dict, summary="导出单份阶段性报告 PDF")
async def export_stage_report(
    report_id: int,
    body: dict = Body(default={}),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """P5：阶段报告豁免图片审查，不调用 export_guard。"""
    data, html = await _render_one(session, report_id)

    settings = get_settings()
    # 与课程报告共用同一导出根目录（custom_output_dir 优先），放到
    # {日期}_{班级}/阶段报告/ 子目录，方便在课程报告导出位置一并找到。
    from backend.config import PROJECT_ROOT

    base_str = (
        body.get("output_dir")
        or settings.report.custom_output_dir
        or settings.report.output_dir
    )
    base_dir = Path(base_str)
    if not base_dir.is_absolute():
        base_dir = PROJECT_ROOT / base_str

    # 日期取报告更新时间（无单独上课日期），格式 YYYY-MM-DD
    updated = data.get("updated_at")
    date_part = updated.strftime("%Y-%m-%d") if updated else datetime.now(UTC).strftime("%Y-%m-%d")
    class_part = _safe_name(data["class_name"])
    output_dir = base_dir / f"{date_part}_{class_part}" / "阶段报告"
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    filename = (
        f"阶段报告_{_safe_name(data['class_name'])}_{_safe_name(data['student_name'])}"
        f"_{timestamp}.pdf"
    )
    path = output_dir / filename
    try:
        await PDFGenerator().generate(
            html, str(path), margin={"top": "10mm", "right": "10mm", "bottom": "10mm", "left": "10mm"}
        )
    except PDFGenerationError as e:
        raise HTTPException(status_code=500, detail=f"PDF 生成失败: {e}") from e
    # 导出后标记为已导出（与课程报告状态语义一致）
    await stage_svc.update_stage_report(session, report_id, {"status": "finalized"})
    return {
        "pdf_path": f"/api/reports/pdf/{filename}",
        "filename": filename,
        "path": str(path),
        "output_dir": str(output_dir),
    }


@router.post("/export-class", response_model=dict, summary="按班级批量导出阶段性报告")
async def export_stage_class(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_session),
) -> dict:
    class_id = body.get("class_id")
    if class_id is None:
        raise HTTPException(status_code=400, detail="class_id 必填")
    report_ids = body.get("report_ids")
    if report_ids:
        reports = await stage_svc.list_stage_reports(session, class_id=int(class_id))
        wanted = set(int(x) for x in report_ids)
        reports = [r for r in reports if r["id"] in wanted]
    else:
        reports = await stage_svc.list_stage_reports(session, class_id=int(class_id))

    results: list[dict] = []
    errors: list[dict] = []
    for report in reports:
        try:
            result = await export_stage_report(report["id"], body, session)
            results.append({
                "student_id": report["student_id"],
                "student_name": report["student_name"],
                "pdf_path": result["pdf_path"],
                "filename": result["filename"],
                "path": result["path"],
                "output_dir": result["output_dir"],
            })
        except Exception as e:
            log.exception("阶段报告批量导出失败: id=%s", report["id"])
            errors.append({
                "student_id": report["student_id"],
                "error": str(e),
            })
    return {"success": len(results), "failed": len(errors), "items": results, "errors": errors}
