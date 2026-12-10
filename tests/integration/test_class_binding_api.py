"""班级仓库/分支绑定的 API 集成测试。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.asyncio


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    )


@pytest.fixture
def bound_repo(tmp_dir: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    repo = tmp_dir / "WaliCode" / "cpp项目"
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "branch", "-M", "master")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Tester")

    folder = repo / "lesson"
    folder.mkdir()
    (folder / "main.py").write_text("# Course: A课\nprint('a')\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "基础")

    _git(repo, "checkout", "-qb", "周六8点")
    (folder / "main.py").write_text(
        "# Course: B课\ndef jump():\n    print('b')\n", encoding="utf-8"
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "B班新课")

    _git(repo, "checkout", "-q", "master")

    from backend.services import git_binding

    monkeypatch.setattr(git_binding, "get_data_root", lambda: tmp_dir / "data")
    return repo, folder


class TestBindingCRUD:
    async def test_create_update_clear_binding(self, api_client, bound_repo) -> None:
        repo, _ = bound_repo
        resp = await api_client.post(
            "/api/classes",
            json={"name": "周六八点班", "repo_path": str(repo), "branch": "周六8点"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["repo_path"] == str(repo)
        assert data["branch"] == "周六8点"

        class_id = data["id"]
        resp = await api_client.patch(
            f"/api/classes/{class_id}", json={"branch": "master"}
        )
        assert resp.status_code == 200
        assert resp.json()["branch"] == "master"
        assert resp.json()["repo_path"] == str(repo)

        resp = await api_client.patch(
            f"/api/classes/{class_id}", json={"repo_path": None, "branch": None}
        )
        assert resp.status_code == 200
        assert resp.json()["repo_path"] is None
        assert resp.json()["branch"] is None

    async def test_half_binding_is_rejected(self, api_client, bound_repo) -> None:
        repo, _ = bound_repo
        resp = await api_client.post(
            "/api/classes", json={"name": "错误班", "repo_path": str(repo)}
        )
        assert resp.status_code == 422


class TestScanUsesBinding:
    async def test_scan_reads_bound_branch(self, api_client, bound_repo) -> None:
        repo, folder = bound_repo
        created = await api_client.post(
            "/api/classes",
            json={"name": "B班", "repo_path": str(repo), "branch": "周六8点"},
        )
        class_id = created.json()["id"]

        resp = await api_client.post(
            "/api/projects/scan",
            json={"folder": str(folder), "class_id": class_id},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["course_title"] == "B课"
        # 响应里的 folder 保留用户原始路径，而不是内部快照路径
        assert data["folder"] == str(folder.resolve())

    async def test_scan_rejects_foreign_folder(self, api_client, bound_repo, tmp_dir) -> None:
        repo, _ = bound_repo
        created = await api_client.post(
            "/api/classes",
            json={"name": "B班", "repo_path": str(repo), "branch": "周六8点"},
        )
        class_id = created.json()["id"]
        other = tmp_dir / "other"
        other.mkdir()

        resp = await api_client.post(
            "/api/projects/scan", json={"folder": str(other), "class_id": class_id}
        )
        assert resp.status_code == 400
        assert "不在绑定仓库内" in resp.json()["detail"]


class TestWorkspaceSwitchAPI:
    async def test_status_and_switch(self, api_client, bound_repo) -> None:
        repo, folder = bound_repo
        status = await api_client.get("/api/classes/workspace", params={"path": str(repo)})
        assert status.status_code == 200
        assert status.json()["current_branch"] == "master"

        resp = await api_client.post(
            "/api/classes/workspace/switch",
            json={"repo_path": str(repo), "branch": "周六8点"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["switched"] is True
        assert data["previous_branch"] == "master"
        assert data["current_branch"] == "周六8点"
        assert "jump" in (folder / "main.py").read_text(encoding="utf-8")

        # 再次切换同一分支是幂等的
        again = await api_client.post(
            "/api/classes/workspace/switch",
            json={"repo_path": str(repo), "branch": "周六8点"},
        )
        assert again.json()["switched"] is False

    async def test_dirty_repo_is_rejected(self, api_client, bound_repo) -> None:
        repo, folder = bound_repo
        (folder / "main.py").write_text("未提交\n", encoding="utf-8")
        resp = await api_client.post(
            "/api/classes/workspace/switch",
            json={"repo_path": str(repo), "branch": "周六8点"},
        )
        assert resp.status_code == 400
        assert "未提交" in resp.json()["detail"]

    async def test_unknown_branch_is_rejected(self, api_client, bound_repo) -> None:
        repo, _ = bound_repo
        resp = await api_client.post(
            "/api/classes/workspace/switch",
            json={"repo_path": str(repo), "branch": "不存在"},
        )
        assert resp.status_code == 400
        assert "不存在分支" in resp.json()["detail"]


class TestObjectivesUsesBinding:
    async def test_objectives_follow_bound_branch(
        self, api_client, bound_repo, monkeypatch
    ) -> None:
        from backend.api import projects as projects_api

        async def fake_generate(diff, provider=None):
            return {
                "course_title": "B课",
                "objectives": ["学会跳跃"],
                "comment_block": "# Course: B课\n# 目标：\n# 1. 学会跳跃",
            }

        monkeypatch.setattr(projects_api, "generate_course_objectives", fake_generate)
        repo, folder = bound_repo
        created = await api_client.post(
            "/api/classes",
            json={"name": "B班", "repo_path": str(repo), "branch": "周六8点"},
        )
        class_id = created.json()["id"]

        resp = await api_client.post(
            "/api/projects/git-objectives",
            json={"folder": str(folder), "class_id": class_id},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["branch"] == "周六8点"
        assert data["objectives"] == ["学会跳跃"]
