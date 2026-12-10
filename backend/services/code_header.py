"""
把课程目标（知识点）注释写入代码文件头部。

行为约定：
- 目标始终是用户选择的文件夹里的入口文件（真实工作区文件，不是 Git 快照）；
- 若文件头部已有注释块（Python 的 # 注释 / 三引号文档字符串，C/C++ 的 // 或 /* */），
  先移除它再用新注释替换；
- 保留 shebang、编码声明、BOM 与原有换行风格；
- 写入采用「临时文件 + 原子替换」，失败时不破坏原文件，并留存 .bak 备份。
"""
from __future__ import annotations

import hashlib
import re
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from backend.services import code_analyzer
from backend.utils.logger import get_logger

log = get_logger(__name__)

CODE_SUFFIXES = {".py", ".pyw", ".cpp", ".cc", ".cxx", ".c++", ".c", ".h", ".hpp", ".hh", ".hxx"}
MAX_FILE_BYTES = 2 * 1024 * 1024

_ENCODING_RE = re.compile(r"^\s*#.*coding[:=]\s*[-\w.]+")
_PY_DOC_QUOTES = ('"""', "'''")


class CodeHeaderError(Exception):
    """写入代码头部失败。"""


@dataclass
class HeaderWriteResult:
    """写入结果。"""
    file: str                    # 相对项目文件夹的路径
    language: str                # python / cpp / c
    previous_comment: str        # 被替换掉的旧头部注释（原文）
    comment_block: str           # 实际写入的注释块
    backup_path: str             # 原文件备份路径


def _read_text(path: Path) -> tuple[str, bool]:
    """读取文本文件，返回 (文本, 是否带 BOM)。"""
    data = path.read_bytes()
    if len(data) > MAX_FILE_BYTES:
        raise CodeHeaderError(f"文件过大，拒绝写入: {path.name}")
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), True
    return data.decode("utf-8", errors="replace"), False


def _detect_eol(source: str) -> str:
    """保留原文件换行风格。"""
    return "\r\n" if "\r\n" in source else "\n"


def _write_text(path: Path, text: str, bom: bool) -> None:
    payload = ("\ufeff" if bom else "") + text
    tmp = path.with_name(f".{path.name}.crg-{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_bytes(payload.encode("utf-8"))
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _split_leading_comment(source: str, language: str) -> tuple[list[str], str, str]:
    """拆分文本为 (保留部分的行, 旧头部注释原文, 代码正文)。

    保留 shebang 与编码声明；紧随其后的连续注释/文档字符串视为旧头部注释。
    """
    eol = "\r\n" if "\r\n" in source else "\n"
    lines = source.splitlines()
    kept: list[str] = []
    i = 0

    # shebang
    if lines and lines[0].startswith("#!"):
        kept.append(lines[0])
        i = 1
        if i < len(lines) and not lines[i].strip():
            kept.append("")
            i += 1
    # 编码声明（Python 必须在前两行）
    if i < len(lines) and _ENCODING_RE.match(lines[i]):
        kept.append(lines[i])
        i += 1

    removed: list[str] = []

    if language == "python":
        # 跳过注释前的空行，把紧随其后的第一个注释块整体移除
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i < len(lines):
            stripped = lines[i].strip()
            if stripped.startswith(_PY_DOC_QUOTES):
                quote = stripped[:3]
                removed.append(lines[i])
                i += 1
                if stripped.count(quote) < 2:  # 多行文档字符串
                    while i < len(lines):
                        removed.append(lines[i])
                        if quote in lines[i]:
                            i += 1
                            break
                        i += 1
            elif stripped.startswith("#"):
                while i < len(lines):
                    s = lines[i].strip()
                    if s.startswith("#") or not s:
                        removed.append(lines[i])
                        i += 1
                    else:
                        break
    else:
        # C/C++：// 行注释 或 /* ... */ 块注释，允许中间空行
        while i < len(lines) and not lines[i].strip():
            i += 1
        while i < len(lines):
            s = lines[i].strip()
            if s.startswith("//"):
                removed.append(lines[i])
                i += 1
            elif s.startswith("/*"):
                removed.append(lines[i])
                i += 1
                if "*/" not in s:
                    while i < len(lines):
                        removed.append(lines[i])
                        if "*/" in lines[i]:
                            i += 1
                            break
                        i += 1
            elif not s:
                removed.append(lines[i])
                i += 1
            else:
                break

    # 去掉被移除注释后紧随的空行，避免正文前堆积空行
    while i < len(lines) and not lines[i].strip():
        i += 1

    kept_text = eol.join(kept)
    old_comment = eol.join(removed).strip()
    body = eol.join(lines[i:])
    return ([kept_text] if kept_text else []), old_comment, body


def _normalize_comment_block(comment: str, language: str) -> str:
    """把用户编辑后的注释统一成目标语言的注释行。"""
    marker = "#" if language == "python" else "//"
    lines = comment.replace("\r\n", "\n").split("\n")
    cleaned: list[str] = []
    for line in lines:
        s = line.strip()
        if not s:
            continue
        # 去掉已有的 # 或 // 前缀，避免叠加
        s = re.sub(r"^(?:#+|//+)\s*", "", s).strip()
        if s:
            cleaned.append(f"{marker} {s}")
    return "\n".join(cleaned)


def find_entry_file(folder: Path, requested: str | None = None) -> tuple[Path, str]:
    """确定要写入的文件及其语言。"""
    if requested:
        candidate = (folder / requested).resolve()
        try:
            candidate.relative_to(folder)
        except ValueError as exc:
            raise CodeHeaderError(f"目标文件不在项目文件夹内: {requested}") from exc
        if not candidate.is_file():
            raise CodeHeaderError(f"目标文件不存在: {requested}")
        if candidate.suffix.lower() not in CODE_SUFFIXES:
            raise CodeHeaderError(f"目标文件不是受支持的代码文件: {requested}")
        language = (
            "python" if candidate.suffix.lower() in {".py", ".pyw"}
            else ("c" if candidate.suffix.lower() in {".c", ".h"} else "cpp")
        )
        return candidate, language

    try:
        meta = code_analyzer.analyze_project(folder)
    except ValueError as exc:
        raise CodeHeaderError(str(exc)) from exc
    if not meta.entry_file:
        raise CodeHeaderError("未能识别入口文件，请手动指定要写入的代码文件")
    entry = (folder / meta.entry_file).resolve()
    if not entry.is_file():
        raise CodeHeaderError(f"入口文件不存在: {meta.entry_file}")
    return entry, meta.language


def write_header_comment(
    folder: str | Path,
    comment: str,
    entry_file: str | None = None,
) -> HeaderWriteResult:
    """把注释块写入入口文件头部，替换已有头部注释。"""
    project = Path(folder).expanduser().resolve()
    if not project.exists() or not project.is_dir():
        raise CodeHeaderError(f"项目文件夹不存在: {project}")

    target, language = find_entry_file(project, entry_file)
    new_comment = _normalize_comment_block(comment, language)
    if not new_comment:
        raise CodeHeaderError("注释内容为空，未写入")

    source, bom = _read_text(target)
    kept, old_comment, body = _split_leading_comment(source, language)
    eol = _detect_eol(source)

    parts = kept + [new_comment]
    if body:
        parts.append(body)
    new_source = eol.join(parts) + eol

    # 备份原文件（放在应用 data 目录，不污染课程仓库）
    from backend.paths import get_data_root

    backup_dir = get_data_root() / "code-header-backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(str(target).encode("utf-8")).hexdigest()[:16]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = backup_dir / f"{digest}-{stamp}{target.suffix}"
    shutil.copy2(target, backup)

    _write_text(target, new_source, bom)
    log.info(
        "课程目标注释已写入: file=%s language=%s old_len=%d backup=%s",
        target, language, len(old_comment), backup,
    )
    return HeaderWriteResult(
        file=str(target.relative_to(project)),
        language=language,
        previous_comment=old_comment,
        comment_block=new_comment,
        backup_path=str(backup),
    )
