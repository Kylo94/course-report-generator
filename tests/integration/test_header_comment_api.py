"""知识点注释写入代码头部 API 集成测试。"""
from __future__ import annotations

import subprocess
from pathlib import Path

from backend.api import projects as projects_api


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def _make_repo(
    repo: Path, *, commit: bool = True, configure_identity: bool = True
) -> Path:
    """建一个带 lesson/main.py 的临时仓库，返回代码文件路径。"""
    folder = repo / "lesson"
    folder.mkdir(parents=True)
    src = folder / "main.py"
    src.write_text("import pgzero\nact()\n", encoding="utf-8")
    _git(repo, "init", "-q")
    if configure_identity:
        _git(repo, "config", "user.email", "test@example.com")
        _git(repo, "config", "user.name", "Tester")
    if commit:
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "初始提交")
    return src


class TestWriteHeaderCommentAPI:
    async def test_write_replaces_old_comment(self, api_client, tmp_dir: Path) -> None:
        folder = tmp_dir / "lesson"
        folder.mkdir()
        src = folder / "main.py"
        src.write_text(
            "# Course: 旧课\n# 目标：\n# 1. 旧目标\nimport pgzero\nact()\n",
            encoding="utf-8",
        )

        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={
                "folder": str(folder),
                "comment": "# Course: 新课\n# 目标：\n# 1. 用方向键移动\n",
            },
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["file"] == "main.py"
        assert data["language"] == "python"
        assert "旧课" in data["previous_comment"]
        new = src.read_text(encoding="utf-8")
        assert new.startswith("# Course: 新课")
        assert "旧目标" not in new
        assert "import pgzero" in new

    async def test_missing_folder_returns_400(self, api_client, tmp_dir: Path) -> None:
        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={"folder": str(tmp_dir / "nope"), "comment": "# Course: 新\n"},
        )
        assert resp.status_code == 400

    async def test_empty_comment_returns_400(self, api_client, tmp_dir: Path) -> None:
        folder = tmp_dir / "lesson"
        folder.mkdir()
        (folder / "main.py").write_text("import pgzero\n", encoding="utf-8")

        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={"folder": str(folder), "comment": "#\n"},
        )
        assert resp.status_code == 400

    async def test_class_branch_mismatch_warning(
        self, api_client, db_session, tmp_dir: Path, monkeypatch
    ) -> None:
        """班级绑定分支与当前检出不同时给出提示。"""
        from backend.models import Class

        folder = tmp_dir / "lesson"
        folder.mkdir()
        (folder / "main.py").write_text("import pgzero\n", encoding="utf-8")
        repo = tmp_dir / "repo"
        repo.mkdir()

        klass = Class(
            name="测试班",
            repo_path=str(repo),
            branch="周日8点",
            sort_order=0,
        )
        db_session.add(klass)
        await db_session.commit()
        await db_session.refresh(klass)

        # 让仓库校验通过，并让当前分支与绑定分支不同
        monkeypatch.setattr(projects_api, "repo_root", lambda p: p, raising=False)
        monkeypatch.setattr(
            projects_api, "current_branch", lambda root: "周六8点", raising=False
        )

        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={
                "folder": str(folder),
                "comment": "# Course: 新\n",
                "class_id": klass.id,
            },
        )
        assert resp.status_code == 200
        assert "周日8点" in resp.json()["warning"]
        assert "周六8点" in resp.json()["warning"]


class TestWriteThenAutoCommit:
    async def test_auto_commit_amends_without_new_commit(
        self, api_client, tmp_dir: Path
    ) -> None:
        repo = tmp_dir / "repo"
        src = _make_repo(repo)
        before_sha = _git(repo, "rev-parse", "HEAD")

        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={
                "folder": str(src.parent),
                "comment": "# Course: 新课\n# 目标：\n# 1. 移动角色\n",
                "auto_commit": True,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["commit"] is not None
        assert data["commit"]["previous_sha"] == before_sha
        assert data["commit"]["new_sha"] != before_sha
        assert data["commit"]["message"] == "初始提交"
        assert data["commit"]["needs_force_push"] is False
        assert len(_git(repo, "log", "--oneline").splitlines()) == 1
        assert "# Course: 新课" in src.read_text(encoding="utf-8")
        assert "act()" in src.read_text(encoding="utf-8")

    async def test_amend_only_includes_target_file(
        self, api_client, tmp_dir: Path
    ) -> None:
        """暂存区里别的文件不会被顺带 amend 进去。"""
        repo = tmp_dir / "repo"
        src = _make_repo(repo)
        other = src.parent / "other.py"
        other.write_text("x = 1\n", encoding="utf-8")
        _git(repo, "add", "lesson/other.py")

        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={
                "folder": str(src.parent),
                "comment": "# Course: 新课\n",
                "auto_commit": True,
            },
        )
        assert resp.status_code == 200
        assert resp.json()["commit"] is not None
        committed = _git(repo, "show", "--pretty=", "--name-only", "HEAD")
        assert "main.py" in committed
        assert "other.py" not in committed
        assert "other.py" in _git(repo, "status", "--porcelain")
        assert len(_git(repo, "log", "--oneline").splitlines()) == 1

    async def test_no_commit_history_warns_but_keeps_write(
        self, api_client, tmp_dir: Path
    ) -> None:
        repo = tmp_dir / "repo"
        src = _make_repo(repo, commit=False)

        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={
                "folder": str(src.parent),
                "comment": "# Course: 新课\n",
                "auto_commit": True,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["commit"] is None
        assert "还没有提交记录" in data["warning"]
        assert "# Course: 新课" in src.read_text(encoding="utf-8")

    async def test_auto_commit_on_bound_branch(
        self, api_client, db_session, tmp_dir: Path
    ) -> None:
        """班级绑定场景下，amend 落在绑定分支而不是别的分支。"""
        from backend.models import Class

        repo = tmp_dir / "repo"
        src = _make_repo(repo)
        _git(repo, "checkout", "-qb", "周六8点")

        klass = Class(
            name="B班", repo_path=str(repo), branch="周六8点", sort_order=0
        )
        db_session.add(klass)
        await db_session.commit()
        await db_session.refresh(klass)

        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={
                "folder": str(src.parent),
                "comment": "# Course: 新课\n",
                "class_id": klass.id,
                "auto_commit": True,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["commit"] is not None
        assert data["commit"]["branch"] == "周六8点"
        assert _git(repo, "branch", "--show-current") == "周六8点"
        assert len(_git(repo, "log", "--oneline").splitlines()) == 1

    async def test_amend_without_git_identity_configured(
        self, api_client, tmp_dir: Path, monkeypatch
    ) -> None:
        """容器里没有 user.name/user.email 时仍能 amend，并沿用原提交身份。"""
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
        monkeypatch.setenv("GIT_CONFIG_SYSTEM", "/dev/null")
        repo = tmp_dir / "repo"
        src = _make_repo(repo, commit=False, configure_identity=False)
        _git(repo, "add", "lesson/main.py")
        # 只在建初始提交时临时指定身份，仓库与全局都不留配置
        subprocess.run(
            [
                "git", "-C", str(repo),
                "-c", "user.email=original@example.com",
                "-c", "user.name=Original Author",
                "commit", "-qm", "初始提交",
            ],
            check=True,
            capture_output=True,
        )
        assert "初始提交" in _git(repo, "log", "-1", "--format=%s")

        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={
                "folder": str(src.parent),
                "comment": "# Course: 新课\n",
                "auto_commit": True,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["commit"] is not None, data
        assert len(_git(repo, "log", "--oneline").splitlines()) == 1
        assert "Original Author" in _git(repo, "log", "-1", "--format=%an <%ae>")

    async def test_amend_after_push_warns_force_push(
        self, api_client, tmp_dir: Path
    ) -> None:
        """已推送到远端的提交被 amend 后，提示需要 force-with-lease。"""
        repo = tmp_dir / "repo"
        src = _make_repo(repo)
        bare = tmp_dir / "remote.git"
        subprocess.run(
            ["git", "init", "--bare", "-q", str(bare)], check=True, capture_output=True
        )
        _git(repo, "remote", "add", "origin", str(bare))
        _git(repo, "push", "-q", "-u", "origin", "HEAD")

        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={
                "folder": str(src.parent),
                "comment": "# Course: 新课\n",
                "auto_commit": True,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["commit"] is not None
        assert data["commit"]["needs_force_push"] is True
        assert "force-with-lease" in data["commit"]["warning"]
        assert len(_git(repo, "log", "--oneline").splitlines()) == 1

    async def test_non_git_folder_warns_but_keeps_write(
        self, api_client, tmp_dir: Path
    ) -> None:
        folder = tmp_dir / "lesson"
        folder.mkdir()
        src = folder / "main.py"
        src.write_text("import pgzero\n", encoding="utf-8")

        resp = await api_client.post(
            "/api/projects/write-header-comment",
            json={
                "folder": str(folder),
                "comment": "# Course: 新课\n",
                "auto_commit": True,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["commit"] is None
        assert "自动提交失败" in data["warning"]
        assert "# Course: 新课" in src.read_text(encoding="utf-8")
