"""模板导出 / 导入（单个 + 批量）。

导出格式约定：
- 单个模板：ZIP 根目录直接是 config.json / template.html / style.css（+ 可选图片），
  与现有 ``upload_template`` 的单模板格式兼容，可直接用旧的单个上传接口导入。
- 批量模板：ZIP 内每个模板一个子目录 ``{template_id}/``，每个子目录内是上述单模板文件。
  导入时自动识别两种结构。

导入策略：覆盖同名（按 config.json 的 id；无 id 时按目录名/id 回退）——
直接用导入内容替换 CUSTOM_TEMPLATES_DIR/{id}/ 下的同名模板。内置模板不允许被覆盖。

安全：拒绝路径穿越；单模板 ZIP 总大小 ≤ MAX_IO_SIZE。
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

from backend.services.report_renderer import (
    CUSTOM_TEMPLATES_DIR,
    TEMPLATES_DIR,
)
from backend.utils.logger import get_logger

log = get_logger(__name__)

MAX_IO_SIZE = 100 * 1024 * 1024  # 100MB（批量导出可能较大）
REQUIRED_FILES = {"config.json", "template.html"}  # style.css 可选（部分内置模板没有）


class TemplateIOError(Exception):
    """模板导入导出失败。"""


def _find_template_dir(template_id: str) -> Path | None:
    for base in (TEMPLATES_DIR, CUSTOM_TEMPLATES_DIR):
        d = base / template_id
        if d.is_dir() and (d / "config.json").exists():
            return d
    return None


# ---------------------------- 导出 ----------------------------

def _zip_template(zf: zipfile.ZipFile, template_dir: Path, arc_prefix: str = "") -> None:
    """把一个模板目录下的所有文件写入 zip，arc_prefix 为归档内前缀。"""
    for f in sorted(template_dir.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(template_dir).as_posix()
        zf.write(f, f"{arc_prefix}{rel}")


def export_template(template_id: str) -> bytes:
    """导出单个模板为 ZIP（根目录即模板文件，兼容旧上传接口）。"""
    tdir = _find_template_dir(template_id)
    if tdir is None:
        raise TemplateIOError(f"模板不存在: {template_id}")
    buf = io.BytesIO()
    try:
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            _zip_template(zf, tdir)
    except Exception as e:  # noqa: BLE001
        raise TemplateIOError(f"打包模板失败: {e}") from e
    return buf.getvalue()


def export_templates(template_ids: list[str] | None = None) -> bytes:
    """批量导出模板：ZIP 内每个模板一个子目录 {id}/。

    template_ids=None 时导出全部（内置 + 自定义）。
    """
    if template_ids is None:
        ids: list[str] = []
        for base in (TEMPLATES_DIR, CUSTOM_TEMPLATES_DIR):
            if not base.exists():
                continue
            for entry in sorted(base.iterdir()):
                if entry.is_dir() and not entry.name.startswith(".") and (entry / "config.json").exists():
                    if entry.name not in ids:
                        ids.append(entry.name)
    else:
        ids = list(template_ids)

    if not ids:
        raise TemplateIOError("没有可导出的模板")

    buf = io.BytesIO()
    exported = 0
    try:
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for tid in ids:
                tdir = _find_template_dir(tid)
                if tdir is None:
                    log.warning("跳过不存在的模板: %s", tid)
                    continue
                _zip_template(zf, tdir, arc_prefix=f"{tid}/")
                exported += 1
    except Exception as e:  # noqa: BLE001
        raise TemplateIOError(f"批量打包失败: {e}") from e
    if exported == 0:
        raise TemplateIOError("没有可导出的模板")
    return buf.getvalue()


# ---------------------------- 导入 ----------------------------

def _safe_member(name: str) -> bool:
    if not name or name.startswith("/") or ".." in name or name.endswith("/"):
        return False
    return "\\" not in name


def _validate_single(files: dict[str, bytes]) -> tuple[str, dict]:
    """校验一组单模板文件，返回 (template_id, config)。"""
    missing = REQUIRED_FILES - set(files)
    if missing:
        raise TemplateIOError(f"缺少文件: {', '.join(sorted(missing))}")
    try:
        config = json.loads(files["config.json"].decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise TemplateIOError(f"config.json 格式无效: {e}") from e
    if not isinstance(config, dict) or not (config.get("name") or "").strip():
        raise TemplateIOError("config.json 必须包含 name 字段")
    if not files["template.html"].strip():
        raise TemplateIOError("template.html 不能为空")
    tid = (config.get("id") or "").strip()
    if not tid:
        raise TemplateIOError("config.json 缺少 id 字段，无法确定模板目录")
    return tid, config


def _write_single(tid: str, config: dict, files: dict[str, bytes]) -> dict[str, Any]:
    """覆盖写入一个模板到 CUSTOM_TEMPLATES_DIR/{id}/。"""
    if not tid or tid in {".", ".."} or "/" in tid or "\\" in tid:
        raise TemplateIOError(f"非法模板 id: {tid}")
    if _find_builtin(tid) is not None:
        # 内置模板随软件分发，无需也无法覆盖；回环导入时视为已存在而跳过。
        return None

    dest = CUSTOM_TEMPLATES_DIR / tid
    dest.mkdir(parents=True, exist_ok=True)

    # 覆盖同名 = 用导入文件逐个替换同名文件（不整目录删除）。
    # 这样既保留目录里 zip 未附带的文件（如额外图片），也不会因批量删除触发系统守卫。
    config = dict(config)
    config["id"] = tid
    config["is_builtin"] = False
    with open(dest / "config.json", "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    for name, content in files.items():
        if name == "config.json":
            continue
        (dest / name).write_bytes(content)

    return {
        "id": tid,
        "name": config.get("name", tid),
        "version": config.get("version", "1.0"),
        "is_builtin": False,
    }


def _find_builtin(tid: str) -> Path | None:
    d = TEMPLATES_DIR / tid
    return d if d.is_dir() and (d / "config.json").exists() else None


def import_templates(zip_bytes: bytes) -> dict[str, Any]:
    """导入模板，自动识别单模板 ZIP 与批量 ZIP（多子目录）。覆盖同名。

    返回 {"imported": [...], "failed": [{"id":..., "error":...}], "count": int}
    """
    if not zip_bytes:
        raise TemplateIOError("空文件")
    if len(zip_bytes) > MAX_IO_SIZE:
        raise TemplateIOError(f"文件超过大小限制 (最大 {MAX_IO_SIZE // (1024 * 1024)}MB)")
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as e:
        raise TemplateIOError("无效的 zip 文件") from e

    with zf:
        names = zf.namelist()
        for name in names:
            if not _safe_member(name):
                raise TemplateIOError(f"非法的文件名: {name}")

        # 判断结构：是否存在子目录（含 '/' 且不是纯目录项）
        has_subdir = any("/" in n for n in names if not n.endswith("/"))
        groups: dict[str, dict[str, bytes]] = {}
        if has_subdir:
            for name in names:
                if name.endswith("/"):
                    continue
                top, _, rest = name.partition("/")
                if not rest:
                    continue
                groups.setdefault(top, {})[rest] = zf.read(name)
            if not groups:
                raise TemplateIOError("zip 中没有模板目录")
        else:
            groups[""] = {name: zf.read(name) for name in names if not name.endswith("/")}

    imported: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    skipped: list[str] = []
    for group_name, files in groups.items():
        try:
            tid, config = _validate_single(files)
            result = _write_single(tid, config, files)
            if result is None:
                skipped.append(tid)
                log.info("模板已存在（内置），跳过: %s", tid)
            else:
                imported.append(result)
                log.info("模板导入成功: %s", tid)
        except Exception as e:  # noqa: BLE001
            label = group_name or "单模板"
            failed.append({"id": label, "error": str(e)})
            log.warning("模板导入失败 %s: %s", label, e)

    return {"imported": imported, "failed": failed, "skipped": skipped, "count": len(imported)}
