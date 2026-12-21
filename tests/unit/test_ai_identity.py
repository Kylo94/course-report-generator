"""AI 身份设定：模板课程类型 → 提示词开头身份注入。"""
from __future__ import annotations

from langchain_core.messages import AIMessage

from backend.services.ai_conversation import AIConversation
from backend.services.template_generation import get_ai_identity
from tests.unit.test_ai import MockProvider


class TestGetAiIdentity:
    def test_explicit_identity_from_template(self) -> None:
        assert get_ai_identity("python") == "少儿 Python 编程老师"
        assert get_ai_identity("robot") == "少儿单片机创客课程老师"

    def test_unknown_template_auto_derive(self) -> None:
        ident = get_ai_identity("瓦力足迹")
        assert ident and "老师" in ident

    def test_none_template(self) -> None:
        assert get_ai_identity(None) == ""


class TestIdentityInjection:
    def test_identity_injected_only_in_first_round(self) -> None:
        provider = MockProvider(["ok1", "ok2"])
        conv = AIConversation(provider, identity="少儿 Python 编程老师")
        # 直接驱动两轮 _call
        import asyncio

        asyncio.run(conv._call("第一步", 0.3))
        asyncio.run(conv._call("第二步", 0.3))
        calls = provider.created_models[0]._state["calls"]  # type: ignore[attr-defined]
        first_prompt = calls[0][0].content
        # 每轮 messages 是累积的：第2轮新增的是倒数第2条（HumanMessage）
        second_new = calls[1][-2].content
        assert "身份设定" in first_prompt
        assert "少儿 Python 编程老师" in first_prompt
        assert "第一步" in first_prompt
        assert "身份设定" not in second_new
        assert second_new == "第二步"

    def test_no_identity_when_empty(self) -> None:
        provider = MockProvider(["ok"])
        conv = AIConversation(provider, identity="")
        import asyncio

        asyncio.run(conv._call("仅此一轮", 0.3))
        calls = provider.created_models[0]._state["calls"]  # type: ignore[attr-defined]
        assert calls[0][0].content == "仅此一轮"

    def test_copy_from_preserves_identity(self) -> None:
        provider = MockProvider(["ok"])
        src = AIConversation(provider, identity="少儿 C++ 编程老师")
        import asyncio

        asyncio.run(src._call("首轮", 0.3))
        dst = AIConversation(provider)
        dst.copy_from(src)
        assert dst.identity == "少儿 C++ 编程老师"
        assert dst._identity_injected is True
        # 复制后继续对话不再重复注入（检查新增的那条 HumanMessage）
        asyncio.run(dst._call("续轮", 0.3))
        calls = provider.created_models[0]._state["calls"]  # type: ignore[attr-defined]
        assert calls[-1][-2].content == "续轮"
