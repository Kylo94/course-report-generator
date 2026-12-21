"""模板驱动的报告内容生成配置与工具。

模板 config.json 中的 ``generation`` 段定义了"这份报告要生成哪些内容项、
每项用什么提示词、填入哪一页、如何渲染"。生成与渲染都以这份配置为准，
从而做到"模板一旦选定，报告内容结构就定下来了；换模板必须重新生成"。

配置格式（generation.items[]）：
    {
      "key": "knowledge_points",       # 唯一键，存入 generated_fields[key]
      "label": "本节课知识点",          # 报告中显示的标题
      "type": "tags",                  # tags | text | cards | table | vocabulary | homework
      "prompt": "生成提示词...",        # AI 生成该项的提示词（可含 {占位符}）
      "page": 1,                       # 填入第几页（从 1 开始）
      "source": "ai"                   # ai=按提示词生成 / evaluation=评价原逻辑 / fixed=固定值
    }

source=evaluation 的项不调用模板提示词，仍走原有"五维分数 + 课堂内容"评价逻辑。
"""
from __future__ import annotations

import ast
import json
from typing import Any

from backend.services.report_renderer import get_template_config
from backend.utils.logger import get_logger

log = get_logger(__name__)

VALID_TYPES = {"tags", "text", "cards", "table", "vocabulary", "homework", "images"}
VALID_SOURCES = {"ai", "evaluation", "fixed"}

# 英文编程方向模板：只有这些方向需要「核心词汇 / 英文单词卡」。
# 其余方向（单片机、大颗粒、无人机、3D打印、Scratch、小颗粒等）不生成、不显示词汇项。
ENGLISH_TEMPLATE_IDS = {"python", "cpp"}


def is_english_orientation(template_id: str | None) -> bool:
    """该模板是否属于需要英文词汇卡的英文编程方向。"""
    return bool(template_id) and str(template_id) in ENGLISH_TEMPLATE_IDS

# 未配置 generation 的模板使用此默认配方，保持与旧版 4 页 python 模板一致。
DEFAULT_GENERATION: dict[str, Any] = {
    "items": [
        {"key": "knowledge_points", "label": "本节课知识点", "type": "tags",
         "prompt": "列出本节课 5 个知识点，每条「技术点+训练能力」，≤15字，输出 JSON 列表。",
         "page": 1, "source": "ai"},
        {"key": "content_items", "label": "课程内容详解", "type": "cards",
         "prompt": "围绕每个知识点写 40-60 字说明，引用实际函数，输出 JSON 数组 [{kp, text}]。",
         "page": 2, "source": "ai"},
        {"key": "ability_improvement", "label": "能力提升", "type": "text",
         "prompt": "围绕知识点逐条总结锻炼的思维能力，40-100 字。",
         "page": 3, "source": "ai"},
        {"key": "vocabulary", "label": "核心词汇", "type": "vocabulary",
         "prompt": "给出本节课 1 个核心英文术语，含音标、释义、例句，输出 JSON 对象。",
         "page": 3, "source": "ai"},
        {"key": "homework", "label": "课后作业", "type": "homework",
         "prompt": "基于本节课内容出 1 道难度适中的作业，输出 JSON 对象 {goal, hint, criteria}。",
         "page": 4, "source": "ai"},
        {"key": "evaluation", "label": "学生评价", "type": "text",
         "prompt": "", "page": 4, "source": "evaluation"},
    ]
}


def _normalize_item(raw: dict[str, Any]) -> dict[str, Any] | None:
    """规范并校验单个内容项定义。"""
    if not isinstance(raw, dict):
        return None
    key = str(raw.get("key") or "").strip()
    if not key:
        return None
    item_type = str(raw.get("type") or "text").strip().lower()
    if item_type not in VALID_TYPES:
        item_type = "text"
    source = str(raw.get("source") or "ai").strip().lower()
    if source not in VALID_SOURCES:
        source = "ai"
    try:
        page = int(raw.get("page") or 1)
    except (TypeError, ValueError):
        page = 1
    page = max(1, min(page, 6))
    return {
        "key": key,
        "label": str(raw.get("label") or key).strip(),
        "type": item_type,
        "prompt": str(raw.get("prompt") or "").strip(),
        "page": page,
        "source": source,
        "fixed_value": raw.get("fixed_value"),
        "image_key": str(raw.get("image_key") or "").strip(),
    }


def _filter_vocabulary(items: list[dict[str, Any]], template_id: str | None) -> list[dict[str, Any]]:
    """非英文方向去掉词汇卡项（英文术语/单词卡仅 python、cpp 需要）。"""
    if is_english_orientation(template_id):
        return items
    return [i for i in items if i.get("type") != "vocabulary"]


def is_template_driven(template_id: str | None) -> bool:
    """模板是否显式配置了 generation.items（区别于旧模板的默认配方）。"""
    if not template_id:
        return False
    try:
        cfg = get_template_config(template_id)
    except Exception:
        return False
    gen = cfg.get("generation")
    return isinstance(gen, dict) and isinstance(gen.get("items"), list) and len(gen["items"]) > 0


def get_generation_config(template_id: str | None) -> dict[str, Any]:
    """读取模板的生成配置；无配置时回退到默认配方。

    非英文编程方向会过滤掉 vocabulary（英文词汇/单词卡）项。
    """
    if not template_id:
        return {"items": _filter_vocabulary(DEFAULT_GENERATION["items"], template_id)}
    try:
        cfg = get_template_config(template_id)
    except Exception as e:
        log.warning("读取模板 %s 生成配置失败，使用默认配方: %s", template_id, e)
        return {"items": _filter_vocabulary(DEFAULT_GENERATION["items"], template_id)}
    gen = cfg.get("generation")
    if not isinstance(gen, dict) or not isinstance(gen.get("items"), list):
        return {"items": _filter_vocabulary(DEFAULT_GENERATION["items"], template_id)}
    items = [norm for raw in gen["items"] if (norm := _normalize_item(raw))]
    if not items:
        return {"items": _filter_vocabulary(DEFAULT_GENERATION["items"], template_id)}
    return {"items": _filter_vocabulary(items, template_id)}


def get_ai_items(template_id: str | None) -> list[dict[str, Any]]:
    """需要调用 AI 提示词生成的内容项。"""
    return [i for i in get_generation_config(template_id)["items"] if i["source"] == "ai"]


def has_evaluation_item(template_id: str | None) -> bool:
    """模板是否声明了评价项（评价始终会生成，此项仅影响渲染位置）。"""
    return any(i["source"] == "evaluation" for i in get_generation_config(template_id)["items"])


def group_items_by_page(template_id: str | None) -> dict[int, list[dict[str, Any]]]:
    """按页码分组内容项，供模板渲染使用。"""
    grouped: dict[int, list[dict[str, Any]]] = {}
    for item in get_generation_config(template_id)["items"]:
        grouped.setdefault(item["page"], []).append(item)
    return grouped


def get_template_meta(template_id: str | None) -> dict[str, Any]:
    """读取模板的副标题与各页标题，供数据驱动渲染使用。"""
    subtitle, page_titles = "", {}
    if template_id:
        try:
            cfg = get_template_config(template_id)
            subtitle = str(cfg.get("subtitle") or "")
            raw_titles = cfg.get("page_titles") or {}
            if isinstance(raw_titles, dict):
                page_titles = {str(k): str(v) for k, v in raw_titles.items()}
        except Exception:
            pass
    return {"subtitle": subtitle, "page_titles": page_titles}


def get_ai_identity(template_id: str | None) -> str:
    """推导 AI 生成时使用的身份描述，注入到各提示词开头。

    优先级：
      1. 模板 config.json 顶层的 ``ai_identity``（教师可显式配置，如「少儿 Python 编程老师」）；
      2. 模板 config.json 顶层的 ``identity``（兼容别名）；
      3. 按模板名称/课程方向自动推断（如「Python 编程」→「少儿 Python 编程老师」）。
    返回空串表示不覆盖（用默认身份）。
    """
    if not template_id:
        return ""
    try:
        cfg = get_template_config(template_id)
    except Exception:
        return ""
    for key in ("ai_identity", "identity"):
        val = str(cfg.get(key) or "").strip()
        if val:
            return val

    # 自动推断：从 name 里提取课程方向，拼成身份。
    name = str(cfg.get("name") or "").strip()
    if not name:
        return ""
    # 去掉常见后缀，保留方向名（Python 编程 → Python；单片机创客 → 单片机）
    subject = name
    for suffix in ("编程", "课程", "课程学习报告", "学习报告", "创客", "主题"):
        subject = subject.replace(suffix, "")
    subject = subject.strip(" ·-—()（）")
    if not subject:
        subject = name
    return f"少儿 {subject} 课程老师"


def get_fixed_values(template_id: str | None) -> dict[str, Any]:
    """读取模板 generation.fixed_values（固定文本项的值）。"""
    if not template_id:
        return {}
    try:
        cfg = get_template_config(template_id)
        gen = cfg.get("generation") or {}
        fv = gen.get("fixed_values") or {}
        return fv if isinstance(fv, dict) else {}
    except Exception:
        return {}


def build_render_pages(
    template_id: str | None,
    fields: dict[str, Any],
    images: dict[str, list[str]],
) -> dict[int, list[dict[str, Any]]]:
    """把模板 items + 生成内容 + 图片组装成渲染用的按页分组结构。

    fields: {item_key → 生成值}
    images: {image_key → 图片 URL 列表}
    """
    fixed = get_fixed_values(template_id)
    grouped: dict[int, list[dict[str, Any]]] = {}
    for item in get_generation_config(template_id)["items"]:
        key = item["key"]
        if item["source"] == "fixed":
            value = fixed.get(key, "")
        else:
            value = fields.get(key, "" if item["type"] == "text" else ([] if item["type"] in ("tags", "cards", "table") else {}))
        # 渲染兜底：历史草稿可能存着字符串化列表字面量的 table 值（如
        # "['步骤1','步骤2']"），这里统一规范化，避免旧数据渲染成一坨。
        if item["type"] == "table":
            value = _table_rows(value)
        enriched = {**item, "value": value}
        if item["type"] == "images":
            enriched["images"] = images.get(item.get("image_key") or "", [])
        grouped.setdefault(item["page"], []).append(enriched)
    return grouped


def empty_fields(template_id: str | None) -> dict[str, Any]:
    """按模板配方生成空字段骨架（值为空），供渲染占位与前端编辑使用。"""
    skeleton: dict[str, Any] = {}
    for item in get_generation_config(template_id)["items"]:
        if item["type"] in ("tags", "cards", "table"):
            skeleton[item["key"]] = []
        elif item["type"] in ("vocabulary", "homework"):
            skeleton[item["key"]] = {}
        else:
            skeleton[item["key"]] = ""
    return skeleton


def _parse_list_literal(value: Any) -> list | None:
    """把字符串化的列表字面量（如 "['a', 'b']"）安全解析为 list。

    AI 有时会把 JSON 列表塞进 value 字段变成字符串；历史草稿里大量存在。
    用 ast.literal_eval 而不是 eval，避免执行任意代码。解析失败返回 None。
    """
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if not (stripped.startswith("[") and stripped.endswith("]")):
        return None
    try:
        parsed = ast.literal_eval(stripped)
    except (ValueError, SyntaxError):
        return None
    return parsed if isinstance(parsed, list) else None


def _table_rows(value: Any) -> list[dict[str, str]]:
    """把任意形态的 table 值规范为 [{key, value}, ...] 行列表。

    支持：
    - dict              → 每个键值对一行；值为 list 时该键展开成多行（行首键复用）
    - list[dict]        → 每项取 key/value；value 若为字符串化列表则展开成多行
    - 字符串化列表字面量 → 先解析成 list 再按上面规则处理
    - 其他              → 空列表

    这是修复「程序逻辑步骤是一坨 ['step1','step2'] 字面量」的核心：
    既覆盖新生成（coerce_value），也覆盖历史草稿（build_render_pages）。
    """
    # 字符串化列表字面量 → list
    parsed = _parse_list_literal(value)
    if parsed is not None:
        value = parsed

    rows: list[dict[str, str]] = []

    def add_row(key: Any, val: Any) -> None:
        # 值为列表时展开：每行带「键名 + 序号」的行标签，避免左列大片空白。
        # 旧实现只有首行带 key、后续行置空，渲染后左列 30% 宽度空一大块。
        inner = _parse_list_literal(val)
        if inner is not None:
            val = inner
        if isinstance(val, list) and val:
            base = str(key).strip() if key is not None else ""
            # steps 这类英文键转成中文「步骤」，避免表格里出现「steps 1」这种中英夹杂。
            base = {"steps": "步骤", "process": "流程", "flow": "流程", "procedures": "步骤"}.get(base.lower(), base)
            for i, item in enumerate(val):
                if isinstance(item, dict):
                    rows.append({
                        "key": str(item.get("key") or item.get("k") or item.get("name") or "").strip(),
                        "value": str(item.get("value") or item.get("v") or item.get("desc") or "").strip(),
                    })
                else:
                    # 有键名时用「步骤1/2/3」，否则退化为「1/2/3」纯序号
                    label = f"{base}{i + 1}" if base else str(i + 1)
                    rows.append({"key": label, "value": str(item).strip()})
        else:
            rows.append({"key": str(key).strip() if key is not None else "", "value": str(val or "").strip()})

    if isinstance(value, dict):
        for k, v in value.items():
            add_row(k, v)
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                key = item.get("key") or item.get("k") or item.get("name") or ""
                add_row(key, item.get("value") if "value" in item else item.get("v", item.get("desc", "")))
            else:
                add_row("", item)
    return rows


def coerce_value(value: Any, item_type: str) -> Any:
    """把 LLM 的任意返回规范为内容项声明的类型。"""
    if item_type == "tags":
        if isinstance(value, dict):
            for k in ("items", "list", "data", "knowledge_points"):
                if isinstance(value.get(k), list):
                    value = value[k]
                    break
        if not isinstance(value, list):
            return []
        return [str(v).strip() for v in value if str(v).strip()][:12]
    if item_type == "cards":
        if isinstance(value, dict):
            for k in ("items", "content_items", "data", "list"):
                if isinstance(value.get(k), list):
                    value = value[k]
                    break
        if not isinstance(value, list):
            return []
        cards = []
        for v in value:
            if isinstance(v, dict):
                cards.append({
                    "kp": str(v.get("kp") or v.get("title") or "").strip(),
                    "text": str(v.get("text") or v.get("desc") or "").strip(),
                })
            elif isinstance(v, str) and v.strip():
                cards.append({"kp": "", "text": v.strip()})
        return cards
    if item_type == "table":
        return _table_rows(value)
    if item_type == "vocabulary":
        if not isinstance(value, dict):
            return {}
        return {
            "word": str(value.get("word") or "").strip(),
            "phonetic": str(value.get("phonetic") or "").strip(),
            "meaning": str(value.get("meaning") or "").strip(),
            "example": str(value.get("example") or "").strip(),
        }
    if item_type == "homework":
        if not isinstance(value, dict):
            return {}
        hint = value.get("hint") or ""
        if not hint and isinstance(value.get("hints"), list) and value["hints"]:
            hint = value["hints"][0]
        return {
            "goal": str(value.get("goal") or "").strip(),
            "hint": str(hint or "").strip(),
            "criteria": value.get("criteria") if isinstance(value.get("criteria"), list) else [],
        }
    # text
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value or "").strip()
