"""
课程阶段推断。

问题背景：学生档案里的 base_level（入学基础）是 Static 字段，创建后从不随
课程推进更新，导致学到 Level 2/3 的学生，评价里仍出现"为入门打下很好的基础"
这类过时话术。

本模块从「课程目录路径」这一最可靠的信号推断当前课程阶段：
    .../常规课/Level 2_V2/4-8.奥特曼历险记
          -> 进阶阶段（Level 2_V2，单元第 4-8 课）

设计原则：
- 纯函数、无 IO，方便单测；
- 推断结果既给"阶段描述"（注入 prompt），也给"禁止话术"和"写作导向"，
  让 LLM 在进阶/高级阶段不再写入门套话；
- 无法从目录判断时（如纯图文课程）返回 unknown，调用方可用历史报告数兜底。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


# Level -> (阶段键, 中文阶段名, 写作导向)
_LEVEL_STAGES: dict[int, tuple[str, str, str]] = {
    0: ("beginner", "启蒙阶段", "以兴趣和简单操作为主，可强调这是编程入门的起步"),
    1: ("basic", "基础阶段", "强调基础概念的巩固与熟练，属于打基础的关键期"),
    2: ("advanced", "进阶阶段", "强调在已有基础上的综合运用与提升，不要再说入门或刚打基础"),
    3: ("comprehensive", "综合应用阶段", "强调综合项目、复杂逻辑与独立解决问题的能力，属于课程后期"),
}

# 进阶及以上阶段禁止出现的"入门期"话术
_ADVANCED_FORBIDDEN = [
    "入门阶段", "刚入门", "打下基础", "为入门", "打基础", "初步接触",
    "刚刚开始", "起步阶段", "入门水平", "基础阶段",
]

# 无 Level 的面向对象专题，视为综合应用阶段
_TOPIC_STAGE_HINTS = ("面向对象",)

_LEVEL_RE = re.compile(r"Level\s*0*(\d+)", re.I)
_LESSON_RANGE_RE = re.compile(r"(\d+)\s*[-–—~]\s*(\d+)\s*[.、]?")
_LESSON_SINGLE_RE = re.compile(r"(\d+)\s*[.、]")


@dataclass
class CourseStage:
    """课程阶段推断结果。"""

    stage_key: str = "unknown"          # beginner/basic/advanced/comprehensive/unknown
    stage_name: str = "未明确阶段"       # 注入 prompt 的中文阶段名
    level_label: str = ""               # 如 "Level 2_V2"
    lesson_range: str = ""              # 如 "第 4-8 课"
    writing_guidance: str = ""          # 写作导向
    forbidden_phrases: list[str] = field(default_factory=list)
    source: str = ""                    # folder / history / fallback

    @property
    def is_advanced(self) -> bool:
        return self.stage_key in {"advanced", "comprehensive"}

    def context_line(self) -> str:
        """生成注入 prompt 的紧凑上下文行。"""
        parts = [f"当前课程处于【{self.stage_name}】"]
        if self.level_label:
            parts.append(self.level_label)
        if self.lesson_range:
            parts.append(self.lesson_range)
        line = "，".join(parts)
        if self.is_advanced:
            forbidden = "、".join(f'"{p}"' for p in self.forbidden_phrases)
            line += f"。写作要求：{self.writing_guidance}；严禁使用 {forbidden} 等入门期话术"
        elif self.writing_guidance:
            line += f"。写作要求：{self.writing_guidance}"
        return line


def infer_stage_from_folder(folder: str) -> CourseStage:
    """从课程目录路径推断阶段。找不到 Level 时返回 unknown。"""
    if not folder:
        return CourseStage(source="fallback")

    parts = [p for p in re.split(r"[/\\]", str(folder)) if p]
    level_value: int | None = None
    level_label = ""
    for part in parts:
        match = _LEVEL_RE.search(part)
        if match:
            level_value = int(match.group(1))
            level_label = part.strip()
            break

    # 面向对象专题（无 Level 命名）视为综合应用
    if level_value is None:
        for part in parts:
            if any(hint in part for hint in _TOPIC_STAGE_HINTS):
                level_value = 3
                level_label = part.strip()
                break

    if level_value is None:
        return CourseStage(source="fallback")

    stage_key, stage_name, guidance = _LEVEL_STAGES.get(
        level_value, ("comprehensive", "综合应用阶段", _LEVEL_STAGES[3][2])
    )
    lesson_range = _extract_lesson_range(parts)
    forbidden = list(_ADVANCED_FORBIDDEN) if stage_key in {"advanced", "comprehensive"} else []
    return CourseStage(
        stage_key=stage_key,
        stage_name=stage_name,
        level_label=level_label,
        lesson_range=lesson_range,
        writing_guidance=guidance,
        forbidden_phrases=forbidden,
        source="folder",
    )


def infer_stage_from_history(lesson_count: int) -> CourseStage:
    """无课程目录时，用该班级历史报告数粗略推断阶段。"""
    if lesson_count <= 0:
        return CourseStage(source="fallback")
    if lesson_count >= 16:
        key, name, guidance = _LEVEL_STAGES[3]
    elif lesson_count >= 8:
        key, name, guidance = _LEVEL_STAGES[2]
    elif lesson_count >= 4:
        key, name, guidance = _LEVEL_STAGES[1]
    else:
        key, name, guidance = _LEVEL_STAGES[0]
    return CourseStage(
        stage_key=key,
        stage_name=name,
        lesson_range=f"已上约 {lesson_count} 节课",
        writing_guidance=guidance,
        forbidden_phrases=list(_ADVANCED_FORBIDDEN) if key in {"advanced", "comprehensive"} else [],
        source="history",
    )


def resolve_course_stage(
    folder: str = "",
    history_count: int = 0,
    override: str = "",
) -> CourseStage:
    """
    统一入口：手动覆盖 > 目录推断 > 历史报告推断。

    override 取值：beginner / basic / advanced / comprehensive / auto（或空）。
    """
    # 按 stage_key 建索引：beginner/basic/advanced/comprehensive -> (key, 名称, 导向)
    name_map = {v[0]: v for v in _LEVEL_STAGES.values()}
    if override and override != "auto" and override in name_map:
        key, name, guidance = name_map[override]
        return CourseStage(
            stage_key=key,
            stage_name=name,
            writing_guidance=guidance,
            forbidden_phrases=list(_ADVANCED_FORBIDDEN) if key in {"advanced", "comprehensive"} else [],
            source="override",
        )
    stage = infer_stage_from_folder(folder)
    if stage.stage_key != "unknown":
        return stage
    return infer_stage_from_history(history_count)


def _extract_lesson_range(parts: list[str]) -> str:
    """从目录名的前导序号推断单元内进度，如 '4-8.奥特曼历险记' -> 第 4-8 课。"""
    for part in parts:
        range_match = _LESSON_RANGE_RE.search(part)
        if range_match:
            start, end = range_match.group(1), range_match.group(2)
            return f"第 {start}-{end} 课" if start != end else f"第 {start} 课"
        single_match = _LESSON_SINGLE_RE.match(part)
        if single_match:
            return f"第 {single_match.group(1)} 课"
    return ""
