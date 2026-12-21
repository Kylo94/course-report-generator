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

import json
from typing import Any

from backend.services.report_renderer import get_template_config
from backend.utils.logger import get_logger

log = get_logger(__name__)

VALID_TYPES = {"tags", "text", "cards", "table", "vocabulary", "homework", "images"}
VALID_SOURCES = {"ai", "evaluation", "fixed"}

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
    """读取模板的生成配置；无配置时回退到默认配方。"""
    if not template_id:
        return DEFAULT_GENERATION
    try:
        cfg = get_template_config(template_id)
    except Exception as e:
        log.warning("读取模板 %s 生成配置失败，使用默认配方: %s", template_id, e)
        return DEFAULT_GENERATION
    gen = cfg.get("generation")
    if not isinstance(gen, dict) or not isinstance(gen.get("items"), list):
        return DEFAULT_GENERATION
    items = [norm for raw in gen["items"] if (norm := _normalize_item(raw))]
    if not items:
        return DEFAULT_GENERATION
    return {"items": items}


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
        if isinstance(value, dict):
            rows = []
            for k, v in value.items():
                rows.append({"key": str(k), "value": str(v)})
            return rows
        if not isinstance(value, list):
            return []
        rows = []
        for v in value:
            if isinstance(v, dict):
                rows.append({
                    "key": str(v.get("key") or v.get("k") or v.get("name") or "").strip(),
                    "value": str(v.get("value") or v.get("v") or v.get("desc") or "").strip(),
                })
        return rows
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
