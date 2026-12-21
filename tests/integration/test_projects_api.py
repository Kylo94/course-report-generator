"""项目扫描 API 集成测试。"""
from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.asyncio


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    )


class TestScanProject:
    async def test_scan_pygame_project(self, api_client, tmp_dir: Path) -> None:
        project = tmp_dir / "demo"
        project.mkdir()
        (project / "main.py").write_text(
            '''# Course: 飞翔的小鸟第一课
import pygame
import random

class Bird:
    def __init__(self):
        self.y = 200
''',
            encoding="utf-8",
        )
        (project / "config.py").write_text("WIDTH = 800\n", encoding="utf-8")

        resp = await api_client.post(
            "/api/projects/scan", json={"folder": str(project)}
        )
        assert resp.status_code == 200
        data = resp.json()

        assert data["entry_file"] == "main.py"
        assert data["project_type"] == "pygame"
        assert data["course_title"] == "飞翔的小鸟第一课"
        assert "pygame" in data["all_imports"]
        assert data["total_lines"] > 0
        assert len(data["py_files"]) == 2
        assert len(data["all_files"]) == 2

    async def test_scan_with_warnings(self, api_client, tmp_dir: Path) -> None:
        project = tmp_dir / "no_comment"
        project.mkdir()
        (project / "main.py").write_text("import os\n", encoding="utf-8")

        resp = await api_client.post(
            "/api/projects/scan", json={"folder": str(project)}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["course_title"] is None
        assert any("课程主题" in w for w in data["warnings"])

    async def test_scan_nonexistent_folder(self, api_client) -> None:
        resp = await api_client.post(
            "/api/projects/scan",
            json={"folder": "/nonexistent/path/12345"},
        )
        assert resp.status_code == 404

    async def test_scan_not_a_directory(
        self, api_client, tmp_dir: Path
    ) -> None:
        file_path = tmp_dir / "a_file.py"
        file_path.write_text("import os\n", encoding="utf-8")

        resp = await api_client.post(
            "/api/projects/scan", json={"folder": str(file_path)}
        )
        assert resp.status_code == 400

    async def test_scan_empty_folder(self, api_client, tmp_dir: Path) -> None:
        empty = tmp_dir / "empty"
        empty.mkdir()

        resp = await api_client.post(
            "/api/projects/scan", json={"folder": str(empty)}
        )
        assert resp.status_code == 400

    async def test_scan_no_python_files(
        self, api_client, tmp_dir: Path
    ) -> None:
        no_py = tmp_dir / "no_py"
        no_py.mkdir()
        (no_py / "readme.md").write_text("hi", encoding="utf-8")

        resp = await api_client.post(
            "/api/projects/scan", json={"folder": str(no_py)}
        )
        assert resp.status_code == 400

    async def test_scan_validates_request(self, api_client) -> None:
        # folder 为空
        resp = await api_client.post(
            "/api/projects/scan", json={"folder": ""}
        )
        assert resp.status_code == 422

    async def test_scan_turtle_project(self, api_client, tmp_dir: Path) -> None:
        project = tmp_dir / "turtle_demo"
        project.mkdir()
        (project / "main.py").write_text(
            "# 课程：绘制五角星\nimport turtle\n",
            encoding="utf-8",
        )
        resp = await api_client.post(
            "/api/projects/scan", json={"folder": str(project)}
        )
        data = resp.json()
        assert data["project_type"] == "turtle"
        assert data["course_title"] == "绘制五角星"

    async def test_py_file_structure(self, api_client, tmp_dir: Path) -> None:
        project = tmp_dir / "structured"
        project.mkdir()
        (project / "main.py").write_text(
            '''# Course: 测试
import os
from typing import List

def foo():
    pass

class Bar:
    pass

@staticmethod
def baz():
    pass
''',
            encoding="utf-8",
        )
        resp = await api_client.post(
            "/api/projects/scan", json={"folder": str(project)}
        )
        data = resp.json()
        entry = next(f for f in data["py_files"] if f["path"] == "main.py")
        assert entry["course_title"] == "测试"
        assert "os" in entry["imports"]
        assert {"module": "typing", "name": "List"} in entry["from_imports"]
        assert "foo" in entry["function_names"]
        assert "Bar" in entry["class_names"]
        assert "staticmethod" in entry["decorators"]

class TestScanCppProject:
    async def test_scan_cpp_project(self, api_client, tmp_dir: Path) -> None:
        project = tmp_dir / "cpp_demo"
        project.mkdir()
        (project / "main.cpp").write_text(
            """/*
 * 课程 01 基本语法
 * 作业
 * 输入两个数，输出长方形周长
 */
#include <iostream>
int main() {
    int a = 0, b = 10;
    std::cin >> a >> b;
    std::cout << (a + b) * 2 << std::endl;
    return 0;
}
""",
            encoding="utf-8",
        )
        (project / "utils.cpp").write_text(
            "int add(int a, int b) { return a + b; }\n",
            encoding="utf-8",
        )
        # 编译产物不应被当成代码文件
        (project / "main").write_bytes(b"\x7fELF")

        resp = await api_client.post(
            "/api/projects/scan", json={"folder": str(project)}
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()

        assert data["language"] == "cpp"
        assert data["entry_file"] == "main.cpp"
        assert data["project_type"] == "cpp"
        assert data["course_title"] == "01 基本语法"
        assert "iostream" in data["all_imports"]
        assert len(data["py_files"]) == 2
        entry = next(f for f in data["py_files"] if f["path"] == "main.cpp")
        assert entry["language"] == "cpp"
        assert entry["has_main_function"] is True
        assert "main" in entry["function_names"]


class TestScanScreenshots:
    """截图扫描：真实工作目录优先，兼容 git 快照回退。"""

    async def test_empty_folder(self, api_client) -> None:
        resp = await api_client.post(
            "/api/projects/scan-screenshots", json={"folder": ""}
        )
        assert resp.status_code == 200
        assert resp.json() == {
            "run_screenshots": [], "code_screenshots": [],
            "homework_screenshots": [], "other_screenshots": [],
        }

    async def test_scan_real_folder_classifies(
        self, api_client, tmp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """非 git 场景：按文件名正确分类。"""
        monkeypatch.setattr(
            "backend.api.projects.get_settings",
            lambda: SimpleNamespace(
                report=SimpleNamespace(screenshot_dir=str(tmp_dir / "shots"))
            ),
        )
        lesson = tmp_dir / "05 数值交换"
        shot = lesson / "截图"
        shot.mkdir(parents=True)
        (shot / "run.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (shot / "代码.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (shot / "作业.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (shot / "misc.png").write_bytes(b"\x89PNG\r\n\x1a\n")

        resp = await api_client.post(
            "/api/projects/scan-screenshots", json={"folder": str(lesson)}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["run_screenshots"]) == 1
        assert len(data["code_screenshots"]) == 1
        assert len(data["homework_screenshots"]) == 1
        assert len(data["other_screenshots"]) == 1

    async def test_git_bound_class_reads_real_workdir_when_pngs_gitignored(
        self, api_client, tmp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """回归：班级绑定 git、截图被 .gitignore 忽略（如 C++ 仓库），
        即使传 class_id + 真实课程目录，也必须从工作目录扫描到截图。
        旧实现把目录解析为 git 快照（只含已提交文件），导致始终扫描不到。"""
        from backend.services import git_binding

        monkeypatch.setattr(
            "backend.api.projects.get_settings",
            lambda: SimpleNamespace(
                report=SimpleNamespace(screenshot_dir=str(tmp_dir / "shots"))
            ),
        )
        monkeypatch.setattr(git_binding, "get_data_root", lambda: tmp_dir / "data")

        repo = tmp_dir / "CPlus"
        repo.mkdir()
        _git(repo, "init", "-q")
        _git(repo, "branch", "-M", "master")
        _git(repo, "config", "user.email", "test@example.com")
        _git(repo, "config", "user.name", "Tester")
        # C++ 仓库：只提交源码，所有图片被忽略
        (repo / ".gitignore").write_text("*\n!*/\n!*.cpp\n", encoding="utf-8")
        lesson = repo / "05 数值交换"
        lesson.mkdir()
        (lesson / "main.cpp").write_text("int main(){return 0;}\n", encoding="utf-8")
        shot = lesson / "截图"
        shot.mkdir()
        (shot / "run.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (shot / "code.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "lesson05")
        _git(repo, "checkout", "-qb", "周六8点")

        # 确认快照里确实没有截图（复现前提）
        snap = git_binding.snapshot_folder(repo, "周六8点", lesson)
        assert not (Path(snap.folder) / "截图").exists()

        klass_resp = await api_client.post(
            "/api/classes",
            json={"name": "周六8点", "repo_path": str(repo), "branch": "周六8点"},
        )
        assert klass_resp.status_code == 201
        class_id = klass_resp.json()["id"]

        # 关键断言：带 class_id + 真实目录，仍能扫描到工作目录里的截图
        resp = await api_client.post(
            "/api/projects/scan-screenshots",
            json={"folder": str(lesson), "class_id": class_id},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["run_screenshots"]) == 1, data
        assert len(data["code_screenshots"]) == 1, data
