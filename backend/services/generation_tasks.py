"""批量报告生成的进程内任务管理。

设计要点：
- 当前部署为单 worker（Docker CMD 直接起 uvicorn），任务状态保存在进程内存中即可。
- 通过 ContextVar 把"当前任务"注入到现有同步生成函数，无需搬动核心生成逻辑。
- 任务可被主动取消：设置 cancel_requested 标志，并由生成链路在关键节点检查。
"""
from __future__ import annotations

import asyncio
import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from backend.utils.logger import get_logger

log = get_logger(__name__)

# 最多保留最近多少个任务（避免长期运行内存泄漏）
MAX_RETAINED_TASKS = 50


class GenerationCancelled(Exception):
    """用户在生成过程中主动取消。"""


@dataclass
class GenerationTask:
    task_id: str
    status: str = "running"  # running / done / failed / cancelled
    phase: str = "starting"
    message: str = "准备中"
    percent: int = 0
    students_done: int = 0
    students_total: int = 0
    started_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    result: dict[str, Any] | None = None
    error: str | None = None
    cancel_requested: bool = False
    handle: asyncio.Task | None = field(default=None, repr=False)

    def snapshot(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "status": self.status,
            "phase": self.phase,
            "message": self.message,
            "percent": self.percent,
            "students_done": self.students_done,
            "students_total": self.students_total,
            "elapsed_seconds": round(time.time() - self.started_at, 1),
            "result": self.result,
            "error": self.error,
            "cancel_requested": self.cancel_requested,
        }


# task_id -> GenerationTask
_tasks: dict[str, GenerationTask] = {}

# 由后台任务 runner 设置，生成链路内部通过它读取当前任务并上报进度
current_task: ContextVar[GenerationTask | None] = ContextVar(
    "crg_generation_task", default=None
)


def create_task(*, students_total: int = 0) -> GenerationTask:
    task = GenerationTask(task_id=uuid.uuid4().hex, students_total=students_total)
    _tasks[task.task_id] = task
    _trim()
    return task


def get_task(task_id: str) -> GenerationTask | None:
    return _tasks.get(task_id)


def _trim() -> None:
    if len(_tasks) <= MAX_RETAINED_TASKS:
        return
    # 按开始时间淘汰最旧且已结束的任务
    finished = [t for t in _tasks.values() if t.status != "running"]
    finished.sort(key=lambda t: t.started_at)
    for t in finished[: len(_tasks) - MAX_RETAINED_TASKS]:
        _tasks.pop(t.task_id, None)


def update_task(
    task: GenerationTask | None,
    *,
    phase: str | None = None,
    message: str | None = None,
    percent: int | None = None,
    students_done: int | None = None,
    students_total: int | None = None,
) -> None:
    if task is None or task.status != "running":
        return
    if phase is not None:
        task.phase = phase
    if message is not None:
        task.message = message
    if percent is not None:
        # 进度单调不回退，避免前端进度条抖动
        task.percent = max(task.percent, min(100, int(percent)))
    if students_done is not None:
        task.students_done = students_done
    if students_total is not None:
        task.students_total = students_total
    task.updated_at = time.time()


def report_progress(
    phase: str,
    message: str,
    percent: int,
    *,
    students_done: int | None = None,
    students_total: int | None = None,
) -> None:
    """由生成链路调用：把阶段进度写到当前任务。非任务上下文时为空操作。"""
    update_task(
        current_task.get(),
        phase=phase,
        message=message,
        percent=percent,
        students_done=students_done,
        students_total=students_total,
    )


def check_cancelled(task: GenerationTask | None = None) -> None:
    """在关键节点检查取消请求；已取消则抛出 GenerationCancelled。"""
    target = task if task is not None else current_task.get()
    if target is not None and target.cancel_requested:
        raise GenerationCancelled()


def request_cancel(task_id: str) -> bool:
    task = _tasks.get(task_id)
    if task is None or task.status != "running":
        return False
    task.cancel_requested = True
    update_task(task, message="正在取消，请稍候…")
    # 立即中断当前 await（可能在 LLM 调用中），由 runner 收敛为 cancelled 状态
    if task.handle is not None:
        task.handle.cancel()
    return True


def finish_task(task: GenerationTask, result: dict[str, Any]) -> None:
    task.status = "cancelled" if task.cancel_requested else "done"
    task.percent = 100 if task.status == "done" else task.percent
    task.result = result
    task.phase = "done" if task.status == "done" else task.phase
    task.message = "生成完成" if task.status == "done" else "已取消"
    task.updated_at = time.time()
    task.handle = None


def fail_task(task: GenerationTask, error: str, *, cancelled: bool = False) -> None:
    task.status = "cancelled" if cancelled else "failed"
    task.error = None if cancelled else error
    task.message = "已取消" if cancelled else f"生成失败：{error[:200]}"
    task.updated_at = time.time()
    task.handle = None
