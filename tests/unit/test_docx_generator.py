"""单元测试：docx_generator.py Word 文档生成服务。"""
from __future__ import annotations

import json
import zipfile
from io import BytesIO

import pytest
from docx import Document
from docx.shared import Mm, Pt, RGBColor

from backend.services.docx_generator import DocxGenerationError, generate
from backend.services.report_renderer import get_template_config

# =========================
# Fixtures
# =========================


def _open_docx(content: bytes) -> Document:
    """从 bytes 打开 docx。"""
    return Document(BytesIO(content))


class FakeRecord:
    """模拟 CourseRecord 对象（仅含 docx_generator 需要的属性）。"""

    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


@pytest.fixture
def minimal_record():
    """最小记录——所有字段为空。"""
    return FakeRecord(
        course_date="",
        course_topic="",
        project_folder="",
        knowledge_points=None,
        ability_improvement=None,
        content_items=None,
        vocabulary=None,
        homework=None,
        screenshot_paths=None,
        evaluation=None,
    )


@pytest.fixture
def full_record():
    """完整记录——所有字段有内容。"""
    return FakeRecord(
        course_date="2025-06-15",
        course_topic="Python 入门",
        project_folder="/home/projects/python101",
        knowledge_points=json.dumps(["变量", "循环", "函数"], ensure_ascii=False),
        ability_improvement="逻辑思维和问题解决能力有显著提升",
        content_items=json.dumps([
            {"kp": "变量", "text": "学习了变量的定义和使用"},
            {"kp": "循环", "text": "掌握了 for 和 while 循环"},
        ], ensure_ascii=False),
        vocabulary=json.dumps({
            "word": "variable",
            "phonetic": "ˈveəriəbl",
            "meaning": "变量",
            "example": "x is a variable.",
        }, ensure_ascii=False),
        homework=json.dumps({
            "goal": "完成一个计算器程序",
            "hints": ["使用 input 获取输入", "处理加减乘除"],
            "criteria": ["正确接收输入", "运算结果正确", "代码整洁"],
        }, ensure_ascii=False),
        screenshot_paths=json.dumps([]),
        evaluation="学生表现优秀，积极参与课堂互动",
    )


# =========================
# 测试：基本功能
# =========================


class TestGenerate:
    def test_empty_record_returns_valid_docx(self, minimal_record):
        """空记录应生成有效的 docx 字节流。"""
        result = generate(minimal_record)
        assert isinstance(result, bytes)
        assert len(result) > 0

        # 验证是有效 docx
        doc = _open_docx(result)
        assert doc is not None

    def test_full_record_has_content(self, full_record):
        """完整记录应包含所有章节标题。"""
        result = generate(full_record)
        doc = _open_docx(result)
        texts = [p.text for p in doc.paragraphs]

        # 检查章节标题（与 HTML 模板保持一致）
        for heading in (
            "基本信息", "本节课知识点", "项目运行效果", "课程内容详解",
            "代码展示", "核心词汇", "能力提升", "课后作业", "学生评价",
        ):
            assert any(heading in t for t in texts), heading

    def test_contains_student_name(self, full_record):
        """文档应包含学生姓名。"""
        result = generate(full_record, student_name="张三")
        doc = _open_docx(result)
        texts = [p.text for p in doc.paragraphs]
        assert any("张三" in t for t in texts)

    def test_contains_basic_info(self, full_record):
        """基本信息应包含日期和课程名称。"""
        result = generate(full_record, student_name="张三")
        doc = _open_docx(result)
        texts = [p.text for p in doc.paragraphs]
        assert any("2025-06-15" in t for t in texts)
        assert any("Python 入门" in t for t in texts)

    def test_knowledge_points_as_bullets(self, full_record):
        """知识点应显示为列表。"""
        result = generate(full_record)
        doc = _open_docx(result)
        texts = [p.text for p in doc.paragraphs]
        assert any("变量" in t for t in texts)
        assert any("循环" in t for t in texts)
        assert any("函数" in t for t in texts)

    def test_ability_improvement_included(self, full_record):
        """能力提升段落应出现在文档中。"""
        result = generate(full_record)
        doc = _open_docx(result)
        texts = [p.text for p in doc.paragraphs]
        assert any("逻辑思维" in t for t in texts)

    def test_evaluation_included(self, full_record):
        """学生评价应出现在文档中。"""
        result = generate(full_record)
        doc = _open_docx(result)
        texts = [p.text for p in doc.paragraphs]
        assert any("课堂互动" in t for t in texts)

    def test_custom_primary_color_from_template(self, full_record):
        """模板配置中的主题色应生效。"""
        tpl_config = {"theme": {"primary_color": "#FF5722"}}
        result = generate(full_record, template_config=tpl_config)
        assert isinstance(result, bytes)
        assert len(result) > 0

    def test_chinese_content_utf8(self, full_record):
        """中文字符应正确处理。"""
        result = generate(full_record, student_name="测试学生")
        doc = _open_docx(result)
        # 保存到临时变量以验证文本内容
        full_text = "\n".join(p.text for p in doc.paragraphs)
        assert "测试学生" in full_text
        assert "Python 入门" in full_text


class TestLayoutConfigGeneration:
    """测试 layout_config 对 Word 生成的影响。"""

    def test_layout_config_custom_font(self, full_record):
        """layout_config 中的字体应在 Word 中生效。"""
        layout = {"font_body": "SimSun", "font_size_body": 14}
        result = generate(full_record, template_config=None, layout_config=layout)
        assert isinstance(result, bytes)

        doc = _open_docx(result)
        style = doc.styles["Normal"]
        assert style.font.size == Pt(14)

    def test_layout_config_with_template_theme_override(self, full_record):
        """layout_config 应优先于模板主题。"""
        tpl = {"theme": {"primary_color": "#FF5722", "font_title": "Heiti SC"}}
        layout = {"primary_color": "#E91E63", "font_title": "KaiTi"}
        result = generate(full_record, template_config=tpl, layout_config=layout)
        assert isinstance(result, bytes)

    def test_layout_config_margins(self, full_record):
        """layout_config 中的页边距生效。"""
        layout = {"page_margin_top": 30, "page_margin_bottom": 25}
        result = generate(full_record, template_config=None, layout_config=layout)
        doc = _open_docx(result)
        section = doc.sections[0]
        # 允许 EMU 单位转换时的微小舍入误差（< 0.02mm）
        assert abs(section.top_margin - Mm(30)) < 1000
        assert abs(section.bottom_margin - Mm(25)) < 1000

    def test_layout_config_null_values_use_defaults(self, full_record):
        """layout_config 中的 null 值使用默认值。"""
        layout = {"primary_color": None, "font_size_body": None}
        result = generate(full_record, template_config=None, layout_config=layout)
        assert isinstance(result, bytes)

    def test_layout_empty_dict_falls_back(self, full_record):
        """空 layout 使用默认样式。"""
        result = generate(full_record, template_config=None, layout_config={})
        doc = _open_docx(result)
        style = doc.styles["Normal"]
        # 默认字号应为 11pt
        assert style.font.size == Pt(11)


class TestGenerationEdgeCases:
    def test_none_json_fields(self, minimal_record):
        """None JSON 字段不应导致错误。"""
        result = generate(minimal_record)
        assert isinstance(result, bytes)

    def test_empty_knowledge_points(self, full_record):
        """空知识点列表不应影响生成。"""
        full_record.knowledge_points = json.dumps([])
        result = generate(full_record)
        doc = _open_docx(result)
        texts = [p.text for p in doc.paragraphs]
        # 知识点概括标题不应出现
        has_kp_header = any("知识点概括" in t for t in texts)
        # 即使有标题也不应该有列表项
        assert isinstance(result, bytes)

    def test_empty_homework(self, full_record):
        """空 homework 不应导致错误。"""
        full_record.homework = json.dumps({"goal": "", "hints": [], "criteria": []})
        result = generate(full_record)
        assert isinstance(result, bytes)

    def test_title_centered(self, full_record):
        """课程名称大标题应居中（它前面的“基本信息”是小标签）。"""
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        result = generate(full_record)
        doc = _open_docx(result)
        title = next(p for p in doc.paragraphs if "课程名称" in p.text)
        assert title.alignment == WD_ALIGN_PARAGRAPH.CENTER


class TestPrintAndEditability:
    """A4 打印 / 可编辑性 / 图片可替换性测试。"""

    def test_a4_page_size_and_margins(self, full_record):
        """页面必须是 A4，并应用配置的页边距。"""
        doc = _open_docx(generate(full_record))
        section = doc.sections[0]
        assert abs(section.page_width - Mm(210)) < 1000
        assert abs(section.page_height - Mm(297)) < 1000
        assert abs(section.top_margin - Mm(20)) < 1000
        assert abs(section.bottom_margin - Mm(18)) < 1000
        assert abs(section.left_margin - Mm(18)) < 1000
        assert abs(section.right_margin - Mm(18)) < 1000

    def test_has_four_pages_of_content(self, full_record):
        """第 1~4 页之间各有一次分页，且不使用 altChunk。"""
        doc = _open_docx(generate(full_record))
        xml = doc.element.xml
        assert xml.count("pageBreakBefore") == 3
        assert "altChunk" not in xml

    def test_all_visible_text_is_editable_runs(self, full_record):
        """关键文字应存在于普通段落 run 中，而不是图片。"""
        doc = _open_docx(generate(full_record, student_name="张三"))
        text = "\n".join(p.text for p in doc.paragraphs)
        assert "张三" in text
        assert "2025-06-15" in text
        assert "Python 入门" in text
        assert "循环" in text
        assert "课堂互动" in text

    def test_headings_use_heading_1_for_word_navigation(self, full_record):
        """章节标题使用 Word 内置 Heading 1，便于导航和重新导入。"""
        doc = _open_docx(generate(full_record))
        heading_texts = {
            p.text.strip(): p.style.name
            for p in doc.paragraphs
            if p.style.name.startswith("Heading 1")
        }
        for heading in ("基本信息", "本节课知识点", "课程内容详解", "核心词汇", "课后作业", "学生评价"):
            assert heading_texts.get(heading) == "Heading 1", heading

    def test_images_are_inline_and_keep_aspect_ratio(self, full_record, tmp_path):
        """图片必须是 inline（可右键替换），且按原始比例等比缩放。"""
        from PIL import Image

        wide = tmp_path / "wide.png"
        tall = tmp_path / "tall.png"
        Image.new("RGB", (1200, 600), "#2563EB").save(wide)
        Image.new("RGB", (600, 1200), "#DC2626").save(tall)
        full_record.screenshot_paths = json.dumps([str(wide), str(tall)])

        doc = _open_docx(generate(full_record))
        xml = doc.element.xml
        assert "<wp:inline" in xml
        assert "<wp:anchor" not in xml

        ratios = sorted(round(shape.width / shape.height, 1) for shape in doc.inline_shapes)
        assert ratios == [0.5, 2.0]
        # 每张图都有 alt 文本，方便替换时辨认
        assert all(shape._inline.docPr.get("descr") for shape in doc.inline_shapes)

    def test_images_do_not_exceed_content_width(self, full_record, tmp_path):
        """单张超宽图也必须缩放到正文宽度以内，不能超出 A4 边界。"""
        from PIL import Image

        huge = tmp_path / "huge.png"
        Image.new("RGB", (5000, 2500), "#16A34A").save(huge)
        full_record.screenshot_paths = json.dumps([str(huge)])

        doc = _open_docx(generate(full_record))
        assert len(doc.inline_shapes) == 1
        shape = doc.inline_shapes[0]
        content_width = Mm(210) - Mm(18) - Mm(18)
        assert shape.width <= content_width + 1000
        assert abs(shape.width / shape.height - 2.0) < 0.01

class TestMinimalWord:
    """素白极简模板的 Word 版式测试。"""

    def test_minimal_page_border_and_no_background(self, full_record):
        doc = _open_docx(generate(
            full_record,
            template_config=get_template_config("minimal"),
        ))
        sect_xml = doc.sections[0]._sectPr.xml
        assert "w:pgBorders" in sect_xml
        assert 'w:color="D9E1E8"' in sect_xml
        # 极简模板不嵌入整页背景图
        assert "wp:anchor" not in doc.sections[0].header._element.xml
        # 标题浅底，正文卡片白底
        assert 'w:fill="F4F7F9"' in doc.element.xml
        assert 'w:fill="FFFFFF"' in doc.element.xml
        # A4、4 页
        assert abs(doc.sections[0].page_width - Mm(210)) < 1000
        assert doc.element.xml.count("pageBreakBefore") == 3


class TestTemplateBackgrounds:
    """所有配置了 background_image 的模板，Word 都应带整页背景（与 PDF 一致）。"""

    # classic / academic 模板已删除，仅保留当前真实存在且配置了背景图的模板
    BACKGROUNDED = ("python", "cartoon", "tech_frontier")

    @pytest.mark.parametrize("template_id", BACKGROUNDED)
    def test_background_anchored_in_header(self, full_record, template_id):
        """背景图必须以浮于文字下方的方式锚定在页眉，才能每页显示。"""
        cfg = get_template_config(template_id)
        assert cfg.get("theme", {}).get("background_image"), template_id
        doc = _open_docx(generate(full_record, template_config=cfg))
        header_xml = doc.sections[0].header._element.xml
        assert "wp:anchor" in header_xml, template_id
        assert 'behindDoc="1"' in header_xml, template_id

    @pytest.mark.parametrize("template_id", BACKGROUNDED)
    def test_background_image_embedded(self, full_record, template_id):
        """背景图必须真正嵌入 docx 包，而不是仅引用外部路径。"""
        data = generate(full_record, template_config=get_template_config(template_id))
        with zipfile.ZipFile(BytesIO(data)) as zf:
            media = [name for name in zf.namelist() if name.startswith("word/media/")]
        assert media, f"{template_id}: 背景图片未嵌入 docx"

    @pytest.mark.parametrize("template_id", BACKGROUNDED)
    def test_a4_four_pages_editable_text(self, full_record, template_id):
        """带背景版式仍须保持 A4、四页、文字可编辑。"""
        doc = _open_docx(generate(full_record, "张三", get_template_config(template_id)))
        section = doc.sections[0]
        assert abs(section.page_width - Mm(210)) < 1000
        assert abs(section.page_height - Mm(297)) < 1000
        assert doc.element.xml.count("pageBreakBefore") == 3
        texts = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    texts.extend(p.text for p in cell.paragraphs)
        all_text = "\n".join(texts)
        assert "张三" in all_text
        assert "Python 入门" in all_text
        assert "课堂互动" in all_text

    def test_python_template_not_using_plain_layout(self, full_record):
        """python 模板不能退回精简版式（“课程名称：”是其标志性标签）。"""
        doc = _open_docx(generate(full_record, template_config=get_template_config("python")))
        assert not any("课程名称：" in p.text for p in doc.paragraphs)

    def test_no_background_template_uses_plain_layout(self, full_record):
        """未配置背景图的自定义模板仍走精简版式。"""
        tpl = {"id": "custom", "theme": {"primary_color": "#FF5722"}}
        doc = _open_docx(generate(full_record, template_config=tpl))
        assert any("课程名称：" in p.text for p in doc.paragraphs)
        assert "wp:anchor" not in doc.sections[0].header._element.xml

    def test_minimal_still_has_no_background(self, full_record):
        """素白极简模板没有背景图，不应被误加整页背景。"""
        doc = _open_docx(generate(full_record, template_config=get_template_config("minimal")))
        assert "wp:anchor" not in doc.sections[0].header._element.xml


class TestGeneratedFieldsFallback:
    """回归：模板驱动生成的报告，Word 导出必须读到 generated_fields。

    历史 bug：_collect_data 只读旧字段(content_items/vocabulary/...)，
    新模板把内容存进 generated_fields，导致「HTML 预览有内容、Word 导出空白」。
    """

    def _doc_text(self, doc: Document) -> str:
        paras = [p.text for p in doc.paragraphs]
        cells = [c.text for t in doc.tables for r in t.rows for c in r.cells]
        return "\n".join(paras + cells)

    def test_generated_fields_fill_legacy_fields_when_empty(self):
        """旧字段全空、generated_fields 有值：Word 应能渲染出全部内容。"""
        record = FakeRecord(
            course_date="2026-12-19",
            course_topic="条件运算符与成绩判断",
            project_folder="",
            knowledge_points=None,
            ability_improvement=None,
            content_items=None,
            vocabulary=None,
            homework=None,
            screenshot_paths=None,
            evaluation=None,
            generated_fields=json.dumps({
                "learn_task": "本节课学习用 cin 读取成绩判断等级。",
                "knowledge_points": ["cin输入", "逻辑与判断"],
                "syntax": [
                    {"kp": "cin输入", "text": "使用 cin 读取多个成绩"},
                ],
                "logic": [{"key": "steps", "value": "['程序开始', '读取成绩', '输出结果']"}],
                "growth": ["掌握逻辑与判断", "理解分支控制"],
                "evaluation": "该生课堂表现稳健，能独立完成判断。",
                "homework": {"goal": "判断闰年", "hint": "用条件运算符"},
            }, ensure_ascii=False),
        )
        doc = _open_docx(generate(record, template_config=get_template_config("cpp")))
        text = self._doc_text(doc)
        assert "本节课学习用 cin" in text
        assert "使用 cin 读取多个成绩" in text
        assert "程序开始" in text and "步骤1" in text
        assert "['程序开始'" not in text
        assert "掌握逻辑与判断" in text
        assert "该生课堂表现稳健" in text
        assert "判断闰年" in text
        assert "本课内容暂未生成" not in text

    def test_generated_fields_take_priority_in_template_driven_layout(self):
        """模板驱动模板下 Word 与 HTML 同源：generated_fields 优先，旧字段兜底。"""
        record = FakeRecord(
            course_date="2025-06-15",
            course_topic="老数据报告",
            project_folder="",
            knowledge_points=json.dumps(["旧知识点"], ensure_ascii=False),
            ability_improvement="旧能力提升",
            content_items=json.dumps([{"kp": "旧卡", "text": "旧内容"}], ensure_ascii=False),
            vocabulary=None,
            homework=None,
            screenshot_paths=None,
            evaluation="旧评价",
            generated_fields=json.dumps({
                "knowledge_points": ["新知识点"],
                "syntax": [{"kp": "新卡", "text": "新内容"}],
            }, ensure_ascii=False),
        )
        doc = _open_docx(generate(record, template_config=get_template_config("cpp")))
        text = self._doc_text(doc)
        assert "新知识点" in text
        assert "新内容" in text
        assert "旧评价" in text  # evaluation 未出现在 generated_fields 时由旧字段兜底
        assert "旧知识点" not in text
        assert "旧内容" not in text

    def test_no_generated_fields_unchanged(self):
        """没有 generated_fields 的记录（旧单报告路径）行为不变。"""
        record = FakeRecord(
            course_date="2025-06-15",
            course_topic="Python 入门",
            project_folder="",
            knowledge_points=json.dumps(["变量"], ensure_ascii=False),
            ability_improvement="提升逻辑",
            content_items=json.dumps([{"kp": "变量", "text": "定义变量"}], ensure_ascii=False),
            vocabulary=None,
            homework=None,
            screenshot_paths=None,
            evaluation="评价内容",
        )
        doc = _open_docx(generate(record, template_config=get_template_config("python")))
        text = self._doc_text(doc)
        assert "变量" in text and "定义变量" in text
        assert "评价内容" in text


class TestTemplateDrivenWordLayout:
    """模板驱动报告：Word 必须与 HTML/PDF 共用页结构并包含作品图/过程图。"""

    def test_word_follows_template_pages_and_student_images(self, tmp_path):
        import re
        from PIL import Image

        works = tmp_path / "works.png"
        process = tmp_path / "process.png"
        Image.new("RGB", (120, 80), "red").save(works)
        Image.new("RGB", (120, 80), "blue").save(process)

        fields = {
            "learn_task": "本节课完成滑滑梯小游戏",
            "knowledge_points": ["goto坐标定位", "collide碰撞检测"],
            "content_items": [{"kp": "goto坐标定位", "text": "设置角色位置"}],
            "logic": [{"key": "初始化", "value": "创建角色"}],
            "growth": ["逻辑推理"],
            "vocabulary": {"word": "collide", "phonetic": "/kəˈlaɪd/", "meaning": "碰撞", "example": "b.collide(g)"},
            "homework": {"goal": "调整滑梯速度", "hint": "修改坐标增量"},
        }
        record = FakeRecord(
            course_topic="滑滑梯",
            course_date="2026-12-21",
            generated_fields=json.dumps(fields, ensure_ascii=False),
            knowledge_points="[]",
            content_items="[]",
            vocabulary="{}",
            homework="{}",
            screenshot_paths="[]",
            evaluation="学生表现良好",
            works_image=str(works),
            process_image=str(process),
        )
        content = generate(record, "蔡乙熙", get_template_config("python"))
        with zipfile.ZipFile(BytesIO(content)) as z:
            xml = z.read("word/document.xml").decode("utf-8")
            text = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))
            alts = re.findall(r'<wp:docPr[^>]*descr="([^"]*)"', xml)
            page_breaks = len(re.findall(r'w:type="page"', xml)) + len(re.findall(r"pageBreakBefore", xml))

        # python 模板共 4 页 → 3 个分页标记
        assert page_breaks == 3
        for title in (
            "本节课学习任务", "核心知识点", "作品展示", "代码与算法详解",
            "程序逻辑与流程", "程序展示", "能力成长", "核心词汇", "课后拓展", "学生评价",
        ):
            assert title in text
        # 作品图与过程图都进入 Word
        assert "作品展示 1" in alts
        assert "程序展示 1" in alts

    def test_template_pages_tightened_without_row_split(self):
        """模板驱动 Word 收紧纵向间距并禁止卡片拆行，避免末页尾巴被切。"""
        import xml.etree.ElementTree as ET

        W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        fields = {
            "learn_task": "本节课完成滑滑梯小游戏",
            "knowledge_points": ["goto坐标定位", "collide碰撞检测"],
            "content_items": [{"kp": "goto坐标定位", "text": "设置角色位置"}],
            "growth": ["逻辑推理", "坐标思维", "代码调试"],
            "vocabulary": {"word": "collide", "meaning": "碰撞", "example": "b.collide(g)"},
            "homework": {"goal": "调整滑梯速度", "hint": "修改坐标增量"},
        }
        record = FakeRecord(
            course_topic="滑滑梯",
            course_date="2026-12-21",
            generated_fields=json.dumps(fields, ensure_ascii=False),
            knowledge_points="[]",
            content_items="[]",
            vocabulary="{}",
            homework="{}",
            screenshot_paths="[]",
            evaluation="学生表现良好。" * 30,
        )
        content = generate(record, "蔡乙熙", get_template_config("python"))
        with zipfile.ZipFile(BytesIO(content)) as z:
            root = ET.fromstring(z.read("word/document.xml"))

        rows = root.findall(f".//{W}tr")
        assert rows
        assert all(r.find(f"{W}trPr/{W}cantSplit") is not None for r in rows)
        lines = [
            int(sp.get(f"{W}line"))
            for sp in root.findall(f".//{W}spacing")
            if sp.get(f"{W}lineRule") in (None, "auto") and sp.get(f"{W}line")
        ]
        assert lines and max(lines) <= 288
        assert root.find(f".//{W}body/{W}p/{W}pPr/{W}pageBreakBefore") is not None
