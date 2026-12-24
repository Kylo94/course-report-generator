"""班级仓库绑定：发现、分支快照、路径校验单元测试。"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

import pytest

from backend.services import git_binding
from backend.services.git_binding import (
    GitBindingError,
    current_branch,
    discover_repos,
    list_branches,
    snapshot_folder,
    switch_branch,
    workspace_status,
)
from backend.services.git_lesson import extract_lesson_diff


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    )


@pytest.fixture
def course_repo(tmp_dir: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    repo = tmp_dir / "WaliCode" / "python课程"
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "branch", "-M", "master")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Tester")

    folder = repo / "常规课" / "lesson"
    folder.mkdir(parents=True)
    (folder / "main.py").write_text("# Course: 基础课\nprint('base')\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "基础课")

    _git(repo, "checkout", "-qb", "A班")
    (folder / "main.py").write_text(
        "# Course: A课\ndef move_a():\n    print('a')\n", encoding="utf-8"
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "A班第二课")

    _git(repo, "checkout", "-q", "master")
    _git(repo, "checkout", "-qb", "B班")
    (folder / "main.py").write_text(
        "# Course: B课\ndef jump():\n    print('b')\n", encoding="utf-8"
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "B班第二课")

    # 只存在于 B 班的目录，用于验证"当前工作区没有该文件夹也能按分支读"
    only_b = repo / "常规课" / "only-b"
    only_b.mkdir()
    (only_b / "main.py").write_text("# Course: 仅B班\nprint('only b')\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "B班专属目录")

    # 工作区停在 A 班，模拟用户正在 PyCharm 里用另一条分支
    _git(repo, "checkout", "-q", "A班")
    monkeypatch.setattr(git_binding, "get_data_root", lambda: tmp_dir / "data")
    return repo, folder


class TestRepoDiscovery:
    def test_discovers_repo_with_branches(self, course_repo, tmp_dir: Path) -> None:
        repos = discover_repos(roots=[str(tmp_dir / "WaliCode")])
        assert len(repos) == 1
        assert repos[0].name == "python课程"
        assert repos[0].branches == ["A班", "B班", "master"]
        assert repos[0].current_branch == "A班"

    def test_list_branches(self, course_repo) -> None:
        repo, _ = course_repo
        assert "A班" in list_branches(repo)
        assert "B班" in list_branches(repo)

    def test_env_root_override(
        self, course_repo, tmp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """容器里 HOME=/root，靠 CRG_COURSE_REPO_ROOTS 覆盖挂载路径。"""
        monkeypatch.setenv("CRG_COURSE_REPO_ROOTS", str(tmp_dir / "WaliCode"))
        repos = discover_repos()
        expected = str((tmp_dir / "WaliCode" / "python课程").resolve())
        assert any(r.path == expected for r in repos)


class TestBranchSnapshot:
    def test_reads_bound_branch_without_checkout(self, course_repo) -> None:
        repo, folder = course_repo
        result = snapshot_folder(repo, "B班", folder)

        assert result.is_snapshot is True
        assert result.branch == "B班"
        assert result.original_folder == str(folder.resolve())
        assert "B课" in (Path(result.folder) / "main.py").read_text(encoding="utf-8")
        # 用户工作区仍停在 A 班，没有被切换
        assert "A课" in (folder / "main.py").read_text(encoding="utf-8")
        current = subprocess.run(
            ["git", "-C", str(repo), "branch", "--show-current"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        assert current == "A班"

    def test_snapshot_is_cached(self, course_repo) -> None:
        repo, folder = course_repo
        first = snapshot_folder(repo, "B班", folder)
        second = snapshot_folder(repo, "B班", folder)
        assert first.folder == second.folder

    def test_reads_folder_absent_from_current_branch(self, course_repo) -> None:
        repo, _ = course_repo
        absent = repo / "常规课" / "only-b"
        assert not absent.exists()  # 当前 checkout 是 A 班
        result = snapshot_folder(repo, "B班", absent)
        assert "仅B班" in (Path(result.folder) / "main.py").read_text(encoding="utf-8")

    def test_folder_outside_repo_is_rejected(self, course_repo, tmp_dir: Path) -> None:
        repo, _ = course_repo
        with pytest.raises(GitBindingError, match="不在绑定仓库内"):
            snapshot_folder(repo, "B班", tmp_dir / "elsewhere")

    def test_unknown_branch_is_rejected(self, course_repo) -> None:
        repo, folder = course_repo
        with pytest.raises(GitBindingError, match="不存在分支"):
            snapshot_folder(repo, "不存在的分支", folder)


class TestWorkspaceSwitch:
    def test_status_reports_current_branch(self, course_repo) -> None:
        repo, _ = course_repo
        status = workspace_status(repo)
        assert status.current_branch == "A班"
        assert status.dirty is False
        assert status.changed_files == []

    def test_switch_changes_working_tree(self, course_repo) -> None:
        repo, folder = course_repo
        after = switch_branch(repo, "B班")
        assert after.current_branch == "B班"
        assert current_branch(repo) == "B班"
        assert "B课" in (folder / "main.py").read_text(encoding="utf-8")
        # 报告读取仍走绑定分支快照，不受 checkout 影响
        snapshot = snapshot_folder(repo, "A班", folder)
        assert "A课" in (Path(snapshot.folder) / "main.py").read_text(encoding="utf-8")

    def test_switch_skips_post_checkout_hook(self, course_repo) -> None:
        """用户仓库的 post-checkout 钩子（如 uv sync）不应在服务端执行。"""
        repo, _ = course_repo
        marker = repo / ".git" / "hook-ran"
        hook = repo / ".git" / "hooks" / "post-checkout"
        hook.write_text(
            f"#!/bin/sh\nprintf ran > '{marker}'\n", encoding="utf-8"
        )
        hook.chmod(0o755)

        after = switch_branch(repo, "B班")

        assert after.current_branch == "B班"
        assert not marker.exists()

    def test_dirty_workspace_blocks_switch(self, course_repo) -> None:
        repo, folder = course_repo
        (folder / "main.py").write_text("未提交的改动\n", encoding="utf-8")
        with pytest.raises(GitBindingError, match="未提交"):
            switch_branch(repo, "B班")
        assert current_branch(repo) == "A班"
        assert "未提交的改动" in (folder / "main.py").read_text(encoding="utf-8")

    def test_unknown_branch_and_noop(self, course_repo) -> None:
        repo, _ = course_repo
        with pytest.raises(GitBindingError, match="不存在分支"):
            switch_branch(repo, "不存在的分支")
        assert switch_branch(repo, "A班").current_branch == "A班"


class TestDiffWithBoundBranch:
    def test_diff_follows_bound_branch(self, course_repo) -> None:
        repo, folder = course_repo
        diff = extract_lesson_diff(folder, branch="B班", repo=repo)
        assert diff.branch == "B班"
        assert diff.last_commit.message == "B班第二课"
        assert "jump" in diff.diff_text


class TestDefaultRoots:
    def test_no_hardcoded_local_absolute_path(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """无环境变量时默认根来自配置常量，不含硬编码的本机绝对路径。"""
        monkeypatch.delenv("CRG_COURSE_REPO_ROOTS", raising=False)
        roots = git_binding._default_roots()
        assert roots
        assert all("/Users/kylo" not in r for r in roots)

    def test_env_override_wins(self, monkeypatch: pytest.MonkeyPatch, tmp_dir: Path) -> None:
        """CRG_COURSE_REPO_ROOTS 注入的容器路径作为默认根。"""
        monkeypatch.setenv("CRG_COURSE_REPO_ROOTS", "/workspace/courses")
        roots = git_binding._default_roots()
        assert roots == ["/workspace/courses"]


class TestSnapshotPruning:
    def test_prunes_old_snapshots_keeping_recent(self, tmp_path: Path) -> None:
        """只保留最近若干快照，且跳过 1 小时内新建的快照。"""
        now = time.time()
        for i in range(5):
            d = tmp_path / f"snap{i}"
            d.mkdir()
            (d / ".crg-source.json").write_text("{}", encoding="utf-8")
            os.utime(d, (now - (10 + i) * 3600, now - (10 + i) * 3600))
        fresh = tmp_path / "fresh"
        fresh.mkdir()
        (fresh / ".crg-source.json").write_text("{}", encoding="utf-8")

        removed = git_binding._prune_snapshots(tmp_path, keep=2)

        assert removed == 3
        assert (tmp_path / "snap0").exists()
        assert (tmp_path / "snap1").exists()
        assert not (tmp_path / "snap2").exists()
        assert fresh.exists()
