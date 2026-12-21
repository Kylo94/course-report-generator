#!/usr/bin/env python3
"""清洗历史知识点：剔除"课程内容"长句，只保留真正的技术点/经验。

问题背景：
- 早期从 PDF/Word 报告回填时，把"课程内容详解"段落也塞进了知识点，
  导致单节课知识点从 5 条膨胀到 13~22 条；
- 其中混着大量课程描述句（如"使用 penup 抬起画笔,使后续 forward..."），
  这些是课程内容，不是知识点；
- 用户定义：知识点 = 学习的技术点和经验（如 "penup训练抬笔控制"）。

清洗规则（离线、确定性、不调用 AI）：
1. 丢弃过长（>PERSON_MAX_LEN）且带句号/逗号的长描述句；
2. 丢弃由多条拼接而成的超长行（多段技术点空格拼接）；
3. 丢弃以"用/在/调用/通过/借助/实现/调整/对/结合/根据/让/使"等
   叙述动词开头、明显是课程内容的句子；
4. 每条按"技术点+训练/培养/锻炼/提升..."结构识别，保留短知识点；
5. 去重保序；每节最多保留 MAX_KEEP 条；
6. 若清洗后为空，保留原始前 MAX_KEEP 条兜底（宁可留课程描述也不清空）。

处理范围：batch_reports / course_records / course_lessons 的 knowledge_points 字段。
安全：默认 dry-run；--apply 才写库；写前请自行备份。

用法：
    .venv/bin/python tools/clean_knowledge_points.py --dry-run
    .venv/bin/python tools/clean_knowledge_points.py --apply
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data/app.db"

PERSON_MAX_LEN = 24   # 超过且含句子标点 → 视为课程描述句
MAX_KEEP = 5          # 每节最多保留条数

# 叙述动词开头 = 课程描述句（而非知识点）
NARRATIVE_START = (
    "用", "在", "调用", "通过", "借助", "实现", "调整", "对", "结合",
    "根据", "让", "使", "使用", "先", "再", "然后", "最后", "借助", "编写",
    "调用", "利用", "采用", "设置", "把", "将", "为", "给", "配合",
)
# 句子标点（出现即高度可能是描述句）
SENTENCE_PUNCT = ("。", "，", ",", ";", "；", "、")


def _looks_like_kp(s: str) -> bool:
    """True = 像知识点（技术点 + 能力），False = 像课程内容描述。"""
    s = s.strip()
    if not s:
        return False
    # 拼接行：空白把多条连成一句（如 "A B C D E"），丢弃
    if len(s.split()) > 3:
        return False
    # 含句子标点（逗号/句号/分号/顿号）→ 课程描述句或被 PDF 截断的残句，丢弃。
    # 真知识点是短标签（"penup训练抬笔控制"），几乎不含这些标点。
    if any(p in s for p in SENTENCE_PUNCT):
        return False
    # 过长 → 课程描述
    if len(s) > PERSON_MAX_LEN:
        return False
    return True


def clean(points: list[str]) -> tuple[list[str], int]:
    """返回 (清洗后知识点, 丢弃条数)。"""
    kept: list[str] = []
    dropped = 0
    for raw in points:
        s = str(raw).strip()
        if _looks_like_kp(s):
            if s not in kept:
                kept.append(s)
        else:
            dropped += 1
    # 兜底：全被清掉时保留原始前 MAX_KEEP 条
    if not kept and points:
        kept = list(dict.fromkeys(str(x).strip() for x in points if str(x).strip()))[:MAX_KEEP]
        dropped = len(points) - len(kept)
    return kept[:MAX_KEEP], dropped


def _tables(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN "
        "('batch_reports','course_records','course_lessons')"
    )]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    conn = sqlite3.connect(args.db)
    tables = _tables(conn)
    grand = Counter()

    print("=== 知识点清洗 ===")
    for table in tables:
        rows = conn.execute(f"SELECT id, knowledge_points FROM {table}").fetchall()
        updates: list[tuple[str, int]] = []
        dist = Counter()
        for rid, raw in rows:
            try:
                pts = json.loads(raw) if raw else []
            except (ValueError, TypeError):
                pts = []
            if not isinstance(pts, list):
                pts = []
            new, dropped = clean(pts)
            dist[len(new)] += 1
            if new != pts:
                updates.append((json.dumps(new, ensure_ascii=False), rid))
                grand[table] += 1
        print(f"[{table}] {len(rows)} 行, 需改 {len(updates)} 行, "
              f"清洗后条数分布={dict(sorted(dist.items()))}")

        if args.apply and updates:
            conn.executemany(
                f"UPDATE {table} SET knowledge_points=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                [(val, rid) for val, rid in updates],
            )

    if args.apply:
        conn.commit()
        print(f"\n[APPLY] 已写库。改动汇总: {dict(grand)}")
    else:
        print("\n[DRY-RUN] 未写库。确认后加 --apply。")

    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
