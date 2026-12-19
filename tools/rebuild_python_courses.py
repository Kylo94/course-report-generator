#!/usr/bin/env python3
"""按 Python 常规课目录重建课程库（阶段 › 章 › 节）。

只重建 course_stages / course_chapters / course_lessons 三张表；
学生、批量报告、上课记录、评分、成长曲线等数据一律不动。

课程节范围：导出报告里出现过、且能在 Python 常规课目录中找到的课程；
知识点按规范化课程名从报告（course_records 优先）聚合。

用法：
    .venv/bin/python tools/rebuild_python_courses.py --dry-run   # 演练，不写库
    .venv/bin/python tools/rebuild_python_courses.py            # 正式重建
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

DEFAULT_ROOT = Path.home() / "Documents/Workspace/WaliCode/python课程/常规课"
DEFAULT_DB = Path(__file__).resolve().parent.parent / "data/app.db"
LEVELS = ["Level 0", "Level 1", "Level 2_V1", "Level 2_V2", "Level 3"]


def strip_no(name: str) -> str:
    """去掉目录名的序号前缀：1.小火车 / 15-16.绘制小汽车 / 41 神奇的二维码。"""
    return re.sub(r"^\d+(-\d+)?[\.、\s]+", "", name).strip()


def norm(s: str) -> str:
    """课程名规范化，用于报告主题与目录课程名匹配。"""
    s = strip_no(s)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"[（(]\d+[)）]$", "", s)
    s = re.sub(r"第?[一二三四五六七八九十\d]+课$", "", s)
    s = re.sub(r"\d+$", "", s)
    return s


def clean_kp(item: str) -> str | None:
    """清洗单条知识点：过滤脏数据（拼接长句、空串）。"""
    item = re.sub(r"\s+", " ", item).strip()
    if not item:
        return None
    if len(item) > 40:
        return None
    # 明显是多个知识点被错误拼成一句（含逗号且过长）
    if item.count("，") >= 3 and len(item) > 30:
        return None
    return item


def parse_kps(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        data = json.loads(value)
    except (ValueError, TypeError):
        return []
    if not isinstance(data, list):
        return []
    out: list[str] = []
    for x in data:
        cleaned = clean_kp(str(x))
        if cleaned and cleaned not in out:
            out.append(cleaned)
    return out


def collect_dir_courses(root: Path) -> list[tuple[str, str, int]]:
    """返回 (level, 课程目录名, 排序序号) 列表。"""
    result: list[tuple[str, str, int]] = []
    for level in LEVELS:
        p = root / level
        if not p.is_dir():
            continue
        courses = [
            d.name for d in p.iterdir()
            if d.is_dir() and not d.name.startswith(".") and d.name != "__pycache__"
        ]
        for name in courses:
            m = re.match(r"^(\d+)", name)
            order = int(m.group(1)) if m else 999
            result.append((level, name, order))
    return result


def collect_report_kps(conn: sqlite3.Connection) -> dict[str, list[str]]:
    """按规范化课程名聚合报告里的知识点。course_records 优先，batch_reports 补充。"""
    kp_map: dict[str, list[str]] = defaultdict(list)

    def add(topic: str | None, kps: list[str]) -> None:
        if not topic or not kps:
            return
        key = norm(topic)
        if not key:
            return
        for kp in kps:
            if kp not in kp_map[key]:
                kp_map[key].append(kp)

    for topic, kp in conn.execute(
        "SELECT course_topic, knowledge_points FROM course_records "
        "WHERE course_topic IS NOT NULL AND course_topic != ''"
    ):
        add(topic, parse_kps(kp))

    for topic, kp in conn.execute(
        "SELECT course_topic, knowledge_points FROM batch_reports "
        "WHERE course_topic IS NOT NULL AND course_topic != ''"
    ):
        add(topic, parse_kps(kp))

    return dict(kp_map)


def collect_report_topics(conn: sqlite3.Connection) -> set[str]:
    """报告里出现过课程主题的规范化集合。"""
    topics: set[str] = set()
    for (topic,) in conn.execute(
        "SELECT course_topic FROM batch_reports "
        "WHERE course_topic IS NOT NULL AND course_topic != ''"
    ):
        key = norm(topic)
        if key:
            topics.add(key)
    for (topic,) in conn.execute(
        "SELECT course_topic FROM course_records "
        "WHERE course_topic IS NOT NULL AND course_topic != ''"
    ):
        key = norm(topic)
        if key:
            topics.add(key)
    return topics


def plan(conn: sqlite3.Connection, root: Path) -> dict:
    dir_courses = collect_dir_courses(root)
    report_topics = collect_report_topics(conn)
    kp_map = collect_report_kps(conn)

    # 只保留报告命中的目录课程
    lessons = []
    for level, dirname, order in dir_courses:
        key = norm(dirname)
        if key not in report_topics:
            continue
        lessons.append({
            "level": level,
            "name": strip_no(dirname),   # 节名去掉序号，便于工作台选课
            "dirname": dirname,
            "order": order,
            "knowledge_points": kp_map.get(key, []),
        })

    # 按 level 顺序、目录序号排序
    level_order = {lv: i for i, lv in enumerate(LEVELS)}
    lessons.sort(key=lambda x: (level_order.get(x["level"], 99), x["order"]))

    chapters: dict[str, list[dict]] = defaultdict(list)
    for lesson in lessons:
        chapters[lesson["level"]].append(lesson)

    return {
        "lessons": lessons,
        "chapters": dict(chapters),
        "report_topics": report_topics,
        "dir_total": len(dir_courses),
    }


def rebuild(conn: sqlite3.Connection, data: dict) -> dict:
    cur = conn.cursor()
    # 只清课程库三级表，不动其他数据
    for table in ("course_lessons", "course_chapters", "course_stages"):
        cur.execute(f"DELETE FROM {table}")

    cur.execute(
        "INSERT INTO course_stages (course_type, name, sort_order) VALUES (?, ?, ?)",
        ("Python", "常规课", 0),
    )
    stage_id = cur.lastrowid

    lesson_count = 0
    kp_count = 0
    for li, level in enumerate(LEVELS):
        chapter_lessons = data["chapters"].get(level, [])
        cur.execute(
            "INSERT INTO course_chapters (stage_id, name, sort_order) VALUES (?, ?, ?)",
            (stage_id, level, li),
        )
        chapter_id = cur.lastrowid
        for oi, lesson in enumerate(chapter_lessons):
            kps = json.dumps(lesson["knowledge_points"], ensure_ascii=False)
            cur.execute(
                "INSERT INTO course_lessons "
                "(chapter_id, name, knowledge_points, content, source, sort_order) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (chapter_id, lesson["name"], kps, "", "batch", oi),
            )
            lesson_count += 1
            kp_count += len(lesson["knowledge_points"])
    conn.commit()
    return {"stage_id": stage_id, "lessons": lesson_count, "kps": kp_count}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只演练不写库")
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="常规课目录")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB, help="数据库路径")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    if not args.root.is_dir():
        raise SystemExit(f"常规课目录不存在: {args.root}")
    if not args.db.exists():
        raise SystemExit(f"数据库不存在: {args.db}")

    conn = sqlite3.connect(str(args.db))
    data = plan(conn, args.root)
    report = {
        "dir_total_lessons": data["dir_total"],
        "report_topics": len(data["report_topics"]),
        "rebuild_lessons": len(data["lessons"]),
        "chapters": {lv: len(cs) for lv, cs in data["chapters"].items()},
        "lessons_with_kp": sum(1 for x in data["lessons"] if x["knowledge_points"]),
        "total_kps": sum(len(x["knowledge_points"]) for x in data["lessons"]),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))

    if args.verbose:
        for level, lessons in data["chapters"].items():
            print(f"\n=== {level} ({len(lessons)} 节) ===")
            for x in lessons:
                print(f"  {x['dirname']} -> {x['name']}  kp={len(x['knowledge_points'])}")

    if args.dry_run:
        print("\n[dry-run] 未写数据库")
        return

    result = rebuild(conn, data)
    print("\n重建完成:", json.dumps(result, ensure_ascii=False))
    conn.close()


if __name__ == "__main__":
    main()
