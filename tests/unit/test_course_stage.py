"""课程阶段推断单元测试。"""
from __future__ import annotations

from backend.services.course_stage import (
    infer_stage_from_folder,
    infer_stage_from_history,
    resolve_course_stage,
)


class TestInferFromFolder:
    def test_level_2_is_advanced(self) -> None:
        stage = infer_stage_from_folder(
            "/Users/kylo/WaliCode/python课程/常规课/Level 2_V2/4-8.奥特曼历险记"
        )
        assert stage.stage_key == "advanced"
        assert stage.stage_name == "进阶阶段"
        assert stage.level_label == "Level 2_V2"
        assert stage.lesson_range == "第 4-8 课"
        assert stage.is_advanced
        assert "入门阶段" in stage.forbidden_phrases
        line = stage.context_line()
        assert "进阶阶段" in line
        assert "严禁使用" in line

    def test_level_3_is_comprehensive(self) -> None:
        stage = infer_stage_from_folder("repo/常规课/Level 3/33-40.植物大战僵尸")
        assert stage.stage_key == "comprehensive"
        assert stage.lesson_range == "第 33-40 课"
        assert stage.is_advanced

    def test_level_1_is_basic(self) -> None:
        stage = infer_stage_from_folder("repo/常规课/Level 1/5.贪吃蛇")
        assert stage.stage_key == "basic"
        assert stage.lesson_range == "第 5 课"
        assert not stage.is_advanced
        assert stage.forbidden_phrases == []

    def test_level_0_is_beginner(self) -> None:
        stage = infer_stage_from_folder("repo/常规课/Level 0/28-30.抓娃娃")
        assert stage.stage_key == "beginner"

    def test_topic_without_level(self) -> None:
        stage = infer_stage_from_folder("repo/面向对象/3.继承与多态")
        assert stage.stage_key == "comprehensive"

    def test_no_level_returns_unknown(self) -> None:
        stage = infer_stage_from_folder("repo/某课程/1.第一节")
        assert stage.stage_key == "unknown"
        assert stage.source == "fallback"

    def test_empty_folder(self) -> None:
        assert infer_stage_from_folder("").stage_key == "unknown"


class TestInferFromHistory:
    def test_many_lessons_is_advanced(self) -> None:
        assert infer_stage_from_history(23).stage_key == "comprehensive"
        assert infer_stage_from_history(10).stage_key == "advanced"

    def test_few_lessons_is_beginner(self) -> None:
        assert infer_stage_from_history(2).stage_key == "beginner"

    def test_zero_is_unknown(self) -> None:
        assert infer_stage_from_history(0).stage_key == "unknown"


class TestResolveStage:
    def test_override_wins(self) -> None:
        stage = resolve_course_stage(
            folder="repo/常规课/Level 0/1.起步",
            history_count=1,
            override="advanced",
        )
        assert stage.stage_key == "advanced"
        assert stage.source == "override"

    def test_auto_uses_folder(self) -> None:
        stage = resolve_course_stage(
            folder="repo/常规课/Level 2_V2/4-8.奥特曼历险记",
            history_count=23,
            override="auto",
        )
        assert stage.stage_key == "advanced"
        assert stage.source == "folder"

    def test_auto_falls_back_to_history(self) -> None:
        stage = resolve_course_stage(folder="", history_count=20, override="")
        assert stage.stage_key == "comprehensive"
        assert stage.source == "history"

    def test_unknown_override_ignored(self) -> None:
        stage = resolve_course_stage(folder="repo/常规课/Level 1/5.贪吃蛇", override="bogus")
        assert stage.stage_key == "basic"
