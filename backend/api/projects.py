"""项目扫描 API 路由。"""
from __future__ import annotations

import re as _re
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.db import get_session
from backend.models import Class
from backend.schemas.project import (
    CommitInfoSchema,
    FileChangeSchema,
    FileInfoSchema,
    GitObjectivesRequest,
    GitObjectivesResponse,
    HeaderCommitSchema,
    ProjectMetaSchema,
    ProjectScanRequest,
    PyStructureSchema,
    WriteHeaderCommentRequest,
    WriteHeaderCommentResponse,
)
from backend.services import code_analyzer
from backend.services.code_header import CodeHeaderError, write_header_comment
from backend.services.course_objectives import generate_course_objectives
from backend.services.git_binding import (
    GitBindingError,
    ResolvedFolder,
    amend_file_commit,
    current_branch,
    relative_path,
    repo_root,
    repo_root_of,
    resolve_class_folder,
)
from backend.services.git_lesson import GitLessonError, extract_lesson_diff
from backend.utils.logger import get_logger

log = get_logger(__name__)

router = APIRouter(prefix="/api/projects", tags=["projects"])

# 常用项目起始目录
_DEFAULT_BROWSER_ROOTS = ["~", "~/Desktop", "~/Documents"]


async def _resolve_folder(
    folder: str, class_id: int | None, session: AsyncSession
) -> ResolvedFolder:
    """若班级绑定了仓库+分支，解析为只读快照路径。"""
    original = str(Path(folder).expanduser().resolve()) if folder else folder
    if not class_id:
        return ResolvedFolder(folder=original, original_folder=original)
    klass = await session.get(Class, class_id)
    if klass is None:
        raise HTTPException(status_code=404, detail="班级不存在")
    try:
        return resolve_class_folder(klass, folder)
    except GitBindingError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.post(
    "/list-dir",
    summary="列出指定路径下的子目录（用于前端文件夹浏览器）",
    response_model=dict,
)
async def list_directory(
    body: dict = Body(default={"path": ""}),
) -> dict:
    """列出指定路径的子目录，返回目录树供前端浏览器使用。

    如果 path 为空，返回常用起始目录（桌面、文稿等）。
    """
    path_str = (body.get("path") or "").strip()

    if not path_str:
        # 默认起始页：列出常用根目录
        items = []
        for d in _DEFAULT_BROWSER_ROOTS:
            p = Path(d).expanduser().resolve()
            if p.exists():
                items.append({
                    "name": "📁 " + p.name,
                    "path": str(p),
                    "is_parent": False,
                    "is_root": True,
                })
        return {"path": "", "items": items, "is_root": True, "error": None}

    target = Path(path_str).expanduser().resolve()
    if not target.exists():
        return {"path": path_str, "items": [], "is_root": False, "error": "目录不存在"}
    if not target.is_dir():
        return {"path": path_str, "items": [], "is_root": False, "error": "不是目录"}

    items = []
    # 返回上级
    parent = target.parent
    if parent != target and parent.exists():
        items.append({
            "name": ".. 返回上级",
            "path": str(parent),
            "is_parent": True,
            "is_root": False,
        })

    # 自然排序：提取前导数字按数值排序，"1." < "2." < "10."
    def _nat_key(p: Path) -> tuple[bool, int, str]:
        m = _re.match(r"(\d+)", p.name)
        return (not p.is_dir(), int(m.group(1)) if m else 999999, p.name)

    try:
        for child in sorted(target.iterdir(), key=_nat_key):
            if child.is_dir() and not child.name.startswith("."):
                items.append({
                    "name": "📁 " + child.name,
                    "path": str(child.resolve()),
                    "is_parent": False,
                    "is_root": False,
                })
    except PermissionError:
        pass

    return {"path": str(target), "items": items, "is_root": False, "error": None}


@router.post(
    "/scan",
    response_model=ProjectMetaSchema,
    summary="扫描代码项目文件夹（Python / C / C++）",
)
async def scan_project(
    req: ProjectScanRequest, session: AsyncSession = Depends(get_session)
) -> ProjectMetaSchema:
    """
    扫描指定路径下的 Python / C / C++ 项目，返回：
    - 启动文件
    - 项目类型（pygame / turtle / web / cpp / c / algorithm 等）
    - 语言（python / cpp / c）
    - 课程主题（从启动文件顶部注释解析）
    - 所有文件清单 + 每个代码文件的结构
    - 全部 import / #include 列表
    - 警告（如未找到课程主题）
    """
    resolved = await _resolve_folder(req.folder, req.class_id, session)
    try:
        meta = code_analyzer.analyze_project(resolved.folder)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except NotADirectoryError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return ProjectMetaSchema(
        folder=resolved.original_folder,
        entry_file=meta.entry_file,
        project_type=meta.project_type,
        language=meta.language,
        course_title=meta.course_title,
        all_files=[FileInfoSchema(**vars(f)) for f in meta.all_files],
        py_files=[
            PyStructureSchema(
                path=s.path,
                language=s.language,
                imports=s.imports,
                from_imports=[
                    {"module": m, "name": n} for m, n in s.from_imports
                ],
                function_names=s.function_names,
                class_names=s.class_names,
                decorators=s.decorators,
                top_comment=s.top_comment,
                course_title=s.course_title,
                line_count=s.line_count,
                has_main_function=s.has_main_function,
            )
            for s in meta.py_files
        ],
        all_imports=meta.all_imports,
        total_lines=meta.total_lines,
        warnings=meta.warnings,
    )


def _empty_screenshots() -> dict:
    return {
        "run_screenshots": [],
        "code_screenshots": [],
        "homework_screenshots": [],
        "other_screenshots": [],
    }


def _scan_screenshot_dir(target: Path, screenshot_store: Path) -> dict:
    """扫描 target/截图 下的图片，复制到 screenshot_store 并按文件名分类。

    按文件名分类：
    - run.* / 运行* / 效果* / 项目* → run_screenshots（运行效果/项目截图）
    - code*.png / 代码*.png         → code_screenshots
    - homework*.png / 作业*.png     → homework_screenshots
    - 其他                         → other_screenshots
    """
    save_dir = target / "截图"
    if not save_dir.is_dir():
        return _empty_screenshots()

    run_imgs: list[dict] = []
    code_imgs: list[dict] = []
    homework_imgs: list[dict] = []
    other_imgs: list[dict] = []

    for png_file in sorted(save_dir.iterdir()):
        if not png_file.is_file() or png_file.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            continue

        ext = png_file.suffix.lower()
        unique_name = f"screenshot_{uuid.uuid4().hex}{ext}"
        dest = screenshot_store / unique_name
        try:
            shutil.copy2(str(png_file), str(dest))
        except OSError as e:
            log.warning("复制截图失败 %s: %s", png_file.name, e)
            continue

        url_path = f"/api/assets/screenshots/{unique_name}"
        info = {"url": url_path, "filename": png_file.name}
        lower_name = png_file.name.lower()
        stem_lower = png_file.stem.lower()
        # 运行截图 run.* / 运行* / 效果* / 项目* → run_screenshots
        if stem_lower == "run" or png_file.name.startswith(("运行", "效果", "项目")):
            run_imgs.append(info)
        # 代码截图 code* / 代码* → code_screenshots
        elif png_file.name.startswith("代码") or lower_name.startswith("code"):
            code_imgs.append(info)
        # 作业截图 homework* / 作业* → homework_screenshots
        elif png_file.name.startswith("作业") or lower_name.startswith("homework"):
            homework_imgs.append(info)
        else:
            other_imgs.append(info)

    return {
        "run_screenshots": run_imgs,
        "code_screenshots": code_imgs,
        "homework_screenshots": homework_imgs,
        "other_screenshots": other_imgs,
    }


def _has_screenshots(result: dict) -> bool:
    return any(
        result[key]
        for key in ("run_screenshots", "code_screenshots", "homework_screenshots", "other_screenshots")
    )


@router.post(
    "/scan-screenshots",
    response_model=dict,
    summary="扫描项目 截图/ 文件夹中的截图并自动上传",
)
async def scan_save_screenshots(
    body: dict = Body(default={"folder": ""}),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """扫描项目文件夹下的 截图/ 目录，查找图片文件，
    自动将其复制到截图目录，返回 URL 路径列表供前端直接使用。

    扫描顺序（重要）：
    1. 真实工作目录 —— 截图是本地产物，常被 .gitignore 忽略或尚未提交，
       因此必须从用户实际看到（或手动更正）的目录读取，不能用 git 快照。
    2. git 分支快照 —— 仅作为兼容回退：部分仓库会把截图提交进 git，
       而工作区当前可能检出在另一个分支，此时真实目录没有、快照里有。

    返回: {
      "run_screenshots": [...],
      "code_screenshots": [...],
      "homework_screenshots": [...],
      "other_screenshots": [...],
    }
    """
    folder = (body.get("folder") or "").strip()
    if not folder:
        return _empty_screenshots()

    settings = get_settings()
    screenshot_store = Path(settings.report.screenshot_dir)
    screenshot_store.mkdir(parents=True, exist_ok=True)

    # 1) 首选真实工作目录：Git 快照只含已提交文件，忽略/未提交的截图不在其中。
    real_target = Path(folder).expanduser().resolve()
    if real_target.is_dir():
        found = _scan_screenshot_dir(real_target, screenshot_store)
        if _has_screenshots(found):
            log.info(
                "截图/ 扫描(工作目录): folder=%s run=%d code=%d homework=%d other=%d",
                real_target, len(found["run_screenshots"]), len(found["code_screenshots"]),
                len(found["homework_screenshots"]), len(found["other_screenshots"]),
            )
            return found

    # 2) 兼容回退：工作目录没截图且班级绑定了 git 时，再尝试分支快照。
    class_id = body.get("class_id")
    if class_id:
        try:
            resolved = await _resolve_folder(folder, class_id, session)
        except HTTPException:
            resolved = None
        if resolved is not None:
            snap = Path(resolved.folder).expanduser().resolve()
            if snap != real_target and snap.is_dir():
                found = _scan_screenshot_dir(snap, screenshot_store)
                if _has_screenshots(found):
                    log.info(
                        "截图/ 扫描(git快照): folder=%s run=%d code=%d homework=%d other=%d",
                        snap, len(found["run_screenshots"]), len(found["code_screenshots"]),
                        len(found["homework_screenshots"]), len(found["other_screenshots"]),
                    )
                    return found

    return _empty_screenshots()


def _commit_schema(commit) -> CommitInfoSchema:
    return CommitInfoSchema(
        sha=commit.sha,
        short_sha=commit.short_sha,
        message=commit.message,
        date=commit.date,
        author=commit.author,
    )


@router.post(
    "/git-objectives",
    response_model=GitObjectivesResponse,
    summary="根据文件夹 Git 提交差异生成课程目标预览（不写文件）",
)
async def git_objectives(
    req: GitObjectivesRequest, session: AsyncSession = Depends(get_session)
) -> GitObjectivesResponse:
    """分析选中文件夹最近两次有效提交的新增代码，生成课程目标预览。"""
    folder = req.folder
    try:
        resolved = await _resolve_folder(folder, req.class_id, session)
    except HTTPException as exc:
        # 切换分支后，旧分支推断出的目录可能已不存在；退回绑定仓库根重新分析。
        if exc.status_code != 400 or not req.class_id:
            raise
        klass = await session.get(Class, req.class_id)
        if klass is None or not getattr(klass, "repo_path", None):
            raise
        folder = str(klass.repo_path)
        log.info(
            "课程目录在绑定分支不可用，退回仓库根: class=%s folder=%s reason=%s",
            req.class_id, req.folder, exc.detail,
        )
        resolved = await _resolve_folder(folder, req.class_id, session)

    # 目录可能属于切换前的另一个仓库；按当前绑定仓库根重新推断。
    if resolved.repo_path:
        try:
            relative_path(Path(resolved.repo_path), folder)
        except GitBindingError:
            folder = str(resolved.repo_path)

    try:
        diff = extract_lesson_diff(
            folder,
            branch=resolved.branch,
            repo=resolved.repo_path,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except NotADirectoryError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except (GitLessonError, GitBindingError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    try:
        generated = await generate_course_objectives(diff)
    except Exception as e:
        log.exception("课程目标生成失败: folder=%s", req.folder)
        raise HTTPException(status_code=502, detail=f"AI 生成课程目标失败: {e}") from e

    return GitObjectivesResponse(
        **generated,
        branch=diff.branch,
        last_commit=_commit_schema(diff.last_commit),
        previous_commit=(
            _commit_schema(diff.previous_commit) if diff.previous_commit else None
        ),
        skipped_commits=[_commit_schema(c) for c in diff.skipped_commits],
        changed_files=[
            FileChangeSchema(
                path=f.path, status=f.status, added_lines=len(f.added_lines)
            )
            for f in diff.files
            if f.status != "D"
        ],
        added_line_count=diff.added_line_count,
        lesson_folder=(
            str((Path(diff.repo_root) / diff.lesson_folder).resolve())
            if diff.lesson_folder else None
        ),
        lesson_folder_exists=bool(
            diff.lesson_folder
            and (Path(diff.repo_root) / diff.lesson_folder).is_dir()
        ),
        warnings=diff.warnings,
    )


@router.post(
    "/list-code-files",
    response_model=dict,
    summary="列出文件夹内可写入头部的代码文件",
)
async def list_code_files(body: dict = Body(default={"folder": ""})) -> dict:
    """列出真实工作区文件夹中的代码文件，供写入目标下拉框使用。"""
    folder = (body.get("folder") or "").strip()
    if not folder:
        return {"files": [], "entry_file": None, "error": None}
    target = Path(folder).expanduser().resolve()
    if not target.exists() or not target.is_dir():
        return {"files": [], "entry_file": None, "error": "文件夹不存在"}
    try:
        meta = code_analyzer.analyze_project(target)
    except (ValueError, OSError) as e:
        return {"files": [], "entry_file": None, "error": str(e)}
    files = [f.path for f in meta.all_files if f.is_code]
    return {"files": files, "entry_file": meta.entry_file, "error": None}


@router.post(
    "/write-header-comment",
    response_model=WriteHeaderCommentResponse,
    summary="把编辑后的知识点注释写入代码文件头部（替换已有头部注释）",
)
async def write_header_comment_api(
    req: WriteHeaderCommentRequest,
    session: AsyncSession = Depends(get_session),
) -> WriteHeaderCommentResponse:
    """把用户手动修改后的课程目标注释写入入口文件顶部。

    写入目标是用户选择的**真实工作区文件**（不是 Git 只读快照），
    因为写回后可被提交到对应班级分支。若班级绑定了分支，而当前 checkout
    的分支不同，会附带一条提示，避免写错分支。
    """
    warning: str | None = None
    bound_repo: str | None = None
    if req.class_id:
        klass = await session.get(Class, req.class_id)
        if klass is None:
            raise HTTPException(status_code=404, detail="班级不存在")
        repo = getattr(klass, "repo_path", None)
        bound = getattr(klass, "branch", None)
        bound_repo = repo
        if repo and bound:
            try:
                checked_out = current_branch(repo_root(repo))
                if checked_out and checked_out != bound:
                    warning = (
                        f"班级绑定分支为 {bound}，但仓库当前检出的是 {checked_out}；"
                        "本次写入作用于当前工作区文件，请确认后再提交。"
                    )
            except GitBindingError as e:
                warning = f"无法校验当前分支: {e}"

    try:
        result = write_header_comment(req.folder, req.comment, req.entry_file)
    except CodeHeaderError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except OSError as e:
        log.exception("写入代码头部失败: folder=%s", req.folder)
        raise HTTPException(status_code=500, detail=f"写入失败: {e}") from e

    # 写入成功后自动把改动并入上次提交（amend），不新增提交记录。
    # 文件已经落盘，所以提交失败只作为 warning 返回，不把这当成写入失败。
    commit: HeaderCommitSchema | None = None
    if req.auto_commit:
        # result.file 是相对课程文件夹的路径（如 main.py），必须拼回 req.folder，
        # 不能按当前工作目录解析，否则会误提交服务进程所在仓库的文件。
        written = (Path(req.folder).expanduser().resolve() / result.file).resolve()
        try:
            if not written.is_file():
                raise GitBindingError(f"写入后的文件不存在: {written}")
            repo_for_commit = bound_repo or str(repo_root_of(written))
            amended = amend_file_commit(repo_for_commit, written)
            commit = HeaderCommitSchema(
                previous_sha=amended.previous_sha,
                new_sha=amended.new_sha,
                message=amended.message,
                branch=amended.branch,
                needs_force_push=amended.needs_force_push,
                warning=(
                    "上次提交已推送到远端；amend 后本地与远端分叉，需要手动 "
                    "git push --force-with-lease 同步。本工具不会自动推送。"
                    if amended.needs_force_push else None
                ),
            )
        except GitBindingError as e:
            warning = (warning + "；" if warning else "") + f"自动提交失败（文件已写入）：{e}"

    return WriteHeaderCommentResponse(**vars(result), warning=warning, commit=commit)
