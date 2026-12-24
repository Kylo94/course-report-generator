"""Git 课程差异提取单元测试。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from backend.services.git_lesson import GitLessonError, extract_lesson_diff


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Tester")


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class TestExtractLessonDiff:
    def test_extracts_last_two_commits_with_code_additions(self, tmp_path: Path) -> None:
        repo = tmp_path / "course"
        _init_repo(repo)
        folder = repo / "课程" / "01 第一课"
        _write(folder / "main.py", "# Course: 第一课\nprint('hello')\n")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "第一课")

        # 夹杂两次只在该文件夹内做清理的提交，不应被当成"上一次提交"
        _write(folder / ".DS_Store", "junk")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "chore: 清理缓存")
        _git(repo, "rm", "-q", "课程/01 第一课/.DS_Store")
        _git(repo, "commit", "-qm", "chore: 删除缓存")

        _write(folder / "main.py", (
            "# Course: 第二课\n"
            "def move_player():\n"
            "    print('move')\n"
        ))
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "第二课")

        diff = extract_lesson_diff(folder)

        assert diff.last_commit.message == "第二课"
        assert diff.previous_commit is not None
        assert diff.previous_commit.message == "第一课"
        assert any("chore" in c.message for c in diff.skipped_commits)
        assert diff.added_line_count > 0
        assert "def move_player():" in diff.diff_text
        assert "print('hello')" not in diff.diff_text

    def test_infers_lesson_folder_when_repo_root_selected(self, tmp_path: Path) -> None:
        repo = tmp_path / "course"
        _init_repo(repo)
        folder = repo / "课程" / "01 第一课"
        _write(folder / "main.py", "print('base')\n")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "基础课")

        _write(folder / "main.py", "def move():\n    print('new')\n")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "第二课")

        diff = extract_lesson_diff(repo)

        assert diff.relative_path == "课程/01 第一课"
        assert diff.lesson_folder == "课程/01 第一课"
        assert diff.last_commit.message == "第二课"
        assert "def move():" in diff.diff_text

    def test_stale_folder_from_other_branch_falls_back_to_inference(self, tmp_path: Path) -> None:
        """切换分支后仍传旧分支的课程目录时，自动按新分支重新推断。"""
        repo = tmp_path / "course"
        _init_repo(repo)
        old_folder = repo / "课程" / "01 旧课"
        _write(old_folder / "main.py", "print('old')\n")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "旧课")

        _git(repo, "checkout", "-qb", "分支B")
        _git(repo, "rm", "-qr", "课程/01 旧课")
        new_folder = repo / "课程" / "02 新课"
        _write(new_folder / "main.py", "def jump():\n    print('new')\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", "新课")

        # 前端还带着旧分支推断出的目录，但绑定已是新分支
        diff = extract_lesson_diff(old_folder, branch="分支B", repo=repo)

        assert diff.branch == "分支B"
        assert diff.relative_path == "课程/02 新课"
        assert diff.last_commit.message == "新课"
        assert "def jump():" in diff.diff_text

    def test_ignores_deletions_and_binary_files(self, tmp_path: Path) -> None:
        repo = tmp_path / "course"
        _init_repo(repo)
        folder = repo / "lesson"
        _write(folder / "main.py", "print('old')\n")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "初始提交")

        (folder / "run.png").write_bytes(b"fake image")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "截图更新")
        _git(repo, "rm", "-q", "lesson/main.py")
        _git(repo, "commit", "-qm", "删除旧版")

        diff = extract_lesson_diff(folder)

        assert diff.added_line_count == 0
        assert "没有可分析的代码新增" in "".join(diff.warnings)

    def test_non_git_folder_raises(self, tmp_path: Path) -> None:
        folder = tmp_path / "plain"
        folder.mkdir()
        with pytest.raises(GitLessonError, match="不在 Git 仓库"):
            extract_lesson_diff(folder)

    def test_missing_folder_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            extract_lesson_diff(tmp_path / "not-exist")

    def test_commit_message_matches_lesson_folder_over_tied_file_counts(self, tmp_path: Path) -> None:
        """提交信息里的课程名优先于改动文件数并列的旧课目录。

        复现真实场景：一次「消灭海盗 1」提交同时修改了「数字华容道」的 3 个文件
        并新增了「消灭海盗」的 3 个文件，旧逻辑按文件数并列取先出现的目录，
        会误识别成数字华容道。
        """
        repo = tmp_path / "course"
        _init_repo(repo)
        old = repo / "常规课" / "21-22.数字华容道"
        new = repo / "常规课" / "23-25.消灭海盗"
        for name in ("app.py", "piece.py", "tools.py"):
            _write(old / name, "print('base')\n")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "数字华容道 1")

        # 旧课目录顺手修改 3 个文件，新课目录新增 3 个文件（并列 3:3）
        for name in ("app.py", "piece.py", "tools.py"):
            _write(old / name, "print('base')\nprint('tuned')\n")
        for name in ("app.py", "gun.py", "pirate.py"):
            _write(new / name, "title('消灭海盗')\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", "消灭海盗 1")

        diff = extract_lesson_diff(repo)

        assert diff.relative_path == "常规课/23-25.消灭海盗"
        assert diff.last_commit.message == "消灭海盗 1"
        assert "title('消灭海盗')" in diff.diff_text
