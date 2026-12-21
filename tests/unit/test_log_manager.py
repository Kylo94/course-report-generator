"""日志清理：只删除过期滚动日志，保留当前写入中的日志。"""
from __future__ import annotations

import os
import time

import backend.services.log_manager as lm


class _Settings:
    log_retention_days = 7
    log_auto_clean = True


def test_cleanup_removes_old_rotated_logs_only(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(lm, "LOG_DIR", tmp_path)
    monkeypatch.setattr(lm, "get_settings", lambda: _Settings())

    old = time.time() - 10 * 86400
    rotated = tmp_path / "app.log.1"
    rotated.write_text("x" * 100, encoding="utf-8")
    os.utime(rotated, (old, old))

    active = tmp_path / "app.log"
    active.write_text("current", encoding="utf-8")
    os.utime(active, (old, old))

    result = lm.cleanup_logs()

    assert result["deleted_count"] == 1
    assert result["deleted"] == ["app.log.1"]
    assert not rotated.exists()
    assert active.exists()


def test_log_summary_counts_files(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(lm, "LOG_DIR", tmp_path)
    monkeypatch.setattr(lm, "get_settings", lambda: _Settings())
    (tmp_path / "app.log").write_text("a", encoding="utf-8")
    (tmp_path / "error.log.2").write_text("bb", encoding="utf-8")

    summary = lm.log_summary()

    assert summary["count"] == 2
    assert summary["total_size"] == 3
    assert any(f["name"] == "app.log" and f["active"] for f in summary["files"])
