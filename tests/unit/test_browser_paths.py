"""浏览器可执行文件解析单元测试（标准版 headless shell / 精简版系统浏览器）。"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from backend.paths import (
    BrowserInfo,
    _BUNDLED_BROWSER_NAMES,
    _SYSTEM_BROWSER_CANDIDATES,
    find_system_browser,
    get_chromium_path,
    resolve_browser_executable,
    system_browser_hint,
)


class TestBundledBrowserNames:
    """打包目录内浏览器识别名单。"""

    def test_headless_shell_first(self) -> None:
        """headless shell 应在识别名单中，且排在完整 Chromium 之前（体积优先）。"""
        assert "chrome-headless-shell" in _BUNDLED_BROWSER_NAMES
        assert "chrome-headless-shell.exe" in _BUNDLED_BROWSER_NAMES
        headless_idx = _BUNDLED_BROWSER_NAMES.index("chrome-headless-shell")
        full_idx = _BUNDLED_BROWSER_NAMES.index("Chromium")
        assert headless_idx < full_idx

    def test_get_chromium_path_dev_mode_returns_none(self) -> None:
        """未打包（开发模式）时返回 None，交给 Playwright 缓存。"""
        with patch("backend.paths._is_frozen", return_value=False):
            assert get_chromium_path() is None


class TestSystemBrowserCandidates:
    """系统浏览器候选路径与优先级。"""

    def test_priority_chrome_then_edge_then_chromium(self) -> None:
        """候选顺序必须是 Chrome > Edge > Chromium。"""
        names = [name for name, _ in _SYSTEM_BROWSER_CANDIDATES]
        assert names == ["Google Chrome", "Microsoft Edge", "Chromium"]

    def test_chrome_candidates_include_all_platforms(self) -> None:
        """Chrome 候选覆盖 macOS / Windows / Linux。"""
        chrome_paths = " ".join(_SYSTEM_BROWSER_CANDIDATES[0][1])
        assert "Google Chrome.app" in chrome_paths
        assert "chrome.exe" in chrome_paths
        assert "google-chrome" in chrome_paths

    def test_edge_candidates_include_all_platforms(self) -> None:
        """Edge 候选覆盖 macOS / Windows / Linux（用户要求 Edge 也能平替）。"""
        edge_paths = " ".join(_SYSTEM_BROWSER_CANDIDATES[1][1])
        assert "Microsoft Edge.app" in edge_paths
        assert "msedge.exe" in edge_paths
        assert "microsoft-edge" in edge_paths


class TestFindSystemBrowser:
    """系统浏览器检测行为。"""

    def test_returns_chrome_when_chrome_exists(self, tmp_path: Path, monkeypatch) -> None:
        """同时存在多个浏览器时优先返回 Chrome。"""
        chrome = tmp_path / "chrome"
        edge = tmp_path / "edge"
        chrome.write_text("")
        edge.write_text("")
        chrome.chmod(0o755)
        edge.chmod(0o755)

        candidates = (
            ("Google Chrome", (str(chrome),)),
            ("Microsoft Edge", (str(edge),)),
            ("Chromium", ()),
        )
        with patch("backend.paths._SYSTEM_BROWSER_CANDIDATES", candidates), \
             patch("backend.paths.shutil.which", return_value=None):
            result = find_system_browser()

        assert result is not None
        assert result.name == "Google Chrome"
        assert result.source == "system"
        assert result.path == str(chrome)

    def test_falls_back_to_edge(self, tmp_path: Path, monkeypatch) -> None:
        """无 Chrome 但有 Edge 时返回 Edge。"""
        edge = tmp_path / "edge"
        edge.write_text("")
        edge.chmod(0o755)

        candidates = (
            ("Google Chrome", ()),
            ("Microsoft Edge", (str(edge),)),
            ("Chromium", ()),
        )
        with patch("backend.paths._SYSTEM_BROWSER_CANDIDATES", candidates), \
             patch("backend.paths.shutil.which", return_value=None):
            result = find_system_browser()

        assert result is not None
        assert result.name == "Microsoft Edge"

    def test_falls_back_to_chromium_via_path(self, monkeypatch) -> None:
        """标准路径都没有时，通过 PATH 找到 Chromium。"""
        def fake_which(cmd: str) -> str | None:
            return "/usr/bin/chromium" if cmd == "chromium" else None

        with patch("backend.paths._SYSTEM_BROWSER_CANDIDATES", ()), \
             patch("backend.paths.shutil.which", side_effect=fake_which), \
             patch("backend.paths._is_executable", return_value=True):
            result = find_system_browser()

        assert result is not None
        assert result.name == "Chromium"
        assert result.path == "/usr/bin/chromium"

    def test_returns_none_when_no_browser(self, monkeypatch) -> None:
        """完全找不到浏览器时返回 None。"""
        with patch("backend.paths._SYSTEM_BROWSER_CANDIDATES", ()), \
             patch("backend.paths.shutil.which", return_value=None):
            assert find_system_browser() is None


class TestResolveBrowserExecutable:
    """统一解析策略。"""

    def test_dev_mode_returns_none(self, monkeypatch) -> None:
        """开发模式默认返回 None（Playwright 缓存），行为不变。"""
        monkeypatch.delenv("CRG_PDF__BROWSER", raising=False)
        with patch("backend.paths._is_frozen", return_value=False):
            assert resolve_browser_executable() is None

    def test_dev_mode_system_preference_finds_browser(self, monkeypatch) -> None:
        """开发模式下强制 system 策略应检测系统浏览器（便于验证精简版）。"""
        monkeypatch.setenv("CRG_PDF__BROWSER", "system")
        info = BrowserInfo(path="/opt/chrome", source="system", name="Google Chrome")
        with patch("backend.paths.find_system_browser", return_value=info):
            result = resolve_browser_executable()
        assert result == info

    def test_packaged_auto_prefers_bundled(self, monkeypatch) -> None:
        """打包模式 auto 策略优先内置 headless shell。"""
        monkeypatch.setenv("CRG_PDF__BROWSER", "auto")
        bundled = BrowserInfo(path="/app/browser/headless", source="bundled", name="Chromium headless shell")
        with patch("backend.paths._is_frozen", return_value=True), \
             patch("backend.paths.get_chromium_path", return_value="/app/browser/headless"), \
             patch("backend.paths.find_system_browser") as sys_mock:
            result = resolve_browser_executable()
        assert result == bundled
        sys_mock.assert_not_called()

    def test_packaged_auto_falls_back_to_system(self, monkeypatch) -> None:
        """打包模式无内置浏览器时回退系统浏览器（精简版核心逻辑）。"""
        monkeypatch.setenv("CRG_PDF__BROWSER", "auto")
        info = BrowserInfo(path="/Applications/Microsoft Edge.app", source="system", name="Microsoft Edge")
        with patch("backend.paths._is_frozen", return_value=True), \
             patch("backend.paths.get_chromium_path", return_value=None), \
             patch("backend.paths.find_system_browser", return_value=info):
            result = resolve_browser_executable()
        assert result == info

    def test_packaged_system_skips_bundled(self, monkeypatch) -> None:
        """打包模式 system 策略跳过内置浏览器。"""
        monkeypatch.setenv("CRG_PDF__BROWSER", "system")
        info = BrowserInfo(path="/usr/bin/google-chrome", source="system", name="Google Chrome")
        with patch("backend.paths.find_system_browser", return_value=info), \
             patch("backend.paths.get_chromium_path") as bundled_mock:
            result = resolve_browser_executable()
        assert result == info
        bundled_mock.assert_not_called()

    def test_packaged_returns_none_when_nothing_available(self, monkeypatch) -> None:
        """打包模式既无内置也无系统浏览器时返回 None（上层给友好错误）。"""
        monkeypatch.setenv("CRG_PDF__BROWSER", "auto")
        with patch("backend.paths._is_frozen", return_value=True), \
             patch("backend.paths.get_chromium_path", return_value=None), \
             patch("backend.paths.find_system_browser", return_value=None):
            assert resolve_browser_executable() is None


class TestSystemBrowserHint:
    """错误提示。"""

    def test_hint_lists_all_supported_browsers(self) -> None:
        """提示中列出三种可用浏览器，包含 Edge。"""
        hint = system_browser_hint()
        assert "Google Chrome" in hint
        assert "Microsoft Edge" in hint
        assert "Chromium" in hint
