"""阶段报告模板分类与渲染单元测试。"""
from __future__ import annotations

from backend.services.report_renderer import list_templates
from backend.services.stage_report_renderer import (
    DEFAULT_STAGE_TEMPLATE,
    list_stage_templates,
    render_stage_preview,
    render_stage_report,
)


class TestStageTemplateDiscovery:
    def test_stage_template_exists(self) -> None:
        """内置阶段模板存在且 category=stage。"""
        tpls = list_stage_templates()
        ids = [t["id"] for t in tpls]
        assert DEFAULT_STAGE_TEMPLATE in ids
        assert all(t.get("category") == "stage" for t in tpls)

    def test_course_templates_exclude_stage(self) -> None:
        """list_templates 带 category，课程模板不含 stage_default。"""
        all_tpls = list_templates()
        by_id = {t["id"]: t for t in all_tpls}
        assert by_id[DEFAULT_STAGE_TEMPLATE]["category"] == "stage"
        course_ids = [t["id"] for t in all_tpls if t.get("category") != "stage"]
        for expected in ("python", "minimal", "cartoon", "tech_frontier"):
            assert expected in course_ids
        for removed in ("classic", "academic", "report_v2"):
            assert removed not in by_id

    def test_removed_templates_are_gone(self) -> None:
        """已删除的模板不再出现在列表。"""
        ids = [t["id"] for t in list_templates()]
        for removed in ("classic", "academic", "report_v2"):
            assert removed not in ids


class TestStageReportRender:
    def _data(self):
        return {
            "class_name": "周六13点",
            "student_name": "张三",
            "period_label": "第二阶段",
            "lessons_snapshot": [
                {"lesson_name": "奥特曼历险记", "knowledge_points": ["goto训练状态移动", "x属性训练边界判断"]},
            ],
            "evaluation": "掌握扎实",
        }

    def test_render_default(self) -> None:
        """默认阶段模板渲染出学生名与知识点。"""
        html = render_stage_report(self._data())
        assert "张三" in html
        assert "goto训练状态移动" in html
        assert "阶段性课程学习报告" in html

    def test_render_explicit_stage_template(self) -> None:
        """显式指定 stage 模板正常渲染。"""
        html = render_stage_report(self._data(), DEFAULT_STAGE_TEMPLATE)
        assert "周六13点" in html
        assert "第二阶段" in html

    def test_render_fallback_for_invalid_template(self) -> None:
        """无效/非 stage 模板回退到默认模板，不抛异常。"""
        html = render_stage_report(self._data(), "python")
        assert "张三" in html
        html2 = render_stage_report(self._data(), "nonexistent_xyz")
        assert "张三" in html2

    def test_render_report_title_override(self) -> None:
        """标题可被 config 覆盖（模板编辑未保存预览）。"""
        html = render_stage_report(
            self._data(), config_override={"report_title": "我的阶段报告"}
        )
        assert "我的阶段报告" in html
        assert "<h1>阶段性课程学习报告</h1>" not in html

    def test_stage_preview_title_override(self) -> None:
        """阶段模板预览使用示例数据并支持标题覆盖。"""
        html = render_stage_preview(
            DEFAULT_STAGE_TEMPLATE, {"report_title": "预览标题"}
        )
        assert "预览标题" in html
        assert "示例班级" in html
