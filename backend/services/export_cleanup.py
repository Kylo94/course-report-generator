"""清理默认导出目录里的过期报告副本。

背景：导出接口会把每次生成的 PDF / Word / 长图在 ``report.output_dir``
（默认 ``data/reports``）留一份，供导出结果弹窗中的 ``/api/reports/pdf/...``
链接下载；这些文件名不写入数据库，且用户在「设置」里配置了
``custom_output_dir`` 后，真正的报告会同步到用户自己的目录。

因此默认目录里的副本属于可再生的临时产物，长期堆积会占用数 GB。
本服务按时间与数量上限做定期清理，避免影响刚导出完的下载链接。
"""
from __future__ import annotations

import time
from pathlib import Path

from backend.config import get_settings
from backend.utils.logger import get_logger

log = get_logger(__name__)

EXPORT_SUFFIXES = {".pdf", ".docx", ".jpg", ".jpeg", ".png"}
# 配置了自定义输出目录时，默认目录只当临时副本；未配置时放宽保留期
KEEP_DAYS_WITH_CUSTOM = 14
KEEP_DAYS_WITHOUT_CUSTOM = 90
MAX_FILES_WITH_CUSTOM = 200
MAX_FILES_WITHOUT_CUSTOM = 1000
# 最近一小时内生成的副本不删，避免导出结果弹窗里的链接立即失效
MIN_KEEP_SECONDS = 3600


def cleanup_default_exports(report_dir: Path | str | None = None) -> int:
    """删除默认导出目录中过期的报告副本，返回删除文件数。"""
    settings = get_settings()
    directory = Path(report_dir) if report_dir is not None else Path(settings.report.output_dir)
    if not directory.is_dir():
        return 0

    has_custom = bool(settings.report.custom_output_dir)
    keep_days = KEEP_DAYS_WITH_CUSTOM if has_custom else KEEP_DAYS_WITHOUT_CUSTOM
    max_files = MAX_FILES_WITH_CUSTOM if has_custom else MAX_FILES_WITHOUT_CUSTOM

    cutoff = time.time() - keep_days * 86400
    now = time.time()
    files: list[tuple[float, Path]] = []
    for entry in directory.iterdir():
        if not entry.is_file() or entry.suffix.lower() not in EXPORT_SUFFIXES:
            continue
        try:
            stat = entry.stat()
        except OSError:
            continue
        files.append((stat.st_mtime, entry))

    # 只清理过期文件，或超过数量上限时最旧的一批（保留最近 1 小时内的）
    to_delete: list[Path] = []
    fresh = sorted(
        ((mtime, path) for mtime, path in files if now - mtime < MIN_KEEP_SECONDS),
        key=lambda item: item[0],
    )
    fresh_paths = {path for _, path in fresh}
    for mtime, path in files:
        if path in fresh_paths:
            continue
        if mtime < cutoff:
            to_delete.append(path)
    if len(files) - len(to_delete) > max_files:
        older = sorted(
            ((mtime, path) for mtime, path in files if path not in fresh_paths and path not in to_delete),
            key=lambda item: item[0],
        )
        excess = len(files) - len(to_delete) - max_files
        to_delete.extend(path for _, path in older[:excess])

    removed = 0
    for path in to_delete:
        try:
            path.unlink()
            removed += 1
        except OSError:
            log.debug("跳过无法删除的过期导出副本: %s", path)
    if removed:
        log.info("默认导出目录清理完成: 删除 %d 个过期副本 (%s)", removed, directory)
    return removed
