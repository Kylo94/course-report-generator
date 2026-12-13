"""PDF 生成器浏览器选择测试（注入系统浏览器 / 缺少浏览器的友好错误）。"""
from __future__ import annotations

import sys
import types
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.paths import BrowserInfo
from backend.services.pdf_generator import PDFGenerationError, PDFGenerator


class _AsyncContextManager:
    def __init__(self, value):
        self.value = value

    async def __aenter__(self):
        return self.value

    async def __aexit__(self, *args):
        return False


class TestPDFBrowserSelection:
    """PDF 渲染时的浏览器注入与错误提示。"""

    async def test_passes_system_browser_to_launch(self, monkeypatch) -> None:
        """解析到系统 Edge 时，把它的路径传给 chromium.launch。"""
        launch = AsyncMock()
        browser = MagicMock()
        page = MagicMock()
        page.set_content = AsyncMock()
        page.wait_for_load_state = AsyncMock()
        page.pdf = AsyncMock(return_value=b"%PDF-1.4 fake")
        browser.new_page = AsyncMock(return_value=page)
        browser.close = AsyncMock()
        launch.return_value = browser

        # 用 patch.dict 避免污染真实 playwright 模块
        pw_module = types.ModuleType("playwright")
        async_api = types.ModuleType("playwright.async_api")
        fake_pw = MagicMock()
        fake_pw.chromium.launch = launch
        async_api.async_playwright = lambda: _AsyncContextManager(fake_pw)

        info = BrowserInfo(path="/Applications/Microsoft Edge.app", source="system", name="Microsoft Edge")
        with (
            patch.dict(sys.modules, {"playwright": pw_module, "playwright.async_api": async_api}),
            patch("backend.paths.resolve_browser_executable", return_value=info),
            patch("backend.paths.is_packaged_app", return_value=True),
        ):
            result = await PDFGenerator().generate_bytes("<html></html>")

        assert result == b"%PDF-1.4 fake"
        launch.assert_awaited_once()
        assert launch.call_args.kwargs["executable_path"] == info.path

    async def test_dev_mode_launches_without_executable_path(self) -> None:
        """开发模式无解析结果时，不传 executable_path，用 Playwright 缓存。"""
        launch = AsyncMock()
        browser = MagicMock()
        page = MagicMock()
        page.set_content = AsyncMock()
        page.wait_for_load_state = AsyncMock()
        page.pdf = AsyncMock(return_value=b"%PDF-1.4")
        browser.new_page = AsyncMock(return_value=page)
        browser.close = AsyncMock()
        launch.return_value = browser

        pw_module = types.ModuleType("playwright")
        async_api = types.ModuleType("playwright.async_api")
        fake_pw = MagicMock()
        fake_pw.chromium.launch = launch
        async_api.async_playwright = lambda: _AsyncContextManager(fake_pw)

        with (
            patch.dict(sys.modules, {"playwright": pw_module, "playwright.async_api": async_api}),
            patch("backend.paths.resolve_browser_executable", return_value=None),
            patch("backend.paths.is_packaged_app", return_value=False),
        ):
            await PDFGenerator().generate_bytes("<html></html>")

        assert "executable_path" not in launch.call_args.kwargs

    async def test_packaged_no_browser_raises_friendly_error(self) -> None:
        """打包精简版找不到浏览器时抛出可操作的友好错误，而非渲染失败。"""
        # 提供完整的假 playwright 模块，确保 import 成功、落到浏览器检查分支
        pw_module = types.ModuleType("playwright")
        async_api = types.ModuleType("playwright.async_api")
        async_api.async_playwright = lambda: _AsyncContextManager(MagicMock())
        pw_module.async_api = async_api

        with (
            patch.dict(sys.modules, {"playwright": pw_module, "playwright.async_api": async_api}),
            patch("backend.paths.resolve_browser_executable", return_value=None),
            patch("backend.paths.is_packaged_app", return_value=True),
        ):
            with pytest.raises(PDFGenerationError) as exc_info:
                await PDFGenerator().generate_bytes("<html></html>")

        msg = str(exc_info.value)
        assert "Chrome" in msg
        assert "Edge" in msg
        assert "PDF 渲染失败" not in msg  # 未被通用异常二次包装
