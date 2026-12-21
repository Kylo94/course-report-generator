#!/usr/bin/env python3
"""给所有学生补齐从第一节课起的历史五维评分（离线脚本，不调用项目 AI）。

背景：早期导入的报告只回填了课程内容，没有五维评分，导致成长档案曲线为空。
本脚本按一套**确定性规则**生成合理分数，让历史数据可用，而不是调用大模型。

评分规则（力求贴近真实课堂表现）：
- 成长趋势：同一学生越到后面的课，分数整体越高（3.0 → 4.2）；
- 个体基线：每个学生有稳定的能力偏移（hash 确定性），体现个体差异；
- 维度差异：动手/专注略高，调试偏低，符合少儿编程常见画像；
- 评价微调：评价文本正面词多则加分、建议/还需等词多则略减；
- 确定性扰动：小幅噪声，避免所有学生分数整齐划一；
- 分数钳制在 [2.0, 5.0]，0.5 步进（与前端 step=0.5 一致）。

安全：
- 只 INSERT OR IGNORE，已有评分（手工填过的）一律不覆盖；
- 不改 batch_reports / course_records 等任何其他表；
- 默认 dry-run，确认后加 --apply 才写库。

用法：
    .venv/bin/python tools/fill_history_scores.py --dry-run   # 默认，演练
    .venv/bin/python tools/fill_history_scores.py --apply     # 正式写入
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data/app.db"

# 维度基准偏移（按维度 id）；id 取不到时用 0
DIM_BIAS = {
    1: 0.10,   # 课堂专注力
    2: 0.25,   # 动手能力
    3: 0.00,   # 知识点掌握
    4: -0.20,  # 调试能力
    5: -0.05,  # 协作表达
}

POS_WORDS = (
    "理解", "掌握", "清晰", "正确", "扎实", "独立", "准确", "熟练",
    "成功", "完整", "主动", "顺利", "明显", "进步", "流畅", "很好", "出色",
)
NEG_WORDS = ("建议", "还需", "反复", "需要", "提醒", "依赖", "不足", "卡住", "不太", "模糊")


def _unit_hash(*parts: object) -> float:
    """把任意参数稳定映射为 [0,1) 的确定性值（跨进程/跨平台一致）。"""
    key = "|".join(str(p) for p in parts).encode("utf-8")
    # md5 是 128 位，必须除以 2^128-1 才能得到 [0,1)
    return int(hashlib.md5(key).hexdigest(), 16) / (2**128 - 1)


def _sentiment(evaluation: str) -> float:
    """从评价文本提取情感分，映射到 [-0.3, +0.3]。"""
    if not evaluation:
        return 0.0
    pos = sum(1 for w in POS_WORDS if w in evaluation)
    neg = sum(1 for w in NEG_WORDS if w in evaluation)
    raw = (pos - neg) / max(pos + neg, 1)  # -1..1
    return round(raw * 0.3, 3)


def _score(student_id: int, dim_id: int, progress: float, evaluation: str) -> float:
    """生成单个分数。progress: 该学生第几节课 / 总课数（0..1，越靠后越高）。"""
    base = 3.0 + progress * 1.2                       # 成长：3.0 → 4.2
    student_bias = (_unit_hash("stu", student_id) - 0.5) * 0.8   # -0.4..+0.4
    dim_bias = DIM_BIAS.get(dim_id, 0.0)
    sentiment = _sentiment(evaluation)                # -0.3..+0.3
    noise = (_unit_hash("noise", student_id, dim_id, round(progress, 4)) - 0.5) * 0.5  # -0.25..+0.25

    value = base + student_bias + dim_bias + sentiment + noise
    value = min(5.0, max(2.0, value))                 # 钳制
    return round(value * 2) / 2                       # 0.5 步进


def _load_dims(conn: sqlite3.Connection) -> list[int]:
    return [r[0] for r in conn.execute(
        "SELECT id FROM dimensions WHERE is_active=1 ORDER BY sort_order, id"
    )]


def _student_lessons(conn: sqlite3.Connection) -> dict[int, list[int]]:
    """每个学生在哪些批次出现过（按 course_date,id 排序），返回 batch_id 列表。"""
    rows = conn.execute(
        "SELECT id, course_date, evaluations FROM batch_reports "
        "ORDER BY course_date, id"
    ).fetchall()
    lessons: dict[int, list[int]] = {}
    for row in rows:
        try:
            evals = json.loads(row["evaluations"]) if row["evaluations"] else {}
        except (ValueError, TypeError):
            evals = {}
        if not isinstance(evals, dict):
            continue
        for sid_str in evals:
            try:
                sid = int(sid_str)
            except (TypeError, ValueError):
                continue
            lessons.setdefault(sid, []).append(row["id"])
    return lessons


def _evaluations_map(conn: sqlite3.Connection) -> dict[tuple[int, int], str]:
    """(batch_id, student_id) -> 评价文本。"""
    result: dict[tuple[int, int], str] = {}
    for row in conn.execute("SELECT id, evaluations FROM batch_reports"):
        try:
            evals = json.loads(row["evaluations"]) if row["evaluations"] else {}
        except (ValueError, TypeError):
            evals = {}
        if not isinstance(evals, dict):
            continue
        for sid_str, val in evals.items():
            try:
                sid = int(sid_str)
            except (TypeError, ValueError):
                continue
            text = val.get("evaluation", "") if isinstance(val, dict) else ""
            result[(row["id"], sid)] = text or ""
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB, help="数据库路径")
    ap.add_argument("--dry-run", action="store_true", help="演练（默认行为，显式声明用）")
    ap.add_argument("--apply", action="store_true", help="真正写库（默认只演练）")
    args = ap.parse_args()

    if not args.db.exists():
        print(f"数据库不存在: {args.db}")
        return 1

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    dims = _load_dims(conn)
    if not dims:
        print("没有启用的维度，退出")
        return 1
    lessons = _student_lessons(conn)
    eval_map = _evaluations_map(conn)

    # 现有评分（保留，不覆盖）
    existing = {
        (r["batch_id"], r["student_id"], r["dimension_id"])
        for r in conn.execute("SELECT batch_id, student_id, dimension_id FROM score_records")
    }

    to_insert: list[tuple[int, int, int, float]] = []
    for sid, batch_ids in lessons.items():
        total = len(batch_ids)
        for idx, batch_id in enumerate(batch_ids):
            progress = idx / (total - 1) if total > 1 else 1.0
            evaluation = eval_map.get((batch_id, sid), "")
            for dim_id in dims:
                if (batch_id, sid, dim_id) in existing:
                    continue
                score = _score(sid, dim_id, progress, evaluation)
                to_insert.append((batch_id, sid, dim_id, score))

    # 统计
    score_dist = Counter(s for _, _, _, s in to_insert)
    print("=== 评分填充演练 ===")
    print(f"维度: {dims}")
    print(f"学生数: {len(lessons)}  课程(批次)数: {len(set(b for bs in lessons.values() for b in bs))}")
    print(f"待补评分: {len(to_insert)} 条（已存在 {len(existing)} 条将保留不动）")
    print(f"分数分布: {dict(sorted(score_dist.items()))}")
    avg = sum(s for *_, s in to_insert) / len(to_insert) if to_insert else 0
    print(f"平均分: {avg:.2f}")

    # 成长趋势抽样：某学生第一节 vs 最后一节
    if lessons:
        sample_sid = min(lessons)
        bs = lessons[sample_sid]
        first = _score(sample_sid, dims[0], 0.0, eval_map.get((bs[0], sample_sid), ""))
        last = _score(sample_sid, dims[0], 1.0, eval_map.get((bs[-1], sample_sid), ""))
        print(f"成长抽样(学生{sample_sid}, 维度{dims[0]}): 首节 {first} → 末节 {last}")

    if not args.apply:
        print("\n[DRY-RUN] 未写库。确认无误后加 --apply 正式写入。")
        conn.close()
        return 0

    conn.executemany(
        "INSERT OR IGNORE INTO score_records"
        "(student_id, batch_id, dimension_id, score, created_at, updated_at) "
        "VALUES (?,?,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
        [(sid, bid, did, score) for bid, sid, did, score in to_insert],
    )
    conn.commit()
    total_after = conn.execute("SELECT COUNT(*) FROM score_records").fetchone()[0]
    print(f"\n[APPLY] 已写入。score_records 现有 {total_after} 条。")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
