"""
根据 Git 提交差异生成课程目标。

产物是可直接粘贴到入口文件顶部的注释块，不写回任何用户文件。
"""
from __future__ import annotations

from langchain_core.messages import HumanMessage

from backend.config import get_settings
from backend.llm.base import LLMProvider, get_provider
from backend.services.ai_conversation import _extract_json
from backend.services.git_lesson import LessonDiff
from backend.utils.logger import get_logger

log = get_logger(__name__)

TEMPERATURE = 0.3

PROMPT_TEMPLATE = """你是少儿编程教研老师。请根据下面的 Git 提交差异，写出这节课的课程目标。

【判断依据】
- 只看"新增文件"和"修改文件"里以 + 开头的代码行。
- 被删除的文件/代码是旧版本，绝不能当成这节课的新内容。
- 提交信息只作参考，代码才是事实来源。

【分支】{branch}
【最近一次提交】{last_message}
【上一次提交】{previous_message}
【文件夹】{relative_path}

【本节课新增/修改的代码】
{diff_text}

【输出要求】
1. 严格输出 JSON，不要任何解释：{{"course_title": "...", "objectives": ["...", "..."]}}
2. course_title：≤10 个中文字符，概括这节课主题（可参考提交信息）。
3. objectives：3-5 条，每条 ≤20 个中文字符。
4. 每条目标是学生"能做到什么"的具体动作，用动词开头，例如"用方向键控制角色上下左右移动"。
5. 不要写"了解/掌握/学习"这类空话，不要描述具体类名、文件名或行号。
6. 只依据上面的代码新增内容，不要脑补代码里没有的功能。
"""


def _fallback_title(diff: LessonDiff) -> str:
    title = diff.last_commit.message.strip()
    title = title.split(":", 1)[-1].strip() if ":" in title else title
    return title[:10] or "本节课"


def _clean_objectives(raw: object) -> list[str]:
    if isinstance(raw, dict):
        raw = raw.get("objectives", [])
    if not isinstance(raw, list):
        return []
    result: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            continue
        text = " ".join(item.split()).lstrip("-•0123456789.、 ")
        if text and text not in result:
            result.append(text[:40])
        if len(result) >= 5:
            break
    return result


def build_comment_block(course_title: str, objectives: list[str]) -> str:
    """生成符合项目注释规范的目标块，可直接粘贴到入口文件顶部。"""
    lines = [f"# Course: {course_title}", "# 目标："]
    lines.extend(f"# {i}. {obj}" for i, obj in enumerate(objectives, start=1))
    return "\n".join(lines)


async def generate_course_objectives(
    diff: LessonDiff,
    provider: LLMProvider | None = None,
) -> dict:
    """调用 LLM 生成课程目标与可复制的注释块。"""
    if provider is None:
        provider = get_provider(get_settings().llm)

    prompt = PROMPT_TEMPLATE.format(
        branch=diff.branch,
        last_message=diff.last_commit.message,
        previous_message=(
            diff.previous_commit.message if diff.previous_commit else "（无）"
        ),
        relative_path=diff.relative_path,
        diff_text=diff.diff_text or "（没有可分析的代码新增）",
    )

    llm = provider.get_chat_model(temperature=TEMPERATURE)
    response = await llm.ainvoke([HumanMessage(content=prompt)])
    content = response.content if hasattr(response, "content") else str(response)
    parsed = _extract_json(content)

    if not isinstance(parsed, dict):
        raise ValueError("AI 返回的课程目标格式不正确")

    title = parsed.get("course_title") or _fallback_title(diff)
    objectives = _clean_objectives(parsed.get("objectives"))
    if not objectives:
        raise ValueError("AI 没有生成有效的课程目标，请重试")

    log.info(
        "课程目标生成完成: branch=%s title=%s count=%d",
        diff.branch, title, len(objectives),
    )

    return {
        "course_title": str(title)[:10],
        "objectives": objectives,
        "comment_block": build_comment_block(str(title)[:10], objectives),
    }
