"""AI Orchestrator 单元测试。"""
from __future__ import annotations

import json
from typing import Any

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from backend.config import LLMConfig
from backend.llm.base import LLMProvider
from backend.schemas.project import (
    FileInfoSchema,
    ProjectMetaSchema,
    PyStructureSchema,
)
from backend.schemas.student import StudentRead
from backend.services.ai_orchestrator import (
    STEP_FIELDS,
    AIOrchestrator,
    GenerationResult,
)


# =========================
# Scripted Mock Provider（v3 顺序响应）
# =========================
_READ_CODE_OK = json.dumps({
    "course_topic": "测试课",
    "main_objectives": ["理解 print 与 if"],
    "key_functions": [],
    "python_techniques": ["条件判断"],
}, ensure_ascii=False)

_KP_TWO = json.dumps(["print 使用", "if 分支"], ensure_ascii=False)


def _make_scripted_runnable(responses: list[str]) -> RunnableLambda:
    """按调用顺序返回响应；对话式编排的每一轮共用同一队列。"""
    state = {"responses": list(responses), "calls": []}

    async def _fn(messages: Any) -> AIMessage:
        state["calls"].append(messages)
        text = state["responses"].pop(0) if state["responses"] else "{}"
        return AIMessage(content=text)

    runnable = RunnableLambda(_fn)
    runnable._state = state  # type: ignore[attr-defined]
    return runnable


class _ScriptedProvider(LLMProvider):
    """按预设顺序返回每轮对话响应的 Provider。"""

    def __init__(self, responses: list[str] | None = None):
        cfg = LLMConfig(api_key="test", default_model="mock")
        super().__init__(cfg)
        self.responses = list(responses or [])
        self._models: list[RunnableLambda] = []
        self.name = "mock"

    def get_chat_model(self, temperature: float = 0.5) -> RunnableLambda:
        if not self._models:
            self._models.append(_make_scripted_runnable(self.responses))
        return self._models[0]

    def test_connection(self) -> tuple[bool, str]:
        return True, ""


def _make_project(course_title: str = "测试课") -> ProjectMetaSchema:
    return ProjectMetaSchema(
        folder="/tmp/proj",
        entry_file="main.py",
        project_type="pygame",
        course_title=course_title,
        all_files=[
            FileInfoSchema(
                path="main.py", name="main.py", is_python=True, size_bytes=100
            )
        ],
        py_files=[
            PyStructureSchema(
                path="main.py",
                imports=["pygame"],
                from_imports=[],
                function_names=["main"],
                class_names=["Bird"],
                decorators=[],
                top_comment="# Course: 测试课",
                course_title="测试课",
                line_count=10,
            )
        ],
        all_imports=["pygame"],
        total_lines=10,
        warnings=[],
    )


def _make_student(name: str = "小明") -> StudentRead:
    return StudentRead(
        id=1,
        name=name,
        age=10,
        gender="男",
        grade="三年级",
        base_level="入门",
        characteristics=["内向"],
        parent_contact=None,
        note=None,
        class_id=None,
        created_at="2026-06-29T00:00:00",
        updated_at="2026-06-29T00:00:00",
    )


# =========================
# 测试
# =========================
@pytest.mark.asyncio
class TestGenerateAll:
    async def test_success_all_steps(self) -> None:
        provider = _ScriptedProvider([
            _READ_CODE_OK,
            _KP_TWO,
            json.dumps({
                "content_items": [
                    {"kp": "print", "text": "x" * 70},
                    {"kp": "if", "text": "y" * 70},
                ],
                "ability_improvement": "逻辑思维提升",
            }, ensure_ascii=False),
            json.dumps({
                "homework": {"questions": [{"goal": "练习 if", "hint": "想想判断语句"}]},
                "vocabulary": {"word": "Branch"},
            }, ensure_ascii=False),
            "小明今天在实现 print 函数时，能跟随老师的节奏...",
        ])
        orch = AIOrchestrator(provider)
        result = await orch.generate_all(_make_project(), _make_student())
        assert isinstance(result, GenerationResult)
        assert len(result.knowledge_points) == 5  # 不足 5 条时补齐
        assert len(result.content_items) == 2
        assert result.ability_improvement == "逻辑思维提升"
        assert "小明" in result.evaluation
        assert result.errors == {}

    async def test_step1_failure_recorded(self) -> None:
        provider = _ScriptedProvider(["not json"])  # 读代码阶段解析失败
        orch = AIOrchestrator(provider)
        result = await orch.generate_all(_make_project(), _make_student())
        assert result.knowledge_points == []
        assert "code_analysis" in result.errors

    async def test_step_continues_after_step3_failure(self) -> None:
        """Step 3 失败不应阻止 Step 4 执行。"""
        provider = _ScriptedProvider([
            _READ_CODE_OK,
            json.dumps(["print 使用"], ensure_ascii=False),
            json.dumps({
                "content_items": [{"kp": "print", "text": "x" * 70}],
                "ability_improvement": "x",
            }, ensure_ascii=False),
            "not json",  # homework_vocab 解析失败
            "评价成功",
        ])
        orch = AIOrchestrator(provider)
        result = await orch.generate_all(_make_project(), _make_student())
        assert "评价成功" in result.evaluation
        assert "homework_vocab" in result.errors


@pytest.mark.asyncio
class TestRegenerateOne:
    async def test_knowledge_points(self) -> None:
        provider = _ScriptedProvider([
            _READ_CODE_OK,
            json.dumps(["新知识点1", "新知识点2"], ensure_ascii=False),
        ])
        orch = AIOrchestrator(provider)
        result = await orch.regenerate_one(
            "knowledge_points", _make_project(), _make_student()
        )
        assert result == ["新知识点1", "新知识点2", "for 循环强化重复执行思维", "函数定义培养分解能力", "调试代码提升排查技能"]

    async def test_evaluation(self) -> None:
        provider = _ScriptedProvider([
            _READ_CODE_OK,
            _KP_TWO,
            "新的评价内容，180字以上...",
        ])
        orch = AIOrchestrator(provider)
        result = await orch.regenerate_one(
            "evaluation", _make_project(), _make_student()
        )
        assert "评价内容" in result

    async def test_invalid_field_raises(self) -> None:
        provider = _ScriptedProvider([])
        orch = AIOrchestrator(provider)
        with pytest.raises(ValueError, match="未知字段"):
            await orch.regenerate_one(
                "invalid_field", _make_project(), _make_student()
            )


class TestStepFields:
    def test_step_fields_constant(self) -> None:
        assert STEP_FIELDS == [
            "knowledge_points",
            "content_summary",
            "homework_vocab",
            "evaluation",
        ]


class TestBuildCodeContent:
    def test_includes_entry_and_others(self, tmp_path) -> None:
        (tmp_path / "main.py").write_text("# 测试课\nprint('hi')\n", encoding="utf-8")
        provider = _ScriptedProvider([])
        orch = AIOrchestrator(provider)
        project = _make_project().model_copy(update={"folder": str(tmp_path)})
        content = orch._build_code_content(project)
        assert "测试课" in content
        assert "=== main.py（启动文件）===" in content
