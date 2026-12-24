"""默认导出目录过期副本清理单元测试。"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from backend.services import export_cleanup


def _touch(path: Path, age_hours: float) -> None:
    path.write_bytes(b"dummy")
    ts = time.time() - age_hours * 3600
    os.utime(path, (ts, ts))


def test_cleanup_removes_expired_copies_and_keeps_fresh(tmp_path: Path) -> None:
    old = tmp_path / "batch_report_1_1_20260101_000000.pdf"
    fresh = tmp_path / "batch_report_2_1_20261223_000000.docx"
    keep = tmp_path / ".gitkeep"
    _touch(old, 24 * 30)
    _touch(fresh, 0.2)
    _touch(keep, 24 * 100)

    removed = export_cleanup.cleanup_default_exports(report_dir=tmp_path)

    assert removed == 1
    assert not old.exists()
    assert fresh.exists()
    assert keep.exists()


def test_cleanup_enforces_file_count_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """配置了自定义输出目录时，按数量上限清理最旧的默认副本。"""
    monkeypatch.setattr(export_cleanup, "MAX_FILES_WITH_CUSTOM", 2)
    for i in range(4):
        _touch(tmp_path / f"r{i}.pdf", 24 * (i + 2))

    removed = export_cleanup.cleanup_default_exports(report_dir=tmp_path)

    assert removed == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == ["r0.pdf", "r1.pdf"]
