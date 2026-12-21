#!/usr/bin/env python3
"""按课程库知识体系重建课程报告模板的 generation 配置。

从课程库数据库读取每个课程方向的知识画像（阶段、高频知识点、章节主题、
典型学习目标），据此改写对应模板 config.json 的：
  - subtitle（报告副标题）
  - page_titles（各页标题）
  - generation.items[] 中 AI 项的 prompt（注入该方向的真实知识体系）

版式、背景图、主题配色、Logo 配置、图片项/评价项结构均保持不变；
template.html / style.css 不动（它们是通用数据驱动骨架）。

用法：
    uv run python tools/rebuild_templates_from_library.py            # 重建所有有数据的方向
    uv run python tools/rebuild_templates_from_library.py --only python
    uv run python tools/rebuild_templates_from_library.py --dry-run  # 只打印画像与提示词，不写文件
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
from collections import Counter
from pathlib import Path

from backend.db import get_session
from backend.services.course_library import get_course_tree

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TPL_ROOT = PROJECT_ROOT / "data" / "custom_templates"

# 课程方向 → 模板 id / 展示名 / 领域措辞
SUBJECT_PROFILE = {
    "python":   {"id": "python",       "name": "Python 编程", "domain": "Python 编程", "skill": "编程思维与代码实现"},
    "c++":      {"id": "cpp",          "name": "C++ 编程",    "domain": "C++ 程序设计", "skill": "算法逻辑与语法运用"},
    "无人机":    {"id": "drone",        "name": "无人机",       "domain": "无人机操控与飞行任务", "skill": "操控技能与飞行安全"},
    "3D打印":   {"id": "print3d",      "name": "3D 打印",     "domain": "三维建模与增材制造", "skill": "建模能力与工艺理解"},
    "单片机":    {"id": "robot",        "name": "单片机",       "domain": "单片机与智能控制", "skill": "硬件电路搭建与图形化编程调试"},
    "小颗粒":    {"id": "smallbricks",  "name": "小颗粒编程",   "domain": "小颗粒积木搭建与编程", "skill": "结构搭建与编程逻辑"},
    "大颗粒":    {"id": "bigbricks",    "name": "大颗粒拼搭",   "domain": "大颗粒积木创意拼搭", "skill": "造型结构与动手搭建"},
    "scratch":  {"id": "scratch",      "name": "Scratch 编程", "domain": "Scratch 图形化编程", "skill": "积木脚本与作品创作"},
}

# 知识点归一化：去掉模块名/空格/括号差异，便于统计高频
def _norm_kp(s: str) -> str:
    s = re.sub(r"[\s\(\)（）]", "", s)
    s = re.sub(r"(？\?)", "", s)
    return s.strip()


def build_subject_profile(tree: dict, subject: str) -> dict:
    """从课程树统计某个方向的知识画像。"""
    kp_counter: Counter = Counter()
    obj_counter: Counter = Counter()
    stages: list[str] = []
    chapters: list[str] = []
    total = 0
    for t in tree["types"]:
        if t["name"] != subject:
            continue
        for st in t["stages"]:
            stages.append(st["name"])
            for ch in st["chapters"]:
                chapters.append(ch["name"])
                for ls in ch["lessons"]:
                    total += 1
                    for kp in ls["knowledge_points"]:
                        n = _norm_kp(kp)
                        if n:
                            kp_counter[n] += 1
                    for ob in ls["objectives"]:
                        if ob:
                            obj_counter[ob] += 1

    # 高频知识点取 TOP N（归一化后去重）
    top_kp = [k for k, _ in kp_counter.most_common(24)]
    # 章节主题（去掉 Level N / 单元编号前缀，只取有信息量的主题名）
    topic_chapters = []
    for c in chapters:
        c = c.strip()
        # 形如 "Python Level 3 / 四单元" → 取最后一段「四单元」
        if " / " in c:
            c = c.split(" / ")[-1].strip()
        # 去掉 "Level N" 这类纯编号标题
        if re.fullmatch(r"(?:Python\s*)?Level\s*\d+", c, re.I):
            continue
        if 2 <= len(c) <= 24 and c not in topic_chapters:
            topic_chapters.append(c)
    return {
        "total": total,
        "stages": stages,
        "top_kp": top_kp,
        "topic_chapters": topic_chapters[:14],
        "top_obj": [k for k, _ in obj_counter.most_common(4)],
    }


def knowledge_context(prof: dict, meta: dict, full: bool = True) -> str:
    """生成注入 prompt 的知识体系上下文片段。

    full=True  用于知识点/内容项：给完整阶段、主题、高频知识点清单。
    full=False 用于作业/词汇/评价等：只给一句领域培养脉络，避免冗余。
    """
    if not full:
        return f"本课程方向为{meta['domain']}，报告应体现{meta['skill']}的培养脉络。"
    parts = []
    if prof["stages"]:
        parts.append("本课程体系包含阶段：" + "、".join(prof["stages"]) + "。")
    if prof["topic_chapters"]:
        parts.append("典型课程主题：" + "、".join(prof["topic_chapters"]) + "。")
    if prof["top_kp"]:
        parts.append("本方向高频知识点/技术点（供选取，须与本节实际内容一致，不得凭空堆砌）：" + "、".join(prof["top_kp"][:18]) + "。")
    parts.append(f"报告应体现{meta['skill']}的培养脉络。")
    return "".join(parts)


# 需要用完整知识体系的项（其余用精简版）
FULL_CONTEXT_KEYS = {
    "knowledge_points", "content_items", "syntax", "modeling", "structure",
    "steps", "logic", "principles", "roles", "scripts", "design_task",
    "learn_task", "flight_task", "build_task", "create_task", "theme",
}


def rewrite_prompt(old: str, prof: dict, meta: dict, key: str = "") -> str:
    """在原有 prompt 基础上注入知识上下文（幂等：已有标记先剥离）。"""
    base = re.sub(r"\s*【课程库知识体系】.*?【/知识体系】", "", old, flags=re.S).strip()
    ctx = knowledge_context(prof, meta, full=(key in FULL_CONTEXT_KEYS))
    return f"{base}\n【课程库知识体系】{ctx}【/知识体系】"


# 兼容键配方：供旧版骨架模板（如 python）升级为模板驱动时使用。
# key 与生成侧兼容字段一致，保证旧 template.html 仍能正常渲染。
COMPAT_ITEMS = [
    ("knowledge_points", "本节课知识点", "tags", 1, "列出本节课 5 个知识点，每条「技术点+训练能力」，≤15字，输出 JSON 列表。"),
    ("content_items", "课程内容详解", "cards", 1, "围绕每个知识点写 40-60 字说明，引用实际函数/积木/操作，输出 JSON 数组 [{kp, text}]。"),
    ("ability_improvement", "能力提升", "text", 2, "围绕知识点逐条总结锻炼的思维能力，40-100 字，只输出文本。"),
    ("vocabulary", "核心词汇", "vocabulary", 2, "给出本节课 1 个核心英文术语，含音标、释义、例句，输出 JSON 对象 {word, phonetic, meaning, example}。"),
    ("homework", "课后作业", "homework", 3, "基于本节课内容出 1 道难度适中的作业，输出 JSON 对象 {goal, hint, criteria}。"),
    ("evaluation", "学生评价", "text", 3, "", "evaluation"),
]


def ensure_compat_items(cfg: dict, prof: dict, meta: dict) -> dict:
    """为无 generation 的旧骨架模板补一套兼容键配方（含知识体系）。"""
    items = []
    for spec in COMPAT_ITEMS:
        key, label, typ, page, prompt = spec[:5]
        source = spec[5] if len(spec) > 5 else "ai"
        it = {"key": key, "label": label, "type": typ, "page": page, "source": source}
        if source == "ai":
            it["prompt"] = rewrite_prompt(prompt, prof, meta, key)
        items.append(it)
    cfg["generation"] = {"items": items}
    cfg["page_titles"] = cfg.get("page_titles") or {"2": "能力成长与词汇", "3": "作业与学习评价"}
    return cfg


def rebuild_config(cfg: dict, prof: dict, meta: dict) -> dict:
    """重建单个模板配置的知识体系相关字段。"""
    cfg["subtitle"] = f"{meta['domain']}课程学习报告"
    gen = cfg.get("generation") or {}
    items = gen.get("items") or []

    if not items:
        # 旧骨架模板：补兼容配方，使其纳入模板驱动并注入知识体系
        cfg = ensure_compat_items(cfg, prof, meta)
        cfg["version"] = "2.1"
        return cfg

    for it in items:
        if it.get("source") == "ai" and it.get("prompt"):
            it["prompt"] = rewrite_prompt(it["prompt"], prof, meta, it.get("key", ""))

    cfg["generation"] = gen
    cfg["version"] = "2.1"
    return cfg


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="只重建指定课程方向（目录名，如 python / c++）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    async for session in get_session():
        tree = await get_course_tree(session)
        break

    available = {t["name"]: t for t in tree["types"]}
    targets = [args.only] if args.only else list(SUBJECT_PROFILE.keys())
    print(f"课程库已有方向: {list(available.keys())}")

    for subject in targets:
        if subject not in SUBJECT_PROFILE:
            print(f"跳过（无模板映射）: {subject}")
            continue
        if subject not in available:
            print(f"跳过（课程库暂无数据）: {subject}")
            continue
        meta = SUBJECT_PROFILE[subject]
        prof = build_subject_profile(tree, subject)
        print(f"\n=== {subject} → 模板 {meta['id']} ===")
        print(f"  课数 {prof['total']}，阶段 {prof['stages']}")
        print(f"  高频知识点 {prof['top_kp'][:10]}")
        if args.dry_run:
            continue

        cfg_path = TPL_ROOT / meta["id"] / "config.json"
        if not cfg_path.exists():
            print(f"  跳过（模板不存在）: {cfg_path}")
            continue
        cfg = json.loads(cfg_path.read_text())
        new_cfg = rebuild_config(cfg, prof, meta)
        cfg_path.write_text(json.dumps(new_cfg, ensure_ascii=False, indent=2) + "\n")
        print(f"  已重建: {cfg_path.name} (subtitle={new_cfg['subtitle']}, {len(new_cfg['generation']['items'])} 项)")


if __name__ == "__main__":
    asyncio.run(main())
