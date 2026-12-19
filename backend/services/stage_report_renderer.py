"""阶段性课程报告渲染（P5）：一页 A4 表格，独立于报告模板系统。"""
from __future__ import annotations

from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from backend.services.report_renderer import TEMPLATES_DIR


def render_stage_report(data: dict[str, Any]) -> str:
    """把一条 StageReport 渲染成完整 HTML（一页 A4）。"""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("stage_report.html")
    lessons = data.get("lessons_snapshot") or []
    if not isinstance(lessons, list):
        lessons = []
    return template.render(
        class_name=data.get("class_name") or "",
        student_name=data.get("student_name") or "",
        period_label=data.get("period_label") or "",
        lessons=lessons,
        evaluation=data.get("evaluation") or "",
        compact="compact" if len(lessons) > 8 else "",
    )
