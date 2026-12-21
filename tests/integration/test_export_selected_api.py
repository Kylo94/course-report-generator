"""P4 导出审查 + 多选格式导出 API 集成测试。"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from backend.models import BatchReport, Class, Student

pytestmark = pytest.mark.asyncio


async def _seed_batch(db_session, **overrides):
    klass = Class(name="P4测试班")
    db_session.add(klass)
    await db_session.flush()
    student = Student(name="小明", grade="三年级", age=10)
    db_session.add(student)
    await db_session.flush()
    values = {
        "class_id": klass.id,
        "class_name": "P4测试班",
        "course_topic": "机器人编程",
        "course_date": "2026-12-19",
        "project_folder": "",
        # report_v2 模板已删除，改用现存的 python 模板（导出流程对模板无特殊依赖）
        "template_id": "python",
        "evaluations": '{"' + str(student.id) + '": {"name": "小明", "evaluation": "表现很好"}}',
        "works_image": "/api/assets/bg1.png",
        "process_image": "/api/assets/bg2.png",
    }
    values.update(overrides)
    batch = BatchReport(**values)
    db_session.add(batch)
    await db_session.commit()
    await db_session.refresh(batch)
    return batch, student


class TestExportCheckAPI:
    async def test_check_passes(self, api_client, db_session):
        batch, student = await _seed_batch(db_session)
        r = await api_client.post(
            f"/api/batch-reports/{batch.id}/export-check",
            json={"student_ids": [student.id], "course_date": "2026-12-19"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["ok"] is True

    async def test_check_blocks_missing_images(self, api_client, db_session):
        batch, student = await _seed_batch(
            db_session, works_image=None, process_image=None
        )
        r = await api_client.post(
            f"/api/batch-reports/{batch.id}/export-check",
            json={"student_ids": [student.id], "course_date": "2026-12-19"},
        )
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is False
        assert {i["code"] for i in data["issues"]} == {
            "missing_works_image", "missing_process_image"
        }

    async def test_patch_can_clear_default_images(self, api_client, db_session):
        """显式传 null 可清除默认图（用 model_fields_set 区分未传字段）。"""
        batch, student = await _seed_batch(db_session)
        r = await api_client.patch(
            f"/api/batch-reports/{batch.id}",
            json={"works_image": None, "process_image": None},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["works_image"] is None
        assert data["process_image"] is None

        follow = await api_client.post(
            f"/api/batch-reports/{batch.id}/export-check",
            json={"student_ids": [student.id], "course_date": "2026-12-19"},
        )
        assert follow.json()["ok"] is False

    async def test_check_rejects_bad_date(self, api_client, db_session):
        batch, student = await _seed_batch(db_session)
        r = await api_client.post(
            f"/api/batch-reports/{batch.id}/export-check",
            json={"student_ids": [student.id], "course_date": "不是日期"},
        )
        assert r.status_code == 200
        assert r.json()["issues"][0]["code"] == "invalid_date"


class TestExportSelectedAPI:
    async def test_blocks_before_generation(self, api_client, db_session):
        batch, student = await _seed_batch(
            db_session, works_image=None, process_image=None
        )
        with patch("backend.api.batch_reports.PDFGenerator") as mock_pdf:
            mock_pdf.return_value.generate = AsyncMock()
            r = await api_client.post(
                f"/api/batch-reports/{batch.id}/export-selected",
                json={
                    "student_ids": [student.id],
                    "formats": ["pdf", "word"],
                    "course_date": "2026-12-19",
                },
            )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["blocked"] is True
        assert data["success"] == 0
        assert len(data["issues"]) == 2
        mock_pdf.return_value.generate.assert_not_called()

    async def test_rejects_zero_formats(self, api_client, db_session):
        batch, student = await _seed_batch(db_session)
        r = await api_client.post(
            f"/api/batch-reports/{batch.id}/export-selected",
            json={"student_ids": [student.id], "formats": [], "course_date": "2026-12-19"},
        )
        assert r.status_code == 400

    async def test_multi_format_export_and_date_written_back(
        self, api_client, db_session
    ):
        batch, student = await _seed_batch(db_session, course_date="")
        with (
            patch("backend.api.batch_reports.PDFGenerator") as mock_pdf,
            patch(
                "backend.api.batch_reports.pdf_to_long_image",
                return_value="/tmp/fake-long.jpg",
            ),
            patch(
                "backend.services.docx_generator.generate",
                return_value=b"fake-docx",
            ),
        ):
            mock_pdf.return_value.generate = AsyncMock()
            r = await api_client.post(
                f"/api/batch-reports/{batch.id}/export-selected",
                json={
                    "student_ids": [student.id],
                    "formats": ["pdf", "word", "long"],
                    "course_date": "2026-12-20",
                    "preset_id": None,
                },
            )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["blocked"] is False
        assert data["success"] == 1
        assert data["failed"] == 0
        assert set(data["formats"]) == {"pdf", "word", "long"}
        out = data["results"][0]
        assert out["pdf_path"] and out["docx_path"] and out["jpg_path"]
        assert mock_pdf.return_value.generate.await_count >= 1

        refreshed = await api_client.get(f"/api/batch-reports/{batch.id}")
        assert refreshed.json()["course_date"] == "2026-12-20"

    async def test_word_only_does_not_generate_pdf(self, api_client, db_session):
        batch, student = await _seed_batch(db_session)
        with (
            patch("backend.api.batch_reports.PDFGenerator") as mock_pdf,
            patch(
                "backend.services.docx_generator.generate",
                return_value=b"fake-docx",
            ),
        ):
            mock_pdf.return_value.generate = AsyncMock()
            r = await api_client.post(
                f"/api/batch-reports/{batch.id}/export-selected",
                json={
                    "student_ids": [student.id],
                    "formats": ["word"],
                    "course_date": "2026-12-19",
                },
            )
        assert r.status_code == 200, r.text
        assert r.json()["success"] == 1
        mock_pdf.return_value.generate.assert_not_called()

    async def test_student_image_override_passes_check(self, api_client, db_session):
        """学生手动图覆盖 batch 默认空图时，审查应通过。"""
        batch, student = await _seed_batch(db_session)
        batch.works_image = None
        batch.process_image = None
        batch.student_works_images = (
            '{"' + str(student.id) + '": "/api/assets/showcase/a.jpg"}'
        )
        batch.student_process_images = (
            '{"' + str(student.id) + '": "/api/assets/process/b.jpg"}'
        )
        await db_session.commit()
        r = await api_client.post(
            f"/api/batch-reports/{batch.id}/export-check",
            json={"student_ids": [student.id], "course_date": "2026-12-19"},
        )
        assert r.json()["ok"] is True
