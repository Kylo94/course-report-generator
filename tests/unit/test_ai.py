"""AI 组件单元测试（使用 Mock LLM 避免真实 API 调用）。"""
from __future__ import annotations

import json
from typing import Any

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from backend.config import LLMConfig
from backend.llm.base import LLMProvider, LLMProviderError, get_provider
from backend.llm.providers.openai_compat import OpenAICompatProvider
from backend.services.ai_chains import _extract_json
from backend.services.ai_conversation import AIConversation


# =========================
# Mock Provider（v3 对话式流程）
# =========================
_READ_CODE_OK = json.dumps({
    "course_topic": "测试课",
    "main_objectives": ["理解条件判断"],
    "key_functions": [],
    "python_techniques": ["条件判断"],
}, ensure_ascii=False)


def _make_mock_runnable(responses: list[str]) -> RunnableLambda:
    """按调用顺序返回预设响应；AIConversation 使用 ainvoke 传入消息历史。"""
    state = {"responses": list(responses), "calls": []}

    async def _fn(messages: Any) -> AIMessage:
        state["calls"].append(messages)
        text = state["responses"].pop(0) if state["responses"] else "{}"
        return AIMessage(content=text)

    runnable = RunnableLambda(_fn)
    runnable._state = state  # type: ignore[attr-defined]
    return runnable


class MockProvider(LLMProvider):
    """测试用 Provider，按预设顺序返回每轮对话响应。"""

    def __init__(self, responses: list[str] | None = None):
        cfg = LLMConfig(api_key="test-fake-key", default_model="mock-model")
        super().__init__(cfg)
        self.responses = list(responses or [])
        self.created_models: list[RunnableLambda] = []

    def get_chat_model(self, temperature: float = 0.5) -> RunnableLambda:
        # 对话流程每一步都会重新取 model，必须共享同一个响应队列
        if not self.created_models:
            self.created_models.append(_make_mock_runnable(self.responses))
        return self.created_models[0]

    def test_connection(self) -> tuple[bool, str]:
        return True, ""


# =========================
# _extract_json 测试
# =========================
class TestExtractJson:
    def test_plain_list(self) -> None:
        assert _extract_json('["a", "b"]') == ["a", "b"]

    def test_plain_dict(self) -> None:
        assert _extract_json('{"a": 1}') == {"a": 1}

    def test_markdown_wrapped(self) -> None:
        text = '```json\n["a", "b"]\n```'
        assert _extract_json(text) == ["a", "b"]

    def test_with_surrounding_text(self) -> None:
        text = '好的，结果如下：\n["a", "b"]\n希望对你有帮助'
        assert _extract_json(text) == ["a", "b"]

    def test_nested_dict(self) -> None:
        text = '{"homework": {"goal": "test", "hints": ["a", "b"]}}'
        result = _extract_json(text)
        assert result["homework"]["goal"] == "test"
        assert result["homework"]["hints"] == ["a", "b"]

    def test_invalid_raises(self) -> None:
        with pytest.raises(ValueError, match="无法从 LLM 响应解析 JSON"):
            _extract_json("not json at all")

    def test_empty_raises(self) -> None:
        with pytest.raises(ValueError):
            _extract_json("")


# =========================
# get_provider 工厂测试
# =========================
class TestGetProvider:
    def test_deepseek(self) -> None:
        cfg = LLMConfig(provider="deepseek", api_key="test")
        p = get_provider(cfg)
        assert isinstance(p, OpenAICompatProvider) or p.name == "deepseek"

    def test_deepseek_thinking_disabled_by_default(self) -> None:
        p = get_provider(LLMConfig(provider="deepseek", api_key="test"))
        assert p.get_chat_model().extra_body == {"thinking": {"type": "disabled"}}

    def test_deepseek_thinking_can_be_enabled(self) -> None:
        p = get_provider(LLMConfig(provider="deepseek", api_key="test", thinking_enabled=True))
        assert p.get_chat_model().extra_body == {"thinking": {"type": "enabled"}}

    def test_minimax(self) -> None:
        cfg = LLMConfig(provider="minimax", api_key="test")
        p = get_provider(cfg)
        assert p.name == "minimax"

    def test_qwen(self) -> None:
        cfg = LLMConfig(provider="qwen", api_key="test")
        p = get_provider(cfg)
        assert p.name == "qwen"

    def test_glm(self) -> None:
        cfg = LLMConfig(provider="glm", api_key="test")
        p = get_provider(cfg)
        assert p.name == "glm"

    def test_openai(self) -> None:
        cfg = LLMConfig(provider="openai", api_key="test")
        p = get_provider(cfg)
        assert p.name == "openai"

    def test_unknown_raises(self) -> None:
        cfg = LLMConfig(provider="unknown_xyz")
        with pytest.raises(LLMProviderError, match="不支持"):
            get_provider(cfg)

    def test_provider_name_case_insensitive(self) -> None:
        cfg = LLMConfig(provider="DeepSeek", api_key="test")
        p = get_provider(cfg)
        assert p.name == "deepseek"


# =========================
# v3 对话链测试（带 mock）
# =========================
class TestAIConversation:
    def test_exposes_v3_steps(self) -> None:
        conv = AIConversation(MockProvider([]))
        for name in (
            "step_read_code",
            "step_knowledge_points",
            "step_content_summary",
            "step_homework_vocab",
            "step_evaluation",
            "step_code_excerpt",
        ):
            assert callable(getattr(conv, name))

    async def test_kp_chain_parses_list(self) -> None:
        kp = ["print 使用", "if 分支", "for 循环", "函数定义", "调试排查"]
        provider = MockProvider([_READ_CODE_OK, json.dumps(kp, ensure_ascii=False)])
        conv = AIConversation(provider)
        await conv.step_read_code("print('hi')", "", "test", "cli")
        result = await conv.step_knowledge_points("test", "cli", "")
        assert result == kp

    async def test_content_summary_chain_parses_dict(self) -> None:
        provider = MockProvider([
            _READ_CODE_OK,
            json.dumps({
                "content_items": [
                    {"kp": "print", "text": "test1"},
                    {"kp": "if", "text": "test2"},
                ],
                "ability_improvement": "逻辑思维提升",
            }, ensure_ascii=False),
        ])
        conv = AIConversation(provider)
        await conv.step_read_code("x = 1", "", "test", "cli")
        items, ability = await conv.step_content_summary(["print", "if"], "", "cli")
        assert len(items) == 2
        assert ability == "逻辑思维提升"

    async def test_homework_chain_parses_dict(self) -> None:
        provider = MockProvider([
            _READ_CODE_OK,
            json.dumps({
                "homework": {
                    "questions": [{"goal": "练习 if", "hint": "想想判断语句"}]
                },
                "vocabulary": {
                    "word": "Branch",
                    "phonetic": "/bræntʃ/",
                    "meaning": "分支",
                    "example": "if branch:",
                },
            }, ensure_ascii=False),
        ])
        conv = AIConversation(provider)
        await conv.step_read_code("if x > 5:", "", "test", "cli")
        hw, vocab = await conv.step_homework_vocab(["if"], "入门", "", "cli")
        assert hw["goal"] == "练习 if"
        assert hw["hint"] == "想想判断语句"
        assert vocab["word"] == "Branch"

    async def test_evaluation_chain_returns_text(self) -> None:
        provider = MockProvider([_READ_CODE_OK, "小明今天学习很认真，完成了所有练习。"])
        conv = AIConversation(provider)
        await conv.step_read_code("if x > 5:", "", "if 语句", "cli")
        result = await conv.step_evaluation(
            student_name="小明",
            student_age="10",
            student_gender="男",
            student_level="入门",
            student_characteristics="内向",
            knowledge_points=["if", "else"],
            teacher_observation="（无）",
            entry_comment="",
        )
        assert isinstance(result, str)

    async def test_evaluation_length_guard_retries_to_target(self) -> None:
        # 直接测字数保证：短文本→重试得到达标文本（180-200）
        long_eval = "小明同学本节课围绕条件判断展开学习，" + "课堂练习完成得很扎实，" * 14 + "继续保持这样的探究劲头。"
        assert 180 <= len(long_eval) <= 200  # 测试夹具本身须达标
        conv = AIConversation(MockProvider(["很短。", long_eval]))
        result = await conv._call_evaluation_guarded("写评价")
        assert 180 <= len(result) <= 200
        assert "小明" in result

    async def test_evaluation_length_guard_truncates_oversized(self) -> None:
        # 连续返回超长文本（3 次均不达标），验证兜底截断到 <=200
        oversized = "很棒，" * 200
        conv = AIConversation(MockProvider([oversized, oversized, oversized]))
        result = await conv._call_evaluation_guarded("写评价")
        assert len(result) <= 200


# =========================
# Prompt 模板测试
# =========================
class TestPrompts:
    def test_knowledge_points_has_placeholders(self) -> None:
        from backend.llm.prompts import KNOWLEDGE_POINTS_PROMPT
        assert "{analysis_text}" in KNOWLEDGE_POINTS_PROMPT
        assert "{entry_comment}" in KNOWLEDGE_POINTS_PROMPT
        assert "{course_topic}" in KNOWLEDGE_POINTS_PROMPT
        assert "{project_type}" in KNOWLEDGE_POINTS_PROMPT

    def test_content_summary_has_placeholders(self) -> None:
        from backend.llm.prompts import CONTENT_SUMMARY_PROMPT
        assert "{analysis_text}" in CONTENT_SUMMARY_PROMPT
        assert "{knowledge_points}" in CONTENT_SUMMARY_PROMPT
        assert "ability_improvement" in CONTENT_SUMMARY_PROMPT

    def test_homework_has_placeholders(self) -> None:
        from backend.llm.prompts import HOMEWORK_VOCAB_PROMPT
        assert "{student_level}" in HOMEWORK_VOCAB_PROMPT
        assert "{homework_guidance}" in HOMEWORK_VOCAB_PROMPT

    def test_evaluation_has_placeholders(self) -> None:
        from backend.llm.prompts import EVALUATION_PROMPT
        assert "{student_name}" in EVALUATION_PROMPT
        assert "{student_gender}" in EVALUATION_PROMPT
        assert "{analysis_text}" in EVALUATION_PROMPT
        assert "{course_topic}" in EVALUATION_PROMPT

    def test_prompts_renderable(self) -> None:
        """所有 prompt 应能用 sample 输入正常渲染（不抛错）。"""
        from backend.llm.prompts import (
            CONTENT_SUMMARY_PROMPT,
            EVALUATION_PROMPT,
            HOMEWORK_VOCAB_PROMPT,
            KNOWLEDGE_POINTS_PROMPT,
        )
        KNOWLEDGE_POINTS_PROMPT.format(
            analysis_text="key_functions: []",
            entry_comment="",
            course_topic="test",
            project_type="cli",
        )
        CONTENT_SUMMARY_PROMPT.format(
            analysis_text="key_functions: []",
            entry_comment="",
            knowledge_points="a, b",
            project_type="cli",
        )
        HOMEWORK_VOCAB_PROMPT.format(
            analysis_text="key_functions: []",
            entry_comment="",
            homework_guidance="",
            knowledge_points="a",
            project_type="cli",
            student_level="入门",
        )
        EVALUATION_PROMPT.format(
            student_name="x",
            student_age=10,
            student_gender="男",
            student_level="入门",
            student_characteristics="",
            course_topic="test",
            entry_comment="",
            knowledge_points="a, b",
            analysis_text="key_functions: []",
            teacher_observation="",
        )


# =========================
# 真实 Provider 类测试（不实际调用）
# =========================
class TestProviderClasses:
    def test_deepseek_test_no_api_key(self) -> None:
        from backend.llm.providers.deepseek import DeepSeekProvider
        cfg = LLMConfig(api_key="")
        p = DeepSeekProvider(cfg)
        ok, msg = p.test_connection()
        assert ok is False
        assert "API Key" in msg

    def test_openai_compat_test_no_api_key(self) -> None:
        cfg = LLMConfig(api_key="")
        p = OpenAICompatProvider(cfg, name="test", base_url="http://x")
        ok, msg = p.test_connection()
        assert ok is False

    def test_minimax_default_url(self) -> None:
        cfg = LLMConfig(provider="minimax", api_key="test")
        p = get_provider(cfg)
        assert "minimax" in p._base_url.lower()
