"""P5 阶段报告一页 A4 渲染测试。"""
from __future__ import annotations

from backend.services.stage_report_renderer import render_stage_report


def _data(lesson_count: int = 3):
    return {
        "class_name": "周六 Scratch 进阶班",
        "student_name": "张明轩",
        "period_label": "2026 春季阶段回顾",
        "lessons_snapshot": [
            {
                "lesson_name": f"第{i}课",
                "knowledge_points": ["顺序执行", "变量"],
                "course_date": f"2026-03-{i + 1:02d}",
            }
            for i in range(lesson_count)
        ],
        "evaluation": "这学期整体进步明显，能够独立完成较复杂的搭建。",
    }


class TestStageReportRender:
    def test_contains_required_sections(self):
        html = render_stage_report(_data())
        assert "阶段性课程学习报告" in html
        assert "周六 Scratch 进阶班" in html
        assert "张明轩" in html
        assert "2026 春季阶段回顾" in html
        assert "这学期整体进步明显" in html
        assert "家长反馈" in html
        assert "您最满意孩子的一点" in html
        assert "您希望老师加强的方面" in html
        assert "其他想对老师说的话" in html

    def test_no_signature_or_date_fields(self):
        html = render_stage_report(_data())
        assert "签名" not in html
        assert "日期" not in html

    def test_a4_single_page(self):
        html = render_stage_report(_data())
        assert "width: 210mm" in html
        assert "height: 297mm" in html
        assert html.count('<div class="page') == 1

    def test_compact_when_many_lessons(self):
        html = render_stage_report(_data(10))
        assert 'class="page compact"' in html
        assert html.count("第9课") == 1

    def test_empty_lessons(self):
        html = render_stage_report(_data(0))
        assert "暂无课程记录" in html
