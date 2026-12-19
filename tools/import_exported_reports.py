#!/usr/bin/env python3
"""从已导出的课程报告（PDF / Word）回填：课程库、学生、上课记录、知识点与成长档案。

这是一个**独立于 Web 程序**的离线脚本：不启动 FastAPI、不调用 AI，直接用 sqlite3
读写项目的 data/app.db。已有的学生 / 批量报告 / 课程记录会按名称或文件名中的 ID 合并，
不会被覆盖。

依赖（按需安装，缺哪种格式就装哪种）：
    uv pip install pypdf python-docx --python .venv/bin/python

常用用法：
    # 先演练，不写真实库
    .venv/bin/python tools/import_exported_reports.py --dry-run --limit 20

    # 正式回填批量报告（默认跳过单份报告）
    .venv/bin/python tools/import_exported_reports.py

    # 连单份报告一起导入，并指定写入班级
    .venv/bin/python tools/import_exported_reports.py --include-single --class-id 2

    # 为没有五维评分的旧报告补一个占位分（谨慎，会生成虚构评分）
    .venv/bin/python tools/import_exported_reports.py --default-score 3

说明：
- 旧报告里没有五维评分，默认不会生成 score_records；成长曲线的“时间线 / 知识点 / 课评”
  会显示，五维分数仍为空。只有显式传 --default-score 才会写入占位分。
- 文件名 batch_report_{batch_id}_{student_id}_{timestamp}.pdf 里的 ID 会优先用于匹配
  现有数据库，避免同名学生误合并。
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DATE_RE = re.compile(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})")
BATCH_FILE_RE = re.compile(
    r"^batch_report_(\d+)_(\d+)_(\d{8})_(\d{6})\.(pdf|docx)$", re.I
)
SINGLE_FILE_RE = re.compile(r"^report_(\d+)_(\d{8})_(\d{6})\.(pdf|docx)$", re.I)

SECTION_WORDS = (
    "本节课知识点", "知识点", "项目运行效果", "作品展示", "作品图", "过程图",
    "课程内容详解", "内容详解", "本节课回顾", "代码展示", "核心词汇", "单词学习",
    "能力提升", "成长描述", "课后作业", "作业布置", "学生评价", "评价与作业",
    "思路提示", "课后", "总结", "运行截图位置", "占位",
)
ICON_PREFIXES = ("◆", "▸", "🚀", "🎯", "📖", "💪", "⭐", "📚", "💡", "🧩", "🌱", "🖼️", "📝", "📸", "💻")

# PDF 字体偶尔把简体字映射成 CJK 部首补充区的字形（NFKC 无法还原）。
RADICAL_MAP = {
    "⻆": "角", "⻋": "车", "⻜": "飞", "⻔": "门", "⻳": "龟", "⻚": "页",
    "⻓": "长", "⻢": "马", "⻅": "见", "⻛": "风", "⻰": "龙", "⻬": "齐",
    "⻩": "黄", "⻤": "鬼", "⺫": "目", "⺴": "罒", "⻘": "青", "⻄": "西",
}
RADICAL_TABLE = str.maketrans(RADICAL_MAP)

COURSE_TYPE_RULES = (
    ("Python", ("python", "pygame", "turtle")),
    ("C++", ("c++", "cpp", "dev-c", "visual studio")),
    ("单片机", ("arduino", "mixly", "led", "主控板", "单片机", "传感器", "流水灯")),
    ("机器人", ("机器人", "搭建", "乐高", "舵机", "小车")),
    ("Scratch", ("scratch", "图形化", "积木")),
)


@dataclass
class ReportData:
    path: Path
    student_name: str = ""
    course_date: str = ""
    course_topic: str = ""
    knowledge_points: list[str] = field(default_factory=list)
    evaluation: str = ""
    ability_improvement: str = ""
    content_items: list[dict[str, str]] = field(default_factory=list)
    homework: dict[str, Any] = field(default_factory=dict)
    batch_id: int | None = None
    student_id_hint: int | None = None
    record_id_hint: int | None = None
    is_single: bool = False
    parse_notes: list[str] = field(default_factory=list)


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def norm(value: str | None) -> str:
    """统一 PDF 提取时常见的兼容汉字 / 全角空格。"""
    if not value:
        return ""
    value = unicodedata.normalize("NFKC", value).translate(RADICAL_TABLE)
    return value.replace("\u3000", " ").strip()


def clean_line(line: str) -> str:
    s = norm(line)
    s = re.sub(r"^[◆▸\s]+", "", s)
    s = re.sub(r"^(🚀|🎯|📖|💪|⭐|📚|💡|🧩|🌱|🖼️|📝|📸|💻)\s*", "", s)
    return s.strip()


def is_section_line(s: str) -> bool:
    return any(w in s for w in SECTION_WORDS)


def parse_date(text: str, fallback: str = "") -> str:
    m = DATE_RE.search(text)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return fallback


def split_knowledge_points(lines: list[str]) -> list[str]:
    """把候选行规整成知识点列表。"""
    result: list[str] = []
    for raw in lines:
        s = clean_line(raw)
        if not s or is_section_line(s):
            continue
        compact = re.sub(r"\s+", "", s).upper()
        if "COURSEREPORT" in compact or any(x in s for x in ("截图位置", "占位", "暂未生成")):
            continue
        if len(s) < 2 or len(s) > 80:
            continue
        # “变量 循环”这类短词并列才拆开；长短语保留原样。
        parts = s.split()
        if 1 < len(parts) <= 6 and all(len(p) <= 5 for p in parts):
            # “内 容 详 解”是 PDF 拆字的标题，不是知识点。
            if all(len(p) == 1 for p in parts) and is_section_line("".join(parts)):
                continue
            result.extend(parts)
        else:
            result.append(s)
    # 去重保序
    return list(dict.fromkeys(result))


def read_pdf(path: Path) -> tuple[str, list[str], list]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise SystemExit("读取 PDF 需要 pypdf：uv pip install pypdf --python .venv/bin/python") from exc
    reader = PdfReader(str(path))
    chunks: list[str] = []
    for page in reader.pages:
        chunks.append(page.extract_text() or "")
    text = norm("\n".join(chunks))
    return text, text.splitlines(), []


def read_docx(path: Path) -> tuple[str, list[str], list]:
    """按文档顺序返回段落与表格，避免把作业/评价混进知识点。"""
    try:
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:
        raise SystemExit("读取 Word 需要 python-docx：uv pip install python-docx --python .venv/bin/python") from exc
    doc = Document(str(path))
    blocks: list[tuple[str, Any]] = []
    parts: list[str] = []
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            value = Paragraph(child, doc).text
            blocks.append(("p", value))
            parts.append(value)
        elif child.tag.endswith("}tbl"):
            rows = [[c.text.strip() for c in row.cells] for row in Table(child, doc).rows]
            blocks.append(("table", rows))
            parts.append(" | ".join(" ".join(r) for r in rows))
    text = norm("\n".join(parts))
    return text, text.splitlines(), blocks


def docx_after(blocks: list, keyword: str, stop: tuple[str, ...] = ()) -> str:
    """取 Word 中某个标题之后的第一段非表格文本 / 表格内容。"""
    active = False
    for kind, value in blocks:
        if kind == "p":
            if keyword in value:
                active = True
                continue
            if active and value.strip():
                if stop and any(k in value for k in stop):
                    break
                return norm(value)
        elif kind == "table" and active:
            cells = [c for row in value for c in row if c.strip()]
            if cells:
                return norm(" ".join(cells))
    return ""


def docx_tables_after(blocks: list, keyword: str, stop: tuple[str, ...]) -> list[list[str]]:
    active = False
    rows: list[list[str]] = []
    for kind, value in blocks:
        if kind == "p":
            if keyword in value:
                active = True
                continue
            if active and any(k in value for k in stop):
                break
        elif kind == "table" and active:
            rows.extend(value)
    return rows


def parse_report(path: Path) -> ReportData:
    name = path.name
    data = ReportData(path=path)
    m = BATCH_FILE_RE.match(name)
    if m:
        data.batch_id = int(m.group(1))
        data.student_id_hint = int(m.group(2))
        data.course_date = f"{m.group(3)[:4]}-{m.group(3)[4:6]}-{m.group(3)[6:8]}"
    else:
        m2 = SINGLE_FILE_RE.match(name)
        if m2:
            data.is_single = True
            data.record_id_hint = int(m2.group(1))
            data.course_date = f"{m2.group(2)[:4]}-{m2.group(2)[4:6]}-{m2.group(2)[6:8]}"

    if path.suffix.lower() == ".pdf":
        text, lines, blocks = read_pdf(path)
    else:
        text, lines, blocks = read_docx(path)

    # 标题：第一条有效行
    for line in lines:
        s = clean_line(line)
        if s and not is_section_line(s) and not DATE_RE.search(s):
            data.course_topic = s[:64]
            break

    # 学生与日期：优先从“学生... | ...日期”行解析
    for line in lines[:25]:
        s = clean_line(line)
        if "学生" not in s or "评价" in s or "管理" in s:
            continue
        seg = s.split("学生", 1)[1]
        seg = seg.replace("姓名", "", 1).strip(" :：|｜")
        candidate = re.split(r"[|｜\s]", seg)[0]
        if 1 < len(candidate) <= 16 and not is_section_line(candidate):
            data.student_name = candidate
        break
    data.course_date = parse_date("\n".join(lines[:25]), data.course_date)

    # 知识点：Word 按“本节课知识点”小节取表格；PDF 取首页候选行
    if blocks:
        kp_rows = docx_tables_after(
            blocks, "本节课知识点", ("项目运行效果", "作品展示", "课程内容详解")
        )
        kp_cells = [c for row in kp_rows for c in row]
        data.knowledge_points = split_knowledge_points(kp_cells[:20])
    else:
        head: list[str] = []
        for line in lines[:35]:
            s = clean_line(line)
            if not s or is_section_line(s):
                continue
            if "COURSE REPORT" in s or "截图位置" in s:
                continue
            if s == data.course_topic or s == data.student_name:
                continue
            if "学生" in s or DATE_RE.search(s):
                continue
            compact = re.sub(r"\s+", "", s)
            if compact and (compact in SECTION_WORDS or is_section_line(compact)):
                if head:
                    break
                continue
            head.append(s)
        data.knowledge_points = split_knowledge_points(head[:12])

    # 评价：Word 取“学生评价”后紧邻的表格；PDF 取标题后的段落
    eval_text = ""
    if blocks:
        eval_text = docx_after(blocks, "学生评价", ("课后作业", "作业布置"))
    if not eval_text:
        for i, line in enumerate(lines):
            if "学生评价" in line:
                follow: list[str] = []
                for nxt in lines[i + 1:i + 16]:
                    s = clean_line(nxt)
                    if not s:
                        continue
                    if is_section_line(s) and "评价" not in s:
                        break
                    follow.append(s)
                eval_text = "\n".join(follow)
                break
    data.evaluation = norm(eval_text)

    # 能力提升 / 内容详解 / 作业：尽力提取，缺失留空
    def section_after(keyword: str, limit: int = 10) -> str:
        for i, line in enumerate(lines):
            if keyword in line:
                parts_out: list[str] = []
                for nxt in lines[i + 1:i + limit + 1]:
                    s = clean_line(nxt)
                    if not s:
                        continue
                    if is_section_line(s) and keyword not in s:
                        break
                    parts_out.append(s)
                return "\n".join(parts_out)
        return ""

    if blocks:
        data.ability_improvement = norm(
            docx_after(blocks, "能力提升", ("课后作业", "学生评价"))
        )
        detail_rows = docx_tables_after(
            blocks, "课程内容详解", ("代码展示", "核心词汇", "能力提升", "学生评价")
        )
        detail_texts = [" ".join(c for c in row if c.strip()) for row in detail_rows]
        data.content_items = [
            {"kp": "", "text": norm(t)} for t in detail_texts if norm(t)
        ]
        homework = docx_after(blocks, "课后作业", ("学生评价",))
    else:
        data.ability_improvement = norm(section_after("能力提升"))
        detail = section_after("内容详解")
        if detail:
            data.content_items = [{"kp": "", "text": detail}]
        homework = section_after("课后作业")
    if homework:
        data.homework = {"goal": homework[:500]}

    if not data.student_name:
        data.parse_notes.append("未识别学生姓名")
    if not data.course_topic:
        data.parse_notes.append("未识别课程主题")
    if not data.knowledge_points:
        data.parse_notes.append("未识别知识点")
    return data


def guess_course_type(text: str) -> str:
    low = text.lower()
    for course_type, keywords in COURSE_TYPE_RULES:
        if any(k in low for k in keywords):
            return course_type
    return "未分类"


def jdump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def jload(value: Any, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


class Importer:
    def __init__(self, conn: sqlite3.Connection, args: argparse.Namespace):
        self.conn = conn
        self.args = args
        self.stats: dict[str, int] = {
            "files_scanned": 0, "files_parsed": 0, "files_skipped": 0,
            "students_created": 0, "students_matched": 0,
            "lessons_created": 0, "lessons_updated": 0,
            "batches_created": 0, "batches_updated": 0,
            "records_created": 0, "scores_inserted": 0,
        }
        self.class_id = self._resolve_class()
        self.class_name = self._class_name(self.class_id)
        self.dimensions = [
            r[0] for r in self.conn.execute(
                "SELECT id FROM dimensions WHERE is_active=1 ORDER BY sort_order,id"
            ).fetchall()
        ]
        self.stage_cache: dict[tuple[str, str], int] = {}
        self.chapter_cache: dict[tuple[int, str], int] = {}
        self.lesson_cache: dict[tuple[int, str], int] = {}

    def _class_name(self, class_id: int) -> str:
        row = self.conn.execute("SELECT name FROM classes WHERE id=?", (class_id,)).fetchone()
        return row[0] if row else ""

    def _resolve_class(self) -> int:
        if self.args.class_id:
            row = self.conn.execute("SELECT id FROM classes WHERE id=?", (self.args.class_id,)).fetchone()
            if not row:
                raise SystemExit(f"班级不存在: id={self.args.class_id}")
            return int(row[0])
        row = self.conn.execute(
            "SELECT id FROM classes WHERE name=? ORDER BY id LIMIT 1", (self.args.import_class,)
        ).fetchone()
        if row:
            return int(row[0])
        cur = self.conn.execute(
            "INSERT INTO classes(name, sort_order, created_at, updated_at) "
            "VALUES (?, 999, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
            (self.args.import_class,),
        )
        return int(cur.lastrowid)

    def _get_or_create_student(self, report: ReportData) -> int:
        sid = report.student_id_hint
        if sid:
            row = self.conn.execute("SELECT id FROM students WHERE id=?", (sid,)).fetchone()
            if row:
                self.stats["students_matched"] += 1
                return int(row[0])
        if report.student_name:
            row = self.conn.execute(
                "SELECT id FROM students WHERE name=? ORDER BY id LIMIT 1", (report.student_name,)
            ).fetchone()
            if row:
                self.stats["students_matched"] += 1
                return int(row[0])
        cur = self.conn.execute(
            "INSERT INTO students(name, base_level, characteristics, class_id, created_at, updated_at) "
            "VALUES (?, '入门', '[]', ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
            (report.student_name or "未识别学生", self.class_id),
        )
        self.stats["students_created"] += 1
        return int(cur.lastrowid)

    def _get_stage(self, course_type: str, stage_name: str) -> int:
        key = (course_type, stage_name)
        if key in self.stage_cache:
            return self.stage_cache[key]
        row = self.conn.execute(
            "SELECT id FROM course_stages WHERE course_type=? AND name=?", key
        ).fetchone()
        if row:
            sid = int(row[0])
        else:
            cur = self.conn.execute(
                "INSERT INTO course_stages(course_type,name,sort_order,created_at) "
                "VALUES (?,?,0,CURRENT_TIMESTAMP)", (course_type, stage_name)
            )
            sid = int(cur.lastrowid)
        self.stage_cache[key] = sid
        return sid

    def _get_chapter(self, stage_id: int, name: str) -> int:
        key = (stage_id, name)
        if key in self.chapter_cache:
            return self.chapter_cache[key]
        row = self.conn.execute(
            "SELECT id FROM course_chapters WHERE stage_id=? AND name=?", key
        ).fetchone()
        if row:
            cid = int(row[0])
        else:
            cur = self.conn.execute(
                "INSERT INTO course_chapters(stage_id,name,sort_order,created_at) "
                "VALUES (?,?,0,CURRENT_TIMESTAMP)", key
            )
            cid = int(cur.lastrowid)
        self.chapter_cache[key] = cid
        return cid

    def _ensure_lesson(self, report: ReportData) -> int | None:
        if not report.course_topic:
            return None
        hint = " ".join([report.course_topic, *report.knowledge_points])
        course_type = guess_course_type(hint)
        stage_id = self._get_stage(course_type, self.args.stage_name)
        chapter_id = self._get_chapter(stage_id, self.args.chapter_name)
        key = (chapter_id, report.course_topic)
        if key in self.lesson_cache:
            lid = self.lesson_cache[key]
            created = False
        else:
            row = self.conn.execute(
                "SELECT id FROM course_lessons WHERE chapter_id=? AND name=?", key
            ).fetchone()
            if row:
                lid = int(row[0])
                created = False
            else:
                cur = self.conn.execute(
                    "INSERT INTO course_lessons(chapter_id,name,knowledge_points,content,source,"
                    "sort_order,created_at,updated_at) VALUES (?,?,?,?, 'auto',0,"
                    "CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
                    (chapter_id, report.course_topic, jdump(report.knowledge_points),
                     report.ability_improvement or ""),
                )
                lid = int(cur.lastrowid)
                created = True
            self.lesson_cache[key] = lid
        if created:
            self.stats["lessons_created"] += 1
        else:
            row = self.conn.execute(
                "SELECT knowledge_points, content FROM course_lessons WHERE id=?", (lid,)
            ).fetchone()
            old_kps = jload(row[0], []) if row else []
            old_content = row[1] if row else ""
            merged = list(dict.fromkeys([*old_kps, *report.knowledge_points]))
            changed = merged != old_kps or (not old_content and report.ability_improvement)
            if changed:
                self.conn.execute(
                    "UPDATE course_lessons SET knowledge_points=?, content=?, updated_at=CURRENT_TIMESTAMP "
                    "WHERE id=?",
                    (jdump(merged), old_content or report.ability_improvement or "", lid),
                )
                self.stats["lessons_updated"] += 1
        return lid

    def _find_batch(self, report: ReportData) -> sqlite3.Row | None:
        if report.batch_id:
            row = self.conn.execute(
                "SELECT * FROM batch_reports WHERE id=?", (report.batch_id,)
            ).fetchone()
            if row:
                return row
        if report.course_date and report.course_topic:
            return self.conn.execute(
                "SELECT * FROM batch_reports WHERE course_date=? AND course_topic=? "
                "ORDER BY id LIMIT 1",
                (report.course_date, report.course_topic),
            ).fetchone()
        return None

    def _ensure_batch(self, report: ReportData, student_id: int) -> int:
        row = self._find_batch(report)
        evals = jload(row["evaluations"], {}) if row else {}
        if not isinstance(evals, dict):
            evals = {}
        key = str(student_id)
        existing = evals.get(key)
        existing_text = ""
        if isinstance(existing, dict):
            existing_text = existing.get("evaluation", "")
        elif isinstance(existing, str):
            existing_text = existing
        if not existing_text and report.evaluation:
            evals[key] = {
                "name": report.student_name or evals.get(key, {}).get("name", ""),
                "evaluation": report.evaluation,
            }

        if row is None:
            cur = self.conn.execute(
                "INSERT INTO batch_reports(class_id,class_name,course_date,course_topic,"
                "project_folder,knowledge_points,ability_improvement,content_items,homework,"
                "vocabulary,evaluations,template_id,teacher_observation,status,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
                (
                    self.class_id, self.class_name, report.course_date, report.course_topic,
                    "", jdump(report.knowledge_points), report.ability_improvement,
                    jdump(report.content_items) if report.content_items else None,
                    jdump(report.homework) if report.homework else None,
                    None, jdump(evals), "classic", "", "finalized",
                ),
            )
            self.stats["batches_created"] += 1
            return int(cur.lastrowid)

        batch_id = int(row["id"])
        updates: dict[str, Any] = {"evaluations": jdump(evals)}
        old_kps = jload(row["knowledge_points"], [])
        if not isinstance(old_kps, list):
            old_kps = []
        merged_kps = list(dict.fromkeys([*old_kps, *report.knowledge_points]))
        if merged_kps != old_kps:
            updates["knowledge_points"] = jdump(merged_kps)
        if not row["course_date"] and report.course_date:
            updates["course_date"] = report.course_date
        if not row["course_topic"] and report.course_topic:
            updates["course_topic"] = report.course_topic
        if not row["ability_improvement"] and report.ability_improvement:
            updates["ability_improvement"] = report.ability_improvement
        if not row["content_items"] and report.content_items:
            updates["content_items"] = jdump(report.content_items)
        if not row["homework"] and report.homework:
            updates["homework"] = jdump(report.homework)
        if row["status"] != "finalized":
            updates["status"] = "finalized"
        if updates:
            sets = ", ".join(f"{k}=?" for k in updates)
            self.conn.execute(
                f"UPDATE batch_reports SET {sets}, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (*updates.values(), batch_id),
            )
            self.stats["batches_updated"] += 1
        return batch_id

    def _ensure_course_record(self, report: ReportData, student_id: int) -> None:
        if not report.course_date or not report.course_topic:
            return
        row = self.conn.execute(
            "SELECT id FROM course_records WHERE student_id=? AND course_date=? AND course_topic=? "
            "ORDER BY id LIMIT 1",
            (student_id, report.course_date, report.course_topic),
        ).fetchone()
        if row:
            return
        self.conn.execute(
            "INSERT INTO course_records(student_id,course_date,course_topic,project_folder,"
            "knowledge_points,ability_improvement,content_items,homework,vocabulary,evaluation,"
            "status,template_id,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?, 'archived','classic',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
            (
                student_id, report.course_date, report.course_topic, "",
                jdump(report.knowledge_points), report.ability_improvement,
                jdump(report.content_items) if report.content_items else None,
                jdump(report.homework) if report.homework else None,
                None, report.evaluation,
            ),
        )
        self.stats["records_created"] += 1

    def _ensure_scores(self, batch_id: int, student_id: int) -> None:
        if self.args.default_score is None:
            return
        for dim_id in self.dimensions:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO score_records(student_id,batch_id,dimension_id,score,"
                "created_at,updated_at) VALUES (?,?,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
                (student_id, batch_id, dim_id, self.args.default_score),
            )
            self.stats["scores_inserted"] += cur.rowcount

    def process(self, report: ReportData) -> None:
        student_id = self._get_or_create_student(report)
        # 课程库不由本脚本重建：报告主题不等于课程（会混入学生名/其他语言）。
        # 课程库请用 tools/rebuild_python_courses.py 按 Python 常规课目录重建。
        if self.args.write_courses:
            self._ensure_lesson(report)
        batch_id = self._ensure_batch(report, student_id)
        self._ensure_course_record(report, student_id)
        self._ensure_scores(batch_id, student_id)


def iter_report_files(reports_dir: Path, include_single: bool) -> list[Path]:
    files = []
    for path in sorted(reports_dir.rglob("*")):
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() not in (".pdf", ".docx"):
            continue
        name = path.name
        if name.startswith("stage_report_"):
            continue
        if SINGLE_FILE_RE.match(name) and not include_single:
            continue
        if not BATCH_FILE_RE.match(name) and not SINGLE_FILE_RE.match(name):
            continue
        files.append(path)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reports-dir", default="data/reports", help="报告文件目录（默认 data/reports）")
    parser.add_argument("--db", default="data/app.db", help="SQLite 数据库路径（默认 data/app.db）")
    parser.add_argument("--class-id", type=int, default=None, help="导入到指定班级 ID；不传则自动创建/复用“报告导入”班级")
    parser.add_argument("--import-class", default="报告导入", help="自动创建的班级名称")
    parser.add_argument("--course-type", default="", help="强制课程类型；不传则按课程名/知识点推断")
    parser.add_argument("--stage-name", default="报告导入", help="课程库阶段名称（仅 --write-courses 时生效）")
    parser.add_argument("--chapter-name", default="报告恢复课程", help="课程库章名称（仅 --write-courses 时生效）")
    parser.add_argument("--write-courses", action="store_true",
                        help="按报告主题写课程库（默认关闭）。课程库请用 rebuild_python_courses.py 按目录重建，避免混入学生名/其他语言")
    parser.add_argument("--include-single", action="store_true", help="同时导入 report_*.pdf/docx 单份报告（多为测试数据）")
    parser.add_argument("--default-score", type=float, default=None, help="为旧报告补五维占位分（0-5，谨慎使用）")
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 个文件（0=全部）")
    parser.add_argument("--dry-run", action="store_true", help="在数据库副本上演练，不写真实库")
    parser.add_argument("--verbose", action="store_true", help="逐文件输出解析结果")
    args = parser.parse_args()

    if args.default_score is not None and not (0 <= args.default_score <= 5):
        parser.error("--default-score 必须在 0 到 5 之间")

    reports_dir = Path(args.reports_dir).expanduser().resolve()
    db_path = Path(args.db).expanduser().resolve()
    if not reports_dir.is_dir():
        raise SystemExit(f"报告目录不存在: {reports_dir}")
    if not db_path.is_file():
        raise SystemExit(f"数据库不存在: {db_path}")

    tmp_copy: Path | None = None
    work_db = db_path
    if args.dry_run:
        fd, tmp_name = tempfile.mkstemp(prefix="crg-report-import-", suffix=".db")
        tmp_copy = Path(tmp_name)
        shutil.copy2(db_path, tmp_copy)
        work_db = tmp_copy
        log(f"[dry-run] 使用数据库副本: {tmp_copy}")

    files = iter_report_files(reports_dir, args.include_single)
    if args.limit:
        files = files[:args.limit]
    log(f"待处理报告文件: {len(files)}")

    conn = sqlite3.connect(str(work_db))
    conn.row_factory = sqlite3.Row
    importer = Importer(conn, args)
    importer.stats["files_scanned"] = len(files)

    for path in files:
        try:
            report = parse_report(path)
        except SystemExit:
            raise
        except Exception as exc:
            importer.stats["files_skipped"] += 1
            log(f"跳过（解析失败）: {path.name}: {exc}")
            continue
        importer.stats["files_parsed"] += 1
        if args.verbose:
            log(
                f"{path.name} -> 学生={report.student_name!r} 日期={report.course_date} "
                f"课程={report.course_topic!r} 知识点={len(report.knowledge_points)} "
                f"评价={len(report.evaluation)}字 {' | '.join(report.parse_notes)}"
            )
        importer.process(report)
        conn.commit()

    conn.close()
    if tmp_copy:
        tmp_copy.unlink(missing_ok=True)

    print(json.dumps(importer.stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
