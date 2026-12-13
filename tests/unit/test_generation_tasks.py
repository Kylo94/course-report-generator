"""后台生成任务管理器单元测试。"""
from __future__ import annotations

import pytest

from backend.services import generation_tasks as gt
from backend.services.generation_tasks import (
    GenerationCancelled,
    check_cancelled,
    create_task,
    current_task,
    fail_task,
    finish_task,
    get_task,
    report_progress,
    request_cancel,
)


@pytest.fixture(autouse=True)
def _clean_registry():
    # 每个用例前后清空任务注册表，避免互相干扰
    gt._tasks.clear()
    yield
    gt._tasks.clear()


def test_create_and_get_task():
    task = create_task(students_total=5)
    assert get_task(task.task_id) is task
    snap = task.snapshot()
    assert snap["students_total"] == 5
    assert snap["status"] == "running"
    assert snap["percent"] == 0
    assert get_task("not-exist") is None


def test_progress_is_monotonic():
    task = create_task()
    token = current_task.set(task)
    try:
        report_progress("scan", "扫描中", 30)
        assert task.percent == 30
        # 更低的百分比不应回退
        report_progress("scan", "扫描中", 10)
        assert task.percent == 30
        # 超过 100 被夹紧
        report_progress("done", "完成", 108)
        assert task.percent == 100
    finally:
        current_task.reset(token)


def test_report_progress_uses_context_var():
    task = create_task()
    token = current_task.set(task)
    try:
        report_progress("evaluation", "评价中", 55, students_done=3)
        assert task.message == "评价中"
        assert task.students_done == 3
        assert task.phase == "evaluation"
    finally:
        current_task.reset(token)

    # 离开任务上下文后，上报是空操作
    report_progress("x", "x", 99)
    assert task.percent == 55


def test_check_cancelled():
    task = create_task()
    token = current_task.set(task)
    try:
        check_cancelled()  # 未取消，不抛异常
        request_cancel(task.task_id)
        assert task.cancel_requested is True
        with pytest.raises(GenerationCancelled):
            check_cancelled()
    finally:
        current_task.reset(token)


def test_request_cancel_returns_false_for_finished():
    task = create_task()
    finish_task(task, {"success": 1})
    assert task.status == "done"
    assert request_cancel(task.task_id) is False


def test_finish_task_success_and_cancelled():
    task = create_task()
    finish_task(task, {"success": 2})
    assert task.status == "done"
    assert task.percent == 100
    assert task.message == "生成完成"
    assert task.result == {"success": 2}

    task2 = create_task()
    request_cancel(task2.task_id)
    fail_task(task2, "已取消", cancelled=True)
    assert task2.status == "cancelled"
    assert task2.error is None


def test_fail_task_records_error():
    task = create_task()
    fail_task(task, "LLM 超时")
    assert task.status == "failed"
    assert task.error == "LLM 超时"
    assert "LLM 超时" in task.message
