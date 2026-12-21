"""P5 阶段报告 API 集成测试。"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from backend.models import BatchReport, Class, Student

pytestmark = pytest.mark.asyncio


async def _seed(db_session, *, with_images: bool = False):
    klass = Class(name="阶段测试班")
    db_session.add(klass)
    await db_session.flush()
    students = []
    for name in ("小明", "小红"):
        student = Student(name=name, class_id=klass.id)
        db_session.add(student)
        students.append(student)
    await db_session.flush()
    for idx, student in enumerate(students):
        batch = BatchReport(
            class_id=klass.id,
            class_name=klass.name,
            course_topic=f"课程{idx + 1}",
            course_date=f"2026-03-{idx + 1:02d}",
            project_folder="",
            knowledge_points=json.dumps([f"知识点{idx + 1}"], ensure_ascii=False),
            evaluations=json.dumps({str(student.id): {"name": student.name, "evaluation": "好"}}),
            works_image="/api/assets/bg1.png" if with_images else None,
            process_image="/api/assets/bg2.png" if with_images else None,
        )
        db_session.add(batch)
    await db_session.commit()
    return klass, students


def _pdf_mock():
    mock = patch("backend.api.stage_reports.PDFGenerator")
    generator = mock.start()
    generator.return_value.generate = AsyncMock(
        side_effect=lambda html, path, margin=None: Path(path).write_bytes(b"%PDF-1.4 fake")
    )
    return mock, generator


class TestStageReportsAPI:
    async def test_generate_patch_preview_export_without_images(
        self, api_client, db_session, tmp_path
    ):
        """缺图也能导出（豁免图片审查）。"""
        klass, students = await _seed(db_session, with_images=False)

        gen = await api_client.post("/api/stage-reports/generate", json={
            "class_id": klass.id, "period_label": "春季阶段", "use_ai": False,
        })
        assert gen.status_code == 200, gen.text
        data = gen.json()
        assert data["total"] == 2
        # 阶段报告按班级统一基准：seed 为该班造了 2 节课，每名学生都以这 2 节为基准
        assert all(item["lesson_count"] == 2 for item in data["items"])
        report_id = data["items"][0]["stage_report_id"]

        patched = await api_client.patch(
            f"/api/stage-reports/{report_id}",
            json={"evaluation": "整体进步明显，动手能力提升。"},
        )
        assert patched.status_code == 200
        assert patched.json()["evaluation"] == "整体进步明显，动手能力提升。"

        preview = await api_client.post(f"/api/stage-reports/{report_id}/preview")
        assert preview.status_code == 200
        assert "阶段性课程学习报告" in preview.text

        mock_patch, generator = _pdf_mock()
        try:
            exported = await api_client.post(
                f"/api/stage-reports/{report_id}/export",
                json={"output_dir": str(tmp_path)},
            )
        finally:
            mock_patch.stop()
        assert exported.status_code == 200, exported.text
        assert exported.json()["pdf_path"].endswith(".pdf")
        # 导出落在 {日期}_{班级}/阶段报告/ 子目录，用返回的 path 字段定位真实文件
        assert Path(exported.json()["path"]).exists()
        assert exported.json()["filename"].endswith(".pdf")
        generator.return_value.generate.assert_awaited_once()

    async def test_regenerate_and_class_export(self, api_client, db_session, tmp_path):
        klass, students = await _seed(db_session)
        gen = await api_client.post("/api/stage-reports/generate", json={
            "class_id": klass.id, "use_ai": False,
        })
        report_id = gen.json()["items"][0]["stage_report_id"]

        with patch("backend.services.stage_report._generate_evaluation",
                   AsyncMock(return_value=("重生成的阶段评价", None))) as mock_ai:
            regen = await api_client.post(f"/api/stage-reports/{report_id}/regenerate-evaluation")
        assert regen.status_code == 200
        assert regen.json()["evaluation"] == "重生成的阶段评价"
        mock_ai.assert_awaited_once()

        mock_patch, generator = _pdf_mock()
        try:
            batch_export = await api_client.post("/api/stage-reports/export-class", json={
                "class_id": klass.id, "output_dir": str(tmp_path),
            })
        finally:
            mock_patch.stop()
        assert batch_export.status_code == 200, batch_export.text
        assert batch_export.json()["success"] == 2
        assert generator.return_value.generate.await_count == 2

    async def test_list_and_get(self, api_client, db_session):
        klass, students = await _seed(db_session)
        await api_client.post("/api/stage-reports/generate", json={
            "class_id": klass.id, "use_ai": False,
        })
        listed = await api_client.get(f"/api/stage-reports?class_id={klass.id}")
        assert listed.status_code == 200
        assert listed.json()["total"] == 2
        one = await api_client.get(f"/api/stage-reports/{listed.json()['items'][0]['id']}")
        assert one.status_code == 200
        assert one.json()["student_name"] in ("小明", "小红")

    async def test_nonexistent_report(self, api_client):
        assert (await api_client.get("/api/stage-reports/99999")).status_code == 404
