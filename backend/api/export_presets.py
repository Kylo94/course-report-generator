"""导出模板预设 API（P4）。"""
from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.db import get_session
from backend.schemas.export_preset import (
    ExportPresetCreate,
    ExportPresetUpdate,
    to_read_dict,
)
from backend.services import export_presets as preset_svc
from backend.utils.logger import get_logger

log = get_logger(__name__)

router = APIRouter(prefix="/api/export-presets", tags=["export-presets"])


_ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
_MAX_LOGO_BYTES = 5 * 1024 * 1024


@router.post("/upload-logo", response_model=dict, summary="上传预设专用 Logo")
async def upload_preset_logo(file: UploadFile = File(...)) -> dict:
    """保存到 data/assets/logo-presets/，返回可由三种格式共用的 URL。"""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in _ALLOWED_IMAGE_EXTS:
        raise HTTPException(status_code=400, detail=f"不支持的图片格式: {ext}")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件为空")
    if len(content) > _MAX_LOGO_BYTES:
        raise HTTPException(status_code=400, detail="Logo 不能超过 5MB")

    settings = get_settings()
    save_dir = Path(settings.report.asset_dir) / "logo-presets"
    save_dir.mkdir(parents=True, exist_ok=True)
    filename = f"preset_{uuid4().hex[:12]}{ext}"
    (save_dir / filename).write_bytes(content)
    log.info("预设 Logo 已上传: %s (%d bytes)", filename, len(content))
    return {"path": f"/api/assets/logo-presets/{filename}", "filename": filename}


@router.get("", response_model=dict, summary="列出导出预设")
async def list_presets(session: AsyncSession = Depends(get_session)) -> dict:
    items = await preset_svc.list_presets(session)
    return {"items": items, "total": len(items)}


@router.post("", response_model=dict, summary="新建导出预设")
async def create_preset(
    body: ExportPresetCreate,
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        return await preset_svc.create_preset(
            session, body.model_dump(exclude_unset=True)
        )
    except Exception as e:
        log.exception("新建导出预设失败: %s", e)
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/default", response_model=dict, summary="获取默认导出预设")
async def get_default_preset(session: AsyncSession = Depends(get_session)) -> dict:
    items = await preset_svc.list_presets(session)
    for item in items:
        if item["is_default"]:
            return item
    if items:
        return items[0]
    return await preset_svc.ensure_default_preset(session)


@router.post("/ensure-default", response_model=dict, summary="确保默认预设存在")
async def ensure_default_preset(session: AsyncSession = Depends(get_session)) -> dict:
    return await preset_svc.ensure_default_preset(session)


@router.get("/{preset_id}", response_model=dict, summary="获取单个导出预设")
async def get_preset(
    preset_id: int, session: AsyncSession = Depends(get_session)
) -> dict:
    try:
        preset = await preset_svc.get_preset(session, preset_id)
    except preset_svc.ExportPresetNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return to_read_dict(preset)


@router.put("/{preset_id}", response_model=dict, summary="更新导出预设")
async def update_preset(
    preset_id: int,
    body: ExportPresetUpdate,
    session: AsyncSession = Depends(get_session),
) -> dict:
    try:
        return await preset_svc.update_preset(
            session, preset_id, body.model_dump(exclude_unset=True)
        )
    except preset_svc.ExportPresetNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.delete("/{preset_id}", response_model=dict, summary="删除导出预设")
async def delete_preset(
    preset_id: int, session: AsyncSession = Depends(get_session)
) -> dict:
    try:
        await preset_svc.delete_preset(session, preset_id)
    except preset_svc.ExportPresetNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return {"success": True, "id": preset_id}
