"""批量生成进度上报 / 取消 / 单学生重试的单元测试。"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from backend.config import LLMConfig
from backend.llm.base import LLMProvider
from backend.schemas.project import FileInfoSchema, ProjectMetaSchema, PyStructureSchema
from backend.schemas.student import StudentRead
from backend.services.ai_conversation import AIConversation
from backend.services.ai_orchestrator import AIOrchestrator


class _MockProvider(LLMProvider):
    """每次调用返回一段固定评价文本。"""

    def __init__(self, response: str):
        cfg = LLMConfig(api_key="test", default_model="mock")
        super().__init__(cfg)
        self.response = response
        self.name = "mock"

    def get_chat_model(self, temperature: float = 0.5) -> RunnableLambda:
        async def _fn(messages: Any) -> AIMessage:
            return AIMessage(content=self.response)
        return RunnableLambda(_fn)

    def test_connection(self) -> tuple[bool, str]:
        return True, ""


def _project() -> ProjectMetaSchema:
    return ProjectMetaSchema(
        folder="/tmp/proj",
        entry_file="main.py",
        project_type="pygame",
        course_title="测试课",
        all_files=[FileInfoSchema(path="main.py", name="main.py", is_python=True, size_bytes=50)],
        py_files=[
            PyStructureSchema(
                path="main.py", language="python", imports=[], from_imports=[],
                function_names=["move"], class_names=[], decorators=[],
                top_comment="", course_title="测试课", line_count=5, has_main_function=True,
            )
        ],
        all_imports=[], total_lines=5, warnings=[],
    )


def _student(sid: int, name: str) -> StudentRead:
    return StudentRead(
        id=sid, name=name, gender="男", grade="", base_level="入门",
        characteristics=[],         parent_contact="", note="", class_id=1,
        created_at=datetime.now(), updated_at=datetime.now(),
    )


@pytest.mark.asyncio
async def test_generate_evaluations_reports_progress_per_student():
    orch = AIOrchestrator(provider=_MockProvider("这是一段评价文本。"))
    # 模拟 generate_shared 已建立的共享会话（评价子会话从它复制记忆）
    orch._shared_conv = AIConversation(orch.provider)
    students = [_student(1, "甲"), _student(2, "乙"), _student(3, "丙")]
    shared = {
        "knowledge_points": ["print"],
        "content_items": [{"kp": "print", "text": "打印输出"}],
    }
    calls: list[tuple[int, int]] = []

    results = await orch.generate_evaluations(
        _project(), students, shared,
        progress_cb=lambda done, total: calls.append((done, total)),
    )

    assert len(results) == 3
    assert all(isinstance(r, str) and r for r in results)
    # 每个学生完成都应上报一次，done 递增到 total
    assert len(calls) == 3
    assert [c[0] for c in calls] == [1, 2, 3]
    assert all(c[1] == 3 for c in calls)


@pytest.mark.asyncio
async def test_generate_evaluations_cancel_stops_remaining():
    orch = AIOrchestrator(provider=_MockProvider("评价文本。"))
    orch._shared_conv = AIConversation(orch.provider)
    students = [_student(1, "甲"), _student(2, "乙"), _student(3, "丙")]
    shared = {"knowledge_points": ["print"], "content_items": []}
    calls: list[tuple[int, int]] = []

    # 第一个学生开始后即视为取消，剩余学生应被跳过
    results = await orch.generate_evaluations(
        _project(), students, shared,
        progress_cb=lambda done, total: calls.append((done, total)),
        cancel_cb=lambda: True,
    )

    assert len(results) == 3
    # 取消后所有结果都是异常（被 gather 捕获）
    assert all(isinstance(r, Exception) for r in results)
    assert len(calls) == 3


@pytest.mark.asyncio
async def test_retry_evaluation_returns_text():
    orch = AIOrchestrator(provider=_MockProvider("重试后的评价文本。"))
    shared = {
        "knowledge_points": ["print"],
        "content_items": [{"kp": "print", "text": "打印"}],
        "course_topic": "测试课",
    }
    text = await orch.retry_evaluation(_student(9, "小九"), shared, project=_project())
    assert "重试后的评价文本" in text


@pytest.mark.asyncio
async def test_retry_evaluation_no_code():
    orch = AIOrchestrator(provider=_MockProvider("纯图文评价文本。"))
    shared = {"knowledge_points": [], "content_items": [], "course_topic": "机器人课"}
    text = await orch.retry_evaluation(
        _student(9, "小九"), shared,
        project=None,
        course_description="搭建机器人",
        course_stage=None,
    )
    assert "纯图文评价文本" in text
