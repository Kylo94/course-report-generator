"""日志管理 API：查看占用、设置保留期、手动清理。"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.services.log_manager import cleanup_logs, log_summary

router = APIRouter(prefix="/api/logs", tags=["logs"])


class LogCleanupRequest(BaseModel):
    retention_days: int | None = Field(default=None, ge=1, le=365)


@router.get("/summary", summary="日志文件列表与占用统计")
async def get_log_summary() -> dict:
    return log_summary()


@router.post("/cleanup", summary="清理过期滚动日志")
async def run_log_cleanup(body: LogCleanupRequest = LogCleanupRequest()) -> dict:
    return cleanup_logs(body.retention_days)
