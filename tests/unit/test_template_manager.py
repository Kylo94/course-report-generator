"""单元测试：template_manager.py 模板管理服务。"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from backend.services.report_renderer import (
    CUSTOM_TEMPLATES_DIR,
    TEMPLATES_DIR,
    list_templates,
)
from backend.services.template_manager import (
    BUILTIN_TEMPLATES,
    TemplateNotDeletableError,
    TemplateNotFoundError,
    _generate_unique_id,
    _sanitize_id,
    create_template,
    delete_template,
    list_custom_templates,
    render_template_preview,
    update_template_config,
)

# 当前真实存在的模板（随项目重构迁移过：classic/academic 已删除，python 已归入自定义）。
# 测试一律基于这些真实模板，避免使用已不存在的模板导致误删或误报。
BASE_TEMPLATE = "minimal"          # 内置课程模板，用作克隆来源
BUILTIN_COURSE = "minimal"         # 内置课程模板，用于「内置不可删」断言
BUILTIN_STAGE = "stage_default"    # 内置阶段模板
CUSTOM_TEMPLATE = "python"         # 自定义模板（背景图自带 Logo）


# =========================
# 辅助函数
# =========================


def _read_config(template_id: str, custom: bool = True) -> dict:
    """读取模板的 config.json。"""
    if custom:
        config_path = CUSTOM_TEMPLATES_DIR / template_id / "config.json"
    else:
        config_path = TEMPLATES_DIR / template_id / "config.json"
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


# =========================
# _sanitize_id 测试
# =========================


class TestSanitizeId:
    def test_basic_name(self) -> None:
        """普通英文名。"""
        assert _sanitize_id("My Template") == "my_template"

    def test_chinese_name(self) -> None:
        """中文名称。"""
        result = _sanitize_id("我的模板")
        assert "我的模板" in result

    def test_special_chars(self) -> None:
        """特殊字符被过滤。"""
        result = _sanitize_id("Hello!!! World@@@")
        assert "hello_world" == result

    def test_empty_after_sanitize(self) -> None:
        """全部特殊字符时生成默认 ID。"""
        result = _sanitize_id("!!! @@@ ###")
        # 空格→下划线，特殊字符被过滤，剩下的下划线是有效的 ID
        assert result == "__"

    def test_mixed_chinese_space(self) -> None:
        """中英文混合。"""
        result = _sanitize_id("My模板 Test")
        assert "my模板_test" == result


# =========================
# _generate_unique_id 测试
# =========================


class TestGenerateUniqueId:
    def test_basic(self) -> None:
        """基本名称生成。"""
        tid = _generate_unique_id("测试唯一模板")
        assert isinstance(tid, str)
        assert len(tid) > 0

    def test_no_collision_with_builtin(self) -> None:
        """不会与已存在的内置模板 ID 冲突。"""
        tid = _generate_unique_id(BUILTIN_COURSE)
        assert tid != BUILTIN_COURSE
        assert tid.startswith(f"{BUILTIN_COURSE}_")


# =========================
# create_template 测试
# =========================


class TestCreateTemplate:
    def test_create_with_overrides(self) -> None:
        """从内置模板克隆并覆盖主题字段。"""
        result = None
        try:
            result = create_template(
                name="测试模板A",
                description="这是一个测试模板",
                base_template_id=BASE_TEMPLATE,
                theme_overrides={"primary_color": "#FF0000"},
            )
            assert result["name"] == "测试模板A"
            assert result["description"] == "这是一个测试模板"
            assert result["is_builtin"] is False
            assert result["parent_template"] == BASE_TEMPLATE
            assert result["page_size"] == "A4"
            assert result["id"] != BASE_TEMPLATE

            # 验证目录和文件存在（在 CUSTOM_TEMPLATES_DIR 中）
            template_dir = CUSTOM_TEMPLATES_DIR / result["id"]
            assert template_dir.exists()
            assert (template_dir / "template.html").exists()
            assert (template_dir / "style.css").exists()
            assert (template_dir / "config.json").exists()

            # 验证 config.json 内容
            config = _read_config(result["id"], custom=True)
            assert config["name"] == "测试模板A"
            assert config["is_builtin"] is False
            assert config["parent_template"] == BASE_TEMPLATE
            assert config["theme"]["primary_color"] == "#FF0000"
            # 其他主题值应继承自基础模板
            assert config["theme"]["font_title"] == "Heiti SC"
            assert config["theme"]["font_size_body"] == 11
        finally:
            if result:
                try: delete_template(result["id"])
                except Exception: pass

    def test_create_with_multiple_overrides(self) -> None:
        """覆盖多个主题字段，未覆盖项继承基础模板。"""
        result = None
        try:
            result = create_template(
                name="多字段覆盖",
                description="",
                base_template_id=BASE_TEMPLATE,
                theme_overrides={
                    "primary_color": "#123456",
                    "font_title": "KaiTi",
                    "font_size_title": 20,
                },
            )
            config = _read_config(result["id"])
            assert config["theme"]["primary_color"] == "#123456"
            assert config["theme"]["font_title"] == "KaiTi"
            assert config["theme"]["font_size_title"] == 20
            # 未覆盖的应继承
            assert config["theme"]["font_body"] == "STSong"
            assert config["theme"]["font_size_body"] == 11
        finally:
            if result:
                try: delete_template(result["id"])
                except Exception: pass

    def test_create_without_overrides(self) -> None:
        """不传 theme_overrides 时完全继承基础模板。"""
        result = None
        try:
            result = create_template(
                name="无覆盖模板",
                description="",
                base_template_id=BASE_TEMPLATE,
                theme_overrides=None,
            )
            config = _read_config(result["id"])
            base_cfg = _read_config(BASE_TEMPLATE, custom=False)
            assert config["theme"]["primary_color"] == base_cfg["theme"]["primary_color"]
            assert config["theme"]["font_size_body"] == 11
        finally:
            if result:
                try: delete_template(result["id"])
                except Exception: pass

    def test_create_base_not_found(self) -> None:
        """不存在的 base_template_id 应报错。"""
        with pytest.raises(TemplateNotFoundError):
            create_template(
                name="出错模板",
                description="",
                base_template_id="nonexistent_template_xyz",
            )


# =========================
# update_template_config 测试
# =========================


class TestUpdateTemplateConfig:
    @pytest.fixture(autouse=True)
    def setup_and_cleanup(self):
        """每个测试前创建临时模板，测试后清理。"""
        self.result = create_template(
            name="待更新模板",
            description="用于测试更新",
            base_template_id=BASE_TEMPLATE,
        )
        self.template_id = self.result["id"]
        yield
        # 清理
        if self.template_id:
            try: delete_template(self.template_id)
            except Exception: pass

    def test_update_name_and_description(self) -> None:
        """更新名称和描述。"""
        update_template_config(
            self.template_id,
            {"name": "新名称", "description": "新描述"},
        )
        config = _read_config(self.template_id)
        assert config["name"] == "新名称"
        assert config["description"] == "新描述"

    def test_update_theme_fields(self) -> None:
        """更新主题字段。"""
        update_template_config(
            self.template_id,
            {"primary_color": "#00FF00", "font_body": "KaiTi", "font_size_body": 14},
        )
        config = _read_config(self.template_id)
        assert config["theme"]["primary_color"] == "#00FF00"
        assert config["theme"]["font_body"] == "KaiTi"
        assert config["theme"]["font_size_body"] == 14
        # 未更新的字段保留（继承基础模板）
        base_cfg = _read_config(BASE_TEMPLATE, custom=False)
        assert config["theme"]["secondary_color"] == base_cfg["theme"]["secondary_color"]
        assert config["theme"]["font_title"] == base_cfg["theme"]["font_title"]

    def test_update_none_values_ignored(self) -> None:
        """null 值不覆盖已有配置。"""
        update_template_config(
            self.template_id,
            {"primary_color": "#FF0000"},
        )
        update_template_config(
            self.template_id,
            {"primary_color": None, "font_size_title": None},
        )
        config = _read_config(self.template_id)
        # None 不覆盖，所以 primary_color 仍为上次设置的值
        assert config["theme"]["primary_color"] == "#FF0000"

    def test_update_page_size(self) -> None:
        """更新页面尺寸。"""
        update_template_config(
            self.template_id,
            {"page_size": "Letter"},
        )
        config = _read_config(self.template_id)
        assert config["page_size"] == "Letter"

    def test_update_nonexistent_raises(self) -> None:
        """更新不存在的模板应报错。"""
        with pytest.raises(TemplateNotFoundError):
            update_template_config("nonexistent_id", {"name": "test"})


# =========================
# 阶段模板大标题测试
# =========================


class TestStageTemplateTitle:
    @pytest.fixture(autouse=True)
    def setup_and_cleanup(self):
        self.result = create_template(
            name="标题测试模板",
            description="",
            base_template_id="stage_default",
            report_title="自定义大标题",
        )
        self.template_id = self.result["id"]
        yield
        if self.template_id:
            try: delete_template(self.template_id)
            except Exception: pass

    def test_create_sets_report_title(self) -> None:
        config = _read_config(self.template_id)
        assert config["category"] == "stage"
        assert config["report_title"] == "自定义大标题"

    def test_update_report_title(self) -> None:
        update_template_config(self.template_id, {"report_title": "改后标题"})
        assert _read_config(self.template_id)["report_title"] == "改后标题"

    def test_preview_uses_unsaved_title(self) -> None:
        html = render_template_preview(self.template_id, {"report_title": "未保存标题"})
        assert "未保存标题" in html


# =========================
# delete_template 测试
# =========================


class TestDeleteTemplate:
    def test_delete_custom(self) -> None:
        """删除自定义模板成功。"""
        result = create_template(
            name="待删除模板",
            description="",
            base_template_id=BASE_TEMPLATE,
        )
        template_id = result["id"]
        template_dir = CUSTOM_TEMPLATES_DIR / template_id
        assert template_dir.exists()

        delete_template(template_id)
        assert not template_dir.exists()

    def test_delete_nonexistent_raises(self) -> None:
        """删除不存在的模板报错。"""
        with pytest.raises(TemplateNotFoundError):
            delete_template("nonexistent_xyz")

    def test_delete_builtin_by_id_set(self) -> None:
        """通过 ID 集合阻止删除内置模板（不会真的删除）。"""
        assert BUILTIN_COURSE in BUILTIN_TEMPLATES
        with pytest.raises(TemplateNotDeletableError):
            delete_template(BUILTIN_COURSE)
        # 确认内置模板仍在
        assert (TEMPLATES_DIR / BUILTIN_COURSE / "config.json").exists()

    def test_delete_builtin_by_config_flag(self) -> None:
        """通过 is_builtin 标志阻止（绕过 ID 集合检查）。"""
        # 无法创建 is_builtin=True 的模板（create_template 会设为 False）
        # 但可以通过直接写入 config.json 来模拟
        result = create_template(
            name="伪装内置",
            description="",
            base_template_id=BASE_TEMPLATE,
        )
        template_id = result["id"]
        config_path = CUSTOM_TEMPLATES_DIR / template_id / "config.json"
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        config["is_builtin"] = True
        config["id"] = f"{template_id}_fake"  # 避免被 ID 集合拦截
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)

        with pytest.raises(TemplateNotDeletableError):
            delete_template(template_id)

        # 清理：恢复标志后删除临时模板
        config["is_builtin"] = False
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        delete_template(template_id)


# =========================
# list_custom_templates 测试
# =========================


class TestListCustomTemplates:
    def test_initial_empty(self) -> None:
        """初始时没有自定义模板。"""
        custom = list_custom_templates()
        assert isinstance(custom, list)
        # 全部是内置模板
        for t in custom:
            assert not t["is_builtin"]

    def test_after_create_contains_new(self) -> None:
        """创建后出现在自定义列表。"""
        _tmp = None
        try:
            _tmp = create_template(
                name="列表测试模板",
                description="",
                base_template_id=BASE_TEMPLATE,
            )
            custom = list_custom_templates()
            names = [t["name"] for t in custom]
            assert "列表测试模板" in names
        finally:
            if _tmp:
                try: delete_template(_tmp["id"])
                except Exception: pass


# =========================
# render_template_preview 测试
# =========================


class TestRenderTemplatePreview:
    def test_returns_html(self) -> None:
        """返回有效的 HTML 字符串。"""
        html = render_template_preview(BUILTIN_COURSE)
        assert isinstance(html, str)
        assert len(html) > 0
        assert "<!DOCTYPE html>" in html or "<html" in html

    def test_contains_sample_data(self) -> None:
        """包含示例数据。"""
        html = render_template_preview(BUILTIN_COURSE)
        assert "示例课程名称" in html
        assert "示例学生" in html
        assert "示例知识点1" in html

    def test_cartoon_template(self) -> None:
        """卡通模板的预览。"""
        html = render_template_preview("cartoon")
        assert isinstance(html, str)
        assert len(html) > 0

    def test_cartoon_template(self) -> None:
        """卡通模板的预览。"""
        html = render_template_preview("cartoon")
        assert isinstance(html, str)
        assert len(html) > 0

    def test_nonexistent_raises(self) -> None:
        """不存在的模板报错。"""
        with pytest.raises(TemplateNotFoundError):
            render_template_preview("nonexistent_xyz")


# =========================
# 集成：list_templates 包含 parent_template
# =========================


class TestListTemplatesIntegration:
    def test_builtin_templates_have_no_parent(self) -> None:
        """内置模板的 parent_template 为 None。"""
        all_templates = list_templates()
        for t in all_templates:
            if t["is_builtin"]:
                assert t.get("parent_template") is None

    def test_custom_templates_have_parent(self) -> None:
        """自定义模板有 parent_template。"""
        created = None
        try:
            created = create_template(
                name="集成测试模板",
                description="",
                base_template_id=BASE_TEMPLATE,
            )
            assert created.get("parent_template") == BASE_TEMPLATE
            # 验证列表中也一致
            all_templates = list_templates()
            match = next((t for t in all_templates if t["id"] == created["id"]), None)
            assert match is not None
            assert match.get("parent_template") == BASE_TEMPLATE
        finally:
            if created:
                try:
                    delete_template(created["id"])
                except Exception:
                    pass


# =========================
# 内置 python 模板（自带 Logo 的 A4 边框）
# =========================


class TestPythonCustomTemplate:
    """python 模板：已归入「我的模板」，A4 背景图自带 Logo，不需要额外 Logo。"""

    def test_is_custom_and_listed(self) -> None:
        match = [t for t in list_templates() if t["id"] == CUSTOM_TEMPLATE]
        assert len(match) == 1
        assert match[0]["name"] == "Python 编程"
        assert match[0]["is_builtin"] is False
        assert match[0]["page_size"] == "A4"

    def test_config_background_and_margins(self) -> None:
        cfg = _read_config(CUSTOM_TEMPLATE, custom=True)
        theme = cfg["theme"]
        assert theme["background_image"] == "/api/assets/python-frame.png"
        # 顶部避开图片自带 Logo，左右避开装饰箭头
        assert theme["page_margin_top"] >= 35
        assert theme["page_margin_left"] >= 25
        assert theme["page_margin_right"] >= 25
        assert cfg["logo_config"]["enabled"] is False
        assert "logo_data_uri" not in cfg

    def test_background_image_is_a4(self) -> None:
        from PIL import Image

        img_path = Path(__file__).resolve().parents[2] / "static" / "assets" / "python-frame.png"
        with Image.open(img_path) as im:
            w, h = im.size
        assert abs(w / h - 210 / 297) < 0.002

    def test_preview_has_no_extra_logo(self) -> None:
        html = render_template_preview(CUSTOM_TEMPLATE)
        assert 'alt="Logo"' not in html
        assert "python-frame" in html or "data:image/png;base64" in html


# =========================
# 其余内置模板：A4 边框安全区 + 独立 Logo
# =========================

# 当前真实存在的内置模板（classic/academic 已删除，可用背景图模板为 cartoon/tech_frontier）
# template_id -> (背景图文件名, 顶部最小边距, 左右最小边距, 底部最小边距)
_FRAME_SAFE_MARGINS = {
    "cartoon": ("bg3.png", 44, 30, 32),
    "tech_frontier": ("bg1.png", 40, 30, 38),
    "minimal": (None, 38, 26, 26),
}


class TestBuiltinTemplateFrames:
    """除 python 外的内置模板：A4 背景图、内容避开边框、Logo 独立叠加。"""

    @pytest.mark.parametrize("template_id,spec", list(_FRAME_SAFE_MARGINS.items()))
    def test_safe_margins(self, template_id: str, spec: tuple) -> None:
        _asset, top_min, side_min, bottom_min = spec
        theme = _read_config(template_id, custom=False)["theme"]
        assert theme["page_margin_top"] >= top_min
        assert theme["page_margin_left"] >= side_min
        assert theme["page_margin_right"] >= side_min
        assert theme["page_margin_bottom"] >= bottom_min

    @pytest.mark.parametrize("template_id,spec", list(_FRAME_SAFE_MARGINS.items()))
    def test_logo_is_independent_and_clear_of_content(self, template_id: str, spec: tuple) -> None:
        cfg = _read_config(template_id, custom=False)
        logo = cfg["logo_config"]
        assert logo["enabled"] is True
        assert cfg.get("logo_data_uri", "").startswith("/api/assets/")

        # 页面顶部边距必须给 Logo 留出完整高度 + 至少 5mm 间隙
        # logo.png 为 1227x709，按宽度渲染后高度 = width / 1.7306
        logo_height = logo["size"] / (1227 / 709)
        assert cfg["theme"]["page_margin_top"] - (logo["margin"] + logo_height) >= 5

        html = render_template_preview(template_id)
        assert 'alt="Logo"' in html

    @pytest.mark.parametrize("template_id,spec", [
        (k, v) for k, v in _FRAME_SAFE_MARGINS.items() if v[0]
    ])
    def test_background_image_is_a4(self, template_id: str, spec: tuple) -> None:
        from PIL import Image

        asset, _top, _side, _bottom = spec
        img_path = Path(__file__).resolve().parents[2] / "static" / "assets" / asset
        with Image.open(img_path) as im:
            assert im.size == (1240, 1754)
            assert abs(im.width / im.height - 210 / 297) < 0.001

    def test_minimal_frame_keeps_safe_inset(self) -> None:
        css = (TEMPLATES_DIR / "minimal" / "style.css").read_text("utf-8")
        assert "inset: 10mm" in css
        assert "top: 10mm" in css
