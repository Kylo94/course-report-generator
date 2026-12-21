"""阶段性课程报告渲染（P5）：一页 A4 表格，使用 stage 分类模板。

支持从模板 config 注入背景色 / 背景图 / Logo / 分区比例 / 字号 / 页边距，
与课程报告共用同一套「图片转 data URI」工具，保证 PDF 与预览都能显示。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from backend.config import PROJECT_ROOT, get_settings
from backend.services.report_renderer import (
    TEMPLATES_DIR,
    _find_template_dir,
    _image_to_data_uri,
    _url_to_fs_path,
)

DEFAULT_STAGE_TEMPLATE = "stage_default"
DEFAULT_REPORT_TITLE = "阶段性课程学习报告"


def list_stage_templates() -> list[dict[str, Any]]:
    """返回 category=stage 的模板列表（供阶段报告页选择）。"""
    from backend.services.report_renderer import list_templates

    return [t for t in list_templates() if t.get("category") == "stage"]


def _load_config(tpl_dir: Path) -> dict[str, Any]:
    import json

    cfg_path = tpl_dir / "config.json"
    if not cfg_path.exists():
        return {}
    try:
        return json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _resolve_template(template_id: str | None) -> tuple[Path, str, dict[str, Any]]:
    """返回 (模板目录, 模板文件名, config)，优先所选 stage 模板，逐级回退。"""
    tid = (template_id or "").strip()

    # 1. 用户指定且为合法 stage 模板
    if tid and tid != DEFAULT_STAGE_TEMPLATE:
        tpl_dir = _find_template_dir(tid)
        if tpl_dir is not None and (tpl_dir / "template.html").exists():
            cfg = _load_config(tpl_dir)
            if cfg.get("category") == "stage":
                return tpl_dir, f"{tpl_dir.name}/template.html", cfg

    # 2. 内置 stage_default
    tpl_dir = _find_template_dir(DEFAULT_STAGE_TEMPLATE)
    if tpl_dir is not None and (tpl_dir / "template.html").exists():
        return tpl_dir, f"{tpl_dir.name}/template.html", _load_config(tpl_dir)

    # 3. 旧版独立文件兜底
    if (TEMPLATES_DIR / "stage_report.html").exists():
        return TEMPLATES_DIR, "stage_report.html", {}
    raise FileNotFoundError("未找到阶段报告模板（stage_default 或 stage_report.html）")


def _resolve_image(value: str | None) -> str | None:
    """把 config 中的图片引用解析为 data URI；已是 data URI 原样返回。"""
    if not value or not isinstance(value, str):
        return None
    if value.startswith("data:"):
        return value
    if value.startswith("/api/assets/"):
        fs = _url_to_fs_path(value)
        return _image_to_data_uri(fs) if fs else None
    # 相对路径：相对项目根
    p = Path(value)
    if not p.is_absolute():
        p = PROJECT_ROOT / value
    return _image_to_data_uri(str(p)) if p.exists() else None


def _build_context_style(cfg: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """根据模板 config 生成 CSS 变量覆盖块与 logo 上下文。

    返回 (custom_style_css, logo_ctx)。logo_ctx 为 None 表示不显示 Logo。
    """
    theme = cfg.get("theme") or {}
    logo_cfg = cfg.get("logo_config") or {}
    layout = cfg.get("stage_layout") or {}

    lines = [":root {"]
    # 主题色
    lines.append(f"  --primary: {theme.get('primary_color', '#1e3a8a')};")
    lines.append(f"  --secondary: {theme.get('secondary_color', '#dbeafe')};")
    lines.append(f"  --bg-color: {theme.get('background_color', '#ffffff')};")
    lines.append(f'  --font-body: "{theme.get("font_body", "PingFang SC")}", sans-serif;')
    lines.append(f"  --fs-title: {theme.get('font_size_title', 18)}pt;")
    lines.append(f"  --fs-body: {theme.get('font_size_body', 9.5)}pt;")

    # 背景图
    bg_uri = _resolve_image(theme.get("background_image"))
    if bg_uri:
        lines.append(f"  --bg-image: url('{bg_uri}');")

    # 页边距（mm）
    for side, default in (("top", 10), ("right", 12), ("bottom", 10), ("left", 12)):
        val = theme.get(f"page_margin_{side}", default)
        lines.append(f"  --page-margin-{side}: {val}mm;")

    # 分区比例
    lines.append(f"  --zone-courses: {layout.get('courses', 5.5)};")
    lines.append(f"  --zone-eval: {layout.get('eval', 2.2)};")
    lines.append(f"  --zone-feedback: {layout.get('feedback', 2.2)};")

    # Logo 定位边距
    margin = logo_cfg.get("margin", 9)
    try:
        margin = float(margin)
    except (TypeError, ValueError):
        margin = 9
    lines.append(f"  --logo-top: {margin}mm;")
    lines.append(f"  --logo-bottom: {margin}mm;")
    lines.append(f"  --logo-left: {margin}mm;")
    lines.append(f"  --logo-right: {margin}mm;")
    lines.append("}")

    # Logo 图片与尺寸
    logo_ctx: dict[str, Any] | None = None
    if logo_cfg.get("enabled"):
        logo_uri = _resolve_image(cfg.get("logo_data_uri"))
        if not logo_uri:
            # 回退全局 logo 文件
            asset_dir = Path(get_settings().report.asset_dir)
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                lp = asset_dir / f"logo{ext}"
                if lp.exists():
                    logo_uri = _image_to_data_uri(str(lp))
                    break
        if logo_uri:
            size_val = logo_cfg.get("size", 30)
            if isinstance(size_val, str):
                size_val = {"small": 20, "medium": 30, "large": 45}.get(size_val, 30)
            try:
                size_val = float(size_val)
            except (TypeError, ValueError):
                size_val = 30
            position = logo_cfg.get("position", "top-right")
            if position not in ("top-left", "top-right", "bottom-left", "bottom-right"):
                position = "top-right"
            logo_ctx = {
                "data_uri": logo_uri,
                "position": position,
                "width_mm": size_val,
            }

    return "\n".join(lines), logo_ctx


def render_stage_report(
    data: dict[str, Any],
    template_id: str | None = None,
    config_override: dict[str, Any] | None = None,
) -> str:
    """把一条 StageReport 渲染成完整 HTML（一页 A4）。

    template_id 可指定其它 stage 分类模板；若无效或非 stage 分类，
    回退到内置 stage_default，保证历史数据永远可渲染。
    config_override 用于模板编辑时的未保存预览（标题/主题/logo 等）。
    """
    tpl_dir, template_name, cfg = _resolve_template(template_id)
    if config_override:
        cfg = dict(cfg)
        for key, value in config_override.items():
            if key == "theme" and isinstance(value, dict):
                cfg["theme"] = {**(cfg.get("theme") or {}), **value}
            elif key == "logo_config" and isinstance(value, dict):
                cfg["logo_config"] = {**(cfg.get("logo_config") or {}), **value}
            else:
                cfg[key] = value
    custom_style, logo = _build_context_style(cfg)

    env = Environment(
        loader=FileSystemLoader(str(tpl_dir.parent)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    # 旧版独立文件没有 custom_style / logo 变量，传进去无害
    template = env.get_template(template_name)
    lessons = data.get("lessons_snapshot") or []
    if not isinstance(lessons, list):
        lessons = []
    return template.render(
        class_name=data.get("class_name") or "",
        student_name=data.get("student_name") or "",
        period_label=data.get("period_label") or "",
        report_title=cfg.get("report_title") or DEFAULT_REPORT_TITLE,
        lessons=lessons,
        evaluation=data.get("evaluation") or "",
        compact="compact" if len(lessons) > 8 else "",
        custom_style=custom_style,
        logo=logo,
    )


def render_stage_preview(
    template_id: str, config_override: dict[str, Any] | None = None
) -> str:
    """用示例数据预览阶段模板（含未保存的标题/主题覆盖）。"""
    sample_dates = [
        "2026-09-05", "2026-09-12", "2026-09-19", "2026-09-26", "2026-10-04",
        "2026-10-17", "2026-10-24", "2026-10-31", "2026-11-07", "2026-11-14",
    ]
    sample_topics = [
        "跷跷板", "跳楼机", "滑滑梯", "摩天轮", "海盗船",
        "过山车", "奇幻漂流", "碰碰车", "绘制多边形", "绘制太阳",
    ]
    data = {
        "class_name": "示例班级",
        "student_name": "示例学生",
        "period_label": "2026 秋季阶段",
        "lessons_snapshot": [
            {
                "lesson_name": topic,
                "knowledge_points": ["循环结构", "条件判断", "角色交互"],
                "course_date": date,
                "batch_id": idx + 1,
                "status": "attended",
            }
            for idx, (date, topic) in enumerate(zip(sample_dates, sample_topics))
        ],
        "evaluation": (
            "该生在本阶段能够积极参与课堂互动，对图形绘制与事件响应等知识点掌握较好，"
            "能够独立完成示例项目并主动尝试功能扩展。后续建议加强代码结构梳理，"
            "在复杂项目中逐步培养模块化设计意识。"
        ),
        "template_id": template_id,
    }
    return render_stage_report(data, template_id, config_override=config_override)
