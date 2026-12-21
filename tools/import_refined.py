"""把 AI 提炼好的讲义 JSON 批量导入课程库数据库。

用法：
  uv run python tools/import_refined.py --subject python
  uv run python tools/import_refined.py --subject python --clear   # 导入前清空该方向的旧数据

读取 data/course_import/<subject>/refined/*.json，按 course_type 分组写入。
"""
from __future__ import annotations

import argparse
import asyncio
import json
from collections import defaultdict
from pathlib import Path

from backend.db import get_session
from backend.services.course_library import import_refined_lessons

WORK_DIR = Path(__file__).resolve().parent.parent / "data" / "course_import"


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--subject", default="python")
    ap.add_argument("--clear", action="store_true", help="导入前清空该方向的旧数据")
    args = ap.parse_args()

    refined = WORK_DIR / args.subject / "refined"
    files = sorted(refined.glob("*.json"))
    if not files:
        print(f"没有找到提炼结果: {refined}")
        return

    by_type: dict[str, list] = defaultdict(list)
    for f in files:
        try:
            d = json.loads(f.read_text())
        except Exception as e:  # noqa: BLE001
            print(f"跳过坏文件 {f.name}: {e}")
            continue
        ct = (d.get("course_type") or args.subject).strip() or args.subject
        by_type[ct].append(d)

    print(f"待导入 {len(files)} 份，课程方向: {list(by_type.keys())}")
    async for session in get_session():
        total = {"stages": 0, "chapters": 0, "lessons": 0, "skipped": 0}
        for ct, lessons in by_type.items():
            r = await import_refined_lessons(session, ct, lessons, args.clear)
            print(f"  {ct}: 阶段 {r['stages']} / 章 {r['chapters']} / 课 {r['lessons']} / 跳过 {r['skipped']}")
            for k in total:
                total[k] += r[k]
        print(f"完成：阶段 {total['stages']} / 章 {total['chapters']} / 课 {total['lessons']} / 跳过 {total['skipped']}")
        break


if __name__ == "__main__":
    asyncio.run(main())
