# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 打包配置文件。

用法（macOS/Linux）：
    pyinstaller build.spec

用法（Windows）：
    pyinstaller build.spec

打包前请确保已安装 Playwright（build.py 会自动下载 headless shell）：
    uv add playwright

标准版由 build.py 内置 Chromium headless shell；精简版用 --slim 跳过。
输出目录：dist/课程报告生成工具/
"""
from __future__ import annotations

import os
import platform
import sys
from pathlib import Path

# ── 项目根目录 ──
# PyInstaller 在 exec() spec 时会把 spec 文件的绝对路径注入到全局变量 `SPEC`
# （大写），但不会注入 `__file__`。这里优先用 SPEC 反推，回退到 sys.argv[0]。
_SPEC_PATH = globals().get("SPEC") or sys.argv[0]
PROJECT_ROOT = Path(os.path.dirname(os.path.abspath(_SPEC_PATH)))

# 版本号唯一来源：backend/version.py
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from backend.version import __version__ as APP_VERSION

# ── 应用元信息 ──
APP_NAME = "课程报告生成工具"

# ── 要排除的标准库模块（减小体积） ──
EXCLUDES = [
    "tkinter",
    "test",
    "unittest",
    "http.server",
    "lib2to3",
    "pdb",  # 调试器
    "pydoc",
    "curses",
    "venv",
    "ensurepip",
]

# ── 隐藏 import（PyInstaller 可能找不到的隐式依赖） ──
HIDDEN_IMPORTS = [
    # uvicorn 通过字符串 "backend.app:app" 动态加载，PyInstaller 看不到
    # 这里把 backend 包全部声明，避免漏抓子模块
    "backend",
    "backend.app",
    "backend.config",
    "backend.db",
    "backend.paths",
    "backend.api",
    "backend.services",
    "backend.schemas",
    "backend.models",
    "backend.llm",
    "backend.utils",
    # FastAPI 运行时动态加载的模块
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    # FastAPI 依赖
    "starlette.middleware",
    "starlette.staticfiles",
    # sqlalchemy
    "sqlalchemy.ext.asyncio",
    "sqlalchemy.sql.default_comparator",
    "aiosqlite",
    # pydantic 运行时
    "pydantic_settings",
    "pydantic",
    # Playwright
    "playwright.async_api",
    "playwright.sync_api",
    # yaml
    "yaml",
    # API Key 安全存储
    "cryptography.fernet",
    "keyring",
    "keyring.backends.chainer",
    "keyring.backends.macOS",
    "keyring.backends.Windows",
    "keyring.backends.SecretService",
]

# ── 数据文件（需随应用一起分发的资源） ──
def _collect_data_files() -> list[tuple[str, str]]:
    """返回 [(源路径, 目标目录), ...] 列表。"""
    files = []

    # 前端静态文件
    frontend_dir = PROJECT_ROOT / "frontend"
    if frontend_dir.exists():
        files.append((str(frontend_dir), "frontend"))

    # 报告模板
    templates_dir = PROJECT_ROOT / "templates"
    if templates_dir.exists():
        files.append((str(templates_dir), "templates"))

    # 配置文件
    config_dir = PROJECT_ROOT / "config"
    if config_dir.exists():
        files.append((str(config_dir / "app.yaml"), "config"))
        # llm.yaml.example 作为配置模板
        example = config_dir / "llm.yaml.example"
        if example.exists():
            files.append((str(example), "config"))
        else:
            # 回退：生成一个示例
            pass

    return files


# ════════════════════════════════════════════
# Analysis
# ════════════════════════════════════════════
a = Analysis(
    [str(PROJECT_ROOT / "main.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=_collect_data_files(),
    hiddenimports=HIDDEN_IMPORTS,
    hookspath=[],
    hooksconfig={},
    excludes=EXCLUDES,
    noarchive=False,
    optimize=1,
)

# ════════════════════════════════════════════
# PYZ（压缩字节码）
# ════════════════════════════════════════════
pyz = PYZ(a.pure, a.zipped_data, cipher=None)

# ════════════════════════════════════════════
# EXE（可执行文件）
# ════════════════════════════════════════════
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,          # 开发调试时保留控制台窗口
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(PROJECT_ROOT / "frontend" / "favicon.ico") if (PROJECT_ROOT / "frontend" / "favicon.ico").exists() else None,
)

# ════════════════════════════════════════════
# macOS: 生成 .app 包
# ════════════════════════════════════════════
if platform.system() == "Darwin":
    app = BUNDLE(
        exe,
        name=f"{APP_NAME}.app",
        icon=None,
        display_name=APP_NAME,
        version=APP_VERSION,
        bundle_identifier="com.course-report-generator.app",
        info_plist={
            "NSHighResolutionCapable": True,
            "CFBundleShortVersionString": APP_VERSION,
        },
    )
