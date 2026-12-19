# 📄 课程报告生成工具 v1.7.0

**Course Report Generator** — 少儿编程教师课后报告自动生成工具。

选择学生本节课的程序文件夹 + 上传运行截图，一键生成 9 项结构化报告内容，导出排版精美的 A4 PDF / Word / 长图，批量支持 200+ 名学生。

v1.7 完成七阶段改版：教师与班级归属、学生多班转班、五维评分与成长档案、三级课程库、报告工作台、三页成长报告（作品图①/过程图②）、导出审查与日期登记、模板统一管理外观、阶段性课程报告，以及按厂商独立保存的 AI Key。

项目主页：[https://kylo94.github.io/course-report-generator/](https://kylo94.github.io/course-report-generator/)

## v1.7 主要功能

- **教师与班级归属**：个人版 / 校区版切换，班级归属教师，学生支持多班、转班与退课。
- **五维评分与成长档案**：课堂专注力 / 动手能力 / 知识点掌握 / 调试能力 / 协作表达，0–5 分拖拽打分，学生成长档案一页看曲线与知识点。
- **三级课程库**：阶段 › 章 › 节，节内维护知识点与两张默认图（展示 / 过程）；支持手动录入、AI 识别、文件夹批量导入与报告自动沉淀。
- **报告工作台**：内容来源支持课程库 / Git 分析 / 手动目录 / 手填内容；五维评分卡 + 作品图① / 过程图② 双上传。
- **三页成长报告**：`report_v2` 模板为作品图① + 知识点 / 过程图② + 上课过程与成长 / 评价 + 作业；导出前审查两图并登记上课日期，Word / PDF / 长图可多选。
- **模板统一管理外观**：模板即「版式 + 外观方案」，背景、Logo、位置与微调在「模板管理」里编辑，Word / PDF / 长图三种格式通用；工作台右侧选模板即可切换外观（原「导出预设」已合并进模板）。导出格式（含长图）在系统设置里勾选，工作台第 4 步默认带入。
- **阶段报告**：按班级汇总每位学生近 10 节课与知识点，生成一页 A4 表格与阶段评价，家长反馈区仅保留三个引导问题，豁免图片审查。
- **AI Key 隔离**：DeepSeek / MiniMax / 通义 / 智谱 / OpenAI / Claude 各自保存 Key，切换厂商自动使用对应 Key，旧单 Key 数据平滑兼容。

## 快速体验

### 安装 uv（包管理器）

```bash
# macOS（Homebrew）
brew install uv

# macOS / Linux（官方脚本）
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows（PowerShell）
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"

# 或用 pip 安装
pip install uv
```

### 安装 & 启动

```bash
# 1. 安装项目依赖
uv sync

# 2. 启动（开发模式）
uv run python main.py

# 3. 浏览器打开 http://localhost:8765，在「设置」页面填写 AI 配置
```

首次启动自动创建 SQLite 数据库，无需额外配置。AI 供应商、API Key、模型、默认模板都在「设置」页面维护，保存后即时生效。

### C/C++ 工程

除 Python 外，也支持 C / C++ 工程。把项目文件夹填入“项目文件夹”即可，例如：

```text
/path/to/your/courses/CPlus/01 基本语法
```

系统会自动识别：

- 入口文件：`main.cpp` / `main.c` / 包含 `main()` 的文件
- 函数、类 / 结构体、`#include`
- 文件顶部的 `/* 课程 ... 作业 ... */` 或 `// 课程 ...` 注释

之后与 Python 工程一样，走同一套 AI 生成、模板预览、PDF / Word 导出流程。

---

## Docker 部署

### 前置条件

- 安装 [Docker](https://docs.docker.com/engine/install/) 和 [Docker Compose](https://docs.docker.com/compose/install/)（Compose 插件一般随 Docker Desktop 自带）
- 一个 AI 供应商的 API Key（DeepSeek / 通义千问 / OpenAI / Claude 等）

### 方式一：从 GitHub 拉取镜像（推荐）

GitHub Actions 会在 push 到 `main` 或打 `v*` tag 时自动构建 amd64 / arm64 镜像并推送到 GHCR：

```
ghcr.io/kylo94/course-report-generator:<版本号>
ghcr.io/kylo94/course-report-generator:latest
```

镜像是公开的，直接拉取即可。

```bash
# 拉取指定版本
docker pull ghcr.io/kylo94/course-report-generator:1.7.0

# 或拉取最新版
docker pull ghcr.io/kylo94/course-report-generator:latest
```

用提供的 compose 文件启动：

```bash
# 默认 latest
docker compose -f docker-compose.ghcr.yml up -d

# 固定版本
CRG_IMAGE_TAG=1.7.0 docker compose -f docker-compose.ghcr.yml up -d

# 查看日志 / 停止
docker compose -f docker-compose.ghcr.yml logs -f
docker compose -f docker-compose.ghcr.yml down
```

如果本地构建版正在运行，先执行 `docker compose down`，避免容器名和端口冲突。数据仍然持久化在 `./data`。

### 方式二：本地 docker compose 构建

非敏感的应用配置在 **`config/app.yaml`**；AI 配置与默认模板在应用「设置」页面维护，保存到挂载的 `./data/user_settings.json`，API Key 加密保存在系统钥匙串或 `data/.llm_secret.*`。

> **Compose 文件机制**：`docker-compose.example.yml` 是入库的**默认模板**（示例路径，可修改并推送）；`docker-compose.yml` 是你**本地私有副本**（已被 git 忽略，含你的真实挂载路径，改动不会入库）。
> 首次使用：`cp docker-compose.example.yml docker-compose.yml`，再把其中 `/path/to/...` 换成你的真实路径。仓库默认用法（Dockerfile、`CRG_*` 变量、端口/卷约定等）变更时，改的是模板文件；本地副本需自行对照同步。

```bash
# 0. 首次使用：从模板生成本地私有副本并改成真实路径
cp docker-compose.example.yml docker-compose.yml

# 1. 构建并启动（之后改代码也用这条）
docker compose up -d --build

# 2. 打开浏览器，进入「设置」页面填写 AI 配置
open http://localhost:8765

# 3. 查看日志
docker compose logs -f

# 4. 停止服务
docker compose down
```

`docker-compose.yml` 默认挂载 `./data` 持久化用户设置与加密密钥，并按需要追加课程仓库、报告输出目录的 bind mount；宿主机只发布 **8765** 一个入口。设置页面保存后即时生效，无需重启容器。

> **构建缓存**：Dockerfile 把 Playwright 浏览器下载目录挂到 BuildKit cache mount，并把 README 从依赖层解耦。改代码或改 README 后重新 `docker compose up -d --build`，不会重新下载 Chromium（需启用 BuildKit，Docker Desktop 默认已启用）。GitHub Actions 构建也沿用 GHA 层缓存。

### 方式三：纯 docker

```bash
# 构建镜像
docker build -t course-report-generator .

# 运行容器
docker run -d \
  --name course-report \
  -p 8765:8765 \
  -v "$PWD/data:/app/data" \
  course-report-generator
```

> 注意：`./data` 必须挂载，否则用户设置、加密密钥和报告不会持久化。也可以在运行时用 `-e CRG_LLM__API_KEY=...` 环境变量覆盖页面配置（最高优先级）。

### 配置文件说明

| 文件 | 用途 | 是否入 git |
|---|---|---|
| `config/app.yaml` | 应用配置：服务器端口、数据库、报告目录、Logo 等 | 是 |
| `data/user_settings.json` | 本机用户设置：AI 配置（不含明文 Key）、默认模板、路径等 | 否（已忽略） |
| `data/user_settings.example.json` | 用户设置示例，仅作参考 | 是 |
| `data/.llm_secret.key` / `.llm_secret.enc` | API Key 加密密钥与密文 | 否（已忽略） |
| `config/llm.yaml.example` | 旧版配置格式参考（已废弃） | 是 |

### 环境变量参考

所有配置都可以用 `CRG_` 前缀的环境变量覆盖，优先级高于「设置」页面和 `config/*.yaml`。完整字段对应关系见 [backend/config.py](backend/config.py)。

| 环境变量 | 对应配置 | 说明 | 默认值 |
|---|---|---|---|
| `CRG_LLM__API_KEY` | `llm.api_key` | **AI API Key（必填）** | — |
| `CRG_LLM__PROVIDER` | `llm.provider` | AI 供应商 | `deepseek` |
| `CRG_LLM__DEFAULT_MODEL` | `llm.default_model` | 默认模型 | `deepseek-chat` |
| `CRG_LLM__BASE_URL` | `llm.base_url` | 自定义 API 地址 | （自动） |
| `CRG_LLM__TIMEOUT` | `llm.timeout` | 请求超时（秒） | `60` |
| `CRG_LLM__MAX_RETRIES` | `llm.max_retries` | 失败重试次数 | `2` |
| `CRG_SERVER__HOST` | `server.host` | 监听地址 | `0.0.0.0` |
| `CRG_SERVER__PORT` | `server.port` | 监听端口 | `8765` |
| `CRG_APP__DEBUG` | `app.debug` | 调试模式 | `false` |
| `CRG_APP__LOG_LEVEL` | `app.log_level` | 日志级别 | `INFO` |
| `CRG_DATABASE__URL` | `database.url` | 数据库连接 | `sqlite+aiosqlite:///./data/app.db` |
| `CRG_REPORT__OUTPUT_DIR` | `report.output_dir` | PDF 输出目录 | `./data/reports` |
| `CRG_REPORT__SCREENSHOT_DIR` | `report.screenshot_dir` | 截图目录 | `./data/screenshots` |
| `CRG_REPORT__ASSET_DIR` | `report.asset_dir` | 资产目录 | `./data/assets` |
| `CRG_LOGO__ENABLED` | `logo.enabled` | 启用 Logo | `false` |

> **嵌套字段语法**：双下划线 `__` 表示嵌套层级。例如 `CRG_LLM__API_KEY` 对应配置文件中的 `llm.api_key`。

> **关于 `.env`**：Docker Compose 只会用 `.env` 做 compose 文件里的变量替换，**不会自动把 `.env` 中的变量注入容器**。如果确实想用环境变量覆盖配置，请在 `docker-compose.yml` 的 `environment:` 段显式声明，例如：

```yaml
services:
  course-report-generator:
    environment:
      - CRG_APP__DEBUG=false
      - CRG_LLM__TIMEOUT=120
```

### 持久化数据

容器内部的数据存储在 `/app/data` 目录，默认通过 `./data` bind mount 持久化（也保留 `crg_data` 命名卷写法），包含：

- SQLite 数据库（`app.db`）
- 导出的 PDF 报告
- 上传的截图
- Logo 资产
- 自定义模板

如需将数据存储到宿主机特定目录，修改本地 `docker-compose.yml` 中的卷映射（改默认模板请改 `docker-compose.example.yml`）：

```yaml
volumes:
  - ./data:/app/data     # 挂载宿主机 ./data 目录
```

### 目录约定：工程目录 / 输出目录 / 数据目录

项目把运行期目录归纳为三个核心概念。代码默认值集中在 `backend/config.py` 顶部的 `DEFAULT_PROJECT_ROOTS` / `DEFAULT_OUTPUT_DIR` / `DEFAULT_DATA_DIR`，桌面版（直接运行或打包 exe）用这套默认值；Docker 版由 compose 挂载 + `CRG_*` 环境变量覆盖为容器内路径。**三者务必对齐**——挂载的「冒号右侧」必须与注入的容器路径一致，否则程序读不到。

| 目录 | 作用 | 配置字段 | 桌面版默认值 | Docker 容器内路径 | 覆盖方式 |
|---|---|---|---|---|---|
| **工程目录**（输入） | 班级可绑定的课程代码仓库扫描根，向下扫两层 | `report.course_repo_roots` | `~/Documents/Workspace/WaliCode` | `/workspace/courses` | 环境变量 `CRG_COURSE_REPO_ROOTS`（多个用逗号分隔） |
| **输出目录** | 生成的 PDF / Word 报告产物 | `report.output_dir` | `./data/reports` | `/workspace/output` | 环境变量 `CRG_REPORT__OUTPUT_DIR` |
| **数据目录** | SQLite 数据库、用户设置、截图、Logo、加密密钥 | `database.url` 及 `report.screenshot_dir` / `asset_dir` | `./data`（数据库为 `./data/app.db`） | `/app/data` | 固定挂 `./data:/app/data`，无需额外变量 |

**默认工程目录**是 `~/Documents/Workspace/WaliCode`（`~` 展开为当前用户主目录）。它只用于"发现课程仓库"——班级绑定的是具体仓库 + 分支，扫描根决定候选列表，不在其中的仓库可在「设置」里改 `course_repo_roots` 或用环境变量指定。Docker 容器内 `HOME=/root`，所以不要依赖 `~`，务必用 `CRG_COURSE_REPO_ROOTS` 注入绝对路径。

**compose 如何对齐**（以 `docker-compose.example.yml` 为例，三个目录缺一不可）：

```yaml
environment:
  CRG_COURSE_REPO_ROOTS: /workspace/courses   # ① 工程目录：告诉程序去哪发现仓库
  CRG_REPORT__OUTPUT_DIR: /workspace/output   # ② 输出目录：覆盖默认报告位置
volumes:
  - ./data:/app/data                          # ③ 数据目录：数据库/设置/截图/Logo
  - /path/to/your/courses:/workspace/courses  # ① 冒号右侧对齐上面的环境变量
  - /path/to/your/Reports:/workspace/output   # ② 冒号右侧对齐上面的环境变量
```

> **优先级提示**：报告实际输出目录的选取顺序是「请求指定 > 项目目录 > 设置页的自定义输出目录 > `output_dir`」。若你在「设置」页填过**自定义输出目录**，它会盖过 `CRG_REPORT__OUTPUT_DIR`；Docker 全新部署（数据目录为空）不受影响。另请使用**最新版 compose 模板**——旧模板只挂了工程目录、没有输出目录，报告会默认写进数据目录而非你期望的输出目录。

---

## 功能一览

| 模块 | 功能 |
|------|------|
| **AI 生成** | 基于程序代码 + 注释，一键生成知识点、内容概述、能力提升、课后作业、学生评价等 9 项内容。支持单字段重试和批量差异化评价 |
| **项目分析** | 支持 Python / C / C++ 工程；自动识别 main.py / main.cpp / main.c、函数、类、#include，解析文件顶部课程与作业注释 |
| **学生管理** | 学生/班级 CRUD、Excel/CSV 批量导入导出、搜索、批量删除 |
| **班级 ↔ 课程分支绑定** | 每个班级绑定「Git 仓库路径 + 分支名」，生成报告时只读取该分支已提交内容；Python / C++ 两个项目同名分支互不混淆，绑定随时可改；需要写回代码时可一键把工作区切到绑定分支 |
| **报告编辑** | 富文本编辑器，9 项内容均可手动修改；截图上传（支持 JPG/PNG/WebP） |
| **课程目标生成** | 在「报告工作台」选择课程文件夹后，可一键分析该文件夹当前分支最近两次含代码新增的提交，自动生成 3–5 条课程目标及可复制的入口文件注释；只预览，不改动课程仓库 |
| **草稿系统** | 自动保存（30s 间隔）+ 手动保存，关闭可续编。状态机：草稿 → 已导出 → 已归档 |
| **模板系统** | 6 套内置 A4 模板（经典简约/少儿卡通/学术风/科技前沿/素白极简/python 模板），边框图统一裁切为标准 A4，正文与边框/Logo 留有安全边距；支持自定义排版 JSON 配置、Logo 上传（6 位置 × 3 尺寸）；python 模板 Logo 由背景图自带，其余模板独立叠加 Logo |
| **PDF 导出** | Playwright（Chromium 内核）渲染，精准 4 页 A4 排版，图文混排；与 Word 一起通过「导出报告」一键导出 |
| **Word 导出/导入** | python-docx 原生生成 A4 打印版。Classic / 素白极简采用 PDF 风格卡片版式（Classic 整页背景，素白极简纯白细边框），全部文字可编辑、图片为内嵌型可右键替换；其他模板沿用简洁原生版式。修改后的 docx 可导回工具重新识别 |
| **批量生成** | 单次 ≤ 50 名学生，共用知识点+差异化评价与作业难度 |
| **报告中心** | 按学生/班级/日期检索历史报告，可二次编辑、重新导出 |
| **班级排序** | 支持手动调整班级显示顺序，影响全部下拉选择 |

### 报告工作台使用流程（四步向导）

点击「报告工作台」选择班级进入。班级卡片现在还会显示上次课程与草稿数；已绑定仓库/分支的班级可直接点「分析最新提交」进入工作台并自动分析，或点「继续草稿」打开最近一份批量报告。工作台顶部提供「← 返回班级列表」和「退出工作台」两个入口。

1. **内容来源**：本步只选来源，共三种：
   - **手动选择目录**：只填一个项目目录输入框，适合本地已有代码；
   - **Git 分析**：按班级绑定分支分析最近提交，生成课程目标并识别课程名、日期与目录；需先完成分析才能进入下一步。写回代码头部是可选确认动作，写回后自动 amend 上次提交；不写回也可以继续生成报告；
   - **手动填写内容（无代码）**：适合机器人编程等没有代码的课程，不用选目录，直接填课程描述即可进入下一步；选中后自动开启纯图文模式。
   右侧公共设置从本步起就可见，便于生成前确认模板、输出目录和截图。
2. **预览生成**：简易内容预览——课程日期、课程名称、知识点预览、班级人员勾选（决定本课给哪些学生生成，未勾选的不生成）；点「生成报告」，成功后自动进入第 3 步。
   - **真实阶段进度**：生成改为后台任务，进度条显示真实阶段（校验 → 分析代码 → 生成课程内容 → 学生评价 i/n → 保存草稿），并显示已用时间；AI 开启思考模式可能要 1-2 分钟，页面显示的不是模拟进度。过程中可点「取消生成」随时中止，无需干等。
   - **离开页面继续生成**：任务在后端独立运行，关掉页面或切到别的视图不会中断。首次生成时会顺带申请浏览器通知权限；若生成完成时已离开页面，会收到「课程报告生成完成」通知。再次进入该班级工作台会自动恢复进度或加载已生成结果（跳到第 3 步）；服务重启导致任务失效时会提示并清理，不会卡住。
   - **课程名称 / 日期自动识别**：走 Git 分析时，课程名自动取提交分析出的标题、日期自动取该次提交日期；识别不准可直接手改，手动改过的日期不会被下次分析覆盖。每次进入班级都会清空上一次的课程名/日期/进度/草稿，不会沿用旧记录，进度条也不会默认满格。
   - **课程阶段芯片**：课程名旁显示自动识别的阶段（启蒙/基础/进阶/综合应用）及判断来源（课程目录 / 历史课程数 / 手动指定），点芯片即可改阶段，无需展开折叠区。优先级为手动指定 > 课程目录 Level N > 该班历史报告数；进阶及以上阶段不会再用"入门/打基础"话术。
   - 知识点生成前可在此快速调整；生成草稿后这里改为只读预览，统一到第 3 步编辑，避免两处重复修改。
   - 第 2 步勾选的学生同时决定本课生成与导出范围，后续不再重复勾选。
   - 教师观察、作业题型等次要设置收在「更多生成设置」折叠区；纯图文开关由第 1 步的来源决定，不必再勾。
3. **检查修改**：编辑知识点、内容概述、单词、作业和每位学生评价，可逐份预览；点「保存修改」持久化。生成草稿后也会按设置页的间隔（默认 30 秒）自动保存，顶部显示「已自动保存 / 有未保存修改 / 正在自动保存」。单个学生评价失败时，可在该学生卡片上点「重试该生评价」，只重跑这一人的评价，不必整批重来。
4. **确认并导出**：只读确认第 2 步确定的学生名单；失败项自动跳过，点「导出全部可导出报告」后逐份显示 PDF + Word 导出进度；全部成功后自动回到班级列表，部分失败则保留现场并提示。

右侧栏是**公共设置**（输出目录、模板风格、截图），从第 1 步起显示，对本课所有学生生效；生成后修改模板/截图会随草稿自动保存，导出始终使用当前选择。

工作台顶部常驻**分支状态条**：显示班级绑定仓库/分支、当前检出分支、是否有未提交改动，以及分支是否一致；不一致时可直接刷新状态或一键切换到绑定分支。按钮不可用时会在按钮下方直接说明原因。打开历史草稿时，只恢复当时真正生成过的学生，避免误导出空白评价。

## 技术栈

| 层 | 技术 |
|---|------|
| 前端 | HTML + Vue 3 (CDN) + Element Plus |
| 后端 | **Python 3.11+** + **FastAPI** |
| AI 编排 | LangChain 组件 + 自定义业务编排（多步链式生成 + 单步重试） |
| LLM 适配 | 自定义 `LLMProvider` 抽象层，支持 **DeepSeek / 通义千问 / 智谱 GLM / OpenAI / Claude** |
| 代码解析 | Python `ast` 模块 + C/C++ 轻量正则解析 |
| PDF 渲染 | Playwright 驱动 Chromium：标准版内置 headless shell，精简版复用本机 Chrome/Edge/Chromium |
| Word 处理 | python-docx 原生生成（非 PDF 转 Word） |
| 存储 | SQLite (aiosqlite) + 文件系统 |
| 打包 | PyInstaller（目标：单文件夹发布） |

## 项目结构

```
├── main.py                 # 应用入口（uvicorn 启动）
├── backend/
│   ├── app.py              # FastAPI 应用工厂
│   ├── config.py           # 配置加载（app.yaml + data/user_settings.json）
│   ├── db.py               # SQLAlchemy 异步引擎 + 迁移
│   ├── api/                # RESTful 路由（students/classes/reports/projects/…）
│   ├── services/           # 业务逻辑层（AI 编排、PDF/Word 生成、代码分析…）
│   ├── schemas/            # Pydantic 请求/响应模型
│   ├── models/             # SQLAlchemy ORM 模型
│   ├── llm/                # AI 适配（providers/ + prompts/）
│   └── utils/              # 日志等工具
├── frontend/
│   ├── index.html          # 单页应用入口
│   └── src/                # Vue 3 组件（7 个视图：Dashboard/Classes/Students/…）
├── templates/              # 报告模板（classic / cartoon / academic / 科技前沿 / minimal / python）
│                           # 边框背景图统一为 A4 1240×1754（bg1-bg4、python-frame.png）
│                           # python 模板 Logo 由背景图自带；其余模板通过 logo_config 独立叠加
├── config/                 # 配置文件（app.yaml；llm.yaml.example 仅作迁移参考）
├── data/                   # 运行期数据（SQLite + 报告输出 + 截图 + Logo）
└── tests/                  # 单元测试 + 集成测试
```

## 配置

### 如何编写项目代码以获得最准确的报告

工具通过分析学生项目文件夹中的 Python / C / C++ 文件来生成报告内容。代码注释和结构的格式决定了 AI 能否准确理解课程内容。

### 顶部注释格式（最关键）

启动文件（`main.py` / `main.cpp` / `main.c`）顶部的注释是报告的基础，支持以下**课程主题**格式：

| 格式 | 示例 | 说明 |
|------|------|------|
| `# Course: <主题>` | `# Course: 飞翔的小鸟第一课` | 英文标记+冒号 |
| `# 课程：<主题>` | `# 课程：飞翔的小鸟第一课` | 中文标记+中文冒号 |
| `# 课程: <主题>` | `# 课程: 飞翔的小鸟第一课` | 中文标记+英文冒号 |
| `# 课程 <主题>` | `# 课程 飞翔的小鸟第一课` | 中文标记+空格（Walimaker 风格） |
| `# 课程名：<主题>` | `# 课程名：飞翔的小鸟第一课` | 冗余写法 |
| `# 主题：<主题>` | `# 主题：飞翔的小鸟第一课` | 主题词写法 |

> **推荐**使用 `# Course: 课程名称` 格式，最简单明确。
>
> C/C++ 工程使用 `//` 或 `/* ... */` 注释，标记文字与上表相同，例如 `// 课程：绘制五角星`、`// 作业:`。

### 课程目标（入口注释）

标题之后，每行一个目标，AI 会将其作为知识点提取的依据：

```python
# Course: 飞向地球
# 目标：
# 1. 使用键盘方向键控制飞船移动
# 2. 为黑洞添加引力效果
# 3. 让飞船与地球发生碰撞时显示"成功着陆"
```

### 作业引导配置

如需让 AI 根据指定要求出题，在注释中加入作业引导标记。标记后的内容会传给 AI 作为出题指导：

| 标记 | 示例 |
|------|------|
| `# 作业引导:` | `# 作业引导:` |
| `# 作业指导:` | `# 作业指导:` |
| `# 作业:` | `# 作业:`（Walimaker 风格） |
| `# HomeworkGuidance:` | `# HomeworkGuidance:` |

**示例：**

```python
# Course: 飞向地球
# 目标：
# 1. 使用键盘方向键控制飞船移动
# 2. 为黑洞添加引力效果
# 作业:
#  - 给飞船添加燃料条效果
#  - 给黑洞增加旋转动画
```

### 完整示例

**Walimaker / pgzero 游戏项目（推荐格式）：**

```python
"""
课程 飞向地球
目标：
1. 使用键盘的上下左右四个按键控制飞船的移动
2. 让黑洞有引力
作业:
 - 地球和飞船判断碰撞，地球使用say("成功着陆")
"""
from Walimaker import *

earth = Character('地球.png')
ufo = Character('ufo.png')

while True:
    if key_pressed(K_RIGHT):
        ufo.x += 5
    # ... 更多游戏逻辑
    if ufo.collide(earth):
        ufo.say("成功着陆")

    # 黑洞引力公式
    dis = ufo.distance(blackhole)
    force = 10000 / (dis**2 + 1)
    ufo.slide_to(blackhole.pos, force)
```

**Pygame / 标准 Python 项目：**

```python
# Course: 太空大战第三课
# 目标：
# 1. 实现子弹发射逻辑
# 2. 添加敌机自动生成

import pygame
import random

class Spaceship:
    def __init__(self):
        self.x = 400
        self.bullets = []

    def shoot(self):
        self.bullets.append(Bullet(self.x, self.y))

    def update(self):
        for b in self.bullets[:]:
            b.move()
            if b.off_screen():
                self.bullets.remove(b)
```

**C/C++ 工程（`main.cpp`）：**

```cpp
/*
 * 课程 01 基本语法
 * 目标：
 * 1. 变量与类型
 * 2. 标准输入输出
 * 作业:
 * 使用输入获取长方形边长 a、b，计算并输出周长
 */
#include <stdio.h>

int main() {
    int a, b;
    scanf("%d %d", &a, &b);
    printf("%d\n", (a + b) * 2);
    return 0;
}
```

### 非 Python 课程（Scratch / 机器人 / 硬件等）

在项目文件夹中创建 `course.py`，用注释描述课程内容：

```python
# Course: 小猫过马路第一课
#
# 本节课教学内容：
# 1. 认识 Scratch 界面（舞台、角色区、积木区）
# 2. 使用"移动10步"积木让角色前进
# 3. 使用"当绿旗被点击"事件积木启动程序
# 4. 使用"碰到边缘就反弹"控制角色边界
#
# 学生完成内容：
# - 让小猫从舞台左侧走到右侧
# - 碰到边缘后自动折返
# - 添加了一个小狗角色跟着移动
#
# 本节课重点：
# - 事件驱动编程概念（点击绿旗→执行）
# - 坐标与方向的基本理解
# - 顺序执行的概念
```

### 班级绑定课程仓库 / 分支

在「班级管理」新建或编辑班级时，可以选择「课程仓库」和「课程分支」。工具会自动发现 Git 仓库（默认扫描 `~/Documents/Workspace/WaliCode`，可在 `config/app.yaml` 的 `report.course_repo_roots` 修改，支持 `~`，向下扫描两层），并列出各自的本地分支。

- 绑定的是**仓库路径 + 分支名**，不是裸分支名：Python（PyCharm 管理）和 C++（CLI 管理）项目里都叫 `周六8点` 的两条分支不会串。
- 选中该班级进入报告工作台后，项目扫描、截图扫描、课程目标生成、批量生成都按绑定分支读取；未提交的工作区修改不会被读进来。
- 实现方式是把绑定分支上对应文件夹用 `git archive` 导出成**只读快照**（按 commit 缓存于 `data/git-snapshots/`），**不会 checkout、不动 PyCharm / CLI 工作区**，也不要求当前分支里存在该文件夹。
- 报告记录仍保存教师选择的原始文件夹路径，便于追溯；`ai_meta` 会记录实际使用的 `source_repo` / `source_branch`。
- 绑定可以随时在班级编辑弹窗里修改或清空；清空后退回读取当前工作区的行为。
- Docker 部署时容器内 `HOME=/root`，需在 compose 文件里用 `CRG_COURSE_REPO_ROOTS` 指定课程仓库扫描根目录（多个目录用逗号分隔），并通过 volumes 把宿主机目录挂载到容器内的对应路径。模板文件 `docker-compose.example.yml`（本地构建版）与案例文件 `docker-compose.ghcr.yml`（GHCR 镜像版）里的 `/path/to/your/courses` 等均为示例，请改成你自己机器上的真实路径；本地实际使用的 `docker-compose.yml` 是从模板复制的私有副本（已被 git 忽略）。

### 切换工作区分支

报告读取始终走只读快照，但「⬇ 写入原文件并自动提交」写的是**真实工作区文件**。当班级绑定分支与仓库当前检出分支不一致时，工作台会显示警告并提供「立即切换到绑定分支」；也可以点「切换工作区」在弹窗里选择任意仓库和分支。

- 点击「✨ 从提交生成目标」时**先自动检测工作区分支**：若与班级绑定分支不一致（包括 detached HEAD），自动 checkout 到绑定分支后再开始分析；工作区有未提交改动时中止并提示，绝不强制覆盖。
- 手动切换会改变磁盘上的检出分支，PyCharm / CLI 里打开的同一仓库也会同步变化，操作前会二次确认；
- **工作区有已跟踪文件的未提交改动时拒绝切换**，需先提交或撤销；目标分支不存在也会拒绝；
- 切换本身不改变分析内容：扫描和目标生成始终按班级绑定分支的快照读取；自动切换是为了让推断出的课程目录和写回目标落在同一分支；
- 写入结果里出现分支不一致提示时，可直接点提示旁的「切换到 …」按钮完成切换。
- 工具触发的 checkout 会**跳过仓库的 `post-checkout` 等 Git 钩子**：这类钩子（如自动 `uv sync`）属于本地 IDE 环境行为，在服务端容器里执行会超时，还可能把宿主机 `.venv` 改成容器 Python 路径；在 PyCharm 里手动切换仍会照常触发钩子。大仓库经 Docker 挂载切换较慢时，可用 `CRG_GIT_CHECKOUT_TIMEOUT` 调整超时（秒，默认 180）。

### 从 Git 提交自动生成课程目标（可选）

如果课程文件夹位于 Git 仓库中（例如每个班级一个分支），在「报告工作台」的「项目文件夹」旁点击「✨ 从提交生成目标」：

- 按**文件夹路径**取最近两次含代码新增的提交（班级绑定分支时取该分支，否则取当前分支），跳过只做删除或 `chore` 清理的提交；
- 若选中的是**仓库根目录**，会从最近有效提交推断真正的课程文件夹（改动最集中的目录），并自动把工作台的「项目文件夹」切过去，后续写注释和生成报告不再从根目录读取；
- **切换班级绑定分支或工作区分支后**，工作台会记住课程目录是为哪个分支推断的：分支一变就把「项目文件夹」退回仓库根，下次分析按新分支重新推断；若旧目录在新分支里已不存在或没有提交记录，后端也会自动退回仓库根重新推断，不会读到切换前的内容；
- 只分析新增 / 修改的代码行，忽略被删除的旧版本文件、截图和二进制文件；
- AI 生成 3–5 条课程目标和一段 `# Course` / `# 目标` 注释，弹窗内可修改、可一键复制；
- 注释文本可直接编辑（或改完目标后点「按目标重建注释」），确认后点「⬇ 写入原文件并自动提交」写回真实工作区的代码文件；
- 可下拉选择写入哪个代码文件，默认自动识别入口文件（Python 优先 `main.py`，C/C++ 优先 `main.cpp`/`main.c`）；
- 写入会**删除该文件原有头部注释**（Python 的 `#` 注释/三引号文档字符串、C/C++ 的 `//` / `/* */`），再替换为新注释；原文件自动备份到 `data/code-header-backups/`，shebang、编码声明、BOM 与换行风格均保留；
- 写回成功后会**自动用 `git commit --amend --no-edit` 把改动并入上次提交**，不会产生一条新的提交记录；只并入目标代码文件，暂存区里的其他文件保持原样。提交信息沿用原提交；
- amend 会沿用**原提交**的作者/提交者身份，容器里不需要配置 `user.name` / `user.email`；仓库还没有提交记录、文件不在 Git 仓库内时，文件仍会写入并备份，只是不提交，结果里会给出原因；
- 若上次提交**已经推送到远端**，amend 后本地与远端会分叉，结果会提示手动执行 `git push --force-with-lease`；工具**不会自动推送**。
- 生成目标本身仍是只读分析；只有点「写入原文件并自动提交」才会写文件，且写入目标是工作区文件而非 Git 只读快照。点击按钮前会自动对齐工作区分支（见上节），因此正常流程下写回和 amend 都发生在绑定分支上；若之后又手动切到别的分支，写入结果仍会给出提示。

前置条件：文件夹在 Git 仓库内且至少有两次提交，且已在「设置」中配置 AI 服务。

> 选中已绑定仓库/分支的班级卡片进入工作台时，项目文件夹会自动切到该班级的仓库工程根目录；若当前文件夹已在该根目录内则保持不变。

### 课程阶段判断（评价措辞）

学生表里的 `base_level` 是**入学档案**，创建后不会随课程推进更新，单靠它写评价会出现「学到后期还在说入门阶段打下基础」。生成报告时会自动判断本节课程所处阶段，并让 AI 的评价/内容概述按当前进度措辞：

- **判断优先级**：手动指定 > 课程目录 > 该班历史报告数。
- 课程目录里带 `Level N`（如 `常规课/Level 2_V2/4-8.奥特曼历险记`）时最可靠：`Level 0` 启蒙、`Level 1` 基础、`Level 2` 进阶、`Level 3` / `面向对象` 综合应用，并能识别单元内课程序号（第 4-8 课）。
- 没有代码目录（纯图文课程）时，按该班级历史报告数粗判阶段。
- 进阶/综合应用阶段会在 prompt 里明确禁止「入门阶段 / 刚打基础 / 初步接触」等入门期话术；入学档案写的是「入门」也不会据此判断当前水平。
- 若自动判断不准，可在第 2 步「更多生成设置 → 课程阶段」里手动指定（`auto` 为自动）。

### 项目类型自动识别

工具根据文件中的 `import` / `#include` 语句自动判断项目类型，影响 AI 的知识点取向：

| 框架/库 | 识别的项目类型 | 说明 |
|---------|---------------|------|
| `pygame` | `pygame` | 标准 pygame 游戏 |
| `pgzero` | `pgzero` | PG Zero 框架 |
| `walimaker` | `pgzero` | Walimaker ≈ pgzero（游戏框架）|
| `turtle` | `turtle` | 海龟画图 |
| `tkinter` | `tkinter` | GUI 桌面应用 |
| `pyqt` / `pyside` | `pyqt` | Qt 桌面应用 |
| `arcade` | `arcade` | Arcade 游戏框架 |
| `flask` / `fastapi` / `django` | `web` | Web 服务 |
| `<iostream>` / `<stdio.h>` | `cpp` / `c` | C/C++ 控制台程序 |
| SFML / SDL / Qt / EasyX | `cpp_gui` | C/C++ 图形/游戏程序 |
| 无 GUI import / include | `algorithm` | 纯算法/逻辑项目（C/C++ 控制台会识别为 `cpp`/`c`） |

> **需要注意**：如果检测到错误的项目类型（如将游戏项目识别为 `algorithm`），AI 生成的知识点会偏离课程方向。一旦发现，检查代码中是否正确导入了对应框架包。

### 代码分析范围

工具对代码的分析包括：
- **Python AST / C/C++ 轻量解析**—Python 提取函数定义、类结构、import 依赖、装饰器；C/C++ 提取函数、类/结构体、`#include`
- **启动文件识别**—Python 优先 `main.py`；C/C++ 优先 `main.cpp` / `main.c`，其次包含 `main()` 的文件
- **关联文件读取**—从入口注释的 `# 文件:` / `// 文件:` 行引用的文件也会被完整读取
- **代码截断**—AI 接收最多 10,000 字符的源代码（一般课程完全够用）

### 提高 AI 准确度的建议

1. **注释要具体**："实现碰撞检测"不如"使用 `collide()` 方法检测飞船与陨石的碰撞"
2. **代码结构清晰**：把每节课的核心函数独立出来，函数名体现功能
3. **注释与代码一致**：如果注释说"黑洞引力"但代码里没有引力计算，AI 会产生困惑
4. **作业指导明确**：用 Python 的 `# 作业:` 或 C/C++ 的 `// 作业:` 标记给出具体任务，AI 出题会更贴近课程内容
5. **避免过多无关文件**：项目文件夹中只放本节课相关的 `.py` / `.cpp` / `.c` / `.h` 文件，无关文件会分散 AI 注意力

### AI 配置（设置页面）

在应用左侧「设置」→「AI 服务」卡片中填写供应商、API Key、模型、超时、重试次数、最大 Token、思考模式与各步骤温度参数，点击「保存设置」即时生效。

- **思考模式默认关闭**：DeepSeek 开启后会先输出推理再回答，实测一个 3 人班的生成成本约从 0.026 元升到 0.093 元（空闲时段）、耗时从 11 秒升到 81 秒；需要更强推理时可临时打开。
- API Key 优先保存在系统钥匙串（macOS 钥匙串 / Windows 凭据管理器），不可用时保存为本地加密文件；
- `data/user_settings.json` 中不写入明文 Key，接口只返回「已配置」状态和脱敏尾号；
- 旧版 `config/llm.yaml` 仅在首次升级时迁移一次，之后不再生效；
- 也可以用 `CRG_LLM__*` 环境变量覆盖页面配置（适合 CI / 无界面部署）。

支持供应商及推荐模型：

| 供应商 | 推荐模型 | 特点 |
|--------|---------|------|
| DeepSeek | `deepseek-chat` | 性价比首选，中文效果好 |
| 通义千问 | `qwen-plus` | 阿里云稳定接入 |
| 智谱 GLM | `glm-4` | 教育领域优化 |
| OpenAI | `gpt-4o-mini` | 兜底方案，质量稳定 |
| Claude | `claude-sonnet-4-6` | 高质量长文本 |

### 应用配置 (`config/app.yaml`)

可自定义：服务器端口、报告输出目录、截图保存目录、Logo 设置、草稿自动保存间隔等。

## 开发

```bash
# 安装依赖
uv sync

# 开发模式启动（后端端口 8765，自动重载）
uv run python main.py

# 运行测试
uv run pytest -v

# 测试 + 覆盖率
uv run pytest --cov --cov-report=html

# 代码检查
uv run ruff check .
```

### 版本号管理

版本号唯一来源是 [backend/version.py](backend/version.py)。

- `pyproject.toml` 通过 Hatchling 动态读取该文件；
- `backend/config.py`、`build.py`、`build.spec` 也从该文件读取；
- `config/app.yaml` 不再单独写 `app.version`，避免多处不一致。

发版时只需修改 `backend/version.py` 中的 `__version__`，然后执行 `uv lock` 更新锁文件、同步更新 README 的版本历史，不要再在其它文件手写版本号。

## 打包 & 分发

本工具支持通过 PyInstaller 打包为独立可执行程序，无需用户安装 Python 环境。

提供两种桌面版本，代码完全相同，仅是否内置浏览器不同：

| 版本 | 说明 | 体积 | 适用人群 |
|---|---|---|---|
| **标准版** | 内置 Chromium headless shell，开箱即用 | 约 210MB | 不想折腾、首次使用、用于分发 |
| **精简版**（`-slim`） | 不内置浏览器，导出 PDF 时复用本机浏览器 | 约 60MB | 本机已装 Chrome / Edge / Chromium，追求小巧 |

两种版本的 PDF 渲染效果一致。精简版会按 **Google Chrome → Microsoft Edge → Chromium** 的顺序自动挑选本机浏览器；三者有其一即可，无需额外安装 Playwright 浏览器。也可用环境变量 `CRG_PDF__BROWSER=system` 强制使用系统浏览器（便于排查）。

### 前置条件

```bash
# 1. 安装 PyInstaller
uv add pyinstaller --dev

# 2. 安装 Playwright（标准版会自动下载 headless shell，精简版可跳过）
uv add playwright
```

### 构建

```bash
# 标准版：内置 Chromium headless shell（约 210MB）
uv run python build.py

# 精简版：不内置浏览器，用本机 Chrome/Edge/Chromium（约 60MB）
uv run python build.py --slim

# 清理旧构建后重新打包（可与 --slim 组合）
uv run python build.py --clean
```

构建产物：Windows 为 `dist/课程报告生成工具.exe`，Linux 为 `dist/课程报告生成工具`，macOS 为 `dist/课程报告生成工具.app`。标准版会把 headless shell 复制到可执行文件同级的 `browser/` 目录；精简版不含该目录。

> `--no-chrome` 仍可用，等价于 `--slim`（兼容旧脚本）。

### GitHub Actions 多平台打包

PyInstaller 不支持交叉编译，因此 `.github/workflows/desktop-build.yml` 使用四个原生 runner 分别构建：

| Runner | 产物标识 | 标准版格式 | 精简版格式 |
|---|---|---|---|
| `windows-latest` | `windows-x64` | `.zip` | `.zip` |
| `macos-15-intel` | `macos-x64` | `.dmg` | `.tar.gz` |
| `macos-15` | `macos-arm64` | `.dmg` | `.tar.gz` |
| `ubuntu-latest` | `linux-x64` | `.tar.gz` | `.tar.gz` |

> macOS 精简版为 `.tar.gz`（解压后得到 `.app`）：arm64 runner 上 `hdiutil` 对二次生成的精简 `.app` 会误报磁盘不足，改用 tar.gz 更可靠。标准版仍为 `.dmg`。

触发方式：

- 推送 `v*.*.*` tag：四个平台并行构建，**每个平台同时发布标准版与精简版**两个附件，汇总后统一发布到 GitHub Releases；旧的包会被清理，避免并发发布丢附件。
- 在 Actions 页面手动运行 `Desktop Build`：通过 `variant` 选择 `all`（默认，两版都打）、`standard`（仅标准版）或 `slim`（仅精简版），产出 Actions artifact。

文件名格式：标准版 `course-report-generator-<平台>-v<版本号>.<扩展名>`，精简版 `course-report-generator-<平台>-slim-v<版本号>.<扩展名>`，版本号取自 `backend/version.py`。

### 分发给其他人

#### 标准版（开箱即用，推荐）

`build.py` 会把 Chromium headless shell 打包进去，接收方只需：

1. 将 `dist/` 下对应平台的可执行文件（或 `.app`）和 `browser/` 目录一起拷贝，保持同级结构
2. 双击 `课程报告生成工具.exe`（Windows）或运行 `课程报告生成工具`（macOS/Linux）
3. 浏览器打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)

#### 精简版（体积小巧）

精简版只有主程序，没有 `browser/` 目录。**接收方本机需安装以下任一浏览器**：Google Chrome、Microsoft Edge 或 Chromium。导出 PDF 时会自动按 Chrome → Edge → Chromium 顺序选用，无需任何配置。若一个都没有，导出时会给出明确提示。

macOS 精简版是 `.tar.gz`，下载后执行 `tar -xzf course-report-generator-macos-*-slim-v1.7.0.tar.gz` 解压得到 `.app`，拖到「应用程序」即可（首次运行同样按下方方式放行）。

#### macOS 首次运行（DMG）

DMG 中包含 `课程报告生成工具.app`、`Applications` 快捷方式和 `启动说明.txt`。将 App 拖到 `Applications` 即可安装。

由于应用未做 Apple 开发者签名和公证，macOS 首次打开可能提示“来自身份不明的开发者”。任选一种方式解决：

1. 在「应用程序」中按住 Control 点击 App → 「打开」→ 弹窗中再次选择「打开」。
2. 终端执行 `xattr -cr "/Applications/课程报告生成工具.app"` 后重新双击。
3. 「系统设置」→「隐私与安全性」→ 找到对应提示 → 「仍要打开」。

### 跨平台打包

在对应的平台上分别执行 `uv run python build.py`：

| 平台 | 构建命令 | 产物 |
|------|---------|------|
| Windows | `uv run python build.py` | `dist/课程报告生成工具.exe` + `dist/browser/` |
| macOS | `uv run python build.py` | `dist/课程报告生成工具.app` |
| Linux | `uv run python build.py` | `dist/课程报告生成工具` + `dist/browser/` |

> **注意：** PyInstaller 不支持交叉编译。Windows 包必须在 Windows 上构建，macOS 包同理。

### 首次运行

启动后自动在 exe 同级创建：

```
config/
└── app.yaml            # 应用配置（可编辑）
data/
├── app.db              # SQLite 数据库
├── user_settings.json  # 用户设置（AI 配置、默认模板等，不含明文 Key）
├── .llm_secret.key     # API Key 加密密钥（钥匙串不可用时生成）
├── .llm_secret.enc     # API Key 密文
├── reports/            # 导出 PDF
├── screenshots/        # 上传截图
└── assets/             # Logo 等资产
```

### AI 配置

启动程序后访问 `http://127.0.0.1:8765`，进入「设置」页面：

1. 在「AI 服务」卡片选择供应商并填入 API Key；
2. 确认模型与地址，点击「保存并测试连接」；
3. 在「报告」卡片选择默认模板并保存。

设置即时生效，无需重启。API Key 加密保存，不会明文写入配置文件。

支持的供应商：

| 供应商 | `provider` 值 | 推荐 `default_model` |
|--------|--------------|-------------------|
| DeepSeek | `deepseek` | `deepseek-chat` |
| 通义千问 | `qwen` | `qwen-plus` |
| 智谱 GLM | `glm` | `glm-4` |
| OpenAI | `openai` | `gpt-4o-mini` |
| Claude | `claude` | `claude-sonnet-4-6` |

> 旧版本已有的 `config/llm.yaml` 会在首次启动时自动迁移到设置页面，并清除其中的明文 Key。

### 打包文件结构

```
dist/课程报告生成工具/
├── 课程报告生成工具.exe    # 主程序（Windows）— 直接双击运行
├── _internal/              # Python 运行时 + 依赖库（不要动里面的文件）
├── browser/               # [标准版才有] Chromium headless shell（~210MB；精简版无此目录）
└── 首次启动后自动创建:
    ├── config/            # 用户配置文件目录
    │   └── app.yaml       # 应用设置
    └── data/              # 运行数据
        ├── app.db         # 数据库
        ├── user_settings.json  # 用户设置（页面维护）
        ├── .llm_secret.*  # API Key 加密存储
        ├── reports/       # 导出 PDF
        ├── screenshots/   # 截图
        └── assets/        # Logo
```

## 离线数据工具（独立于 Web 服务）

项目提供两个独立脚本，均直接读写 `data/app.db`，无需启动服务：

```bash
# 1) 按 Python 常规课目录重建课程库（阶段 › 章 › 节）
#    只导入「导出报告里上过、且目录里存在」的 Python 课程；
#    合并节（如 4-8.奥特曼历险记）按目录课时编号拆成多节；
#    节名保留序号；知识点从报告聚合；
#    效果图取自报告 run_screenshots、代码图取自 code_screenshots（即课程默认展示图/过程图）
#    路径默认是 ~/Documents/Workspace/WaliCode/python课程/常规课
.venv/bin/python tools/rebuild_python_courses.py --dry-run   # 演练
.venv/bin/python tools/rebuild_python_courses.py            # 重建（先备份数据库）

# 2) 从已导出报告回填学生 / 上课记录 / 评价（不写课程库，避免混入学生名和其他语言）
.venv/bin/python tools/import_exported_reports.py --dry-run
.venv/bin/python tools/import_exported_reports.py
```

> 课程库只由 `rebuild_python_courses.py` 按目录重建；`import_exported_reports.py` 默认不写课程库。
> 如需让后者也写课程库，可显式加 `--write-courses`，但不推荐。

## 版本历史

```
v1.7.0 — 七阶段改版完成：教师/班级归属/学生多班转班、五维评分与成长曲线、三级课程库、工作台三入口、三页成长报告 + 作品图①/过程图② + 导出审查/日期登记/格式多选/导出预设、阶段性一页 A4 报告、按厂商独立保存 AI Key
v1.6.4 — 统一工程目录 / 输出目录 / 数据目录三类约定并集中到配置常量；Compose 模板显式挂载并对齐输入输出路径；移除代码里硬编码的本机绝对路径；Word 导出按背景配置启用整页背景，覆盖 python 等模板
v1.6.2 — 桌面打包默认切换为 Chromium headless shell（体积从约 376MB 降至 210MB）；新增精简版（约 60MB），不内置浏览器、运行时按 Chrome > Edge > Chromium 复用本机浏览器；tag 打包同时发布标准版与 -slim 精简版
v1.6.1 — 补齐课程阶段芯片与判断来源、长任务离开页面继续与浏览器通知；阶段判断支持启蒙/基础/进阶/综合应用，评价文案随阶段调整
v1.6.0 — 课程阶段判断（目录/历史报告/手动覆盖）；工作台体验优化三批：建立信任感、减少重复动作、长任务真实进度与取消
v1.5.2 — 修复自动切换分支超时：工具触发的 checkout 跳过仓库 Git 钩子（避免容器内 uv sync 拖慢并破坏宿主机 venv），独立放宽 checkout 超时
v1.5.1 — 六套内置模板统一 A4 边框与安全边距，Logo 独立叠加不压边框；旧 AI v3 用例迁移到当前对话链，全部测试通过
v1.5.0 — 新增班级 Git 仓库/分支绑定与分支切换、提交差异生成课程目标、知识点写回代码头部并自动 amend；重构分步引导工作台，支持无代码课程与导出进度；新增带 A4 边框图的 python 内置模板
v1.4.2 — 优化报告工作台布局与全局视觉风格；将「生成单词知识点」移至基本信息区，与「纯图文课程」并排展示
v1.4.1 — 修复 Windows 打包输出编码与 onefile 产物识别；改为发布平台原生安装包（zip / dmg / tar.gz）并统一下载入口；镜像构建只由版本 tag 触发；GitHub Actions 升级到 Node 24；新增项目主页
v1.4.0 — DeepSeek 思考模式默认关闭并提供设置开关（班级报告成本约降 70%）；GitHub Actions 自动构建多架构镜像并推送 GHCR，支持四平台桌面打包发布，提供 docker-compose.ghcr.yml 拉取方案
v1.3.0 — AI 配置迁移到「设置」页面；API Key 加密存储（系统钥匙串 / 本地加密文件）；默认模板改为后端持久化；配置保存即时生效
v1.2.0 — 支持 C/C++ 工程；新增「素白极简」低打印负担模板；Classic/素白极简 Word 采用 PDF 风格卡片版式；导出按钮合并为「导出报告」；宿主机端口固定 8765
v1.1.0 — 重构项目文档，详述代码注释规范以提高AI准确度；去除作业评分标准
v1.0.0 — 正式版。完整功能闭环比对、文档完善、打包准备
v0.8.0 — 批量生成 + 报告中心 + AI 对话记忆
v0.7.0 — Word 导入导出（python-docx + AI 辅助识别）
v0.6.0 — 模板系统 + PDF 导出（3 套内置模板 + Logo 配置）
v0.5.0 — 报告编辑 + 草稿系统（自动保存 30s / 手动保存 / 续编）
v0.4.0 — AI 集成（LangChain + 多供应商 + 链式生成）
v0.3.0 — 代码分析（AST 解析 + 注释提取）
v0.2.0 — 学生/班级管理（CRUD + CSV 批量导入导出）
v0.1.0 — 项目脚手架（FastAPI + SQLAlchemy + 配置 + 日志）
```

## 许可

本项目为个人开发者工具，仅供授权用户使用。
