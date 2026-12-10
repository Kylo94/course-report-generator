"""代码头部注释写入服务单元测试。"""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.services.code_header import (
    CodeHeaderError,
    _split_leading_comment,
    find_entry_file,
    write_header_comment,
)


class TestSplitLeadingComment:
    def test_python_hash_comment_replaced(self):
        source = "# Course: 旧课程\n# 目标：\n# 1. 旧目标\nimport pgzero\n\nact()\n"
        kept, old, body = _split_leading_comment(source, "python")
        assert kept == []
        assert "旧课程" in old
        assert old.count("\n") >= 2
        assert body.startswith("import pgzero")

    def test_python_docstring_replaced(self):
        source = '"""\n课程 旧课\n目标\n1. 旧目标\n"""\n\nimport pgzero\nact()\n'
        kept, old, body = _split_leading_comment(source, "python")
        assert kept == []
        assert "旧课" in old
        assert body.startswith("import pgzero")

    def test_shebang_and_encoding_preserved(self):
        source = (
            "#!/usr/bin/env python3\n"
            "# -*- coding: utf-8 -*-\n"
            "# Course: 旧课\n"
            "import pgzero\n"
        )
        kept, old, body = _split_leading_comment(source, "python")
        assert any("!/usr/bin/env" in line for line in kept)
        assert any("coding" in line for line in kept)
        assert "旧课" in old
        assert body.startswith("import pgzero")

    def test_no_leading_comment(self):
        source = "import pgzero\nact()\n"
        kept, old, body = _split_leading_comment(source, "python")
        assert kept == []
        assert old == ""
        assert body.startswith("import pgzero")

    def test_cpp_block_comment_replaced(self):
        source = "/* 课程 旧课\n目标\n1. 旧目标\n*/\n#include <iostream>\nint main() {}\n"
        kept, old, body = _split_leading_comment(source, "cpp")
        assert "旧课" in old
        assert body.startswith("#include")

    def test_cpp_line_comments_replaced(self):
        source = "// Course: 旧课\n// 目标\n#include <iostream>\n"
        kept, old, body = _split_leading_comment(source, "cpp")
        assert "旧课" in old
        assert body.startswith("#include")


class TestWriteHeaderComment:
    def test_python_roundtrip(self, tmp_dir: Path) -> None:
        src = tmp_dir / "main.py"
        src.write_text(
            "# Course: 旧课\n# 目标：\n# 1. 旧目标\nimport pgzero\n\nact()\n",
            encoding="utf-8",
        )
        result = write_header_comment(
            tmp_dir, "# Course: 新课\n# 目标：\n# 1. 用方向键移动\n"
        )
        assert result.file == "main.py"
        assert result.language == "python"
        assert "旧课" in result.previous_comment
        assert "用方向键移动" in result.comment_block
        new = src.read_text(encoding="utf-8")
        assert new.startswith("# Course: 新课")
        assert "# 1. 用方向键移动" in new
        assert "旧目标" not in new
        assert "import pgzero" in new
        assert "act()" in new
        assert Path(result.backup_path).exists()

    def test_user_edited_objectives_are_written(self, tmp_dir: Path) -> None:
        src = tmp_dir / "main.py"
        src.write_text("import pgzero\n", encoding="utf-8")
        write_header_comment(
            tmp_dir,
            "# Course: 幽灵射击\n# 目标：\n# 1. 手动改过的内容\n# 2. 第二条\n",
        )
        new = src.read_text(encoding="utf-8")
        assert "# 1. 手动改过的内容" in new
        assert "# 2. 第二条" in new
        assert new.count("# 目标") == 1

    def test_explicit_entry_file(self, tmp_dir: Path) -> None:
        (tmp_dir / "main.py").write_text("import pgzero\n", encoding="utf-8")
        target = tmp_dir / "app.py"
        target.write_text("# Course: 旧\nprint(1)\n", encoding="utf-8")
        result = write_header_comment(tmp_dir, "# Course: 新\n", entry_file="app.py")
        assert result.file == "app.py"
        assert "# Course: 新" in target.read_text(encoding="utf-8")
        assert "print(1)" in target.read_text(encoding="utf-8")

    def test_cpp_uses_slash_comments(self, tmp_dir: Path) -> None:
        (tmp_dir / "main.cpp").write_text(
            "// Course: 旧\n#include <iostream>\n", encoding="utf-8"
        )
        result = write_header_comment(
            tmp_dir, "# Course: 新\n# 目标：\n# 1. 学会循环\n"
        )
        assert result.language == "cpp"
        new = (tmp_dir / "main.cpp").read_text(encoding="utf-8")
        assert new.startswith("// Course: 新")
        assert "// 1. 学会循环" in new
        assert "# Course" not in new

    def test_bom_and_crlf_preserved(self, tmp_dir: Path) -> None:
        src = tmp_dir / "main.py"
        src.write_bytes(
            b"\xef\xbb\xbf# Course: \xe6\x97\xa7\r\nimport pgzero\r\n"
        )
        write_header_comment(tmp_dir, "# Course: 新\n")
        data = src.read_bytes()
        assert data.startswith(b"\xef\xbb\xbf")
        assert b"\r\n" in data

    def test_no_code_file_raises(self, tmp_dir: Path) -> None:
        (tmp_dir / "notes.txt").write_text("hello", encoding="utf-8")
        with pytest.raises(CodeHeaderError):
            write_header_comment(tmp_dir, "# Course: 新\n")

    def test_empty_comment_raises(self, tmp_dir: Path) -> None:
        (tmp_dir / "main.py").write_text("import pgzero\n", encoding="utf-8")
        with pytest.raises(CodeHeaderError):
            write_header_comment(tmp_dir, "#\n#\n")

    def test_path_traversal_rejected(self, tmp_dir: Path) -> None:
        (tmp_dir / "main.py").write_text("import pgzero\n", encoding="utf-8")
        with pytest.raises(CodeHeaderError):
            write_header_comment(
                tmp_dir, "# Course: 新\n", entry_file="../main.py"
            )

    def test_find_entry_file_prefers_main(self, tmp_dir: Path) -> None:
        (tmp_dir / "app.py").write_text("def a():\n    pass\n", encoding="utf-8")
        (tmp_dir / "main.py").write_text("import pgzero\n", encoding="utf-8")
        entry, language = find_entry_file(tmp_dir)
        assert entry.name == "main.py"
        assert language == "python"
