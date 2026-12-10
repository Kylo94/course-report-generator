"""课程目标预览 API 集成测试。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from backend.api import projects as projects_api


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    )


@pytest.fixture
def course_repo(tmp_dir: Path) -> Path:
    repo = tmp_dir / "course"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Tester")

    folder = repo / "lesson"
    folder.mkdir()
    (folder / "main.py").write_text("print('old')\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "第一课")

    (folder / "main.py").write_text(
        "def move():\n    print('left')\n", encoding="utf-8"
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "第二课")
    return folder


class TestGitObjectivesAPI:
    async def test_preview_returns_objectives_and_source(
        self, api_client, course_repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        async def fake_generate(diff, provider=None):
            return {
                "course_title": "第二课",
                "objectives": ["用按键控制角色移动"],
                "comment_block": "# Course: 第二课\n# 目标：\n# 1. 用按键控制角色移动",
            }

        monkeypatch.setattr(projects_api, "generate_course_objectives", fake_generate)

        resp = await api_client.post(
            "/api/projects/git-objectives", json={"folder": str(course_repo)}
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["course_title"] == "第二课"
        assert data["objectives"] == ["用按键控制角色移动"]
        assert data["last_commit"]["message"] == "第二课"
        assert data["previous_commit"]["message"] == "第一课"
        assert data["added_line_count"] > 0
        assert data["changed_files"][0]["status"] in ("A", "M")
        assert Path(data["lesson_folder"]).resolve() == course_repo.resolve()
        assert data["lesson_folder_exists"] is True

    async def test_non_git_folder_returns_400(self, api_client, tmp_dir: Path) -> None:
        folder = tmp_dir / "plain"
        folder.mkdir()

        resp = await api_client.post(
            "/api/projects/git-objectives", json={"folder": str(folder)}
        )

        assert resp.status_code == 400
        assert "Git 仓库" in resp.json()["detail"]
