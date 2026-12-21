# 📄 课程报告生成工具 v1.8.0

**Course Report Generator** — 少儿编程 / 科技课程教师课后报告生成工具。

> **一句话理解这个项目：模板即产品。** 把模板写好——定义好每页生成哪些内容项、用什么提示词、配什么版式与知识体系——选好模板、勾好学生，就能一键生成排版精美的 A4 报告（PDF / Word / 长图）。模板决定报告长什么样、写什么内容；换模板即换一整套报告结构。

项目主页：[https://kylo94.github.io/course-report-generator/](https://kylo94.github.io/course-report-generator/)

---

## 为什么是「模板驱动」

从 v1.6 起，报告内容不再由代码里的固定步骤写死，而是由**模板配置驱动**：

- 每个模板的 `config.json` 里有一个 `generation.items[]`，声明这份报告**生成哪些内容项**（知识点、任务、过程、作业、评价……）、**每项用什么 AI 提示词**、**填在第几页**、**用什么渲染类型**（标签 / 文本 / 卡片 / 表格 / 词汇 / 作业 / 图片）。
- 选定模板后，生成流程逐项读取配置、调用 AI、把结果按页组装；渲染层同样按配置遍历，不含硬编码字段。
- **换模板 = 换一整套内容结构与提示词**，必须重新生成。同一节课用不同模板，会得到结构完全不同、各自贴合其知识体系的报告。

模板还承载课程知识体系：主题模板（Python / C++ / 无人机 / 3D 打印 / 机器人 / 小颗粒 / 大颗粒 / Scratch）的提示词与页标题，均按其课程库里的**上课流程、重点知识与知识点内容**编排，而不是泛泛的通用措辞。

---

## 四大管理维度

项目围绕四个维度组织数据与流程。理解这四个维度，就理解了整个软件。

### 1. 班级管理

班级是「生成报告」的入口，也是模板与课程的落点。

- **教师归属**：个人版 / 校区版切换；班级归属教师，工作台与班级列表默认只显示当前教师，可随时切换。教师页显示名下班级数，「管理班级」可跳转到同页「班级」tab 并预选教师。
- **班级预设模板**：每个班级可设置「预设课程报告模板」，生成课程报告时直接读取该模板，免去每次手动选择；优先级为 **班级预设 > 最近使用 > 第一个课程模板**。
- **课程仓库 / 分支绑定**：班级可绑定「Git 仓库路径 + 分支名」，生成报告时只读该分支已提交内容；Python / C++ 同名分支互不混淆，可一键把工作区切到绑定分支。绑定的是「仓库路径 + 分支名」而非裸分支名，通过 `git archive` 导出只读快照（按 commit 缓存于 `data/git-snapshots/`），不 checkout、不动 IDE 工作区。
- **批量生成入口**：班级卡片显示上次课程与草稿数，可直接「分析最新提交」进入工作台，或「继续草稿」。支持手动调整班级显示顺序。

### 2. 学生管理

学生是报告的生成对象，也是成长档案的主体。

- **增删改查**：学生 CRUD、Excel / CSV 批量导入导出、搜索、批量删除。
- **多班与转班**：一个学生可属于多个班级，支持转班与退课，历史报告不丢失。
- **基础档案**：姓名、年龄、性别、基础水平（`base_level`）、性格特点等，直接参与评价措辞与作业难度。
- **按班筛选**：生成报告时按当前班级勾选学生，未勾选的不生成；勾选结果同时决定本课导出范围。

### 3. 知识点管理（课程库）

课程库是报告内容的**知识底座**，为生成提供目标、知识点、过程、作业等结构化语料。

- **从在线 PPT 自动建库**：内置数据管线遍历瓦力工厂课程 URL，用浏览器渲染在线 PPT，提取每页正文与讲师备注，再由 AI 提炼为结构化字段：`objectives` 学习目标、`knowledge_points` 知识点、`process` 上课过程、`homework` 课后作业、`vocabulary` 核心词汇、`exercises` 练习。
- **三级结构**：按目录自动建立 **课程方向 › 阶段 › 章 › 节**，覆盖 Python / C++ / 无人机 / 3D 打印 / 机器人 / 小颗粒 / 大颗粒 / Scratch / 单片机 / 考级 / 智趣科创 等方向。
- **卡片式浏览**：以彩色卡片一层层展开（方向 → 阶段 → 章 → 课），支持搜索、收藏、面包屑导航；课程详情展示目标 / 知识点 / 过程 / 作业 / 词汇 / 练习。
- **录入方式**：手动录入、AI 识别录入、文件夹批量导入；节内可维护知识点与两张默认图（展示图 / 过程图）。
- 数据管线见 [课程库数据管线](#课程库数据管线)。

### 4. 成长维度管理

成长维度把「一节课的报告」串成「一个学生的成长轨迹」。

- **五维评分**：课堂专注力 / 动手能力 / 知识点掌握 / 调试能力 / 协作表达，0–5 分拖拽打分。
- **成长档案**：一页看曲线与知识点积累；历史评分用确定性规则补合理基线（不调用 AI），已手工填过的不覆盖。
- **阶段性课程报告**：按班级汇总每位学生近 10 节课与知识点，生成一页 A4 连贯表格与阶段评价，缺课占位；使用独立的阶段报告模板，导出到与课程报告相同的输出目录。
- **报告记录**：原「草稿管理」更名为「报告记录」，课程报告与阶段报告统一在此记录、按类型筛选、可二次编辑与重新导出。

---

## 模板系统

模板是「版式 + 外观方案 + 内容生成配方」。在「模板管理」中维护，分两类、互不混用：

- **课程报告模板**：按课程方向编排（Python / C++ / 无人机 / 3D 打印 / 机器人 / 小颗粒 / 大颗粒 / Scratch 等），供工作台生成单节课程报告。
- **阶段报告模板**：供「阶段报告」页面生成班级阶段性汇总报告。

UI 只显示「我的模板」；内置模板作为创建时的基础可选并预览，不单列为杂乱列表。工作台右侧选课程模板，阶段报告页选阶段模板。背景、Logo、位置与微调都在「模板管理」里编辑，Word / PDF / 长图三种格式通用。

### 模板内容项

`generation.items[]` 每一项：

| 字段 | 说明 |
|---|---|
| `key` | 唯一键，结果存入 `generated_fields[key]` |
| `label` | 报告中显示的标题 |
| `type` | 渲染类型：`tags` / `text` / `cards` / `table` / `vocabulary` / `homework` / `images` |
| `page` | 填入第几页（1–6） |
| `source` | `ai` 按提示词生成 / `evaluation` 走五维评价原逻辑 / `fixed` 固定值 |
| `prompt` | `source=ai` 时的专属生成提示词 |

无 `generation` 配置的旧模板回退到默认配方（知识点 / 内容详解 / 能力提升 / 词汇 / 作业 / 评价），保证向后兼容。模板开发细节见 [templates/README.md](templates/README.md)。

### 创建与编辑模板

- 在「模板管理」点「创建模板」，可选任一内置课程 / 阶段模板作为基础，选择时可预览样式。
- 可编辑副标题、各页标题、报告大标题，以及每个内容项的标签、类型、页码和提示词。
- 背景图与 Logo 可配置；主题模板的背景图自带 Logo，位置以案例图为准。

---

## 报告生成流程

从「报告工作台」选班级进入，四步向导：

1. **内容来源**：手动选择目录 / Git 分析（按绑定分支分析最近提交，识别课程名与日期）/ 手动填写内容（无代码课程）。右侧公共设置（输出目录、模板、截图）从第 1 步起可见。
2. **预览生成**：确认课程日期、名称、知识点预览，勾选本课学生；点「生成报告」后由后台任务执行，显示真实阶段进度，可取消、可离开页面继续，完成时浏览器通知。
3. **检查修改**：编辑知识点、内容详解、单词、作业与每位学生评价，支持单学生评价重试、30 秒自动保存。
4. **确认并导出**：确认名单，逐份导出 PDF + Word（+ 长图），失败项自动跳过。

工作台顶部常驻分支状态条，显示绑定仓库 / 分支、当前检出分支与一致性，可一键切换。

---

## 导出

- **PDF**：Playwright 驱动 Chromium 渲染精准 A4 排版；标准版内置 headless shell，精简版复用本机 Chrome / Edge / Chromium。
- **Word**：python-docx 原生生成（非 PDF 转 Word），全部文字可编辑、图片内嵌可替换；修改后的 docx 可导回工具。
- **长图**：HTML 直出截图，导出结果文件夹中包含长图文件。
- **导出审查**：导出前审查作品图① / 过程图②并登记上课日期；若设置了个人图，默认图为空也可通过审查。默认图展示名统一为「展示图」与「过程图」。

---

## 课程库数据管线

数据管线独立于 Web 服务，位于 `tools/`，分三步：

```bash
# 1) 抓取：遍历课程目录下所有 ppt.url，用浏览器渲染在线 PPT，提取每页正文 + 讲师备注
uv run python tools/build_course_library.py crawl --subject python --workers 2 --wait 3000
#    其他方向：--subject c++ / 3D打印 / scratch / 单片机 / 大颗粒 / 小颗粒 / 无人机 / 智趣科创 / 考级
#    全方向批量：./tools/build_all_course_library.sh

# 2) 提炼：AI 把讲义提炼为 objectives / knowledge_points / process / homework / vocabulary / exercises
uv run python tools/build_course_library.py refine --subject python --workers 6

# 3) 导入：按目录层级写入课程库数据库
uv run python tools/import_refined.py --subject python --clear
```

中间结果落在 `data/course_import/<方向>/raw/` 与 `refined/`，支持断点续传（已存在的文件自动跳过）。`--clear` 会在导入前清空该方向旧数据，避免重复。

> 课程库内容用于报告生成的知识底座；知识点字段也作为报告兜底语料。课程库与报告记录是两套独立数据，历史回填脚本默认不写课程库。

---

## 快速开始

```bash
# 1. 安装 uv（包管理器）
curl -LsSf https://astral.sh/uv/install.sh | sh        # macOS / Linux
# brew install uv                                       # macOS Homebrew
# powershell -c "irm https://astral.sh/uv/install.ps1 | iex"  # Windows

# 2. 安装依赖并启动
uv sync
uv run python main.py

# 3. 浏览器打开 http://localhost:8765，在「设置」页面填写 AI 配置
```

首次启动自动创建 SQLite 数据库，无需额外配置。AI 供应商、API Key、模型都在「设置」页面维护，加密保存，保存后即时生效。

### C/C++ 工程

把项目文件夹填入「项目文件夹」即可，例如 `/path/to/your/courses/CPlus/01 基本语法`。系统自动识别入口文件（`main.cpp` / `main.c` / 含 `main()` 的文件）、函数 / 类 / 结构体、`#include`，以及顶部的 `/* 课程 ... 作业 ... */` 或 `// 课程 ...` 注释，之后走同一套生成与导出流程。

---

## 提高 AI 准确度的代码注释规范

启动文件顶部的注释是 AI 理解课程内容的依据。

| 格式 | 示例 | 说明 |
|------|------|------|
| `# Course: <主题>` | `# Course: 飞翔的小鸟第一课` | 英文标记+冒号（推荐） |
| `# 课程：<主题>` / `# 课程 <主题>` | `# 课程：飞翔的小鸟第一课` | 中文标记（Walimaker 风格） |
| `# 主题：<主题>` / `# 课程名：<主题>` | `# 主题：飞翔的小鸟第一课` | 其它写法 |

标题之后每行一个目标，AI 会据此提取知识点：

```python
# Course: 飞向地球
# 目标：
# 1. 使用键盘方向键控制飞船移动
# 2. 为黑洞添加引力效果
# 作业:
#  - 给飞船添加燃料条效果
```

C/C++ 使用 `//` 或 `/* ... */`，标记文字相同（如 `// 课程：绘制五角星`、`// 作业:`）。非 Python 课程（Scratch / 机器人 / 硬件）可在项目文件夹建 `course.py`，用注释描述「本节课教学内容 / 学生完成内容 / 本节课重点」。

**建议**：注释要具体（「用 `collide()` 检测飞船与陨石碰撞」优于「实现碰撞检测」）；代码结构清晰、函数名体现功能；项目文件夹只放本节课相关源码。

### 项目类型自动识别

工具根据 `import` / `#include` 判断项目类型，影响 AI 的知识点取向：

| 框架/库 | 识别类型 | 框架/库 | 识别类型 |
|---------|---------|---------|---------|
| `pygame` | `pygame` | `pgzero` / `walimaker` | `pgzero` |
| `turtle` | `turtle` | `tkinter` | `tkinter` |
| `pyqt` / `pyside` | `pyqt` | `arcade` | `arcade` |
| `flask` / `django` | `web` | `<iostream>` / `<stdio.h>` | `cpp` / `c` |

### 从 Git 提交自动生成课程目标（可选）

在「报告工作台」点「✨ 从提交生成目标」，按文件夹路径取最近两次含代码新增的提交，AI 生成 3–5 条课程目标及 `# Course` / `# 目标` 注释，弹窗内可修改、可复制。点「⬇ 写入原文件并自动提交」会写回真实工作区、自动备份原文件，并用 `git commit --amend --no-edit` 并入上次提交（不新增提交记录，沿用原作者身份；不自动推送）。写入前会自动对齐工作区分支，有未提交改动时拒绝覆盖。

### 课程阶段判断（评价措辞）

生成时自动判断课程阶段，让评价按当前进度措辞。**优先级**：手动指定 > 课程目录 `Level N` > 该班历史报告数。目录含 `Level 0/1/2/3` 分别对应启蒙 / 基础 / 进阶 / 综合应用；进阶及以上阶段在 prompt 中禁用「入门 / 刚打基础」等话术。判断不准可在第 2 步「更多生成设置 → 课程阶段」手动指定。

---

## 配置

非敏感配置在 `config/app.yaml`；AI 配置与模板选择在「设置」页面维护，保存到 `data/user_settings.json`，API Key 加密保存在系统钥匙串或 `data/.llm_secret.*`。

所有配置可用 `CRG_` 前缀环境变量覆盖，优先级高于页面与配置文件（双下划线 `__` 表示嵌套层级）。完整字段见 [backend/config.py](backend/config.py)。

| 环境变量 | 说明 | 默认值 |
|---|---|---|
| `CRG_LLM__API_KEY` | **AI API Key（必填）** | — |
| `CRG_LLM__PROVIDER` | AI 供应商 | `deepseek` |
| `CRG_LLM__DEFAULT_MODEL` | 默认模型 | `deepseek-chat` |
| `CRG_LLM__BASE_URL` | 自定义 API 地址 | （自动） |
| `CRG_SERVER__PORT` | 监听端口 | `8765` |
| `CRG_DATABASE__URL` | 数据库连接 | `sqlite+aiosqlite:///./data/app.db` |
| `CRG_REPORT__OUTPUT_DIR` | 报告输出目录 | `./data/reports` |
| `CRG_COURSE_REPO_ROOTS` | 工程目录（多个逗号分隔） | `~/Documents/Workspace/WaliCode` |
| `CRG_PDF__BROWSER` | 强制浏览器（`system`） | （自动） |

支持的 AI 供应商：DeepSeek（`deepseek`）、通义千问（`qwen`）、智谱 GLM（`glm`）、OpenAI（`openai`）、Claude（`claude`），各自独立保存 Key，切换厂商自动使用对应 Key。思考模式默认关闭（开启后成本约升 3 倍、耗时显著增加）。

### 目录约定

| 目录 | 作用 | 桌面版默认 | Docker 容器内 |
|---|---|---|---|
| 工程目录 | 班级可绑定的课程代码仓库扫描根 | `~/Documents/Workspace/WaliCode` | `/workspace/courses` |
| 输出目录 | 生成的 PDF / Word / 长图 | `./data/reports` | `/workspace/output` |
| 数据目录 | SQLite、设置、截图、Logo、密钥 | `./data` | `/app/data` |

Docker 版务必让 compose 挂载的「冒号右侧」与 `CRG_*` 注入路径一致。

---

## Docker 部署

GitHub Actions 在 push 到 `main` 或打 `v*` tag 时自动构建 amd64 / arm64 镜像推送到 GHCR（公开）：

```bash
docker pull ghcr.io/kylo94/course-report-generator:latest
docker compose -f docker-compose.ghcr.yml up -d          # latest
CRG_IMAGE_TAG=1.8.0 docker compose -f docker-compose.ghcr.yml up -d  # 固定版本
docker compose -f docker-compose.ghcr.yml logs -f
```

本地构建：

```bash
cp docker-compose.example.yml docker-compose.yml   # 首次：生成私有副本，改成真实路径
docker compose up -d --build
docker compose logs -f
docker compose down
```

> `docker-compose.example.yml` 是入库的默认模板；`docker-compose.yml` 是本地私有副本（已 git 忽略，含真实挂载路径）。仓库默认用法（Dockerfile、`CRG_*` 变量、端口 / 卷约定）变更时，模板正常更新，**本地副本需自行对照同步**。

> `./data` 必须挂载，否则设置、密钥与报告不会持久化。Compose 只发布 **8765** 一个入口。

---

## 开发

```bash
uv sync                                # 安装依赖
uv run python main.py                  # 开发模式启动（自动重载）
uv run pytest -q                       # 运行测试
uv run pytest --cov --cov-report=html  # 覆盖率
uv run ruff check .                    # 代码检查
```

版本号唯一来源是 [backend/version.py](backend/version.py)，`pyproject.toml`、`backend/config.py`、`build.py`、`build.spec` 都从这里读取。发版只改该文件，再 `uv lock` 更新锁文件、同步 README 版本历史。

---

## 打包 & 分发

PyInstaller 打包为独立可执行程序，两种版本代码相同、仅是否内置浏览器不同：

| 版本 | 说明 | 体积 |
|---|---|---|
| 标准版 | 内置 Chromium headless shell，开箱即用 | 约 210MB |
| 精简版（`--slim`） | 复用本机 Chrome / Edge / Chromium | 约 60MB |

```bash
uv run python build.py          # 标准版
uv run python build.py --slim   # 精简版
uv run python build.py --clean  # 清理旧构建
```

`.github/workflows/desktop-build.yml` 用四个原生 runner（Windows / macOS-intel / macOS-arm64 / Linux）分别构建；推送 `v*.*.*` tag 时每个平台同时发布标准版与精简版到 GitHub Releases。产物名：`course-report-generator-<平台>-v<版本号>.<扩展名>`（精简版含 `-slim`）。

macOS 首次运行若提示「身份不明」，按住 Control 点击 App → 打开，或执行 `xattr -cr "/Applications/课程报告生成工具.app"`。

---

## 版本历史

```
v1.8.0 — 模板驱动重构：按课程库知识体系重建全部课程模板；课程库改为在线 PPT 自动建库（抓取 + AI 提炼 + 卡片式浏览）；移除全局默认模板与「创建报告自动加课程」；班级预设模板与最近使用；README 以模板为核心重写
v1.7.0 — 七阶段改版：教师/班级归属、学生多班转班、五维评分与成长曲线、三级课程库、工作台三入口、三页成长报告、导出审查、阶段性一页 A4 报告、按厂商独立保存 AI Key
v1.6.4 — 统一工程/输出/数据三类目录约定并集中到配置常量；Compose 模板显式挂载并对齐路径；Word 导出按背景配置启用整页背景
v1.6.2 — 桌面打包默认切换 Chromium headless shell；新增精简版；tag 打包同时发布标准版与 -slim
v1.6.1 — 课程阶段芯片与判断来源、长任务离开页面继续与浏览器通知
v1.6.0 — 课程阶段判断；工作台体验优化三批
v1.5.x — 修复分支切换超时；内置模板统一 A4 边框与安全边距；班级 Git 仓库/分支绑定、提交差异生成课程目标、知识点写回代码头部并自动 amend；分步引导工作台
v1.4.x — 平台原生安装包与统一下载入口；DeepSeek 思考模式开关；GHCR 多架构镜像与四平台桌面打包
v1.3.0 — AI 配置迁移到设置页面；API Key 加密；默认模板后端持久化
v1.2.0 — 支持 C/C++ 工程；素白极简模板；导出按钮合并
v1.1.0 — 详述代码注释规范以提高 AI 准确度
v1.0.0 — 正式版：完整功能闭环比对、文档完善、打包准备
```

## 许可

本项目为个人开发者工具，仅供授权用户使用。
