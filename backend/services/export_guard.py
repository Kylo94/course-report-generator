"""导出前审查（P4）。

规则（对应改版文档 7.3 / 5.2）：
- 单次课程报告导出前，作品图①与过程图②都必须存在；
  每学生手动上传的图优先，课程默认图兜底。
- 上课日期必须登记（导出时由调用方写回 batch 后传入）。
- 阶段性报告（P5）不含图片，调用方可传 require_images=False 豁免。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ExportIssue:
    """一条审查问题。"""

    student_id: int | None
    student_name: str
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "student_id": self.student_id,
            "student_name": self.student_name,
            "code": self.code,
            "message": self.message,
        }


@dataclass
class ExportCheckResult:
    """审查结果。"""

    ok: bool
    issues: list[ExportIssue] = field(default_factory=list)
    checked_students: list[int] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "issues": [i.to_dict() for i in self.issues],
            "checked_students": self.checked_students,
        }


def _load_map(value: Any) -> dict[str, Any]:
    """把 JSON 字符串字段解析为 dict。"""
    if isinstance(value, dict):
        return value
    if not value or not isinstance(value, str):
        return {}
    try:
        parsed = json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _first(*values: Any) -> str | None:
    """返回第一个非空字符串值。"""
    for value in values:
        if isinstance(value, str) and value.strip():
            return value
        if isinstance(value, str) and value:
            return value
    return None


def resolve_student_images(
    batch: Any,
    student_id: int,
    *,
    showcase_photo: str | None = None,
) -> tuple[str | None, str | None]:
    """解析某学生最终使用的（作品图①, 过程图②）。

    优先级：
    - 作品图①：student_works_images[sid] → showcase_photo（PR3 学生展示图）
      → batch.works_image（课程库默认图）
    - 过程图②：student_process_images[sid] → batch.process_image（课程库默认图）
    """
    works_map = _load_map(getattr(batch, "student_works_images", None))
    process_map = _load_map(getattr(batch, "student_process_images", None))
    works = _first(
        works_map.get(str(student_id)),
        showcase_photo,
        getattr(batch, "works_image", None),
    )
    process = _first(
        process_map.get(str(student_id)),
        getattr(batch, "process_image", None),
    )
    return works, process


def check_export(
    batch: Any,
    student_ids: list[int],
    *,
    require_images: bool = True,
    require_date: bool = True,
    course_date: str | None = None,
    student_names: dict[int, str] | None = None,
) -> ExportCheckResult:
    """执行一次导出前审查。

    Args:
        batch: BatchReport ORM 对象（或具备同名字段的兼容对象）。
        student_ids: 本次要导出的学生 ID 列表。
        require_images: 是否要求作品图① / 过程图②（阶段报告可关闭）。
        require_date: 是否要求上课日期。
        course_date: 导出时填写的日期；传入时优先于 batch.course_date。
        student_names: 可选的学生姓名映射，用于生成可读的提示。
    """
    issues: list[ExportIssue] = []
    names = student_names or {}

    # 日期登记：从 evaluations 里补充姓名，便于统一提示
    evaluations = _load_map(getattr(batch, "evaluations", None))
    for sid_str, value in evaluations.items():
        if isinstance(value, dict) and value.get("name"):
            try:
                names.setdefault(int(sid_str), str(value["name"]))
            except (TypeError, ValueError):
                pass

    effective_date = course_date if course_date is not None else getattr(batch, "course_date", "")
    if require_date and not (effective_date or "").strip():
        issues.append(
            ExportIssue(
                student_id=None,
                student_name="",
                code="missing_date",
                message="未登记上课日期，请先在导出设置中填写上课日期",
            )
        )

    if require_images:
        for sid in student_ids:
            works, process = resolve_student_images(batch, sid)
            name = names.get(sid, "")
            label = f"{name}（ID {sid}）" if name else f"ID {sid}"
            if not works:
                issues.append(
                    ExportIssue(
                        student_id=sid,
                        student_name=name,
                        code="missing_works_image",
                        message=f"{label} 缺少作品图①，请先添加或设置课程默认图",
                    )
                )
            if not process:
                issues.append(
                    ExportIssue(
                        student_id=sid,
                        student_name=name,
                        code="missing_process_image",
                        message=f"{label} 缺少过程图②，请先添加或设置课程默认图",
                    )
                )

    return ExportCheckResult(
        ok=not issues,
        issues=issues,
        checked_students=list(student_ids),
    )
