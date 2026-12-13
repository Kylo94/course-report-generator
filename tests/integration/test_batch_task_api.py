"""后台批量生成任务生命周期集成测试。

不依赖真实 LLM：mock 掉核心生成函数，验证 ContextVar 进度传播、
任务状态收敛（done / cancelled / failed）以及 API 端点行为。
"""
from __future__ import annotations

import asyncio

import pytest

from backend.schemas.batch import BatchGenerateRequest, BatchGenerateResponse, BatchStudentResult
from backend.services import generation_tasks as gt

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _clean_tasks():
    gt._tasks.clear()
    yield
    gt._tasks.clear()


async def test_run_batch_task_reports_phases_and_finishes(monkeypatch):
    from backend.api import reports as reports_api

    async def fake_generate(body, session):
        # 模拟生成链路通过 ContextVar 上报进度
        reports_api.report_progress("scan", "扫描中", 12)
        reports_api.report_progress("evaluation", "评价中", 60, students_done=2)
        reports_api.report_progress("saving", "保存中", 90)
        return BatchGenerateResponse(
            batch_id=7, class_name="测试班", total=2, success=2, failed=0,
            results=[
                BatchStudentResult(student_id=1, student_name="甲", evaluation="很好"),
                BatchStudentResult(student_id=2, student_name="乙", evaluation="不错"),
            ],
        )

    monkeypatch.setattr(reports_api, "batch_generate_reports", fake_generate)

    task = gt.create_task(students_total=2)
    await reports_api._run_batch_task(task, BatchGenerateRequest(class_id=1))

    assert task.status == "done"
    assert task.percent == 100
    assert task.result["batch_id"] == 7
    assert task.result["success"] == 2
    assert len(task.result["results"]) == 2
    # 阶段进度按上报顺序收敛到最大
    assert task.phase == "saving" or task.phase == "done"


async def test_run_batch_task_failure_marks_failed(monkeypatch):
    from backend.api import reports as reports_api

    async def failing_generate(body, session):
        raise RuntimeError("模拟失败")

    monkeypatch.setattr(reports_api, "batch_generate_reports", failing_generate)

    task = gt.create_task(students_total=1)
    await reports_api._run_batch_task(task, BatchGenerateRequest(class_id=1))

    assert task.status == "failed"
    assert "模拟失败" in task.error


async def test_cancel_mid_run_marks_cancelled(monkeypatch):
    from backend.api import reports as reports_api

    started = asyncio.Event()

    async def slow_generate(body, session):
        started.set()
        # 等进度检查点抛取消（由 request_cancel 触发的 handle.cancel 会中断此 await）
        await asyncio.sleep(30)

    monkeypatch.setattr(reports_api, "batch_generate_reports", slow_generate)

    task = gt.create_task(students_total=1)
    handle = asyncio.create_task(reports_api._run_batch_task(task, BatchGenerateRequest(class_id=1)))
    task.handle = handle
    await asyncio.wait_for(started.wait(), timeout=3)
    await asyncio.sleep(0)  # 让 runner 进入 sleep

    assert gt.request_cancel(task.task_id) is True
    await asyncio.wait_for(handle, timeout=3)

    assert task.status == "cancelled"
