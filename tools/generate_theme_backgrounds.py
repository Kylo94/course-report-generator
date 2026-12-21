#!/usr/bin/env python3
"""生成课程报告主题背景图。

仿照 templates 中「3D 打印 / 无人机」背景的风格、尺寸（1292x1820）与布局：
- 白色底 + 八边形双线边框
- 顶部渐变装饰条 / 圆点 / 速度线
- 两侧主题线稿图标列 + 点线轨道
- 顶部复用原图「瓦力工厂 WaliMaker」Logo

用法：
    .venv/bin/python tools/generate_theme_backgrounds.py
"""
from __future__ import annotations

import asyncio
import base64
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = PROJECT_ROOT / "static" / "assets"
# 使用独立的透明 logo 源文件，避免从背景图裁切时把右侧图标（机器人/3D打印机）切掉
# logo-text.png 由用户案例（无人机背景）提取，与案例保持完全一致的视觉与配色
SRC_LOGO = PROJECT_ROOT / "static" / "assets" / "logo-text.png"

W, H = 1292, 1820
# logo 源文件非透明边界（bbox），只取真实内容，去掉四周大面积透明留白
LOGO_BBOX = (0, 0, 318, 75)
# 合成到背景图上的目标尺寸与位置
# 对齐用户提供的案例（无人机/3D打印背景）：logo 约 318x75，位于顶部 x≈706, y≈160
LOGO_TARGET_W = 318
LOGO_POS = (706, 160)


# ---------------------------------------------------------------- 图标定义
# 每个图标返回 <g> 内部 SVG 片段，统一在 0..40 坐标系内绘制，stroke 由外层控制。
def gear(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<circle cx="20" cy="20" r="9" fill="none" stroke="C" stroke-width="2"/>
<circle cx="20" cy="20" r="3.5" fill="none" stroke="C" stroke-width="2"/>
<path d="M20 4v5M20 31v5M4 20h5M31 20h5M8.7 8.7l3.5 3.5M27.8 27.8l3.5 3.5M31.3 8.7l-3.5 3.5M12.2 27.8l-3.5 3.5" stroke="C" stroke-width="2" stroke-linecap="round"/></g>'''


def code(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M14 12L6 20l8 8M26 12l8 8-8 8" fill="none" stroke="C" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></g>'''


def battery(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<rect x="7" y="12" width="24" height="16" rx="3" fill="none" stroke="C" stroke-width="2"/>
<path d="M31 17h3v6h-3" fill="none" stroke="C" stroke-width="2"/>
<rect x="10" y="15" width="11" height="10" rx="1" fill="C" opacity=".55"/></g>'''


def wifi(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M8 16a17 17 0 0 1 24 0M12 20a11 11 0 0 1 16 0M16 24a5 5 0 0 1 8 0" fill="none" stroke="C" stroke-width="2" stroke-linecap="round"/>
<circle cx="20" cy="29" r="1.8" fill="C"/></g>'''


def cloud(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M11 27a6 6 0 0 1 0-12 8 8 0 0 1 15-2 6.5 6.5 0 0 1 2 13z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/></g>'''


def pin(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M20 5a9 9 0 0 0-9 9c0 6 9 18 9 18s9-12 9-18a9 9 0 0 0-9-9z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/>
<circle cx="20" cy="14" r="3" fill="none" stroke="C" stroke-width="2"/></g>'''


def layers(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M20 6L6 14l14 8 14-8z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/>
<path d="M6 21l14 8 14-8M6 27l14 8 14-8" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round" opacity=".65"/></g>'''


def wrench(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M25 6a8 8 0 0 0-9 11L6 27a3 3 0 0 0 4 4l10-10a8 8 0 0 0 11-9l-5 5-5-1-1-5z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/></g>'''


def propeller(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<circle cx="20" cy="20" r="3" fill="none" stroke="C" stroke-width="2"/>
<path d="M20 17c-2-6-1-11 0-11s3 5 1 11M23 20c6-2 11-1 11 0s-5 3-11 1M20 23c2 6 1 11 0 11s-3-5-1-11M17 20c-6 2-11 1-11 0s5-3 11-1" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/></g>'''


def arrow(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M20 6v24M20 30l-6-6M20 30l6-6" fill="none" stroke="C" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></g>'''


def robot(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<rect x="9" y="13" width="22" height="18" rx="5" fill="none" stroke="C" stroke-width="2"/>
<path d="M20 13V8M20 8a2 2 0 1 0 0-.1" fill="none" stroke="C" stroke-width="2" stroke-linecap="round"/>
<circle cx="15" cy="21" r="1.8" fill="C"/><circle cx="25" cy="21" r="1.8" fill="C"/>
<path d="M15 26h10M4 20v6M36 20v6" fill="none" stroke="C" stroke-width="2" stroke-linecap="round"/></g>'''


def chip(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<rect x="11" y="11" width="18" height="18" rx="2" fill="none" stroke="C" stroke-width="2"/>
<rect x="16" y="16" width="8" height="8" rx="1" fill="none" stroke="C" stroke-width="1.6"/>
<path d="M15 11V6M25 11V6M15 34v-5M25 34v-5M11 15H6M11 25H6M34 15h-5M34 25h-5" stroke="C" stroke-width="2" stroke-linecap="round"/></g>'''


def arm(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M8 32h10l6-12 8 4" fill="none" stroke="C" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
<circle cx="18" cy="32" r="2.5" fill="none" stroke="C" stroke-width="2"/>
<circle cx="24" cy="20" r="2.5" fill="none" stroke="C" stroke-width="2"/>
<path d="M32 24v6M29 24h6" stroke="C" stroke-width="2" stroke-linecap="round"/></g>'''


def wheel(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<circle cx="20" cy="20" r="12" fill="none" stroke="C" stroke-width="2"/>
<circle cx="20" cy="20" r="4" fill="none" stroke="C" stroke-width="2"/>
<path d="M20 8v8M20 24v8M8 20h8M24 20h8" stroke="C" stroke-width="2"/></g>'''


def minifig(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<circle cx="20" cy="9" r="5" fill="none" stroke="C" stroke-width="2"/>
<path d="M14 17h12v11H14z" fill="none" stroke="C" stroke-width="2"/>
<path d="M14 20l-6 5M26 20l6 5M17 28v6M23 28v6" fill="none" stroke="C" stroke-width="2" stroke-linecap="round"/></g>'''


def brick(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<rect x="7" y="16" width="26" height="14" rx="2" fill="none" stroke="C" stroke-width="2"/>
<circle cx="14" cy="12" r="2.6" fill="none" stroke="C" stroke-width="2"/>
<circle cx="26" cy="12" r="2.6" fill="none" stroke="C" stroke-width="2"/></g>'''


def stud_plate(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<rect x="6" y="18" width="28" height="11" rx="2" fill="none" stroke="C" stroke-width="2"/>
<circle cx="12" cy="14" r="2.2" fill="none" stroke="C" stroke-width="1.8"/>
<circle cx="20" cy="14" r="2.2" fill="none" stroke="C" stroke-width="1.8"/>
<circle cx="28" cy="14" r="2.2" fill="none" stroke="C" stroke-width="1.8"/></g>'''


def cat(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M10 17l2-8 7 5h2l7-5 2 8v8a7 7 0 0 1-14 0z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/>
<circle cx="16" cy="21" r="1.3" fill="C"/><circle cx="24" cy="21" r="1.3" fill="C"/>
<path d="M18 26h4M13 25l-5-2M27 25l5-2" stroke="C" stroke-width="1.6" stroke-linecap="round"/></g>'''


def flag(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M14 6v28" stroke="C" stroke-width="2.4" stroke-linecap="round"/>
<path d="M15 7h17l-4 6 4 6H15z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/></g>'''


def play(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<circle cx="20" cy="20" r="13" fill="none" stroke="C" stroke-width="2"/>
<path d="M17 14l9 6-9 6z" fill="C"/></g>'''


def sprite(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<rect x="6" y="8" width="28" height="24" rx="3" fill="none" stroke="C" stroke-width="2"/>
<path d="M6 15h28" stroke="C" stroke-width="1.6"/>
<circle cx="11" cy="11.5" r="1" fill="C"/><circle cx="15" cy="11.5" r="1" fill="C"/>
<path d="M13 25l4-5 4 5z" fill="none" stroke="C" stroke-width="1.8" stroke-linejoin="round"/></g>'''


def bigbrick(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<rect x="6" y="17" width="28" height="14" rx="2" fill="none" stroke="C" stroke-width="2"/>
<circle cx="12" cy="13" r="3" fill="none" stroke="C" stroke-width="2"/>
<circle cx="28" cy="13" r="3" fill="none" stroke="C" stroke-width="2"/></g>'''


def axle(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<rect x="8" y="18" width="24" height="4" rx="2" fill="none" stroke="C" stroke-width="2"/>
<circle cx="12" cy="20" r="6" fill="none" stroke="C" stroke-width="2"/>
<circle cx="28" cy="20" r="6" fill="none" stroke="C" stroke-width="2"/></g>'''


def house(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M6 20L20 8l14 12" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/>
<path d="M10 19v13h20V19M17 32v-8h6v8" fill="none" stroke="C" stroke-width="2"/></g>'''


def bulb(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M14 24a8 8 0 1 1 12 0v4H14z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/>
<path d="M15 31h10M17 34h6" stroke="C" stroke-width="2" stroke-linecap="round"/></g>'''


def screwdriver(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M24 6l10 10-8 8-10-10z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/>
<path d="M16 14L6 34" stroke="C" stroke-width="3" stroke-linecap="round"/></g>'''


def music(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M16 27V11l14-3v16" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/>
<circle cx="13" cy="28" r="3.5" fill="none" stroke="C" stroke-width="2"/>
<circle cx="27" cy="25" r="3.5" fill="none" stroke="C" stroke-width="2"/></g>'''


def pencil(x, y, s=1.0):
    return f'''<g transform="translate({x},{y}) scale({s})">
<path d="M10 30l3-8 14-14 5 5L18 27z" fill="none" stroke="C" stroke-width="2" stroke-linejoin="round"/>
<path d="M10 30l4 2M27 8l5 5" stroke="C" stroke-width="2" stroke-linecap="round"/></g>'''


THEMES = {
    "机器人": {
        "file": "robot-frame.png",
        "frame": "#F97316", "inner": "#2563EB", "dot": "#38BDF8",
        "corner": [robot, gear], "left": [chip, gear, arm, code, wheel, gear, wrench, battery, chip],
        "right": [robot, wifi, gear, propeller, code, pin, gear, cloud, arm],
    },
    "小颗粒编程": {
        "file": "small-brick-frame.png",
        "frame": "#F59E0B", "inner": "#0EA5E9", "dot": "#FBBF24",
        "corner": [brick, minifig], "left": [stud_plate, gear, code, minifig, brick, wifi, gear, battery, stud_plate],
        "right": [brick, screwdriver, gear, code, wheel, cloud, minifig, pin, gear],
    },
    "Scratch编程": {
        "file": "scratch-frame.png",
        "frame": "#F97316", "inner": "#06B6D4", "dot": "#FDBA74",
        "corner": [cat, flag], "left": [sprite, cat, code, flag, play, gear, music, layers, cat],
        "right": [flag, pencil, code, sprite, play, cloud, cat, wifi, flag],
    },
    "大颗粒拼搭": {
        "file": "big-brick-frame.png",
        "frame": "#EF4444", "inner": "#6366F1", "dot": "#F97316",
        "corner": [bigbrick, house], "left": [bigbrick, axle, gear, wheel, house, layers, wrench, bigbrick, minifig],
        "right": [house, bigbrick, gear, axle, wheel, bulb, bigbrick, pin, gear],
    },
    "C++编程": {
        "file": "cpp-frame.png",
        "frame": "#1D4ED8", "inner": "#0891B2", "dot": "#38BDF8",
        "corner": [code, chip],
        "left": [code, chip, layers, gear, code, battery, cloud, code, chip],
        "right": [code, gear, code, wifi, chip, code, bulb, layers, gear],
    },
}


def build_svg(theme: dict, logo_uri: str) -> str:
    c1 = theme["frame"]   # 外框/装饰橙红系
    c2 = theme["inner"]   # 内框/图标蓝青系
    c3 = theme["dot"]     # 点线浅色

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
    parts.append(f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>')

    # ---- 外八边形框 ----
    oct_outer = "76,40 1216,40 1263,100 1263,1700 1216,1780 76,1780 29,1700 29,100"
    oct_inner = "95,58 1197,58 1246,115 1246,1685 1197,1762 95,1762 46,1685 46,115"
    parts.append(f'<polygon points="{oct_outer}" fill="none" stroke="{c1}" stroke-width="1.6"/>')
    parts.append(f'<polygon points="{oct_inner}" fill="none" stroke="{c2}" stroke-width="1.4" opacity=".9"/>')
    # 内框第二条更细
    oct_inner2 = "100,64 1192,64 1239,118 1239,1682 1192,1756 100,1756 53,1682 53,118"
    parts.append(f'<polygon points="{oct_inner2}" fill="none" stroke="{c2}" stroke-width=".8" opacity=".45"/>')

    # ---- 顶部装饰 ----
    parts.append(f'<rect x="120" y="58" width="470" height="3" rx="1.5" fill="{c2}" opacity=".3"/>')
    parts.append(f'<circle cx="385" cy="58" r="6" fill="{c1}"/>')
    parts.append(f'<rect x="700" y="53" width="290" height="8" rx="4" fill="{c2}" opacity=".85"/>')
    parts.append(f'<path d="M816 70q-14-8-28 0M824 78q-14-8-28 0M832 86q-14-8-28 0" fill="none" stroke="{c2}" stroke-width="3" stroke-linecap="round" opacity=".8"/>')

    # ---- 左侧点线轨道 + 右侧虚线轨道 ----
    parts.append(f'<path d="M88 175V1700" stroke="{c2}" stroke-width="1.4" opacity=".55"/>')
    for yy in range(180, 1700, 26):
        parts.append(f'<circle cx="88" cy="{yy}" r="2.2" fill="{c2}" opacity="{0.8 if yy%52 else 0.45}"/>')
    parts.append(f'<path d="M1204 175V1700" stroke="{c1}" stroke-width="1.6" stroke-dasharray="4 7" opacity=".75"/>')

    # ---- Logo（渲染后由 PIL 合成，SVG 作为 img 加载时无法内嵌 data URI 图片） ----

    # ---- 四角大图标 ----
    corners = theme["corner"]
    corner_spots = [(96, 100), (1136, 100), (96, 1624), (1136, 1624)]
    for idx, (xx, yy) in enumerate(corner_spots):
        fn = corners[idx % len(corners)]
        parts.append(f'<g stroke="{c2}" stroke-linecap="round" opacity=".9">{fn(xx, yy, 1.15).replace("C", c2)}</g>')

    # ---- 两侧图标列 ----
    left_icons = theme["left"]
    right_icons = theme["right"]
    step = 158
    for i, fn in enumerate(left_icons[:9]):
        yy = 270 + i * step
        parts.append(f'<g opacity=".88">{fn(60, yy, 0.95).replace("C", c2)}</g>')
    for i, fn in enumerate(right_icons[:9]):
        yy = 270 + i * step
        parts.append(f'<g opacity=".88">{fn(1172, yy, 0.95).replace("C", c1 if i % 3 == 0 else c2)}</g>')

    # ---- 底部装饰 ----
    parts.append(f'<rect x="120" y="1760" width="470" height="3" rx="1.5" fill="{c2}" opacity=".3"/>')
    parts.append(f'<circle cx="385" cy="1760" r="5" fill="{c1}"/>')
    parts.append(f'<path d="M700 1760q14-8 28 0M708 1768q14-8 28 0" fill="none" stroke="{c2}" stroke-width="2.5" stroke-linecap="round" opacity=".8"/>')
    parts.append(f'<rect x="860" y="1756" width="200" height="8" rx="4" fill="{c2}" opacity=".85"/>')
    parts.append(f'<circle cx="1218" cy="1760" r="3" fill="{c1}"/>')

    parts.append("</svg>")
    return "\n".join(parts)


async def render_svg_to_png(svg: str, out_path: Path) -> None:
    html = (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<style>html,body{margin:0;padding:0;background:#fff}</style></head><body>'
        f'<img width="{W}" height="{H}" src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}">'
        "</body></html>"
    )
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
            await page.set_content(html, wait_until="load")
            await page.screenshot(path=str(out_path), full_page=False)
        finally:
            await browser.close()


def make_logo_uri() -> str:
    im = Image.open(SRC_LOGO).convert("RGBA")
    buf = __import__("io").BytesIO()
    im.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def load_scaled_logo() -> Image.Image:
    """从透明源 logo 中裁出真实内容并等比缩放，确保 logo 完整不被裁切。"""
    src = Image.open(SRC_LOGO).convert("RGBA")
    # 以实际非透明 bbox 为准（若头部常量过时则自动重算），去掉四周留白
    bbox = src.getchannel("A").getbbox() or LOGO_BBOX
    logo = src.crop(bbox)
    ratio = LOGO_TARGET_W / logo.width
    target_h = round(logo.height * ratio)
    return logo.resize((LOGO_TARGET_W, target_h), Image.LANCZOS)


async def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    logo = load_scaled_logo()
    for name, theme in THEMES.items():
        out = OUT_DIR / theme["file"]
        await render_svg_to_png(build_svg(theme, ""), out)
        # 合成 Logo（透明图直接 alpha 覆盖，等比缩放后完整贴入，不裁切）
        im = Image.open(out).convert("RGBA")
        im.alpha_composite(logo, LOGO_POS)
        im.convert("RGB").save(out)
        print(f"{name}: {out} {im.size} logo={logo.size} {out.stat().st_size} bytes")


if __name__ == "__main__":
    asyncio.run(main())
