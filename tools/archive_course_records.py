#!/usr/bin/env python3
"""归档 course_records 清理工具（备份 → 删除 → 可恢复）。

背景：早期从 PDF/Word 回填历史报告时，同一份报告被双写到 batch_reports
（成长档案/导出真正使用的表）和 course_records（status=archived）。
这些归档不参与任何程序功能，但会刷屏草稿管理列表。

本脚本：
  1. 默认（dry-run）：把 course_records 中 status=archived 的全部记录
     完整导出为 JSON 备份（含所有字段原值），不改动数据库。
  2. --apply：导出备份后，从数据库删除这些归档记录。
  3. --restore <备份.json>：从备份文件把记录恢复回数据库（按 id 主键）。

安全设计：
  - 删除前强制先写备份文件，备份失败则中止删除。
  - 只删 status='archived' 的记录，其它状态一律不动。
  - 恢复时用 INSERT OR REPLACE，保留原始 id；若 id 冲突会覆盖，
    因此恢复前请确认目标库未写入新的同 id 记录。

用法：
  .venv/bin/python tools/archive_course_records.py                 # 仅导出备份，不删
  .venv/bin/python tools/archive_course_records.py --apply         # 导出备份并删除
  .venv/bin/python tools/archive_course_records.py --restore <json>  # 从备份恢复
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "app.db"
BACKUP_DIR = ROOT / "data" / "archives"
ARCHIVED_STATUS = "archived"


def _table_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def _fetch_archived(conn: sqlite3.Connection) -> list[dict]:
    cols = _table_columns(conn, "course_records")
    rows = conn.execute(
        f"SELECT {','.join(cols)} FROM course_records WHERE status=? ORDER BY id",
        (ARCHIVED_STATUS,),
    ).fetchall()
    return [dict(zip(cols, row)) for row in rows]


def export_backup(conn: sqlite3.Connection, db_path: Path) -> Path:
    records = _fetch_archived(conn)
    if not records:
        raise SystemExit("没有 status=archived 的记录，无需导出。")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = BACKUP_DIR / f"course_records_archived_{ts}.json"
    payload = {
        "source_db": str(db_path),
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "table": "course_records",
        "status": ARCHIVED_STATUS,
        "count": len(records),
        "columns": list(records[0].keys()),
        "records": records,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def delete_archived(conn: sqlite3.Connection) -> int:
    cur = conn.execute("DELETE FROM course_records WHERE status=?", (ARCHIVED_STATUS,))
    return cur.rowcount


def restore(conn: sqlite3.Connection, backup_path: Path) -> int:
    payload = json.loads(backup_path.read_text(encoding="utf-8"))
    records = payload.get("records", [])
    if not records:
        raise SystemExit("备份文件里没有记录。")
    cols = list(records[0].keys())
    placeholders = ",".join("?" for _ in cols)
    sql = f"INSERT OR REPLACE INTO course_records ({','.join(cols)}) VALUES ({placeholders})"
    conn.executemany(sql, [tuple(r[c] for c in cols) for r in records])
    return len(records)


def main() -> None:
    ap = argparse.ArgumentParser(description="归档 course_records 备份/删除/恢复工具")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB, help="数据库路径")
    ap.add_argument("--apply", action="store_true", help="导出备份后真正删除（默认只导出）")
    ap.add_argument("--restore", type=Path, metavar="JSON", help="从指定备份 JSON 恢复记录")
    args = ap.parse_args()

    conn = sqlite3.connect(args.db)
    try:
        if args.restore:
            n = restore(conn, args.restore)
            conn.commit()
            print(f"已恢复 {n} 条归档记录（来自 {args.restore.name}）")
            print(f"当前 course_records 总数: {conn.execute('SELECT COUNT(*) FROM course_records').fetchone()[0]}")
            return

        n = len(_fetch_archived(conn))
        print(f"检测到 status=archived 的归档记录: {n} 条")

        backup = export_backup(conn, args.db)
        size_mb = backup.stat().st_size / 1024 / 1024
        print(f"备份已写入: {backup}  ({size_mb:.2f} MB)")

        if not args.apply:
            print("【演练模式】未删除任何数据。确认备份无误后加 --apply 执行删除。")
            return

        deleted = delete_archived(conn)
        conn.commit()
        print(f"已删除 {deleted} 条归档记录")
        print(f"当前 course_records 总数: {conn.execute('SELECT COUNT(*) FROM course_records').fetchone()[0]}")
        print(f"如需恢复: .venv/bin/python tools/archive_course_records.py --restore {backup}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
