"""日志文件管理：统计占用、按保留期清理、定时清理。

只处理 logs/ 下的滚动备份（app.log.1、error.log.* 等），
当前正在写入的 app.log / error.log 不会被删除，避免占用中的文件句柄出问题。
"""
from __future__ import annotations

import asyncio
import time

from backend.config import get_settings
from backend.utils.logger import LOG_DIR, get_logger

log = get_logger(__name__)

ACTIVE_LOGS = {"app.log", "error.log"}
CLEAN_INTERVAL_SECONDS = 24 * 60 * 60


def _human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def log_summary() -> dict:
    """返回日志文件列表与占用统计。"""
    files = []
    total = 0
    for path in sorted(LOG_DIR.glob("*.log*"), key=lambda p: p.stat().st_mtime, reverse=True):
        if not path.is_file():
            continue
        stat = path.stat()
        total += stat.st_size
        files.append({
            "name": path.name,
            "size": stat.st_size,
            "size_human": _human_size(stat.st_size),
            "modified_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
            "active": path.name in ACTIVE_LOGS,
        })
    settings = get_settings()
    return {
        "dir": str(LOG_DIR),
        "files": files,
        "count": len(files),
        "total_size": total,
        "total_size_human": _human_size(total),
        "retention_days": settings.log_retention_days,
        "auto_clean": settings.log_auto_clean,
    }


def cleanup_logs(retention_days: int | None = None) -> dict:
    """删除超过保留期的滚动日志；返回清理结果。"""
    settings = get_settings()
    days = retention_days if retention_days is not None else settings.log_retention_days
    days = max(1, min(365, int(days)))
    cutoff = time.time() - days * 86400

    deleted: list[str] = []
    freed = 0
    for path in LOG_DIR.glob("*.log*"):
        if not path.is_file() or path.name in ACTIVE_LOGS:
            continue
        try:
            stat = path.stat()
            if stat.st_mtime >= cutoff:
                continue
            size = stat.st_size
            path.unlink()
            deleted.append(path.name)
            freed += size
        except OSError as exc:  # noqa: BLE001
            log.warning("清理日志失败 %s: %s", path.name, exc)

    result = {
        "deleted": deleted,
        "deleted_count": len(deleted),
        "freed_bytes": freed,
        "freed_human": _human_size(freed),
        "retention_days": days,
    }
    log.info("日志清理完成: 删除 %s 个，释放 %s", len(deleted), result["freed_human"])
    return result


async def log_cleanup_loop() -> None:
    """后台定时清理：启动时执行一次，之后每 24 小时一次。"""
    while True:
        try:
            settings = get_settings()
            if settings.log_auto_clean:
                cleanup_logs()
            else:
                log.debug("日志自动清理已关闭")
            # 默认导出目录里的报告副本同样按保留期清理（不受日志开关影响）
            try:
                from backend.services.export_cleanup import cleanup_default_exports
                cleanup_default_exports()
            except Exception:  # noqa: BLE001
                log.exception("默认导出目录清理失败")
        except Exception:  # noqa: BLE001
            log.exception("日志定时清理失败")
        await asyncio.sleep(CLEAN_INTERVAL_SECONDS)
