#!/usr/bin/env python3
"""按 Python 常规课目录重建课程库（阶段 › 章 › 节）。

只重建 course_stages / course_chapters / course_lessons 三张表；
学生、批量报告、上课记录、评分、成长曲线等数据一律不动。

规则：
- 只导入「导出报告里出现过、且目录里存在」的 Python 课程；
- 合并节（如 4-8.奥特曼历险记）按目录课时编号拆成多节；
- 节名保留序号前缀（如 "1.小火车"、"4.奥特曼历险记"）；
- 知识点、效果图、代码图按报告主题里的课时号分配到对应节；
  效果图取自 run_screenshots，代码图取自 code_screenshots。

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

CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
          "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def cn2num(s: str) -> int | None:
    if s.isdigit():
        return int(s)
    if s in CN_NUM:
        return CN_NUM[s]
    if s.startswith("十"):
        return 10 + CN_NUM.get(s[1:], 0)
    if "十" in s:
        a, b = s.split("十", 1)
        return CN_NUM.get(a, 1) * 10 + CN_NUM.get(b, 0)
    return None


def strip_no(name: str) -> str:
    """去掉目录名的序号前缀：1.小火车 / 15-16.绘制小汽车 / 41 神奇的二维码。"""
    return re.sub(r"^\d+(-\d+)?[\.、\s]+", "", name).strip()


def norm(s: str) -> str:
    """课程名规范化，用于报告主题与目录课程名匹配（不含课时号）。"""
    s = strip_no(s)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"[（(]\d+[)）]$", "", s)
    s = re.sub(r"第?[一二三四五六七八九十\d]+[课节]$", "", s)
    s = re.sub(r"[A-Za-z]+$", "", s) if s.endswith("Demo") else s
    s = re.sub(r"\d+$", "", s)
    return s


def parse_lesson_no(topic: str) -> int | None:
    """从报告主题里提取课时号：第X课 / 第X节 / X / (X) / 结尾数字。"""
    m = re.search(r"第?([一二三四五六七八九十\d]+)[课节]", topic)
    if m:
        return cn2num(m.group(1))
    m = re.search(r"[（(](\d+)[)）]$", topic)
    if m:
        return int(m.group(1))
    m = re.search(r"\s(\d+)$", topic)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)$", topic)
    if m:
        return int(m.group(1))
    return None


def clean_kp(item: str) -> str | None:
    item = re.sub(r"\s+", " ", item).strip()
    if not item or len(item) > 40:
        return None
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


def parse_urls(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        data = json.loads(value)
    except (ValueError, TypeError):
        return []
    if not isinstance(data, list):
        return []
    return [str(x) for x in data if isinstance(x, str) and x.strip()]


def collect_dir_courses(root: Path) -> list[tuple[str, str, int, int]]:
    """返回 (level, 目录名, 起始课时, 结束课时)。单课时目录 start==end。"""
    result: list[tuple[str, str, int, int]] = []
    for level in LEVELS:
        p = root / level
        if not p.is_dir():
            continue
        for d in p.iterdir():
            if not d.is_dir() or d.name.startswith(".") or d.name == "__pycache__":
                continue
            m = re.match(r"^(\d+)(?:-(\d+))?[\.、\s]+", d.name)
            if not m:
                result.append((level, d.name, 999, 999))
                continue
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else start
            result.append((level, d.name, start, end))
    return result


def collect_report_data(conn: sqlite3.Connection) -> dict[str, dict]:
    """按规范化课程名聚合报告数据：知识点、效果图、代码图，以及按课时号的分组。"""
    data: dict[str, dict] = defaultdict(lambda: {
        "kps": [], "effect": [], "code": [], "by_lesson": defaultdict(lambda: {
            "kps": [], "effect": [], "code": []
        }),
    })

    def add(topic, kps, effect, code):
        key = norm(topic)
        if not key:
            return
        bucket = data[key]
        lesson_no = parse_lesson_no(topic)
        targets = [bucket]
        if lesson_no is not None:
            targets.append(bucket["by_lesson"][lesson_no])
        for t in targets:
            for kp in kps:
                if kp not in t["kps"]:
                    t["kps"].append(kp)
            for img in effect:
                if img not in t["effect"]:
                    t["effect"].append(img)
            for img in code:
                if img not in t["code"]:
                    t["code"].append(img)

    rows = conn.execute(
        "SELECT course_topic, knowledge_points, run_screenshots, code_screenshots "
        "FROM batch_reports WHERE course_topic IS NOT NULL AND course_topic != ''"
    ).fetchall()
    for topic, kp, run, code in rows:
        add(topic, parse_kps(kp), parse_urls(run), parse_urls(code))

    rows = conn.execute(
        "SELECT course_topic, knowledge_points FROM course_records "
        "WHERE course_topic IS NOT NULL AND course_topic != ''"
    ).fetchall()
    for topic, kp in rows:
        add(topic, parse_kps(kp), [], [])

    # 递归转普通 dict
    for bucket in data.values():
        bucket["by_lesson"] = dict(bucket["by_lesson"])
    return dict(data)


def plan(conn: sqlite3.Connection, root: Path) -> dict:
    dir_courses = collect_dir_courses(root)
    report_data = collect_report_data(conn)
    report_topics = set(report_data.keys())

    lessons: list[dict] = []
    for level, dirname, start, end in dir_courses:
        key = norm(dirname)
        if key not in report_topics:
            continue
        bucket = report_data[key]
        base = strip_no(dirname)
        # 报告里出现的最小课时号，用于把"第1课"映射到目录起始课时
        report_nos = sorted(bucket["by_lesson"].keys())
        for lesson_no in range(start, end + 1):
            # 报告课时号 -> 目录课时号：按报告中课时序号位置对齐
            idx = lesson_no - start
            report_no = report_nos[idx] if idx < len(report_nos) else (report_nos[-1] if report_nos else None)
            src = bucket["by_lesson"].get(report_no, {}) if report_no is not None else {}
            kps = src.get("kps") or bucket["kps"]
            effect = src.get("effect") or bucket["effect"]
            code = src.get("code") or bucket["code"]
            # 单课时目录不加"第X课"后缀；合并节加
            name = f"{lesson_no}.{base}" if end > start else f"{start}.{base}"
            lessons.append({
                "level": level,
                "name": name,
                "dirname": dirname,
                "order": lesson_no,
                "knowledge_points": kps,
                "showcase_image": effect[0] if effect else None,
                "process_image": code[0] if code else None,
            })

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
    for table in ("course_lessons", "course_chapters", "course_stages"):
        cur.execute(f"DELETE FROM {table}")

    cur.execute(
        "INSERT INTO course_stages (course_type, name, sort_order) VALUES (?, ?, ?)",
        ("Python", "常规课", 0),
    )
    stage_id = cur.lastrowid

    lesson_count = 0
    kp_count = 0
    img_count = 0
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
                "(chapter_id, name, knowledge_points, content, source, sort_order, "
                "default_showcase_image, default_process_image) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (chapter_id, lesson["name"], kps, "", "batch", oi,
                 lesson["showcase_image"], lesson["process_image"]),
            )
            lesson_count += 1
            kp_count += len(lesson["knowledge_points"])
            img_count += bool(lesson["showcase_image"]) + bool(lesson["process_image"])
    conn.commit()
    return {"stage_id": stage_id, "lessons": lesson_count, "kps": kp_count, "images": img_count}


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
        "lessons_with_showcase": sum(1 for x in data["lessons"] if x["showcase_image"]),
        "lessons_with_process": sum(1 for x in data["lessons"] if x["process_image"]),
        "total_kps": sum(len(x["knowledge_points"]) for x in data["lessons"]),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))

    if args.verbose:
        for level, lessons in data["chapters"].items():
            print(f"\n=== {level} ({len(lessons)} 节) ===")
            for x in lessons:
                flags = ("图" if x["showcase_image"] else "-") + ("/" if x["process_image"] else "-")
                print(f"  {x['dirname']:22} -> {x['name']:22} kp={len(x['knowledge_points']):2d} {flags}")

    if args.dry_run:
        print("\n[dry-run] 未写数据库")
        return

    result = rebuild(conn, data)
    print("\n重建完成:", json.dumps(result, ensure_ascii=False))
    conn.close()


if __name__ == "__main__":
    main()
