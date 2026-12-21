"""单元测试：模板导入导出（单个 + 批量，覆盖同名）。"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from backend.services import template_io


def _make_template_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()


def _single_files(tid: str, name: str) -> dict[str, bytes]:
    config = {"id": tid, "name": name, "version": "1.0", "is_builtin": False}
    return {
        "config.json": json.dumps(config, ensure_ascii=False).encode(),
        "template.html": b"<div>hello</div>",
        "style.css": b"body{}",
    }


@pytest.fixture
def io_dirs(tmp_path, monkeypatch):
    """把模板目录指向临时目录，避免污染真实数据。"""
    custom = tmp_path / "custom"
    builtin = tmp_path / "builtin"
    custom.mkdir()
    builtin.mkdir()
    monkeypatch.setattr(template_io, "CUSTOM_TEMPLATES_DIR", custom)
    monkeypatch.setattr(template_io, "TEMPLATES_DIR", builtin)
    return custom, builtin


class TestTemplateExport:
    def test_export_single(self, io_dirs):
        custom, _ = io_dirs
        d = custom / "mytpl"
        d.mkdir()
        for name, content in _single_files("mytpl", "我的模板").items():
            (d / name).write_bytes(content)
        data = template_io.export_template("mytpl")
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            assert set(zf.namelist()) == {"config.json", "template.html", "style.css"}

    def test_export_missing(self, io_dirs):
        with pytest.raises(template_io.TemplateIOError):
            template_io.export_template("not_exist")

    def test_export_batch_multidir(self, io_dirs):
        custom, builtin = io_dirs
        for base, tid in ((custom, "a"), (builtin, "b")):
            d = base / tid
            d.mkdir()
            for name, content in _single_files(tid, tid).items():
                (d / name).write_bytes(content)
        data = template_io.export_templates()
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            assert "a/config.json" in names
            assert "b/config.json" in names


class TestTemplateImport:
    def test_import_single(self, io_dirs):
        custom, _ = io_dirs
        data = _make_template_zip(_single_files("new", "新模板"))
        result = template_io.import_templates(data)
        assert result["count"] == 1
        assert (custom / "new" / "config.json").exists()
        cfg = json.loads((custom / "new" / "config.json").read_text())
        assert cfg["name"] == "新模板"
        assert cfg["is_builtin"] is False

    def test_import_batch_and_overwrite(self, io_dirs):
        custom, _ = io_dirs
        # 先建一个旧模板
        d = custom / "dup"
        d.mkdir()
        for name, content in _single_files("dup", "旧").items():
            (d / name).write_bytes(content)
        # 批量导入覆盖同名
        batch = {
            "dup/config.json": json.dumps({"id": "dup", "name": "新", "is_builtin": False}).encode(),
            "dup/template.html": b"<div>new</div>",
            "dup/style.css": b"x{}",
            "other/config.json": json.dumps({"id": "other", "name": "其他", "is_builtin": False}).encode(),
            "other/template.html": b"<div>o</div>",
            "other/style.css": b"y{}",
        }
        result = template_io.import_templates(_make_template_zip(batch))
        assert result["count"] == 2
        cfg = json.loads((custom / "dup" / "config.json").read_text())
        assert cfg["name"] == "新"

    def test_import_skips_builtin_id(self, io_dirs):
        _, builtin = io_dirs
        d = builtin / "core"
        d.mkdir()
        for name, content in _single_files("core", "内置").items():
            (d / name).write_bytes(content)
        data = _make_template_zip(_single_files("core", "试图覆盖"))
        result = template_io.import_templates(data)
        assert result["count"] == 0
        assert "core" in result["skipped"]
        assert not result["failed"]

    def test_import_rejects_path_traversal(self, io_dirs):
        data = _make_template_zip({"../evil.txt": b"bad"})
        with pytest.raises(template_io.TemplateIOError):
            template_io.import_templates(data)
