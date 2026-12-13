"""PDF 生成服务：HTML → PDF。

使用 Playwright（Chromium 内核）渲染 HTML 为 A4 PDF。
渲染效果与浏览器一致，零系统依赖（无需 GTK/Pango/Cairo）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.utils.logger import get_logger

log = get_logger(__name__)

_DEFAULT_MARGIN: dict[str, str] = {
    "top": "20mm",
    "right": "18mm",
    "bottom": "18mm",
    "left": "18mm",
}


class PDFGenerationError(Exception):
    """PDF 生成失败。"""

    def __init__(self, message: str, original: Exception | None = None):
        self.original = original
        super().__init__(message)


class PDFGenerator:
    """PDF 生成器。

    将 HTML 字符串通过 Chromium 内核转换为 PDF 文件或 bytes。
    """

    async def generate_bytes(self, html: str, margin: dict[str, Any] | None = None) -> bytes:
        """渲染 HTML → PDF bytes。

        margin: 边距字典如 {"top": "20mm", "right": "18mm", ...}，
                不传则使用默认值 (20/18/18/18 mm)。
        """
        if margin is None:
            margin = _DEFAULT_MARGIN
        try:
            from playwright.async_api import async_playwright

            from backend.paths import (
                is_packaged_app,
                resolve_browser_executable,
                system_browser_hint,
            )

            browser_info = resolve_browser_executable()
            launch_kwargs: dict[str, Any] = {}
            if browser_info:
                launch_kwargs["executable_path"] = browser_info.path
                log.info(
                    "PDF 渲染使用浏览器: %s (%s)",
                    browser_info.name or browser_info.source,
                    browser_info.path,
                )
            elif is_packaged_app():
                # 打包版（尤其精简版）找不到任何浏览器：给出可操作的提示
                raise PDFGenerationError(system_browser_hint())

            async with async_playwright() as pw:
                browser = await pw.chromium.launch(**launch_kwargs)
                try:
                    page = await browser.new_page()
                    # 使用 domcontentloaded 避免 networkidle 在字体/资源缺失时长时间等待
                    await page.set_content(html, wait_until="domcontentloaded", timeout=30000)
                    # 再额外等一下图片解码（图片以 base64 data URI 内联，无网络等待）
                    await page.wait_for_load_state("load", timeout=10000)
                    pdf_bytes = await page.pdf(
                        format="A4",
                        print_background=True,
                        margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
                    )
                    return pdf_bytes
                finally:
                    await browser.close()
        except PDFGenerationError:
            # 已是可操作的友好错误（如精简版缺少浏览器），直接透传
            raise
        except ImportError:
            raise PDFGenerationError(
                "Playwright 未安装，请运行: uv add playwright && python -m playwright install chromium"
            )
        except Exception as e:
            raise PDFGenerationError(f"PDF 渲染失败: {e}", original=e)

    async def generate(
        self,
        html: str,
        output_path: str | Path,
        margin: dict[str, Any] | None = None,
    ) -> str:
        """渲染 HTML → 写入 PDF 文件。返回输出路径。"""
        pdf_bytes = await self.generate_bytes(html, margin=margin)
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(pdf_bytes)
        log.info("PDF 已生成: %s (%d bytes)", path, len(pdf_bytes))
        return str(path.resolve())
