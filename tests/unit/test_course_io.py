"""单元测试：课程库导入导出（单课程 + 批量，覆盖同名，图片打包）。"""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from backend.services import course_io
from backend.services import course_library as svc

pytestmark = pytest.mark.asyncio


class TestCourseExport:
    async def test_export_single_course(self, db_session, monkeypatch, tmp_path):
        monkeypatch.setattr(course_io, "_asset_dir", lambda: tmp_path / "assets")
        st = await svc.create_stage(db_session, "单片机", "Level 1")
        ch = await svc.create_chapter(db_session, st.id, "第一章")
        await svc.create_lesson(
            db_session, chapter_id=ch.id, name="第1课 点灯",
            knowledge_points=["GPIO", "延时"],
        )
        data = await course_io.export_course(db_session, "单片机")
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            manifest = json.loads(zf.read("manifest.json"))
        assert manifest["format"] == "course-library-export"
        assert len(manifest["course_types"]) == 1
        assert manifest["course_types"][0]["name"] == "单片机"
        lesson = manifest["course_types"][0]["stages"][0]["chapters"][0]["lessons"][0]
        assert lesson["knowledge_points"] == ["GPIO", "延时"]

    async def test_export_all_courses(self, db_session, monkeypatch, tmp_path):
        monkeypatch.setattr(course_io, "_asset_dir", lambda: tmp_path / "assets")
        await svc.create_stage(db_session, "Python", "Level 1")
        await svc.create_stage(db_session, "单片机", "Level 1")
        data = await course_io.export_all_courses(db_session)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            manifest = json.loads(zf.read("manifest.json"))
        assert {c["name"] for c in manifest["course_types"]} == {"Python", "单片机"}


class TestCourseImport:
    async def test_import_and_overwrite(self, db_session, monkeypatch, tmp_path):
        monkeypatch.setattr(course_io, "_asset_dir", lambda: tmp_path / "assets")
        # 导出一份数据
        st = await svc.create_stage(db_session, "Python", "Level 1")
        ch = await svc.create_chapter(db_session, st.id, "第一章")
        await svc.create_lesson(db_session, chapter_id=ch.id, name="第1课", knowledge_points=["变量"])
        data = await course_io.export_course(db_session, "Python")

        # 再次导入（覆盖同名），应幂等
        result = await course_io.import_courses(db_session, data)
        assert result["count"] == 1
        assert result["imported"][0]["lessons"] == 1

        tree = await svc.get_course_tree(db_session)
        py = [t for t in tree["types"] if t["name"] == "Python"]
        assert len(py) == 1
        lessons = py[0]["stages"][0]["chapters"][0]["lessons"]
        assert lessons[0]["knowledge_points"] == ["变量"]

    async def test_import_with_image(self, db_session, monkeypatch, tmp_path):
        asset = tmp_path / "assets"
        monkeypatch.setattr(course_io, "_asset_dir", lambda: asset)
        st = await svc.create_stage(db_session, "无人机", "Level 1")
        ch = await svc.create_chapter(db_session, st.id, "第一章")
        await svc.create_lesson(
            db_session, chapter_id=ch.id, name="第1课",
            default_showcase_image="/api/assets/course/show.png",
        )
        # 造一张图片
        (asset).mkdir(parents=True, exist_ok=True)
        (asset / "show.png").write_bytes(b"PNGDATA")
        data = await course_io.export_course(db_session, "无人机")
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            assert "images/show.png" in zf.namelist()

        # 删掉图片再导入，应恢复
        (asset / "show.png").unlink()
        await course_io.import_courses(db_session, data)
        assert (asset / "show.png").read_bytes() == b"PNGDATA"

    async def test_import_invalid_manifest(self, db_session, monkeypatch, tmp_path):
        monkeypatch.setattr(course_io, "_asset_dir", lambda: tmp_path / "assets")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("manifest.json", json.dumps({"format": "wrong"}))
        with pytest.raises(course_io.CourseIOError):
            await course_io.import_courses(db_session, buf.getvalue())
