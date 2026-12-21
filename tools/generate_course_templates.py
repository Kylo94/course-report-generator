#!/usr/bin/env python3
"""生成主题课程模板（数据驱动的「我的模板」）。

模板采用「数据驱动」结构：
  - config.json 的 generation.items[] 声明每页有哪些内容项、每项的 AI 提示词、
    渲染类型与来源；模板一旦选定，报告内容结构即固定。
  - template.html 是通用渲染骨架，遍历 gen_pages[页码] 渲染各项，不含硬编码字段。
  - 换模板必须重新生成，因为不同模板的 items 提示词不同。

主题模板现已归入「我的模板」，输出到 data/custom_templates/，is_builtin=false。
为避免覆盖用户已编辑的模板，默认只生成尚不存在的模板；加 --force 可强制覆盖。

用法：
    .venv/bin/python tools/generate_course_templates.py            # 生成全部（跳过已存在）
    .venv/bin/python tools/generate_course_templates.py --only cpp # 只生成 C++
    .venv/bin/python tools/generate_course_templates.py --only cpp --force
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TPL_ROOT = PROJECT_ROOT / "data" / "custom_templates"

# ---------------------------------------------------------------- 共享样式
STYLE_CSS = r"""/* 主题课程报告模板 · 数据驱动通用样式 */
@page { size: A4; margin: 0; }
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  font-family: var(--font-body, "STSong", "SimSun", serif);
  font-size: var(--fs-body, 11pt); line-height: 1.7;
  color: #1F2937; background: var(--bg-color, #FFFFFF);
}
.logo { position: absolute; z-index: 2; }
.logo-top-left    { top: var(--logo-offset-top, 9mm); left: var(--logo-offset-left, 9mm); }
.logo-top-right   { top: var(--logo-offset-top, 9mm); right: var(--logo-offset-right, 9mm); }
.logo-top-center  { top: var(--logo-offset-top, 9mm); left: 50%; transform: translateX(-50%); }

.cover-head { text-align: center; margin-bottom: 5mm; }
.cover-title {
  font-family: var(--font-title, "Heiti SC", "PingFang SC", sans-serif);
  font-size: var(--fs-title, 24pt); font-weight: 700;
  color: var(--primary); letter-spacing: 2pt; line-height: 1.35;
}
.cover-sub { margin-top: 3mm; font-size: 10.5pt; color: #475569; }
.student-chip {
  display: inline-block; margin-top: 3mm; padding: 2mm 7mm;
  border: 1px solid #DCE3EA; border-radius: 10mm; background: #FFFFFF;
  font-size: 11pt; color: #334155;
}
.page-header {
  font-family: var(--font-title, "Heiti SC", "PingFang SC", sans-serif);
  font-size: 16pt; font-weight: 700; color: var(--primary);
  text-align: center; margin-bottom: 6mm; padding-bottom: 3mm;
  border-bottom: 1px solid #DCE3EA;
}
.sec-title {
  font-family: var(--font-title, "Heiti SC", "PingFang SC", sans-serif);
  font-size: 13pt; font-weight: 700; color: var(--primary);
  margin: 5mm 0 3mm; padding: 2mm 4mm;
  background: var(--secondary); border-radius: 2mm;
  display: flex; align-items: center; gap: 2.5mm;
}
.sec-title::before { content: ""; width: 3px; height: 4mm; background: var(--primary); border-radius: 2px; }
.mission {
  border: 1px solid #E2E8F0; border-left: 4px solid var(--primary);
  border-radius: 0 3mm 3mm 0; background: var(--secondary);
  padding: 4mm 5mm; margin: 3mm 0 4mm;
}
.mission-text { font-size: 10.5pt; color: #334155; line-height: 1.75; }
.kp-grid { display: flex; flex-wrap: wrap; gap: 3mm; margin: 3mm 0; }
.kp-item {
  border: 1px solid #E2E8F0; border-radius: 2mm; padding: 2.5mm 4mm;
  font-size: 10pt; color: #334155; background: #FFFFFF;
}
.block { border-top: 1px dashed #DCE3EA; padding: 3mm 0; }
.block:first-child { border-top: 0; }
.block-title { font-weight: 700; color: var(--primary); font-size: 11pt; margin-bottom: 1.5mm; }
.block-text { font-size: 10pt; color: #475569; line-height: 1.7; }
.spec { width: 100%; border-collapse: collapse; margin: 3mm 0; font-size: 9.5pt; }
.spec td { border: 1px solid #E2E8F0; padding: 2.2mm 3mm; vertical-align: top; }
.spec td.k { width: 30%; background: var(--secondary); color: var(--primary); font-weight: 600; }
.spec td.v { color: #334155; line-height: 1.55; }
.tips {
  margin: 3mm 0; padding: 3mm 4mm; background: #FFFBEB;
  border: 1px solid #FDE68A; border-radius: 2mm;
  font-size: 9.5pt; color: #78530B; line-height: 1.6;
}
.vocab-card {
  margin: 3mm 0; padding: 4mm 5mm; background: #FFFFFF;
  border: 1px solid #E2E8F0; border-left: 3px solid var(--primary); border-radius: 0 2mm 2mm 0;
}
.vocab-word { font-size: 14pt; font-weight: 700; color: var(--primary); margin-right: 4mm; }
.vocab-phonetic { font-size: 10pt; color: #94A3B8; font-style: italic; }
.vocab-row { margin-bottom: 2mm; font-size: 10.5pt; color: #334155; }
.vocab-label { font-weight: 600; color: #64748B; margin-right: 2mm; }
.eval {
  border: 1px solid #E2E8F0; border-radius: 3mm; padding: 4mm 5mm;
  background: #FFFFFF; font-size: 10.5pt; color: #334155;
  line-height: 1.85; text-indent: 2em;
}
.img-grid { --grid-h: 52mm; }
.img-grid .img-cell { border: 1px solid #E1E7ED; background: #FFFFFF; }
.ph {
  border: 1px dashed #CBD5E1; border-radius: 2mm; background: #FFFFFF;
  color: #94A3B8; display: flex; align-items: center; justify-content: center;
  height: 100%; font-size: 10pt;
}
.density-compact .cover-title { font-size: calc(var(--fs-title, 24pt) * 0.85); }
.density-compact .sec-title { font-size: 11.5pt; margin: 3.5mm 0 2mm; }
.density-compact .mission-text, .density-compact .block-text { font-size: 9.5pt; line-height: 1.6; }
.density-ultra .cover-title { font-size: calc(var(--fs-title, 24pt) * 0.75); }
.density-ultra .sec-title { font-size: 10.5pt; margin: 3mm 0 2mm; }
.density-ultra .mission-text, .density-ultra .block-text { font-size: 9pt; line-height: 1.5; }
.density-ultra .kp-item { font-size: 9pt; padding: 2mm 3mm; }
"""

# ---------------------------------------------------------------- 通用 HTML
# 遍历 gen_pages[页码] 渲染每一项，按 type 选择渲染方式，不含任何硬编码字段。
TEMPLATE_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>{{ css_content | safe }}</style>
<style>{{ custom_style | safe }}</style>
</head>
<body>
{% macro pics(imgs, h) %}{% set arr = (imgs or [])[:4] %}{% if arr|length > 0 %}<div class="img-grid count-{{ arr|length }}" style="--grid-h:{{ h }}mm">{% for s in arr %}<div class="img-cell"><img src="{{ s }}" alt=""></div>{% endfor %}</div>{% else %}<div style="height:{{ h }}mm"><div class="ph">相关图片待补充</div></div>{% endif %}{% endmacro %}
{% macro render_item(it, density) %}
  {% if it.type == 'images' %}
    <div class="sec-title">{{ it.label }}</div>{{ pics(it.images, 50) }}
  {% elif it.type == 'tags' %}
    <div class="sec-title">{{ it.label }}</div>
    <div class="kp-grid">{% for v in (it.value or []) %}<span class="kp-item">{{ v }}</span>{% else %}<span class="kp-item">暂无记录</span>{% endfor %}</div>
  {% elif it.type == 'cards' %}
    <div class="sec-title">{{ it.label }}</div>
    {% for c in (it.value or []) %}<div class="block"><div class="block-title">{{ c.kp }}</div><div class="block-text">{{ c.text }}</div></div>{% else %}<div class="block"><div class="block-text">本课内容暂未生成。</div></div>{% endfor %}
  {% elif it.type == 'table' %}
    <div class="sec-title">{{ it.label }}</div>
    <table class="spec">{% for row in (it.value or []) %}<tr><td class="k">{{ row.key }}</td><td class="v">{{ row.value }}</td></tr>{% else %}<tr><td class="k">—</td><td class="v">暂无记录</td></tr>{% endfor %}</table>
  {% elif it.type == 'vocabulary' %}
    <div class="sec-title">{{ it.label }}</div>
    <div class="vocab-card">
      <div class="vocab-row"><span class="vocab-word">{{ it.value.word }}</span><span class="vocab-phonetic">{{ it.value.phonetic }}</span></div>
      <div class="vocab-row"><span class="vocab-label">释义：</span>{{ it.value.meaning }}</div>
      <div class="vocab-row"><span class="vocab-label">例句：</span>{{ it.value.example }}</div>
    </div>
  {% elif it.type == 'homework' %}
    <div class="sec-title">{{ it.label }}</div>
    <div class="mission"><div class="mission-text">{{ it.value.goal or '暂无作业' }}</div></div>
    {% if it.value.hint %}<div class="tips"><b>思路提示：</b>{{ it.value.hint }}</div>{% endif %}
  {% else %}
    <div class="sec-title">{{ it.label }}</div>
    <div class="mission"><div class="mission-text">{{ it.value or '暂无记录' }}</div></div>
  {% endif %}
{% endmacro %}
{% set pages = gen_pages.keys()|sort|list %}
{% for pno in pages %}
<div class="page page-{{ pno }} {{ density['p' ~ pno] if density else '' }}">
  {% if logo and (pno == 1 or logo.show_on_all_pages) %}<div class="logo logo-{{ logo.position if logo else 'top-right' }}">{% if logo.data_uri %}<img src="{{ logo.data_uri }}" alt="Logo" style="width: {{ logo.width_mm }}mm;">{% endif %}</div>{% endif %}
  {% if pno == 1 %}
  <div class="cover-head">
    <div class="cover-title">{{ course_topic }}</div>
    <div class="cover-sub">{{ gen_subtitle }}</div>
    <div class="student-chip">{{ student_name }} ｜ {{ course_date }}</div>
  </div>
  {% else %}
  <div class="page-header">{{ gen_page_titles.get(pno|string, gen_page_titles.get(pno, '')) }}</div>
  {% endif %}
  <div class="page-body"><div class="fit">
    {% for it in gen_pages[pno] %}{{ render_item(it, density) }}{% endfor %}
  </div></div>
</div>
{% endfor %}
</body>
</html>
"""

# ---------------------------------------------------------------- 6 个主题配方
# 每项: (key, label, type, source, page, prompt/image_key)
def item(key, label, type_, page, prompt="", source="ai", image_key=""):
    d = {"key": key, "label": label, "type": type_, "page": page, "source": source}
    if source == "ai":
        d["prompt"] = prompt
    if type_ == "images":
        d["image_key"] = image_key
    return d


THEMES = [
    {
        "id": "print3d", "name": "3D 打印", "bg": "/api/assets/3d-print-frame.png",
        "primary": "#0E7490", "secondary": "#ECFEFF",
        "desc": "3D 打印主题边框（自带 Logo），青橙配色。封面+建模设计+打印工艺+成品评价四页结构。",
        "subtitle": "三维建模与增材制造课程学习报告",
        "page_titles": {"2": "建模思路与结构设计", "3": "打印过程与工艺记录", "4": "成品展示与学习评价"},
        "items": [
            item("design_task", "本节课设计任务", "text", 1, "用 60 字描述本节课的 3D 建模与打印任务目标。"),
            item("knowledge_points", "核心技术要点", "tags", 1, "列出本节课 5 个 3D 建模/切片/打印技术点，每条「技术点+能力」，≤15字，输出 JSON 列表。"),
            item("preview", "作品预览", "images", 1, source="fixed", image_key="effect_images"),
            item("modeling", "建模思路与结构设计", "cards", 2, "围绕每个建模技术点写 40-60 字说明，引用实际操作，输出 JSON 数组 [{kp, text}]。"),
            item("params", "切片与工艺参数", "table", 3, "列出本节课涉及的切片/打印参数（如层高、填充率、材料），输出 JSON 对象。"),
            item("process", "打印过程记录", "images", 3, source="fixed", image_key="process_images"),
            item("final", "成品展示", "images", 4, source="fixed", image_key="works_images"),
            item("review", "技术要点回顾", "tags", 4, "用 5 条标签总结本节课的 3D 打印技术要点，输出 JSON 列表。"),
            item("evaluation", "学生评价", "text", 4, source="evaluation"),
            item("homework", "课后拓展", "homework", 4, "基于本节课内容出 1 道 3D 建模/打印实践作业，输出 JSON 对象 {goal, hint}。"),
        ],
    },
    {
        "id": "drone", "name": "无人机", "bg": "/api/assets/drone-frame.png",
        "primary": "#6D28D9", "secondary": "#F5F3FF",
        "desc": "无人机主题边框（自带 Logo），紫青配色。封面+飞行原理+训练记录+任务成果四页结构。",
        "subtitle": "无人机操控与飞行任务课程学习报告",
        "page_titles": {"2": "飞行原理与操控解析", "3": "飞行训练与安全规范", "4": "任务成果与综合评价"},
        "items": [
            item("flight_task", "本节课飞行任务", "text", 1, "用 60 字描述本节课的无人机飞行任务目标。"),
            item("knowledge_points", "飞行技术要点", "tags", 1, "列出本节课 5 个无人机操控/原理技术点，每条「技术点+能力」，≤15字，输出 JSON 列表。"),
            item("preview", "飞行画面预览", "images", 1, source="fixed", image_key="effect_images"),
            item("principles", "原理与操控要点", "cards", 2, "围绕每个飞行技术点写 40-60 字说明，输出 JSON 数组 [{kp, text}]。"),
            item("safety", "安全提示", "text", 2, source="fixed"),
            item("log", "训练记录与飞行日志", "table", 3, "列出本节课飞行训练的关键数据/步骤（如起降、悬停、航线），输出 JSON 对象。"),
            item("training", "训练过程记录", "images", 3, source="fixed", image_key="run_images"),
            item("results", "飞行成果展示", "images", 4, source="fixed", image_key="works_images"),
            item("growth", "技能成长", "tags", 4, "用 5 条标签总结本节课的无人机技能成长，输出 JSON 列表。"),
            item("evaluation", "学生评价", "text", 4, source="evaluation"),
            item("homework", "课后拓展", "homework", 4, "基于本节课内容出 1 道无人机飞行练习作业，输出 JSON 对象 {goal, hint}。"),
        ],
        "fixed": {"safety": "飞行前检查电量与桨叶状态，起飞后保持在视线范围内操控，遇到异常立即降落。"},
    },
    {
        "id": "robot", "name": "机器人", "bg": "/api/assets/robot-frame.png",
        "primary": "#2563EB", "secondary": "#EFF6FF",
        "desc": "机器人主题背景，橙蓝配色。封面+机械结构搭建+程序逻辑调试+运行成果四页结构。",
        "subtitle": "机器人搭建与智能控制课程学习报告",
        "page_titles": {"2": "机械结构与搭建步骤", "3": "程序逻辑与调试记录", "4": "运行展示与学习评价"},
        "items": [
            item("build_task", "本节课搭建任务", "text", 1, "用 60 字描述本节课的机器人搭建与控制任务目标。"),
            item("knowledge_points", "核心技术要点", "tags", 1, "列出本节课 5 个机器人搭建/控制技术点，每条「技术点+能力」，≤15字，输出 JSON 列表。"),
            item("preview", "机器人预览", "images", 1, source="fixed", image_key="effect_images"),
            item("structure", "结构拆解与搭建", "cards", 2, "围绕每个搭建技术点写 40-60 字说明，输出 JSON 数组 [{kp, text}]。"),
            item("sensor", "传感器与行为逻辑", "table", 3, "列出本节课用到的传感器、触发条件与执行动作，输出 JSON 对象。"),
            item("code", "程序与调试截图", "images", 3, source="fixed", image_key="code_images"),
            item("running", "运行效果展示", "images", 4, source="fixed", image_key="works_images"),
            item("growth", "能力成长", "tags", 4, "用 5 条标签总结本节课的能力成长，输出 JSON 列表。"),
            item("evaluation", "学生评价", "text", 4, source="evaluation"),
            item("homework", "课后拓展", "homework", 4, "基于本节课内容出 1 道机器人搭建/编程作业，输出 JSON 对象 {goal, hint}。"),
        ],
    },
    {
        "id": "smallbricks", "name": "小颗粒编程", "bg": "/api/assets/small-brick-frame.png",
        "primary": "#0284C7", "secondary": "#F0F9FF",
        "desc": "小颗粒编程主题背景，橙蓝配色。封面+颗粒结构搭建+编程逻辑+作品评价四页结构。",
        "subtitle": "小颗粒积木搭建与编程课程学习报告",
        "page_titles": {"2": "颗粒结构与搭建图解", "3": "编程逻辑与传感器应用", "4": "作品展示与学习评价"},
        "items": [
            item("build_task", "本节课搭建任务", "text", 1, "用 60 字描述本节课的小颗粒搭建任务目标。"),
            item("knowledge_points", "知识点", "tags", 1, "列出本节课 5 个小颗粒搭建/编程知识点，每条「技术点+能力」，≤15字，输出 JSON 列表。"),
            item("preview", "作品预览", "images", 1, source="fixed", image_key="effect_images"),
            item("steps", "搭建步骤解析", "cards", 2, "分步骤说明本节课的小颗粒搭建过程，输出 JSON 数组 [{kp, text}]。"),
            item("logic", "程序逻辑解析", "cards", 3, "围绕每个编程知识点写 40-60 字说明，输出 JSON 数组 [{kp, text}]。"),
            item("code", "程序展示", "images", 3, source="fixed", image_key="code_images"),
            item("final", "成品展示", "images", 4, source="fixed", image_key="works_images"),
            item("evaluation", "学生评价", "text", 4, source="evaluation"),
            item("homework", "课后拓展", "homework", 4, "基于本节课内容出 1 道小颗粒搭建/编程作业，输出 JSON 对象 {goal, hint}。"),
        ],
    },
    {
        "id": "scratch", "name": "Scratch 编程", "bg": "/api/assets/scratch-frame.png",
        "primary": "#EA580C", "secondary": "#FFF7ED",
        "desc": "Scratch 编程主题背景，橙青配色。封面+角色舞台设计+脚本积木逻辑+作品测试四页结构。",
        "subtitle": "Scratch 图形化编程课程学习报告",
        "page_titles": {"2": "角色与舞台设计", "3": "脚本与积木逻辑", "4": "作品测试与学习评价"},
        "items": [
            item("create_task", "本节课创作任务", "text", 1, "用 60 字描述本节课的 Scratch 创作任务目标。"),
            item("knowledge_points", "编程知识点", "tags", 1, "列出本节课 5 个 Scratch 编程知识点，每条「积木/技术点+能力」，≤15字，输出 JSON 列表。"),
            item("preview", "作品预览", "images", 1, source="fixed", image_key="effect_images"),
            item("roles", "角色设定与舞台说明", "cards", 2, "说明本节课的角色与舞台设计，输出 JSON 数组 [{kp, text}]。"),
            item("role_img", "角色与背景图", "images", 2, source="fixed", image_key="run_images"),
            item("scripts", "积木脚本解析", "cards", 3, "围绕每个编程知识点写 40-60 字脚本说明，输出 JSON 数组 [{kp, text}]。"),
            item("code", "脚本截图", "images", 3, source="fixed", image_key="code_images"),
            item("show", "作品运行展示", "images", 4, source="fixed", image_key="works_images"),
            item("evaluation", "学生评价", "text", 4, source="evaluation"),
            item("homework", "课后拓展", "homework", 4, "基于本节课内容出 1 道 Scratch 创作作业，输出 JSON 对象 {goal, hint}。"),
        ],
    },
    {
        "id": "bigbricks", "name": "大颗粒拼搭", "bg": "/api/assets/big-brick-frame.png",
        "primary": "#4F46E5", "secondary": "#EEF2FF",
        "desc": "大颗粒拼搭主题背景，红紫配色。封面+造型结构搭建+成果评价三页结构。",
        "subtitle": "大颗粒积木创意拼搭课程学习报告",
        "page_titles": {"2": "造型结构与搭建过程", "3": "成果展示与学习评价"},
        "items": [
            item("theme", "本节课搭建主题", "text", 1, "用 60 字描述本节课的大颗粒拼搭主题与目标。"),
            item("knowledge_points", "搭建知识点", "tags", 1, "列出本节课 5 个大颗粒拼搭知识点，每条「结构/技巧+能力」，≤15字，输出 JSON 列表。"),
            item("preview", "作品预览", "images", 1, source="fixed", image_key="effect_images"),
            item("steps", "搭建步骤解析", "cards", 2, "分步骤说明本节课的大颗粒搭建过程，输出 JSON 数组 [{kp, text}]。"),
            item("process", "搭建过程图", "images", 2, source="fixed", image_key="process_images"),
            item("final", "成品展示", "images", 3, source="fixed", image_key="works_images"),
            item("evaluation", "学生评价", "text", 3, source="evaluation"),
            item("homework", "课后拓展", "homework", 3, "基于本节课内容出 1 道大颗粒创意拼搭作业，输出 JSON 对象 {goal, hint}。"),
        ],
    },
    {
        "id": "cpp", "name": "C++ 编程", "bg": "/api/assets/cpp-frame.png",
        "primary": "#1D4ED8", "secondary": "#EFF6FF",
        "desc": "C++ 编程主题背景，蓝青配色。封面+语法要点+程序逻辑+作品评价四页结构。",
        "subtitle": "C++ 程序设计与算法基础课程学习报告",
        "page_titles": {"2": "语法要点与代码解析", "3": "程序逻辑与调试记录", "4": "作品展示与学习评价"},
        "items": [
            item("learn_task", "本节课学习任务", "text", 1, "用 60 字描述本节课的 C++ 编程学习任务目标。"),
            item("knowledge_points", "核心语法知识点", "tags", 1, "列出本节课 5 个 C++ 语法/算法知识点，每条「技术点+能力」，≤15字，输出 JSON 列表。"),
            item("preview", "代码预览", "images", 1, source="fixed", image_key="code_images"),
            item("syntax", "语法要点解析", "cards", 2, "围绕每个 C++ 语法知识点写 40-60 字说明，引用实际代码，输出 JSON 数组 [{kp, text}]。"),
            item("logic", "程序逻辑与流程", "table", 3, "列出本节课程序的关键逻辑步骤（如输入处理、条件分支、循环），输出 JSON 对象。"),
            item("code", "代码与调试截图", "images", 3, source="fixed", image_key="run_images"),
            item("final", "作品运行展示", "images", 4, source="fixed", image_key="works_images"),
            item("growth", "能力成长", "tags", 4, "用 5 条标签总结本节课的 C++ 编程能力成长，输出 JSON 列表。"),
            item("evaluation", "学生评价", "text", 4, source="evaluation"),
            item("homework", "课后拓展", "homework", 4, "基于本节课内容出 1 道 C++ 编程练习作业，输出 JSON 对象 {goal, hint}。"),
        ],
    },
]


def build_config(t: dict) -> dict:
    generation = {"items": [i for i in t["items"] if i.get("key")]}
    fixed = t.get("fixed") or {}
    if fixed:
        generation["fixed_values"] = fixed
    return {
        "id": t["id"],
        "name": t["name"],
        "version": "2.0",
        "is_builtin": False,
        "parent_template": None,
        "thumbnail": "",
        "description": t["desc"],
        "page_size": "A4",
        "category": "course",
        "subtitle": t["subtitle"],
        "page_titles": t["page_titles"],
        "generation": generation,
        "theme": {
            "primary_color": t["primary"],
            "secondary_color": t["secondary"],
            "font_title": "Heiti SC",
            "font_body": "STSong",
            "font_size_title": 24,
            "font_size_body": 11,
            "background_color": "#FFFFFF",
            "background_image": t["bg"],
            "page_margin_top": 42,
            "page_margin_right": 28,
            "page_margin_bottom": 26,
            "page_margin_left": 28,
        },
        "logo_config": {
            "enabled": False, "position": "top-right", "size": 30,
            "show_on_all_pages": False, "margin": 9,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="只生成指定 id 的模板（如 cpp）")
    parser.add_argument("--force", action="store_true", help="覆盖已存在的模板目录")
    args = parser.parse_args()

    TPL_ROOT.mkdir(parents=True, exist_ok=True)
    for t in THEMES:
        if args.only and t["id"] != args.only:
            continue
        d = TPL_ROOT / t["id"]
        if d.exists() and (d / "config.json").exists() and not args.force:
            print(f"跳过（已存在，未加 --force）: {t['name']} -> {d}")
            continue
        d.mkdir(parents=True, exist_ok=True)
        (d / "config.json").write_text(
            json.dumps(build_config(t), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (d / "style.css").write_text(STYLE_CSS, encoding="utf-8")
        (d / "template.html").write_text(TEMPLATE_HTML, encoding="utf-8")
        print(f"{t['name']}: {d} ({len(t['items'])} 项)")


if __name__ == "__main__":
    main()
