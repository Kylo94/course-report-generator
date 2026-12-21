"""6 个主题课程模板（3D 打印/无人机/机器人/小颗粒/Scratch/大颗粒）单元测试。

这些模板归入「我的模板」（自定义），可编辑可删除；内置默认模板仅保留 tech_frontier/素白极简/少儿卡通。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.services.report_renderer import ReportRenderer, list_templates
from backend.services.template_manager import BUILTIN_TEMPLATES

THEME_IDS = ["print3d", "drone", "robot", "smallbricks", "scratch", "bigbricks"]
THEME_PAGES = {"print3d": 4, "drone": 4, "robot": 4, "smallbricks": 4, "scratch": 4, "bigbricks": 3}


def _record() -> SimpleNamespace:
    return SimpleNamespace(
        course_topic="仿生机器人小车的设计与制作",
        course_date="2026-12-20",
        knowledge_points='["舵机控制","超声波测距","循环判断"]',
        ability_improvement="提升动手搭建能力与逻辑推理能力。",
        content_items='[{"kp":"结构搭建","text":"注意左右轮对称与重心分布，保证直行稳定。"}]',
        vocabulary="{}",
        homework='{"goal":"尝试增加巡线功能。"}',
        evaluation="本节课能够独立完成搭建，调试思路清晰。",
        screenshot_paths="[]",
        logo_config='{"enabled":false}',
        logo_data_uri="",
        project_meta=None,
        project_folder="",
        ai_meta=None,
        works_image=None,
        process_image=None,
    )


class TestThemeTemplates:
    def test_all_registered_as_custom(self) -> None:
        """主题模板已按用户要求归入「我的模板」，为可编辑可删除的自定义模板。"""
        by_id = {t["id"]: t for t in list_templates()}
        for tid in THEME_IDS:
            assert tid in by_id, f"模板 {tid} 未出现在列表"
            assert by_id[tid]["is_builtin"] is False
            assert by_id[tid]["category"] == "course"
            assert tid not in BUILTIN_TEMPLATES

    @pytest.mark.parametrize("tid", THEME_IDS)
    def test_render_pages_and_background(self, tid: str) -> None:
        html = ReportRenderer(tid).render(_record(), student_name="测试学生")
        assert html.count('class="page ') == THEME_PAGES[tid]
        assert "仿生机器人小车的设计与制作" in html
        # 背景图已内联为 data URI
        assert "data:image/png;base64," in html
        # 各学科专属分区标题存在
        topics = {
            "print3d": "建模思路与结构设计",
            "drone": "飞行原理与操控解析",
            "robot": "硬件电路与搭建步骤",
            "smallbricks": "颗粒结构与搭建图解",
            "scratch": "脚本与积木逻辑",
            "bigbricks": "造型结构与搭建过程",
        }
        assert topics[tid] in html

    def test_distinct_primary_colors(self) -> None:
        colors = {ReportRenderer(tid).config["theme"]["primary_color"] for tid in THEME_IDS}
        assert len(colors) == len(THEME_IDS), "主题配色应各不相同"
