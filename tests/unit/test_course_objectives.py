"""课程目标 AI 生成单元测试。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.services.course_objectives import (
    build_comment_block,
    generate_course_objectives,
)
from backend.services.git_lesson import CommitInfo, LessonDiff


def _make_diff() -> LessonDiff:
    return LessonDiff(
        repo_root="/repo",
        branch="周日15点",
        folder="/repo/lesson",
        relative_path="lesson",
        last_commit=CommitInfo("a" * 40, "幽灵射击 1", "2026-12-09", "teacher"),
        previous_commit=CommitInfo("b" * 40, "消灭海盗 3", "2026-12-08", "teacher"),
        diff_text="[新增文件] lesson/app.py\n+ def move():\n+     print('move')",
    )


class FakeLLM:
    def __init__(self, content: str):
        self.content = content
        self.messages = None

    async def ainvoke(self, messages):
        self.messages = messages
        return SimpleNamespace(content=self.content)


class FakeProvider:
    def __init__(self, content: str):
        self.llm = FakeLLM(content)

    def get_chat_model(self, temperature: float = 0.5):
        self.temperature = temperature
        return self.llm


class TestGenerateCourseObjectives:
    async def test_parses_json_and_builds_comment(self) -> None:
        content = """```json
{"course_title": "幽灵射击", "objectives": ["用方向键控制角色移动", "用循环持续更新画面"]}
```"""
        provider = FakeProvider(content)

        result = await generate_course_objectives(_make_diff(), provider)

        assert result["course_title"] == "幽灵射击"
        assert result["objectives"] == ["用方向键控制角色移动", "用循环持续更新画面"]
        assert "# Course: 幽灵射击" in result["comment_block"]
        assert "# 1. 用方向键控制角色移动" in result["comment_block"]
        assert "diff_text" not in str(result["comment_block"])
        assert provider.llm.messages is not None

    async def test_cleans_and_caps_objectives(self) -> None:
        raw = {
            "course_title": "",
            "objectives": [f"- 目标{i}" for i in range(8)] + [123, ""],
        }
        provider = FakeProvider(str(raw).replace("'", '"'))

        result = await generate_course_objectives(_make_diff(), provider)

        assert len(result["objectives"]) == 5
        assert result["objectives"][0] == "目标0"
        assert result["course_title"] == "幽灵射击 1"

    async def test_rejects_empty_objectives(self) -> None:
        provider = FakeProvider('{"course_title": "测试", "objectives": []}')
        with pytest.raises(ValueError, match="没有生成有效"):
            await generate_course_objectives(_make_diff(), provider)


def test_build_comment_block() -> None:
    block = build_comment_block("测试课", ["目标一", "目标二"])
    assert block.splitlines() == [
        "# Course: 测试课",
        "# 目标：",
        "# 1. 目标一",
        "# 2. 目标二",
    ]
