"""
全局 pytest 配置与共享 fixtures

约定：
- 单元测试：tests/unit/**，标记 @pytest.mark.unit，可独立运行
- 集成测试：tests/integration/**，标记 @pytest.mark.integration
- 共享 fixtures 放本文件，子目录可按需覆盖
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio

# 把项目根加入 sys.path，确保 import 路径稳定
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# =========================
# 导出/输出目录隔离（全局 autouse）
# =========================
_SANDBOX_ROOT: Path | None = None
_PATCHED_SETTINGS: dict[int, tuple[Any, dict[str, str]]] = {}


def _patch_output_dirs(settings: Any) -> None:
    """把 settings 实例的所有运行期数据目录重定向到测试沙箱。

    覆盖 output_dir / custom_output_dir / screenshot_dir / asset_dir，
    避免测试导出、上传截图、写 logo 与代码头备份污染真实 data 目录。
    直接改单例属性而非 CRG_REPORT__OUTPUT_DIR 环境变量，避免破坏
    test_config.py 里对 Settings() 默认值的断言；同时覆盖 test_db 重置
    settings 缓存后重新创建的实例。
    """
    if _SANDBOX_ROOT is None or settings is None:
        return
    key = id(settings)
    report = settings.report
    target = {
        "output_dir": str(_SANDBOX_ROOT / "reports"),
        "custom_output_dir": str(_SANDBOX_ROOT / "reports"),
        "screenshot_dir": str(_SANDBOX_ROOT / "screenshots"),
        "asset_dir": str(_SANDBOX_ROOT / "assets"),
    }
    if key not in _PATCHED_SETTINGS:
        _PATCHED_SETTINGS[key] = (
            settings,
            {name: getattr(report, name) for name in target},
        )
    for name, value in target.items():
        setattr(report, name, value)


@pytest.fixture(scope="session", autouse=True)
def _isolate_export_dirs() -> Iterator[Path]:
    """
    把所有导出/输出目录重定向到系统临时目录，测试会话结束后自动删除。

    背景：后端 get_settings() 会读取用户真实的 data/user_settings.json，
    其中 custom_output_dir 指向用户的同步目录；output_dir 默认
    ./data/reports 会写进项目导出目录。集成测试走导出 API 时，报告
    PDF/Word/长图会污染这些目录。

    这里同时覆盖 output_dir 与 custom_output_dir，并把已固化的模块级
    settings 单例一并重定向，确保任何测试都不会写出垃圾文件。
    """
    global _SANDBOX_ROOT
    sandbox = Path(tempfile.mkdtemp(prefix="crg_test_exports_"))
    reports = sandbox / "reports"
    for sub in ("reports", "screenshots", "assets", "data"):
        (sandbox / sub).mkdir(parents=True, exist_ok=True)
    _SANDBOX_ROOT = sandbox
    os.environ["CRG_REPORT__CUSTOM_OUTPUT_DIR"] = str(reports)

    # get_data_root() 被 git 快照、代码头备份等模块直接调用，一并重定向
    from unittest.mock import patch
    root_patchers = [
        patch("backend.paths.get_data_root", return_value=sandbox / "data"),
        patch("backend.config.get_data_root", return_value=sandbox / "data"),
        patch("backend.services.git_binding.get_data_root", return_value=sandbox / "data"),
    ]
    for patcher in root_patchers:
        patcher.start()

    # 关键：多个 API 模块在导入时就把 get_settings() 的单例固化成模块级变量
    # （如 backend.api.reports.settings）。reset_settings_cache() 只影响后续
    # get_settings() 调用，不会更新这些已持有的旧对象。因此直接修改单例对象
    # 的属性——所有模块持有的是同一实例，一处修改全部生效。
    try:
        from backend.config import get_settings, reset_settings_cache
        reset_settings_cache()
        _patch_output_dirs(get_settings())
        import importlib
        for mod_name in ("backend.api.reports", "backend.api.batch_reports",
                         "backend.api.stage_reports"):
            try:
                mod = importlib.import_module(mod_name)
            except Exception:
                continue
            _patch_output_dirs(getattr(mod, "settings", None))
    except Exception:
        pass
    try:
        yield reports
    finally:
        os.environ.pop("CRG_REPORT__CUSTOM_OUTPUT_DIR", None)
        for st, original in _PATCHED_SETTINGS.values():
            for name, value in original.items():
                try:
                    setattr(st.report, name, value)
                except Exception:
                    pass
        _PATCHED_SETTINGS.clear()
        _SANDBOX_ROOT = None
        for patcher in reversed(root_patchers):
            patcher.stop()
        try:
            from backend.config import reset_settings_cache
            reset_settings_cache()
        except Exception:
            pass
        shutil.rmtree(sandbox, ignore_errors=True)


# =========================
# 日志 fixture
# =========================
@pytest.fixture(autouse=True)
def _setup_test_logging(caplog) -> Iterator[None]:
    """
    自动为每个测试启用 logging 捕获，level=DEBUG。
    失败时 pytest -s 可见完整日志。
    """
    import logging
    caplog.set_level(logging.DEBUG)
    yield


# =========================
# 临时目录 fixture
# =========================
@pytest.fixture
def tmp_dir() -> Iterator[Path]:
    """提供一个独立的临时目录，测试结束后自动清理。"""
    d = Path(tempfile.mkdtemp(prefix="crg_test_"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def project_tmp_dir(tmp_dir: Path) -> Path:
    """提供一个模拟项目目录，内含 main.py 与示例代码。"""
    src = tmp_dir / "project"
    src.mkdir(parents=True, exist_ok=True)
    (src / "main.py").write_text(
        '''# Course: 测试课程第一课
# 知识点示例
import random

# 初始化角色
bird_y = 200

# 模拟重力
gravity = 0.5

print("Game started")
''',
        encoding="utf-8",
    )
    return src


# =========================
# 环境变量 fixture
# =========================
@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """清理可能影响测试的全局环境变量。"""
    for key in list(os.environ.keys()):
        if key.startswith("CRG_") or key == "LOG_LEVEL":
            monkeypatch.delenv(key, raising=False)


# =========================
# 配置 fixture
# =========================
@pytest.fixture
def sample_llm_config() -> dict[str, Any]:
    """示例 LLM 配置（用于单元测试，不发起真实网络请求）。"""
    return {
        "provider": "deepseek",
        "api_key": "test-fake-key",
        "default_model": "deepseek-chat",
        "timeout": 30,
        "max_retries": 1,
    }


# =========================
# 测试数据库 fixture（异步 SQLAlchemy + 内存 SQLite）
# =========================
@pytest_asyncio.fixture
async def test_db(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    """
    为每个测试创建独立的内存 SQLite 数据库。

    使用 monkeypatch 覆盖 CRG_DATABASE__URL 环境变量，
    然后调用 get_settings() 重新加载。
    """
    # 1. 强制重置 settings 缓存
    from backend.config import reset_settings_cache
    reset_settings_cache()

    # 2. 设置测试用数据库 URL（内存 SQLite）
    test_url = "sqlite+aiosqlite:///:memory:"
    monkeypatch.setenv("CRG_DATABASE__URL", test_url)

    # 3. 重置 settings 缓存让 env 生效，并重新套用导出目录沙箱
    reset_settings_cache()
    from backend.config import get_settings
    _patch_output_dirs(get_settings())

    # 4. 重置 engine 和 session factory
    from backend import db
    if db._engine is not None:
        try:
            await db._engine.dispose()
        except Exception:
            pass
    db._engine = None
    db._session_factory = None

    # 5. 初始化数据库表
    from backend.db import init_db
    await init_db()

    yield

    # 清理
    if db._engine is not None:
        try:
            await db._engine.dispose()
        except Exception:
            pass
    db._engine = None
    db._session_factory = None
    reset_settings_cache()


@pytest_asyncio.fixture
async def db_session(test_db) -> AsyncIterator[Any]:
    """提供一个测试用的 AsyncSession。"""
    from backend.db import get_session_factory
    factory = get_session_factory()
    async with factory() as session:
        yield session


# =========================
# FastAPI TestClient fixture
# =========================
@pytest_asyncio.fixture
async def api_client(test_db) -> AsyncIterator[Any]:
    """提供一个配置好的 FastAPI AsyncClient。"""
    from httpx import ASGITransport, AsyncClient

    from backend.app import create_app

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 触发 lifespan 启动
        async with app.router.lifespan_context(app):
            yield client


# =========================
# 标记 hook（自动添加 marker）
# =========================
def pytest_collection_modifyitems(config, items):
    """根据文件路径自动打 marker。"""
    for item in items:
        if "tests/unit" in str(item.fspath):
            item.add_marker(pytest.mark.unit)
        elif "tests/integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)
