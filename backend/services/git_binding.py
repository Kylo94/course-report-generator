"""
班级 ↔ Git 仓库/分支绑定。

设计目标：
- 一个班级绑定的是「仓库路径 + 分支名」，不是裸分支名。这样 Python（PyCharm 管理）
  和 C++（CLI 管理）两个项目里同名的分支不会互相串。
- 读取课程数据时**不 checkout、不改用户工作区**。用 `git archive` 把绑定分支上
  指定文件夹的内容导出成一份只读快照，供扫描/AI 使用。
- 快照按 commit sha 缓存，同一分支同一提交只导出一次。

快照中只保留文本代码与图片，且带路径穿越保护；未提交的工作区修改不会被读取，
这正是「按分支数据生成报告」的语义。
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import tarfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from backend.config import DEFAULT_PROJECT_ROOTS, get_settings
from backend.paths import get_data_root
from backend.utils.logger import get_logger

log = get_logger(__name__)

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 60 * 1024 * 1024
# 快照按 commit sha 缓存，可随时从 git archive 重建；只保留最近若干个，避免无限膨胀
MAX_SNAPSHOTS = 12
SNAPSHOT_MIN_KEEP_SECONDS = 3600
_KEEP_SUFFIXES = {
    ".py", ".pyw", ".cpp", ".cc", ".cxx", ".c++", ".c", ".h", ".hpp", ".hh", ".hxx",
    ".txt", ".md", ".json", ".png", ".jpg", ".jpeg", ".webp", ".gif",
}
_DISCOVERY_DEPTH = 2


class GitBindingError(Exception):
    """仓库绑定解析失败。"""


@dataclass
class RepoInfo:
    """可被班级绑定的 Git 仓库。"""
    name: str
    path: str
    branches: list[str]
    current_branch: str | None = None
    error: str | None = None


@dataclass
class WorkspaceStatus:
    """仓库当前检出的工作区状态。"""
    repo_path: str
    current_branch: str | None
    dirty: bool
    changed_files: list[str]


@dataclass
class ResolvedFolder:
    """班级绑定解析结果。"""
    folder: str                      # 实际供读取的路径（快照或原始路径）
    original_folder: str             # 用户选择的路径（写回数据库）
    repo_path: str | None = None
    branch: str | None = None
    commit_sha: str | None = None
    is_snapshot: bool = False


def _git(
    repo: Path,
    *args: str,
    check: bool = True,
    timeout: int = 30,
    env: dict[str, str] | None = None,
) -> str:
    """执行 git 命令，统一 UTF-8 输出，不使用 shell。"""
    cmd = ["git", "-c", "core.quotePath=false", "-C", str(repo), *args]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            env=env,
        )
    except FileNotFoundError as exc:
        raise GitBindingError("本机未安装 git，无法按分支读取数据") from exc
    except subprocess.TimeoutExpired as exc:
        raise GitBindingError(
            f"git 命令超时（{' '.join(args)}），请确认仓库状态正常"
        ) from exc

    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip().splitlines()
        msg = detail[-1] if detail else f"git 命令失败: {' '.join(args)}"
        raise GitBindingError(msg)
    return proc.stdout


def _has_git_dir(path: Path) -> bool:
    """仓库目录（含 worktree 的 .git 文件）。"""
    return (path / ".git").is_dir() or (path / ".git").is_file()


def repo_root(repo: str | Path) -> Path:
    """校验并返回仓库根目录。"""
    path = Path(repo).expanduser().resolve()
    if not path.exists() or not _has_git_dir(path):
        raise GitBindingError(f"不是有效的 Git 仓库目录: {path}")
    top = _git(path, "rev-parse", "--show-toplevel", check=False).strip()
    if not top:
        raise GitBindingError(f"无法识别 Git 仓库: {path}")
    return Path(top).resolve()


def repo_root_of(path: str | Path) -> Path:
    """从仓库内任意文件/目录向上定位仓库根。

    与 :func:`repo_root` 不同：后者要求传入目录本身带 ``.git``，这里允许传入
    课程子目录或单个代码文件。
    """
    target = Path(path).expanduser().resolve()
    probe = target if target.is_dir() else target.parent
    if not probe.exists():
        raise GitBindingError(f"路径不存在: {probe}")
    top = _git(probe, "rev-parse", "--show-toplevel", check=False).strip()
    if not top:
        raise GitBindingError(f"该路径不在 Git 仓库中: {target}")
    return Path(top).resolve()


def list_branches(repo: str | Path) -> list[str]:
    """列出仓库本地分支（按名称排序）。"""
    root = repo_root(repo)
    raw = _git(
        root,
        "for-each-ref",
        "--format=%(refname:short)",
        "refs/heads/",
    )
    return sorted({line.strip() for line in raw.splitlines() if line.strip()})


def _default_roots() -> list[str]:
    # 独立的自定义环境变量，避免 CRG_REPORT__* 触发 pydantic-settings
    # 对嵌套 BaseModel 的 JSON 解析（容器内只需要覆盖这一个字段）。
    from_env = os.getenv("CRG_COURSE_REPO_ROOTS", "").strip()
    if from_env:
        roots = [item.strip() for item in from_env.split(",") if item.strip()]
    else:
        try:
            configured = get_settings().report.course_repo_roots
        except Exception:  # pragma: no cover - 配置异常时降级
            configured = []
        roots = [str(r) for r in configured if str(r).strip()] or list(
            DEFAULT_PROJECT_ROOTS
        )
    # 工程目录统一由配置默认值或 CRG_COURSE_REPO_ROOTS 注入，
    # 不再硬编码任何本机绝对路径（Docker 场景由 compose 挂载并注入容器路径）。
    return roots


def discover_repos(roots: list[str] | None = None) -> list[RepoInfo]:
    """在配置的根目录下发现 Git 仓库，并列出各自的分支。

    只向下扫两层，避免误把整个用户目录都翻一遍。仓库本身直接放在根目录里也支持。
    """
    scan_roots = roots if roots is not None else _default_roots()
    found: dict[str, Path] = {}

    def _inspect(candidate: Path) -> None:
        try:
            if not _has_git_dir(candidate):
                return
            root = repo_root(candidate)
        except (GitBindingError, OSError):
            return
        found.setdefault(str(root), root)

    for raw in scan_roots:
        base = Path(raw).expanduser().resolve()
        if not base.exists() or not base.is_dir():
            continue
        _inspect(base)
        for child in sorted(base.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            _inspect(child)
            for grandchild in sorted(child.iterdir()):
                if grandchild.is_dir() and not grandchild.name.startswith("."):
                    _inspect(grandchild)

    repos: list[RepoInfo] = []
    for path in sorted(found.values(), key=lambda p: (p.name, str(p))):
        try:
            branches = list_branches(path)
            current = _git(path, "branch", "--show-current").strip() or None
            repos.append(
                RepoInfo(
                    name=path.name,
                    path=str(path),
                    branches=branches,
                    current_branch=current,
                )
            )
        except GitBindingError as e:
            repos.append(
                RepoInfo(name=path.name, path=str(path), branches=[], error=str(e))
            )
    return repos


def relative_path(root: Path, folder: str | Path) -> str:
    """计算文件夹相对仓库根的路径；不在仓库内则报错。"""
    target = Path(folder).expanduser().resolve()
    try:
        rel = target.relative_to(root)
    except ValueError as exc:
        raise GitBindingError(
            f"文件夹不在绑定仓库内: {target}（仓库: {root}）"
        ) from exc
    return rel.as_posix() if str(rel) else "."


def current_branch(repo: str | Path) -> str | None:
    """读取仓库当前检出的分支名（detached HEAD 时返回 None）。"""
    root = repo_root(repo)
    return _git(root, "branch", "--show-current").strip() or None


def commit_sha(root: Path, branch: str) -> str:
    """取分支最新提交 sha。"""
    if not branch or branch.startswith("-") or ".." in branch or " " in branch:
        raise GitBindingError(f"分支名不合法: {branch}")
    sha = _git(
        root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}^{{commit}}",
        check=False,
    ).strip()
    if not sha:
        raise GitBindingError(f"仓库中不存在分支: {branch}")
    return sha


def workspace_status(repo: str | Path) -> WorkspaceStatus:
    """查看仓库当前检出的分支与未提交改动。

    只看已跟踪文件的改动：未跟踪文件不阻塞切换（但 git checkout 本身仍会
    拒绝会被目标分支覆盖的情况）。
    """
    root = repo_root(repo)
    branch = current_branch(root)
    raw = _git(root, "status", "--porcelain", "--untracked-files=no")
    changed = [line[3:].strip() for line in raw.splitlines() if len(line) >= 4]
    return WorkspaceStatus(
        repo_path=str(root),
        current_branch=branch,
        dirty=bool(changed),
        changed_files=changed[:50],
    )


def switch_branch(repo: str | Path, branch: str) -> WorkspaceStatus:
    """把仓库的实际检出分支切到 ``branch``，返回切换后的状态。

    这是一次**写操作**：会改变磁盘上的工作区，PyCharm / CLI 里打开的同一
    仓库也会跟着变。因此切换前要求工作区干净，且目标分支必须已存在。
    """
    root = repo_root(repo)
    if not branch or branch.startswith("-") or ".." in branch or " " in branch:
        raise GitBindingError(f"分支名不合法: {branch}")
    target_sha = commit_sha(root, branch)  # 不存在则报错

    before = workspace_status(root)
    if before.current_branch == branch:
        return before
    if before.dirty:
        preview = "、".join(before.changed_files[:5])
        raise GitBindingError(
            f"工作区有未提交的修改，请先提交或撤销后再切换: {preview}"
        )

    # 用户仓库常带 post-checkout 钩子（例如本项目的 python课程 会自动
    # `uv sync`）。这类钩子属于本地 IDE/开发环境行为：在服务端容器里执行
    # 既可能因为网络/挂载目录而非常慢，也可能把宿主机 .venv 改成容器内的
    # Python 路径，导致 PyCharm 解释器失效。工具只需要切换代码文件，
    # 因此显式跳过所有钩子；大仓库经 Docker 挂载 checkout 较慢，超时放宽。
    no_hooks = get_data_root() / "git-no-hooks"
    no_hooks.mkdir(parents=True, exist_ok=True)
    try:
        checkout_timeout = max(30, int(os.getenv("CRG_GIT_CHECKOUT_TIMEOUT", "180")))
    except ValueError:
        checkout_timeout = 180
    _git(
        root,
        "-c", f"core.hooksPath={no_hooks}",
        "checkout", branch,
        timeout=checkout_timeout,
    )
    after = workspace_status(root)
    if after.current_branch != branch:
        raise GitBindingError(
            f"切换后校验失败：当前检出 {after.current_branch}，预期 {branch}"
        )
    log.info(
        "切换工作区分支: repo=%s from=%s to=%s sha=%s",
        root, before.current_branch, branch, target_sha[:8],
    )
    return after


@dataclass
class AmendResult:
    """把单个文件并入 HEAD 提交的结果（提交数不变）。"""
    repo_path: str
    branch: str | None
    previous_sha: str
    new_sha: str
    message: str
    needs_force_push: bool


def amend_file_commit(repo: str | Path, file_path: str | Path) -> AmendResult:
    """把单个文件的最新内容并入 HEAD 提交（``git commit --amend``）。

    这是写历史的操作：不会新增提交记录，而是用原提交的父提交重建 HEAD。
    通过 pathspec 提交，只把 ``file_path`` 的**工作区内容**并入 HEAD；
    暂存区里其他文件保持原样，不会被顺带提交。

    身份处理：直接沿用**原提交**的作者与提交者（通过 GIT_AUTHOR_* /
    GIT_COMMITTER_* 注入），因此容器里即使没有 user.name/user.email 全局配置
    也能 amend，且不会把提交者伪装成别的身份。

    失败场景：仓库无提交、文件不在仓库内、hook 拒绝提交。
    """
    root = repo_root(repo)
    rel = relative_path(root, file_path)
    target = root / rel
    if not target.is_file():
        raise GitBindingError(f"提交目标文件不存在: {target}")

    previous_sha = _git(
        root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}", check=False
    ).strip()
    if not previous_sha:
        raise GitBindingError("仓库还没有提交记录，无法修改上次提交")

    previous_msg = _git(root, "log", "-1", "--format=%s").strip()
    branch = current_branch(root)
    upstream = _git(
        root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", check=False
    ).strip()
    needs_force_push = bool(upstream) and upstream != "@{u}"

    # amend 必须是"修改上次提交"，身份沿用原提交最自然，也避免容器/服务进程
    # 环境里没有 git 身份配置时报 "unable to auto-detect email address"。
    parts = _git(
        root, "log", "-1", "--format=%an%x1f%ae%x1f%cn%x1f%ce"
    ).strip().split("\x1f")
    author_name = parts[0] if len(parts) > 0 and parts[0] else "课程报告工具"
    author_email = parts[1] if len(parts) > 1 and parts[1] else "course-report@localhost"
    committer_name = parts[2] if len(parts) > 2 and parts[2] else author_name
    committer_email = parts[3] if len(parts) > 3 and parts[3] else author_email
    commit_env = os.environ.copy()
    commit_env.update({
        "GIT_AUTHOR_NAME": author_name,
        "GIT_AUTHOR_EMAIL": author_email,
        "GIT_COMMITTER_NAME": committer_name,
        "GIT_COMMITTER_EMAIL": committer_email,
    })

    _git(root, "add", "--", rel)
    _git(root, "commit", "--amend", "--no-edit", "--", rel, env=commit_env)
    new_sha = _git(root, "rev-parse", "HEAD").strip()
    new_msg = _git(root, "log", "-1", "--format=%s").strip()

    log.info(
        "Amend 上次提交: repo=%s branch=%s %s -> %s msg=%s",
        root, branch, previous_sha[:8], new_sha[:8], new_msg,
    )
    return AmendResult(
        repo_path=str(root),
        branch=branch,
        previous_sha=previous_sha,
        new_sha=new_sha,
        message=new_msg or previous_msg,
        needs_force_push=needs_force_push,
    )


def _safe_extract(tar_bytes: bytes, dest: Path) -> int:
    """安全解包 git archive：只保留普通文件和目录，拒绝越界路径。"""
    dest_resolved = dest.resolve()
    written = 0
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:") as tar:
        for member in tar.getmembers():
            if not (member.isfile() or member.isdir()):
                continue
            name = member.name.lstrip("./")
            if not name or name.startswith(".git/") or name == ".git":
                continue
            parts = Path(name).parts
            if ".." in parts:
                continue
            target = (dest_resolved / name).resolve()
            if not target.is_relative_to(dest_resolved):
                continue
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if Path(name).suffix.lower() not in _KEEP_SUFFIXES:
                continue
            if member.size > MAX_FILE_BYTES or written + member.size > MAX_TOTAL_BYTES:
                log.warning("快照解包跳过超大文件: %s (%d bytes)", name, member.size)
                continue
            source = tar.extractfile(member)
            if source is None:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read())
            written += member.size
    return written


def _prune_snapshots(base: Path, keep: int = MAX_SNAPSHOTS) -> int:
    """清理超过数量上限的旧 Git 快照缓存。

    快照只是 `git archive` 的只读副本，按 commit sha 可随时重建，不需要长期保留。
    最近 1 小时内产生的快照一律跳过，避免删掉正在被并发请求使用的目录。
    """
    now = time.time()
    entries: list[tuple[float, Path]] = []
    try:
        for entry in base.iterdir():
            if not entry.is_dir() or entry.name.startswith(".tmp-"):
                continue
            if not (entry / ".crg-source.json").exists():
                continue
            try:
                mtime = entry.stat().st_mtime
            except OSError:
                continue
            if now - mtime < SNAPSHOT_MIN_KEEP_SECONDS:
                continue
            entries.append((mtime, entry))
    except OSError:
        return 0

    entries.sort(key=lambda item: item[0], reverse=True)
    removed = 0
    for _, old in entries[keep:]:
        try:
            shutil.rmtree(old)
            removed += 1
        except OSError:
            log.debug("跳过无法删除的旧快照: %s", old)
    if removed:
        log.info("已清理 %d 个过期 Git 快照缓存，保留最近 %d 个", removed, keep)
    return removed


def snapshot_folder(repo: str | Path, branch: str, folder: str | Path) -> ResolvedFolder:
    """把分支上指定文件夹导出为只读快照，返回快照路径。"""
    root = repo_root(repo)
    rel = relative_path(root, folder)
    sha = commit_sha(root, branch)

    key = hashlib.sha256(
        f"{root}\n{branch}\n{rel}\n{sha}".encode()
    ).hexdigest()[:20]
    base = get_data_root() / "git-snapshots"
    base.mkdir(parents=True, exist_ok=True)
    dest = base / key
    marker = dest / ".crg-source.json"
    expected = {"repo": str(root), "branch": branch, "sha": sha, "path": rel}

    if marker.exists():
        try:
            if json.loads(marker.read_text(encoding="utf-8")) == expected:
                target = dest if rel == "." else dest / rel
                if target.exists():
                    return ResolvedFolder(
                        folder=str(target),
                        original_folder=str(Path(folder).expanduser().resolve()),
                        repo_path=str(root),
                        branch=branch,
                        commit_sha=sha,
                        is_snapshot=True,
                    )
        except (OSError, ValueError):
            pass  # 缓存损坏则重建

    tmp = base / f".tmp-{key}-{uuid.uuid4().hex[:8]}"
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        args = ["archive", "--format=tar", sha]
        if rel != ".":
            args += ["--", rel]
        raw = subprocess.run(
            ["git", "-c", "core.quotePath=false", "-C", str(root), *args],
            capture_output=True,
            timeout=60,
            check=False,
        )
        if raw.returncode != 0:
            detail = raw.stderr.decode("utf-8", errors="replace").strip()
            raise GitBindingError(f"导出分支快照失败: {detail}")

        written = _safe_extract(raw.stdout, tmp)
        if written == 0:
            raise GitBindingError(
                f"分支 {branch} 中不存在可读取的课程文件夹: {rel}"
            )

        (tmp / ".crg-source.json").write_text(
            json.dumps(expected, ensure_ascii=False, sort_keys=True),
            encoding="utf-8",
        )
        if dest.exists():
            # 极端并发下已有同 key 目录，保留先完成的那份
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            os.replace(tmp, dest)
    except Exception:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
        raise

    _prune_snapshots(base)
    target = dest if rel == "." else dest / rel
    log.info(
        "Git 分支快照: repo=%s branch=%s sha=%s path=%s files=%d",
        root, branch, sha[:8], rel, written,
    )
    return ResolvedFolder(
        folder=str(target),
        original_folder=str(Path(folder).expanduser().resolve()),
        repo_path=str(root),
        branch=branch,
        commit_sha=sha,
        is_snapshot=True,
    )


def resolve_class_folder(klass, folder: str) -> ResolvedFolder:
    """按班级绑定解析实际读取路径；未绑定时原样返回。"""
    original = str(Path(folder).expanduser().resolve()) if folder else folder
    repo_path = getattr(klass, "repo_path", None)
    branch = getattr(klass, "branch", None)
    if not repo_path or not branch:
        return ResolvedFolder(folder=original, original_folder=original)
    return snapshot_folder(repo_path, branch, folder)
