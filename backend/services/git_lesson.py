"""
从 Git 提交差异中提取"本节课新增内容"。

用途：教师选好课程文件夹后，不依赖手写注释，而是从该文件夹最近两次
有实质代码新增的提交里提取新增/修改的代码行，交给 AI 推导课程目标。

设计要点：
- 按文件夹路径做 path-limited log，而不是取仓库全局 HEAD，避免一次提交里
  其他课程的清理动作干扰判断。
- 跳过只有删除 / chore 的提交；它们不代表"本节课新增了什么"。
- 只返回代码文件的 '+' 行，二进制文件、截图、系统文件直接忽略。
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from backend.services.git_binding import relative_path
from backend.services.git_binding import repo_root as _bound_root
from backend.utils.logger import get_logger

log = get_logger(__name__)

CODE_SUFFIXES = {".py", ".cpp", ".cc", ".cxx", ".c++", ".c", ".h", ".hpp", ".hh", ".hxx"}
SKIP_NAMES = {".DS_Store", "Thumbs.db"}
MAX_LOG_COMMITS = 40
MAX_ADDED_LINES = 240
MAX_LINES_PER_FILE = 60


class GitLessonError(Exception):
    """Git 课程差异提取失败。"""


@dataclass
class CommitInfo:
    sha: str
    message: str
    date: str
    author: str

    @property
    def short_sha(self) -> str:
        return self.sha[:8]


@dataclass
class FileChange:
    path: str
    status: str  # A / M / D
    added_lines: list[str] = field(default_factory=list)


@dataclass
class LessonDiff:
    repo_root: str
    branch: str
    folder: str
    relative_path: str
    last_commit: CommitInfo
    previous_commit: CommitInfo | None
    skipped_commits: list[CommitInfo] = field(default_factory=list)
    files: list[FileChange] = field(default_factory=list)
    added_line_count: int = 0
    diff_text: str = ""
    lesson_folder: str | None = None  # 从提交推断出的课程文件夹（仓库相对路径）
    warnings: list[str] = field(default_factory=list)


def _git(repo: Path, *args: str, check: bool = True) -> str:
    """执行 git 命令，统一 UTF-8 输出，不使用 shell。"""
    cmd = ["git", "-c", "core.quotePath=false", "-C", str(repo), *args]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitLessonError("本机未安装 git，无法分析提交差异") from exc
    except subprocess.TimeoutExpired as exc:
        raise GitLessonError("git 命令超时，请确认仓库状态正常") from exc

    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip().splitlines()
        msg = detail[-1] if detail else f"git 命令失败: {' '.join(args)}"
        raise GitLessonError(msg)
    return proc.stdout


def _path_exists_in_ref(repo_root: Path, ref: str, relpath: str) -> bool:
    """判断路径是否存在于指定分支的提交树中（不看当前工作区）。"""
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "cat-file", "-e", f"{ref}:{relpath}"],
        capture_output=True,
        check=False,
        timeout=20,
    )
    return proc.returncode == 0


def find_repo_root(folder: str | Path) -> Path:
    """从文件夹向上定位所属 Git 仓库根目录。"""
    target = Path(folder).expanduser().resolve()
    if not target.exists():
        raise FileNotFoundError(f"项目文件夹不存在: {target}")
    if not target.is_dir():
        raise NotADirectoryError(f"不是文件夹: {target}")

    result = _git(target, "rev-parse", "--show-toplevel", check=False)
    if not result.strip():
        raise GitLessonError(f"该文件夹不在 Git 仓库中: {target}")
    return Path(result.strip()).resolve()


def _relative_path(repo_root: Path, folder: Path) -> str:
    try:
        rel = folder.relative_to(repo_root)
    except ValueError:
        return "."
    return rel.as_posix() if str(rel) else "."


def _log_commits(repo_root: Path, relpath: str, ref: str = "HEAD") -> list[CommitInfo]:
    fmt = "%H%x1f%ad%x1f%an%x1f%s"
    raw = _git(
        repo_root,
        "log",
        ref,
        f"--max-count={MAX_LOG_COMMITS}",
        f"--format={fmt}",
        "--date=short",
        "--",
        relpath,
    )
    commits: list[CommitInfo] = []
    for line in raw.splitlines():
        parts = line.split("\x1f")
        if len(parts) < 4:
            continue
        commits.append(
            CommitInfo(sha=parts[0], date=parts[1], author=parts[2], message=parts[3])
        )
    return commits


def _is_code_file(path: str) -> bool:
    name = Path(path).name
    if name in SKIP_NAMES or name.startswith("."):
        return False
    return Path(path).suffix.lower() in CODE_SUFFIXES


def _parse_diff(text: str) -> list[FileChange]:
    """解析 unified diff，只保留文件路径、状态和新增行。"""
    changes: list[FileChange] = []
    current: FileChange | None = None

    for line in text.splitlines():
        if line.startswith("diff --git "):
            match = re.match(r"^diff --git a/(.+?) b/(.+)$", line)
            if not match:
                current = None
                continue
            path = match.group(2)
            current = FileChange(path=path, status="M")
            changes.append(current)
        elif current is None:
            continue
        elif line.startswith("new file mode"):
            current.status = "A"
        elif line.startswith("deleted file mode"):
            current.status = "D"
        elif line.startswith("+") and not line.startswith("+++"):
            stripped = line[1:].rstrip()
            if stripped.strip() and len(current.added_lines) < MAX_LINES_PER_FILE:
                current.added_lines.append(stripped)

    return changes


def _commit_changes(repo_root: Path, sha: str, relpath: str) -> list[FileChange]:
    raw = _git(
        repo_root, "show", "--format=", "--no-renames", "-U0", sha, "--", relpath
    )
    return _parse_diff(raw)


def _has_added_code(changes: list[FileChange]) -> bool:
    return any(
        c.status != "D" and _is_code_file(c.path) and c.added_lines
        for c in changes
    )


def _commit_keywords(message: str) -> list[str]:
    """从提交信息中提取可用于匹配课程目录的关键词（长词优先）。

    例如 ``"消灭海盗 1"`` → ``["消灭海盗"]``；``"feat: 数字华容道2"`` → ``["数字华容道"]``。
    """
    clean = re.sub(r"^[a-zA-Z]+(\([^)]*\))?!?:\s*", "", message.strip())
    words = re.findall(r"[\u4e00-\u9fff]+|[A-Za-z]{2,}", clean)
    seen: set[str] = set()
    result: list[str] = []
    for word in sorted(words, key=len, reverse=True):
        if word not in seen:
            seen.add(word)
            result.append(word)
    return result


def _infer_lesson_relpath(repo_root: Path, ref: str) -> str | None:
    """当选中仓库根目录时，从最近有效提交推断真正的课程文件夹。

    优先用提交信息里的课程关键词匹配目录名（例如提交「消灭海盗 1」对应
    「23-25.消灭海盗」），避免一次提交中顺手修改的旧课目录因改动文件数并列
    而被误选；没有关键词命中时，再按新增文件数、新增代码行数评分。
    """
    for commit in _log_commits(repo_root, ".", ref):
        changes = _commit_changes(repo_root, commit.sha, ".")
        candidates = [
            c for c in changes
            if c.status != "D" and _is_code_file(c.path) and c.added_lines
        ]
        # 目录 -> [新增文件数, 新增代码行数, 首次出现顺序]
        stats: dict[str, list[int]] = {}
        for idx, change in enumerate(candidates):
            parent = PurePosixPath(change.path).parent.as_posix()
            if not parent or parent == ".":
                continue
            entry = stats.setdefault(parent, [0, 0, idx])
            if change.status == "A":
                entry[0] += 1
            entry[1] += len(change.added_lines)
        if not stats:
            continue

        for keyword in _commit_keywords(commit.message):
            matched = [
                directory for directory in stats
                if keyword in PurePosixPath(directory).name
            ]
            if matched:
                return max(
                    matched,
                    key=lambda d: (stats[d][0], stats[d][1], -stats[d][2]),
                )

        return max(
            stats.items(),
            key=lambda item: (item[1][0], item[1][1], -item[1][2]),
        )[0]
    return None


def _between_commits(
    repo_root: Path, previous: CommitInfo | None, last: CommitInfo, relpath: str
) -> list[FileChange]:
    if previous is None:
        return _commit_changes(repo_root, last.sha, relpath)
    raw = _git(
        repo_root,
        "diff",
        "--no-renames",
        "-U0",
        previous.sha,
        last.sha,
        "--",
        relpath,
    )
    return _parse_diff(raw)


def _build_diff_text(changes: list[FileChange]) -> tuple[str, int, bool]:
    blocks: list[str] = []
    total = 0
    truncated = False

    for change in changes:
        if change.status == "D" or not _is_code_file(change.path):
            continue
        if not change.added_lines:
            continue
        label = "新增文件" if change.status == "A" else "修改文件"
        blocks.append(f"[{label}] {change.path}")
        for line in change.added_lines:
            if total >= MAX_ADDED_LINES:
                truncated = True
                break
            blocks.append("+ " + line)
            total += 1
        if truncated:
            break

    return "\n".join(blocks), total, truncated


def extract_lesson_diff(
    folder: str | Path,
    branch: str | None = None,
    repo: str | Path | None = None,
) -> LessonDiff:
    """提取选中文件夹内最近两次有效提交的新增代码差异。

    - branch / repo 由班级绑定传入时，按指定分支的提交历史分析，且文件夹不要求
      存在于当前工作区（可能当前 checkout 在别的分支）。
    - 未绑定时保持原行为：按当前 checkout 的分支分析。
    """
    target = Path(folder).expanduser().resolve()
    if repo is not None:
        repo_root = _bound_root(repo)
        relpath = relative_path(repo_root, target)
        resolved_branch = (branch or "").strip()
        if not resolved_branch:
            resolved_branch = _git(repo_root, "branch", "--show-current").strip() or "detached HEAD"
    else:
        repo_root = find_repo_root(target)
        relpath = _relative_path(repo_root, target)
        resolved_branch = (branch or "").strip() or (
            _git(repo_root, "branch", "--show-current").strip() or "detached HEAD"
        )
    if resolved_branch == "detached HEAD":
        ref = "HEAD"
    else:
        ref = f"refs/heads/{resolved_branch}"

    # 分支切换后，前端可能还带着上一个分支推断出的课程目录。若该目录
    # 在当前分支的提交树里根本不存在，就退回仓库根重新推断，避免用旧
    # 目录做 path-limited 分析而读到切换前的内容。
    if repo is not None and relpath != "." and not _path_exists_in_ref(repo_root, ref, relpath):
        log.info(
            "旧课程目录不在当前分支，退回仓库根重新推断: repo=%s branch=%s old_path=%s",
            repo_root, resolved_branch, relpath,
        )
        relpath = "."

    # 班级刚绑定时文件夹通常是仓库根；此时从最近提交推断真正的课程目录，
    # 否则会把整条分支上其他课程的改动都算进本节课目标。
    if relpath == ".":
        inferred = _infer_lesson_relpath(repo_root, ref)
        if inferred:
            relpath = inferred
            log.info("从提交推断课程目录: repo=%s branch=%s path=%s", repo_root, resolved_branch, relpath)

    commits = _log_commits(repo_root, relpath, ref)
    if not commits and repo is not None and relpath != ".":
        # 旧目录在新分支里存在但没有任何提交（例如新分支换了课程目录），
        # 同样从仓库根按新分支重新推断。
        fallback = _infer_lesson_relpath(repo_root, ref)
        if fallback and fallback != relpath:
            log.info(
                "旧课程目录在当前分支无提交，改用推断目录: repo=%s branch=%s old=%s new=%s",
                repo_root, resolved_branch, relpath, fallback,
            )
            relpath = fallback
            commits = _log_commits(repo_root, relpath, ref)
    if not commits:
        raise GitLessonError(f"该文件夹在 Git 中没有提交记录: {target}")

    warnings: list[str] = []
    meaningful: list[CommitInfo] = []
    skipped: list[CommitInfo] = []
    for commit in commits:
        if len(meaningful) >= 2:
            skipped.append(commit)
            continue
        if _has_added_code(_commit_changes(repo_root, commit.sha, relpath)):
            meaningful.append(commit)
        else:
            skipped.append(commit)

    if len(meaningful) >= 2:
        last, previous = meaningful[0], meaningful[1]
    elif len(commits) >= 2:
        last, previous = commits[0], commits[1]
        meaningful = commits[:2]
        skipped = commits[2:]
        warnings.append("未找到两次含代码新增的提交，已回退到最近两次提交")
    else:
        last, previous = commits[0], None
        meaningful = commits[:1]
        skipped = []
        warnings.append("该文件夹只有一次提交，已按该提交的新增内容分析")

    changes = _between_commits(repo_root, previous, last, relpath)
    diff_text, added_count, truncated = _build_diff_text(changes)
    if truncated:
        warnings.append(f"新增代码较多，已截取前 {MAX_ADDED_LINES} 行")
    if not added_count:
        warnings.append("最近两次提交没有可分析的代码新增，请确认文件夹是否正确")

    log.info(
        "Git 课程差异: repo=%s branch=%s path=%s last=%s prev=%s added=%d",
        repo_root, resolved_branch, relpath, last.short_sha,
        previous.short_sha if previous else "-", added_count,
    )

    return LessonDiff(
        repo_root=str(repo_root),
        branch=resolved_branch,
        folder=str(target),
        relative_path=relpath,
        last_commit=last,
        previous_commit=previous,
        skipped_commits=skipped,
        files=changes,
        added_line_count=added_count,
        diff_text=diff_text,
        lesson_folder=relpath if relpath != "." else None,
        warnings=warnings,
    )
