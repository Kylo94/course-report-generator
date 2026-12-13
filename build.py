#!/usr/bin/env python3
"""
构建脚本：打包课程报告生成工具为可分发应用。

用法：
    python build.py               # 标准版：内置 Chromium headless shell（约 210MB）
    python build.py --slim        # 精简版：不内置浏览器，用本机 Chrome/Edge/Chromium（约 60MB）
    python build.py --clean       # 清理后构建
    python build.py --no-chrome   # --slim 的兼容别名

工作流程：
  1. 安装/验证依赖
  2. 标准版确保 Playwright Chromium headless shell 已安装（精简版跳过）
  3. 运行 PyInstaller 打包
  4. （标准版）将 headless shell 复制到输出目录
  5. 输出构建报告
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from backend.version import __version__

# Windows 控制台默认 cp1252 无法输出中文/emoji，CI 与本地构建都统一使用 UTF-8。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parent
DIST_DIR = PROJECT_ROOT / "dist"
APP_NAME = "课程报告生成工具"

# 打包时查找的浏览器可执行文件：优先 headless shell（体积小），
# 与 backend/paths.py 的识别名单保持一致。
_BROWSER_EXE_NAMES = (
    "chrome-headless-shell",
    "chrome-headless-shell.exe",
    "headless_shell",
    "Chromium",
    "chrome",
    "chrome.exe",
    "Google Chrome for Testing",
)


def log(msg: str) -> None:
    print(f"  → {msg}")


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(cmd, check=True, **kwargs)


# ── 步骤 1: 环境检测 ──
def check_environment() -> None:
    print("\n📋 环境检测")
    log(f"Python: {sys.version.split()[0]}")
    log(f"平台: {sys.platform}")

    # 检查 PyInstaller
    try:
        import PyInstaller  # noqa: F401
        log("PyInstaller: ✓")
    except ImportError:
        log("PyInstaller 未安装，正在安装...")
        run([sys.executable, "-m", "pip", "install", "pyinstaller"])

    # 检查 Playwright
    try:
        import playwright  # noqa: F401
        log("Playwright: ✓")
    except ImportError:
        log("Playwright 未安装，正在安装...")
        run([sys.executable, "-m", "pip", "install", "playwright"])


# ── 步骤 2: Chromium headless shell ──
def ensure_browser() -> None:
    """确保 Playwright Chromium headless shell 已安装（标准版用）。"""
    print("\n🌐 Playwright Chromium headless shell")
    if find_browser_exe():
        log("Chromium headless shell 已安装: ✓")
        return
    log("正在安装 Chromium headless shell（约 150MB）...")
    env = dict(os.environ)
    env.setdefault("PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT", "120000")
    run(
        [sys.executable, "-m", "playwright", "install", "--only-shell", "chromium"],
        env=env,
    )


# ── 步骤 3: 查找浏览器可执行文件 ──
def find_browser_exe() -> Path | None:
    """查找 Playwright 安装的 Chromium(headless shell) 可执行文件。"""
    cache_candidates: list[Path] = []
    if sys.platform == "darwin":
        cache_candidates.append(Path.home() / "Library" / "Caches" / "ms-playwright")
    elif sys.platform == "win32":
        cache_candidates.append(Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright")
        cache_candidates.append(Path.home() / "AppData" / "Local" / "ms-playwright")
    else:
        cache_candidates.append(Path.home() / ".cache" / "ms-playwright")

    # 优先 headless shell 目录，其次完整 chromium 目录
    prefixes = ("chromium_headless_shell-", "chromium-")

    def _rev(entry: Path) -> int:
        """从目录名尾部提取 Playwright 修订号，用于选最新内核。"""
        tail = entry.name.rsplit("-", 1)[-1]
        return int(tail) if tail.isdigit() else 0

    for cache_dir in cache_candidates:
        if not cache_dir.exists():
            continue
        # 修订号大的排前面，避免打包到过时的浏览器内核
        entries = sorted(
            (e for e in cache_dir.iterdir() if e.is_dir()),
            key=lambda e: _rev(e),
            reverse=True,
        )
        for prefix in prefixes:
            for entry in entries:
                if not entry.name.startswith(prefix):
                    continue
                for f in sorted(entry.rglob("*")):
                    if f.is_file() and f.name in _BROWSER_EXE_NAMES:
                        if os.access(str(f), os.X_OK) or f.suffix == ".exe":
                            log(f"找到浏览器: {f}")
                            return f
    return None


def copy_browser(browser_exe: Path, browser_dir: Path) -> None:
    """将 Chromium(headless shell) 复制到可执行文件同级的 browser 目录。"""
    target_dir = browser_dir
    log(f"正在复制 Chromium 到 {target_dir}...")

    browser_root = browser_exe.parent
    # 向上找到 chrome-* / chromium_* 开头的发行目录
    while (
        not (
            browser_root.name.startswith("chrome-")
            or browser_root.name.startswith("chromium_")
            or browser_root.name.startswith("chromium-")
        )
        and browser_root.parent != browser_root
    ):
        browser_root = browser_root.parent

    target_browser = target_dir / browser_root.name
    if target_browser.exists():
        log("Chromium 已存在，跳过复制（执行 --clean 强制重新复制）")
        return

    target_browser.parent.mkdir(parents=True, exist_ok=True)
    # 使用系统 cp/symlink 而非 shutil.copytree（Chromium 可能很大）
    if sys.platform == "darwin":
        # macOS 上使用 ditto 保留符号链接和属性
        run(["ditto", str(browser_root), str(target_browser)])
    else:
        shutil.copytree(str(browser_root), str(target_browser), ignore_dangling_symlinks=True)
    log(f"Chromium 已复制 ({_dir_size(target_browser) // 1024 // 1024} MB)")


def _dir_size(path: Path) -> int:
    total = 0
    for f in path.rglob("*"):
        if f.is_file():
            total += f.stat().st_size
    return total


# ── 步骤 4: 构建 ──
def find_build_output() -> Path:
    """兼容 onefile / onedir / macOS .app 三种布局。"""
    exe_name = APP_NAME + ".exe" if sys.platform == "win32" else APP_NAME
    candidates = [
        DIST_DIR / f"{APP_NAME}.app",
        DIST_DIR / exe_name,
        DIST_DIR / APP_NAME,
    ]
    for candidate in candidates:
        if candidate.exists():
            log(f"构建产物: {candidate}")
            return candidate

    # 兜底：取 dist 根目录最近生成的可执行文件
    for pattern in ("*.exe", "*.app", APP_NAME):
        matches = sorted(
            (p for p in DIST_DIR.glob(pattern) if p.is_file() or p.suffix == ".app"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if matches:
            log(f"构建产物: {matches[0]}")
            return matches[0]

    log("错误: 构建产物未找到")
    sys.exit(1)


def browser_dir_for(output: Path) -> Path:
    """浏览器目录必须与真正执行时 sys.executable 同级。"""
    if output.suffix == ".app":
        return output / "Contents" / "MacOS" / "browser"
    if output.is_dir():
        return output / "browser"
    return output.parent / "browser"


def entry_point_for(output: Path) -> Path | None:
    if output.suffix == ".app":
        return output / "Contents" / "MacOS" / APP_NAME
    if output.is_dir():
        return output / (APP_NAME + ".exe" if sys.platform == "win32" else APP_NAME)
    return output


def run_pyinstaller(clean: bool = False) -> Path:
    print("\n🔨 PyInstaller 构建")
    if clean and DIST_DIR.exists():
        log("清理 dist/")
        shutil.rmtree(DIST_DIR)

    spec = PROJECT_ROOT / "build.spec"
    if not spec.exists():
        log("错误: build.spec 不存在")
        sys.exit(1)

    run([sys.executable, "-m", "PyInstaller", str(spec), "--noconfirm"])
    return find_build_output()


# ── 步骤 5: 输出报告 ──
def print_report(output: Path, slim: bool, with_browser: bool) -> None:
    print("\n✅ 构建完成")
    print(f"   版本类型: {'精简版 (slim)' if slim else '标准版 (standard)'}")
    print(f"   输出:     {output}")

    total = _dir_size(output) if output.is_dir() else output.stat().st_size
    if with_browser:
        total += _dir_size(browser_dir_for(output))
    print(f"   总大小:   {total // 1024 // 1024} MB")

    entry = entry_point_for(output)
    if entry is not None:
        print(f"   入口:     {entry}")
        print(f"   用法:     运行 {entry.name} 启动，浏览器打开 http://127.0.0.1:8765")

    if with_browser:
        browser_dir = browser_dir_for(output)
        print(f"   其中浏览器: {_dir_size(browser_dir) // 1024 // 1024} MB ({browser_dir})")
    elif slim:
        print("   精简版：未内置浏览器（体积更小）")
        print("         运行需本机安装 Google Chrome / Microsoft Edge / Chromium 之一")
        print("         PDF 渲染会自动按 Chrome > Edge > Chromium 顺序选用")
    else:
        print("   警告: 标准版未打包浏览器，PDF 导出可能不可用")
        print("         可改用 --slim 精简版并让用户安装 Chrome/Edge")

    print()


# ════════════════════════════════════════════════════════════
# Main
# ════════════════════════════════════════════════════════════
def main() -> None:
    parser = argparse.ArgumentParser(description="构建课程报告生成工具")
    parser.add_argument("--clean", action="store_true", help="清理 dist/ 后构建")
    parser.add_argument(
        "--slim",
        action="store_true",
        help="精简版：不内置浏览器，运行时使用本机 Chrome/Edge/Chromium（体积更小）",
    )
    parser.add_argument(
        "--no-chrome",
        action="store_true",
        help="--slim 的兼容别名（不内置浏览器）",
    )
    args = parser.parse_args()
    slim = args.slim or args.no_chrome

    print(f"📦 {APP_NAME} 构建脚本")
    print(f"   版本: {__version__}")
    print(f"   类型: {'精简版 (slim)' if slim else '标准版 (standard)'}")
    print(f"   目录: {PROJECT_ROOT}")

    check_environment()

    if not slim:
        ensure_browser()

    output = run_pyinstaller(clean=args.clean)

    with_browser = False
    if not slim:
        browser_exe = find_browser_exe()
        if browser_exe:
            copy_browser(browser_exe, browser_dir_for(output))
            with_browser = True
        else:
            log("警告: 未找到 Chromium headless shell，跳过打包")

    print_report(output, slim=slim, with_browser=with_browser)


if __name__ == "__main__":
    main()
