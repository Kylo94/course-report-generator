#!/usr/bin/env python3
"""阶段报告归档清理工具（备份 → 删除 → 可恢复）。

背景：阶段报告改为「以班级为单位」组织后，历史遗留的 stage_reports
记录形态与新口径不一致，需要归档备份后清理，再按班级重新生成。

本脚本：
  1. 默认（dry-run）：把 stage_reports 全部记录完整导出为 JSON 备份，不改动数据库。
  2. --apply：导出备份后，从数据库删除这些记录。
  3. --restore <备份.json>：从备份文件把记录恢复回数据库（按 id 主键）。

安全设计：
  - 删除前强制先写备份文件，备份失败则中止删除。
  - 备份含所有字段原值，恢复用 INSERT OR REPLACE 保留原始 id。

用法：
  .venv/bin/python tools/archive_stage_reports.py                    # 仅导出备份，不删
  .venv/bin/python tools/archive_stage_reports.py --apply            # 导出备份并删除
  .venv/bin/python tools/archive_stage_reports.py --restore <json>   # 从备份恢复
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
TABLE = "stage_reports"


def _table_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def _fetch_all(conn: sqlite3.Connection) -> list[dict]:
    cols = _table_columns(conn, TABLE)
    rows = conn.execute(f"SELECT {','.join(cols)} FROM {TABLE} ORDER BY id").fetchall()
    return [dict(zip(cols, row)) for row in rows]


def export_backup(conn: sqlite3.Connection, db_path: Path) -> Path:
    records = _fetch_all(conn)
    if not records:
        raise SystemExit("stage_reports 为空，无需导出。")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = BACKUP_DIR / f"stage_reports_{ts}.json"
    payload = {
        "source_db": str(db_path),
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "table": TABLE,
        "count": len(records),
        "columns": list(records[0].keys()),
        "records": records,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def delete_all(conn: sqlite3.Connection) -> int:
    cur = conn.execute(f"DELETE FROM {TABLE}")
    return cur.rowcount


def restore(conn: sqlite3.Connection, backup_path: Path) -> int:
    payload = json.loads(backup_path.read_text(encoding="utf-8"))
    records = payload.get("records", [])
    if not records:
        raise SystemExit("备份文件里没有记录。")
    cols = [c for c in list(records[0].keys()) if c in _table_columns(conn, TABLE)]
    placeholders = ",".join("?" for _ in cols)
    sql = f"INSERT OR REPLACE INTO {TABLE} ({','.join(cols)}) VALUES ({placeholders})"
    conn.executemany(sql, [tuple(r[c] for c in cols) for r in records])
    return len(records)


def main() -> None:
    ap = argparse.ArgumentParser(description="阶段报告归档备份/删除/恢复工具")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB, help="数据库路径")
    ap.add_argument("--apply", action="store_true", help="导出备份后真正删除（默认只导出）")
    ap.add_argument("--restore", type=Path, metavar="JSON", help="从指定备份 JSON 恢复记录")
    args = ap.parse_args()

    conn = sqlite3.connect(args.db)
    try:
        if args.restore:
            n = restore(conn, args.restore)
            conn.commit()
            print(f"已恢复 {n} 条阶段报告（来自 {args.restore.name}）")
            print(f"当前 stage_reports 总数: {conn.execute(f'SELECT COUNT(*) FROM {TABLE}').fetchone()[0]}")
            return

        n = len(_fetch_all(conn))
        print(f"检测到阶段报告记录: {n} 条")

        backup = export_backup(conn, args.db)
        size_kb = backup.stat().st_size / 1024
        print(f"备份已写入: {backup}  ({size_kb:.1f} KB)")

        if not args.apply:
            print("【演练模式】未删除任何数据。确认备份无误后加 --apply 执行删除。")
            return

        deleted = delete_all(conn)
        conn.commit()
        print(f"已删除 {deleted} 条阶段报告")
        print(f"当前 stage_reports 总数: {conn.execute(f'SELECT COUNT(*) FROM {TABLE}').fetchone()[0]}")
        print(f"如需恢复: .venv/bin/python tools/archive_stage_reports.py --restore {backup}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
