"""模板驱动生成配置与渲染单元测试。"""
from __future__ import annotations

import json
from types import SimpleNamespace

from backend.services.report_renderer import ReportRenderer, _compute_page_density_from_pages
from backend.services.template_generation import (
    build_render_pages,
    coerce_value,
    get_ai_items,
    get_generation_config,
    get_template_meta,
    is_template_driven,
)

THEME_IDS = ["print3d", "drone", "robot", "smallbricks", "scratch", "bigbricks"]


def _record(fields: dict) -> SimpleNamespace:
    return SimpleNamespace(
        course_topic="测试课程", course_date="2026-12-20",
        knowledge_points="[]", ability_improvement="", content_items="[]",
        vocabulary="{}", homework="{}", evaluation="本节课表现良好。",
        screenshot_paths="[]", logo_config='{"enabled":false}', logo_data_uri="",
        project_meta=None, project_folder="", ai_meta=None,
        works_image=None, process_image=None,
        generated_fields=json.dumps(fields, ensure_ascii=False),
    )


class TestGenerationConfig:
    def test_theme_templates_are_driven(self) -> None:
        for tid in THEME_IDS:
            assert is_template_driven(tid), f"{tid} 应有 generation 配置"
            cfg = get_generation_config(tid)
            assert cfg["items"]
            assert any(i["source"] == "evaluation" for i in cfg["items"]), f"{tid} 应含评价项"
            assert len(get_ai_items(tid)) > 0

    def test_legacy_template_not_driven(self) -> None:
        assert not is_template_driven("minimal")
        # 旧模板回退到默认配方，仍可渲染
        assert get_generation_config("minimal")["items"]

    def test_meta(self) -> None:
        meta = get_template_meta("drone")
        assert meta["subtitle"]
        assert meta["page_titles"].get("2")

    def test_coerce_types(self) -> None:
        assert coerce_value(["a", "b"], "tags") == ["a", "b"]
        assert coerce_value({"knowledge_points": ["x"]}, "tags") == ["x"]
        cards = coerce_value([{"kp": "A", "text": "B"}], "cards")
        assert cards == [{"kp": "A", "text": "B"}]
        assert coerce_value({"起飞": "平稳"}, "table") == [{"key": "起飞", "value": "平稳"}]
        # 回归：字符串化列表字面量必须拆成多行，不再 str() 成一坨
        literal = "['程序从 main 函数开始', '读取三个成绩', '输出结果']"
        rows = coerce_value([{"key": "steps", "value": literal}], "table")
        assert len(rows) == 3
        # 每行都带序号标签，左列不再大片空白
        assert rows[0] == {"key": "步骤1", "value": "程序从 main 函数开始"}
        assert rows[1] == {"key": "步骤2", "value": "读取三个成绩"}
        assert rows[2] == {"key": "步骤3", "value": "输出结果"}
        # dict 的 list 值同样展开
        rows2 = coerce_value({"steps": ["步骤一", "步骤二"]}, "table")
        assert rows2 == [
            {"key": "步骤1", "value": "步骤一"},
            {"key": "步骤2", "value": "步骤二"},
        ]
        assert coerce_value("hello", "text") == "hello"
        hw = coerce_value({"goal": "练习", "hints": ["提示1"]}, "homework")
        assert hw["hint"] == "提示1"


class TestPageDensity:
    def test_sparse_inner_page_gets_loose(self) -> None:
        pages = {
            1: [{"type": "text", "value": "任务"}, {"type": "images", "images": ["a"]}],
            2: [{"type": "cards", "value": [{"kp": "A", "text": "短"}]}],
            3: [{"type": "table", "value": [{"key": "k", "value": "v"}]}],
        }
        d = _compute_page_density_from_pages(pages)
        assert d["p2"] == "density-loose"
        assert d["p3"] == "density-loose"
        assert d["p1"] == ""  # 封面页不参与舒展

    def test_dense_page_not_loose(self) -> None:
        long_text = "字" * 1400
        pages = {2: [{"type": "text", "value": long_text}]}
        d = _compute_page_density_from_pages(pages)
        assert d["p2"] == "density-ultra"


class TestDataDrivenRender:
    def test_build_render_pages_normalizes_legacy_table_literal(self) -> None:
        """回归：历史草稿里存成字符串化列表的 table，渲染时也要拆行。"""
        literal = "['步骤一', '步骤二', '步骤三']"
        fields = {"logic": [{"key": "steps", "value": literal}]}
        pages = build_render_pages("cpp", fields, {})
        logic_item = next(it for pg in pages.values() for it in pg if it["key"] == "logic")
        assert len(logic_item["value"]) == 3
        assert logic_item["value"][0]["value"] == "步骤一"

    def test_render_uses_generation_fields(self) -> None:
        fields = {
            "flight_task": "学习飞行任务。",
            "knowledge_points": ["姿态控制", "航线规划"],
            "principles": [{"kp": "姿态控制", "text": "调整四轴转速。"}],
            "growth": ["空间判断", "规划能力"],
            "homework": {"goal": "练习八字航线", "hint": "保持匀速"},
        }
        html = ReportRenderer("drone").render(_record(fields), student_name="张三")
        assert "学习飞行任务。" in html
        assert "姿态控制" in html
        assert "调整四轴转速。" in html
        assert "本节课飞行任务" in html
        assert "学生评价" in html
        assert "本节课表现良好。" in html

    def test_page_count_by_config(self) -> None:
        fields = {}
        for tid, expected in (("print3d", 4), ("drone", 4), ("bigbricks", 3)):
            html = ReportRenderer(tid).render(_record(fields), student_name="张三")
            # 数据驱动模板用 page-N 类标记页数
            pages = {p for p in ("page-1", "page-2", "page-3", "page-4") if f'class="page {p}' in html}
            assert len(pages) == expected, f"{tid} 应有 {expected} 页，实际 {pages}"

    def test_render_pages_grouping(self) -> None:
        pages = build_render_pages("drone", {"flight_task": "任务"}, {"works_images": ["a.png"]})
        assert 1 in pages and 4 in pages
        p1_keys = [i["key"] for i in pages[1]]
        assert "flight_task" in p1_keys
        preview = [i for i in pages[1] if i["key"] == "preview"][0]
        assert preview["images"] == ["a.png"]


class TestGeneratedFieldRoundTrip:
    def test_batch_read_exposes_generated_fields(self) -> None:
        from backend.schemas.batch import BatchReportRead

        read = BatchReportRead(
            id=1, class_id=1, class_name="测试班", course_date="2026-12-21",
            course_topic="测试课", project_folder="", template_id="python",
            generated_fields={"knowledge_points": ["条件判断"]},
        )
        assert read.generated_fields == {"knowledge_points": ["条件判断"]}

    def test_batch_update_accepts_generated_fields(self) -> None:
        from backend.schemas.batch import BatchReportUpdate

        update = BatchReportUpdate(generated_fields={"steps": [{"kp": "搭建", "text": "步骤"}]})
        assert "steps" in update.generated_fields
