"""
应用路径解析：兼容开发模式与 PyInstaller 打包模式。

在开发时使用 `__file__` 推导项目根目录，
在 PyInstaller 打包后使用 `sys._MEIPASS` 获取解压目录。

浏览器可执行文件解析（PDF 渲染）：
  - 标准版：优先打包目录 browser/ 内的 Chromium headless shell（约 210MB）；
  - 精简版（--slim）：不内置浏览器，回退检测本机已安装的浏览器，
    按 Google Chrome > Microsoft Edge > Chromium 的顺序挑选；
  - 开发/ CI：未打包时交给 Playwright 从自身缓存加载，行为保持不变。

可用环境变量 CRG_PDF__BROWSER 覆盖策略：auto（默认）/ system / bundled。
"""
from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


def _is_frozen() -> bool:
    """是否运行在 PyInstaller 打包环境中。"""
    return getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS")


def _meipass() -> Path:
    """PyInstaller 解压临时目录。"""
    return Path(sys._MEIPASS)


def _dev_root() -> Path:
    """开发模式下后端模块所在目录的父级。"""
    return Path(__file__).resolve().parent.parent


def get_app_root() -> Path:
    """应用根目录（含 frontend/、templates/、config/、main.py 的目录）。"""
    if _is_frozen():
        return _meipass()
    return _dev_root()


def get_data_root() -> Path:
    """运行期数据目录（SQLite、报告、截图、Logo 等）。

    打包模式下默认与应用同级目录下的 data/ 文件夹。
    用户可通过环境变量 CRG_REPORT__OUTPUT_DIR 等覆盖各个路径。
    """
    if _is_frozen():
        # 打包后数据目录不能放在临时解压目录，放在 exe 同级
        return Path(sys.executable).resolve().parent / "data"
    return get_app_root() / "data"


def get_user_config_dir() -> Path:
    """用户可编辑的配置目录。

    打包模式下返回 exe 同级 config/ 目录，
    开发模式下返回项目 config/ 目录。
    """
    if _is_frozen():
        return Path(sys.executable).resolve().parent / "config"
    return get_app_root() / "config"


# ════════════════════════════════════════════════════════════
# 浏览器可执行文件解析
# ════════════════════════════════════════════════════════════

# 打包目录内可识别的浏览器可执行文件名。
# headless shell 排在最前：标准版从 376MB 完整 Chromium 切换为约 210MB 的 shell。
_BUNDLED_BROWSER_NAMES = (
    "chrome-headless-shell",
    "chrome-headless-shell.exe",
    "headless_shell",
    "Chromium",
    "chrome",
    "chrome.exe",
    "Google Chrome for Testing",
)

# 系统浏览器检测的相对路径（按优先级分组：Chrome > Edge > Chromium）。
# 路径可含 ~，会自动展开；覆盖 macOS / Windows / Linux 常见安装位置。
_SYSTEM_BROWSER_CANDIDATES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Google Chrome",
        (
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "C:/Program Files/Google/Chrome/Application/chrome.exe",
            "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
            "~/AppData/Local/Google/Chrome/Application/chrome.exe",
            "/opt/google/chrome/chrome",
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
        ),
    ),
    (
        "Microsoft Edge",
        (
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "~/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
            "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
            "~/AppData/Local/Microsoft/Edge/Application/msedge.exe",
            "/opt/microsoft/msedge/msedge",
            "/usr/bin/microsoft-edge",
            "/usr/bin/microsoft-edge-stable",
        ),
    ),
    (
        "Chromium",
        (
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "~/Applications/Chromium.app/Contents/MacOS/Chromium",
            "~/AppData/Local/Chromium/Application/chrome.exe",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
        ),
    ),
)

# PATH 兜底查找命令名（覆盖 Linux 上非标准安装位置及自定义软链）。
_PATH_BROWSER_COMMANDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Google Chrome", ("google-chrome", "google-chrome-stable")),
    ("Microsoft Edge", ("microsoft-edge", "microsoft-edge-stable")),
    ("Chromium", ("chromium", "chromium-browser")),
)


@dataclass(frozen=True)
class BrowserInfo:
    """解析出的浏览器信息。"""

    path: str
    source: str  # bundled | system
    name: str = ""


def _is_executable(path: Path) -> bool:
    """判断路径是否为可执行文件（Windows 的 .exe 只需存在）。"""
    if not path.is_file():
        return False
    if os.name == "nt":
        return path.suffix.lower() == ".exe"
    return os.access(str(path), os.X_OK)


def _get_browser_dir() -> Path | None:
    """打包模式下 browser/ 目录的路径。"""
    if not _is_frozen():
        return None
    base = Path(sys.executable).resolve().parent / "browser"
    return base if base.exists() else None


def get_chromium_path() -> str | None:
    """查找打包目录内的 Chromium(headless shell) 可执行文件路径。

    打包模式下从 exe 同级 browser/ 目录递归查找；未打包则返回 None
    （由 Playwright 从缓存加载）。
    """
    base = _get_browser_dir()
    if base is None:
        return None
    for f in base.rglob("*"):
        if f.is_file() and f.name in _BUNDLED_BROWSER_NAMES and _is_executable(f):
            return str(f)
    return None


def find_system_browser() -> BrowserInfo | None:
    """检测本机已安装的浏览器，按 Chrome > Edge > Chromium 顺序返回第一个。

    先查各平台标准安装路径，再通过 PATH 兜底。找不到返回 None。
    """
    for name, candidates in _SYSTEM_BROWSER_CANDIDATES:
        for raw in candidates:
            path = Path(raw).expanduser()
            if _is_executable(path):
                return BrowserInfo(path=str(path), source="system", name=name)

    for name, commands in _PATH_BROWSER_COMMANDS:
        for cmd in commands:
            found = shutil.which(cmd)
            if found:
                path = Path(found)
                if _is_executable(path):
                    return BrowserInfo(path=str(path), source="system", name=name)

    return None


def _browser_preference() -> str:
    """读取 CRG_PDF__BROWSER 策略：auto / system / bundled。"""
    return (os.getenv("CRG_PDF__BROWSER", "auto") or "auto").strip().lower()


def resolve_browser_executable() -> BrowserInfo | None:
    """解析 PDF 渲染应使用的浏览器。

    策略由 CRG_PDF__BROWSER 控制（默认 auto）：
      - 开发 / CI（未打包）：返回 None，交给 Playwright 缓存，行为不变；
      - auto + 打包：内置 headless shell 优先，无内置则回退系统浏览器；
      - system：强制使用系统浏览器（精简版 / 排查用）；
      - bundled：强制使用内置浏览器。

    返回 None 表示调用方应让 Playwright 使用默认缓存；在打包模式下
    若确实无浏览器可用，调用方需给出友好错误（见 system_browser_hint）。
    """
    preference = _browser_preference()

    # 强制系统浏览器：开发与打包模式都生效，便于验证精简版行为。
    if preference == "system":
        return find_system_browser()

    # 开发 / CI：保持原行为，用 Playwright 自带缓存。
    if not _is_frozen():
        return None

    bundled = get_chromium_path()
    if preference != "system" and bundled:
        return BrowserInfo(
            path=bundled, source="bundled", name="Chromium headless shell"
        )

    # 精简版：打包目录无内置浏览器，回退系统浏览器。
    return find_system_browser()


def is_packaged_app() -> bool:
    """是否运行在 PyInstaller 打包环境（供上层区分错误提示）。"""
    return _is_frozen()


def system_browser_hint() -> str:
    """给用户的系统浏览器安装/排查提示。"""
    return (
        "未找到可用浏览器。精简版需要本机安装以下任一浏览器："
        "Google Chrome、Microsoft Edge 或 Chromium；"
        "或改用内置浏览器的标准版。"
    )
