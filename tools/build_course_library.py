"""从瓦力工厂在线 PPT 建立课程库。

三个阶段（可分别执行，均支持断点续传）：
  crawl  遍历 data 目录下的 ppt.url，用浏览器逐页抓取正文 + 备注，落盘为讲义 JSON。
  refine 调用 DeepSeek 把每份讲义提炼成结构化字段（知识点/目标/过程/作业/词汇/练习）。
  stats  查看抓取/提炼进度。

用法示例：
  uv run python tools/build_course_library.py crawl --root /path/to/data --subject python --workers 4
  uv run python tools/build_course_library.py crawl --root /path/to/data --subject python --limit 10   # 试点
  uv run python tools/build_course_library.py refine --subject python --limit 10
  uv run python tools/build_course_library.py stats --subject python

中间产物默认写入 data/course_import/<subject>/ ：
  raw/<id>.json      抓取的讲义（含目录路径、逐页正文、备注）
  refined/<id>.json  AI 提炼的结构化字段
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
import time
from pathlib import Path

# ---------- 常量 ----------

# 从 URL 里提取腾讯文档 file id，作为稳定 key
FILE_ID_RE = re.compile(r"/office/p/([^?]+)")

# 每页正文提取脚本：取主舞台（非缩略图）svg 的 tspan
EXTRACT_PAGE_JS = r"""() => {
  const mainSvg = [...document.querySelectorAll('svg')]
    .filter(s => !s.closest('#thumbnail'))
    .find(s => s.querySelectorAll('tspan').length);
  const text = mainSvg
    ? [...mainSvg.querySelectorAll('tspan')].map(t => (t.textContent || '').trim()).filter(Boolean)
    : [];
  const ta = document.querySelector('#remark_eidt') || document.querySelector('.wpp_remark_container textarea');
  const note = ta ? (ta.value || ta.textContent || '').trim() : '';
  return { text, note };
}"""

REFINE_SYSTEM = """你是少儿编程课程教研助手。根据一节课的 PPT 讲义文字（逐页正文 + 讲师备注），提炼出用于生成家长课程报告的结构化信息。
只输出 JSON，不要任何解释、不要 markdown 代码块。字段要求：
{
  "name": "课程名称（简洁，如：第1课 神奇的二维码）",
  "objectives": ["学习目标，2-4条，每条一句，面向孩子应掌握的能力/知识"],
  "knowledge_points": ["知识点/技术点，3-8条，简短名词或短语，如：变量、赋值号、坐标、goto语句"],
  "process": "上课过程描述，150-300字，连贯段落，概括这节课怎么讲、孩子做什么、有哪些环节",
  "homework": "课后作业，1-3句，描述需要孩子课后完成的任务",
  "vocabulary": ["本课涉及的英文单词/专业词汇，2-8条，没有则空数组"],
  "exercises": ["课后练习题或思考题，1-5条，没有则空数组"]
}
务必基于讲义原文，不要编造讲义里完全没有的内容。若某字段原文没有依据，用空字符串或空数组。"""

DEFAULT_ROOT = Path("/Users/kylo/Documents/Workspace/project/wali/wali-courseware/data")
WORK_DIR = Path(__file__).resolve().parent.parent / "data" / "course_import"


def subject_dir(subject: str) -> Path:
    return WORK_DIR / subject


def raw_dir(subject: str) -> Path:
    p = subject_dir(subject) / "raw"
    p.mkdir(parents=True, exist_ok=True)
    return p


def refined_dir(subject: str) -> Path:
    p = subject_dir(subject) / "refined"
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_url(path: Path) -> str:
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("URL="):
            return line.split("=", 1)[1].strip()
    return ""


def make_key(url: str, rel: str) -> str:
    m = FILE_ID_RE.search(url)
    base = m.group(1) if m else hashlib.md5(url.encode()).hexdigest()
    return re.sub(r"[^A-Za-z0-9_-]", "_", base)[:80]


def parse_path(rel_path: str) -> dict:
    """把 ppt.url 的相对路径解析成课程树层级。

    rel 形如 python/常规课1.0/Python Level 1/一单元/第1课 xxx/ppt.url
    parts = [python, 常规课1.0, Python Level 1, 一单元, 第1课 xxx, ppt.url]
    course_type = parts[0]
    stage = parts[1]                       (常规课1.0 / 假期班 / Demo课 ...)
    chapter = parts[2] 若存在              (Python Level 1 / 主题一 ...)
    lesson  = 最后一个目录名                (第1课 xxx)
    """
    parts = Path(rel_path).parts
    parts = [p for p in parts if p not in ("ppt.url",)]
    if not parts:
        return {}
    course_type = parts[0]
    stage = parts[1] if len(parts) > 1 else "未分组"
    # 中间层（stage 与 lesson 之间）合并为章名，保留完整层级信息
    middle = parts[2:-1] if len(parts) > 3 else (parts[2:3] if len(parts) == 3 else [])
    chapter = " / ".join(middle) if middle else "未分组"
    lesson = parts[-1] if len(parts) > 1 else course_type
    return {
        "course_type": course_type,
        "stage": stage,
        "chapter": chapter,
        "lesson": lesson,
        "source_path": rel_path,
    }


# ---------- crawl ----------

async def _eval_retry(page, expr: str, retries: int = 3) -> object:
    """evaluate 带重试，规避 PPT 加载期上下文短暂失效。"""
    last = None
    for i in range(retries):
        try:
            return await page.evaluate(expr)
        except Exception as e:  # noqa: BLE001
            last = e
            await page.wait_for_timeout(600 * (i + 1))
    raise last


async def crawl_one(page, url: str, wait_ms: int) -> dict:
    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
    # 等待核心对象就绪（最多 20 秒），比固定 sleep 更稳
    try:
        await page.wait_for_function(
            "window.APP && window.APP.presentation && window.APP.presentation.getSlideCount() > 0",
            timeout=20000,
        )
    except Exception:
        pass
    await page.wait_for_timeout(min(wait_ms, 3000))

    count = 0
    try:
        count = await _eval_retry(page, "window.APP.presentation.getSlideCount()")
    except Exception:
        count = 0
    if not count:
        try:
            count = await _eval_retry(
                page, "document.querySelectorAll('.thumbnail_view g[id^=\"s_\"]').length"
            )
        except Exception:
            count = 0
    count = max(int(count or 0), 1)
    first_note = ""
    pages = []
    for i in range(count):
        data = await _eval_retry(page, EXTRACT_PAGE_JS)
        text = data.get("text") or []
        note = data.get("note") or ""
        if i == 0:
            first_note = note
        pages.append({"i": i, "text": text})
        if i < count - 1:
            await page.keyboard.press("PageDown")
            await page.wait_for_timeout(100)
    # 合并正文：每页一行，tspan 之间用空格（PPT 常把一句话拆成多个 tspan）
    body_lines = []
    for p in pages:
        line = "".join(p["text"]).strip() if p["text"] else ""
        if line:
            body_lines.append(line)
    return {"slide_count": count, "body": "\n".join(body_lines), "note": first_note}


async def crawl(args) -> None:
    from playwright.async_api import async_playwright

    root = Path(args.root)
    if not root.exists():
        print(f"根目录不存在: {root}", file=sys.stderr)
        return
    # 收集目标 ppt.url
    if args.subject:
        base = root / args.subject
    else:
        base = root
    files = sorted(base.rglob("ppt.url"))
    if args.limit:
        files = files[: args.limit]
    odir = raw_dir(args.subject or "all")
    print(f"[crawl] 目标文件 {len(files)} 个，输出 {odir}")

    sem = asyncio.Semaphore(args.workers)
    done = 0
    failed = 0

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)

        async def worker(idx: int, f: Path) -> None:
            nonlocal done, failed
            rel = f.relative_to(root).as_posix()
            url = read_url(f)
            if not url:
                return
            key = make_key(url, rel)
            out = odir / f"{key}.json"
            if out.exists() and not args.force:
                return
            async with sem:
                last_err = None
                for attempt in range(3):
                    context = None
                    try:
                        # 每个任务独立 context，避免共享 page 状态冲突
                        context = await browser.new_context(viewport={"width": 1280, "height": 800})
                        page = await context.new_page()
                        content = await crawl_one(page, url, args.wait)
                        payload = {
                            "key": key,
                            "url": url,
                            **parse_path(rel),
                            **content,
                        }
                        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
                        done += 1
                        if done % 10 == 0:
                            print(f"  已抓取 {done} 份 (失败 {failed})", flush=True)
                        last_err = None
                        break
                    except Exception as e:  # noqa: BLE001
                        last_err = e
                        await asyncio.sleep(1.5 * (attempt + 1))
                    finally:
                        if context is not None:
                            try:
                                await context.close()
                            except Exception:
                                pass
                if last_err is not None:
                    failed += 1
                    print(f"  失败: {rel} -> {last_err}", file=sys.stderr, flush=True)

        t0 = time.time()
        await asyncio.gather(*(worker(i, f) for i, f in enumerate(files)))
        await browser.close()
    print(f"[crawl] 完成：新抓取 {done}，失败 {failed}，耗时 {time.time()-t0:.0f}s")


# ---------- refine ----------

def call_llm(messages: list[dict], temperature: float = 0.3) -> str:
    import httpx

    from backend.config import get_settings

    s = get_settings()
    resp = httpx.post(
        s.llm.base_url.rstrip("/") + "/chat/completions",
        headers={"Authorization": "Bearer " + s.llm.api_key},
        json={
            "model": s.llm.default_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": 2000,
        },
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def parse_json_loose(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    # 截取第一个 {...}
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


async def refine_one_sync(raw: dict, out: Path) -> bool:
    if out.exists():
        return False
    body = raw.get("body") or ""
    note = raw.get("note") or ""
    if not body and not note:
        return False
    # 控制长度：正文最多 6000 字，备注最多 3000 字
    user = (
        f"课程名称（目录名）：{raw.get('lesson', '')}\n"
        f"课程路径：{raw.get('course_type','')} / {raw.get('stage','')} / {raw.get('chapter','')}\n\n"
        f"=== PPT 逐页正文 ===\n{body[:6000]}\n\n"
        f"=== 讲师备注 ===\n{note[:3000]}\n"
    )
    for attempt in range(3):
        try:
            text = await asyncio.to_thread(
                call_llm,
                [
                    {"role": "system", "content": REFINE_SYSTEM},
                    {"role": "user", "content": user},
                ],
                0.3,
            )
            data = parse_json_loose(text)
            payload = {
                "key": raw["key"],
                "url": raw.get("url", ""),
                "course_type": raw.get("course_type", ""),
                "stage": raw.get("stage", ""),
                "chapter": raw.get("chapter", ""),
                "lesson": raw.get("lesson", ""),
                "source_path": raw.get("source_path", ""),
                "slide_count": raw.get("slide_count", 0),
                **data,
            }
            out.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
            return True
        except Exception as e:  # noqa: BLE001
            if attempt == 2:
                print(f"  refine失败: {raw.get('lesson')} -> {e}", file=sys.stderr, flush=True)
                return False
            await asyncio.sleep(2 * (attempt + 1))
    return False


async def refine(args) -> None:
    idir = raw_dir(args.subject or "all")
    odir = refined_dir(args.subject or "all")
    files = sorted(idir.glob("*.json"))
    if args.limit:
        files = files[: args.limit]
    print(f"[refine] 讲义 {len(files)} 份，输出 {odir}")
    sem = asyncio.Semaphore(args.workers)
    done = 0
    skipped = 0

    async def one(f: Path) -> None:
        nonlocal done, skipped
        out = odir / f.name
        if out.exists() and not args.force:
            return
        raw = json.loads(f.read_text())
        async with sem:
            ok = await refine_one_sync(raw, out)
        if ok:
            done += 1
            if done % 10 == 0:
                print(f"  已提炼 {done} 份", flush=True)
        else:
            skipped += 1

    t0 = time.time()
    await asyncio.gather(*(one(f) for f in files))
    print(f"[refine] 完成：新提炼 {done}，跳过/失败 {skipped}，耗时 {time.time()-t0:.0f}s")


# ---------- stats ----------

def stats(args) -> None:
    subj = args.subject or "all"
    raw = list(raw_dir(subj).glob("*.json"))
    ref = list(refined_dir(subj).glob("*.json"))
    total_text = 0
    for f in raw[:1000]:
        try:
            d = json.loads(f.read_text())
            total_text += len(d.get("body", ""))
        except Exception:
            pass
    print(f"[stats] {subj}: 讲义 {len(raw)} 份，已提炼 {len(ref)} 份")


def main() -> None:
    ap = argparse.ArgumentParser(description="从瓦力在线 PPT 建立课程库")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_crawl = sub.add_parser("crawl", help="抓取 PPT 讲义")
    p_crawl.add_argument("--root", default=str(DEFAULT_ROOT))
    p_crawl.add_argument("--subject", default="python", help="课程方向目录名，如 python")
    p_crawl.add_argument("--workers", type=int, default=4)
    p_crawl.add_argument("--wait", type=int, default=7000, help="页面加载后等待毫秒")
    p_crawl.add_argument("--limit", type=int, default=0)
    p_crawl.add_argument("--force", action="store_true")
    p_crawl.set_defaults(func=crawl)

    p_refine = sub.add_parser("refine", help="AI 提炼结构化字段")
    p_refine.add_argument("--subject", default="python")
    p_refine.add_argument("--workers", type=int, default=6)
    p_refine.add_argument("--limit", type=int, default=0)
    p_refine.add_argument("--force", action="store_true")
    p_refine.set_defaults(func=refine)

    p_stats = sub.add_parser("stats", help="查看进度")
    p_stats.add_argument("--subject", default="python")
    p_stats.set_defaults(func=stats)

    args = ap.parse_args()
    if asyncio.iscoroutinefunction(args.func):
        asyncio.run(args.func(args))
    else:
        args.func(args)


if __name__ == "__main__":
    main()
