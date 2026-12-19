"""P4 report_v2 三页模板渲染测试。"""
from __future__ import annotations

import base64
import json
from unittest.mock import MagicMock

from backend.services.report_renderer import ReportRenderer, get_template_config
from backend.services.template_manager import BUILTIN_TEMPLATES

_TINY_PNG = (
    "data:image/png;base64,"
    + base64.b64encode(
        bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
            "1f15c4890000000a49444154789c6360000002000100"
            "ffff03000006000557bfabd40000000049454e44ae426082"
        )
    ).decode("ascii")
)


def _record(**overrides):
    defaults = {
        "course_topic": "机器人编程",
        "course_date": "2026-12-19",
        "ability_improvement": "动手能力明显提升",
        "evaluation": "本节课表现积极，作品完成度高。",
        "knowledge_points": json.dumps(["循环", "条件判断"], ensure_ascii=False),
        "content_items": json.dumps(
            [{"kp": "循环", "text": "搭建重复执行的积木"}], ensure_ascii=False
        ),
        "homework": json.dumps({"goal": "完成小车搭建"}, ensure_ascii=False),
        "vocabulary": json.dumps({}, ensure_ascii=False),
        "screenshot_paths": json.dumps([], ensure_ascii=False),
        "logo_config": json.dumps({"enabled": False}, ensure_ascii=False),
        "works_image": _TINY_PNG,
        "process_image": _TINY_PNG,
    }
    defaults.update(overrides)
    return MagicMock(**defaults)


class TestReportV2Template:
    def test_registered_as_builtin(self):
        assert "report_v2" in BUILTIN_TEMPLATES
        cfg = get_template_config("report_v2")
        assert cfg["id"] == "report_v2"
        assert cfg["page_size"] == "A4"

    def test_render_has_three_pages(self):
        html = ReportRenderer("report_v2").render(_record(), student_name="小明")
        assert "page page-1" in html
        assert "page page-2" in html
        assert "page page-3" in html
        assert html.count('class="page ') >= 3

    def test_render_works_and_process_images(self):
        html = ReportRenderer("report_v2").render(_record(), student_name="小明")
        assert "作品图" in html
        assert "过程图" in html
        assert _TINY_PNG in html

    def test_render_placeholders_when_images_missing(self):
        html = ReportRenderer("report_v2").render(
            _record(works_image=None, process_image=None), student_name="小明"
        )
        assert "作品图①位置" in html
        assert "过程图②位置" in html

    def test_render_content_sections(self):
        html = ReportRenderer("report_v2").render(_record(), student_name="小明")
        assert "循环" in html
        assert "搭建重复执行的积木" in html
        assert "本节课表现积极" in html
        assert "完成小车搭建" in html

    def test_preset_background_override(self):
        cfg = get_template_config("report_v2")
        override = {
            "theme": {"background_color": "#F0F8FF", "background_image": "/api/assets/bg1.png"}
        }
        renderer = ReportRenderer("report_v2", config_override=override)
        assert renderer.config["theme"]["background_color"] == "#F0F8FF"
        assert renderer.config["theme"]["background_image"] == "/api/assets/bg1.png"
        assert cfg["theme"]["background_color"] == "#FFFFFF"  # 原配置不变
        html = renderer.render(_record())
        assert "background-image" in html

    def test_logo_offset_css(self):
        record = _record(
            logo_config=json.dumps(
                {"enabled": True, "position": "top-right", "size": 30, "margin": 10,
                 "offset_x": 4, "offset_y": -3},
                ensure_ascii=False,
            )
        )
        html = ReportRenderer("report_v2").render(record)
        assert "--logo-offset-right: 6mm" in html
        assert "--logo-offset-top: 7mm" in html
