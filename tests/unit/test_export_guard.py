"""P4 导出前审查单元测试。"""
from __future__ import annotations

from types import SimpleNamespace

from backend.services.export_guard import check_export, resolve_student_images


def _batch(**overrides):
    values = {
        "course_date": "2026-12-19",
        "works_image": "/api/assets/bg1.png",
        "process_image": "/api/assets/bg2.png",
        "student_works_images": "{}",
        "student_process_images": "{}",
        "student_showcase_photos": "{}",
        "evaluations": '{"7": {"name": "小明", "evaluation": "表现好"}}',
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class TestResolveStudentImages:
    def test_batch_defaults_when_no_override(self):
        batch = _batch()
        works, process = resolve_student_images(batch, 7)
        assert works == "/api/assets/bg1.png"
        assert process == "/api/assets/bg2.png"

    def test_student_override_beats_default(self):
        batch = _batch(
            student_works_images='{"7": "/api/assets/showcase/works.jpg"}',
            student_process_images='{"7": "/api/assets/process/p.jpg"}',
        )
        works, process = resolve_student_images(batch, 7)
        assert works == "/api/assets/showcase/works.jpg"
        assert process == "/api/assets/process/p.jpg"

    def test_showcase_photo_fallback_for_works(self):
        batch = _batch()
        works, process = resolve_student_images(
            batch, 7, showcase_photo="/api/assets/showcase/older.jpg"
        )
        assert works == "/api/assets/showcase/older.jpg"
        assert process == "/api/assets/bg2.png"

    def test_student_showcase_map_is_read_without_explicit_photo(self):
        """审查端未显式传 showcase_photo 时，也要能读到个人展示图。"""
        batch = _batch(
            works_image=None,
            process_image=None,
            student_showcase_photos='{"7": "/api/assets/showcase/works.jpg"}',
            student_process_images='{"7": "/api/assets/process/p.jpg"}',
        )
        works, process = resolve_student_images(batch, 7)
        assert works == "/api/assets/showcase/works.jpg"
        assert process == "/api/assets/process/p.jpg"

    def test_broken_json_is_tolerated(self):
        batch = _batch(student_works_images="not-json", student_process_images="[]")
        works, process = resolve_student_images(batch, 7)
        assert works == "/api/assets/bg1.png"
        assert process == "/api/assets/bg2.png"

    def test_run_and_code_screenshots_fallback_when_no_defaults(self):
        """用户上传的运行效果图/代码截图本身就是默认图位，可作为最后兜底。"""
        batch = _batch(
            works_image=None,
            process_image=None,
            run_screenshots=["/api/assets/screenshots/run.png"],
            code_screenshots=["/api/assets/screenshots/code.png"],
        )
        works, process = resolve_student_images(batch, 7)
        assert works == "/api/assets/screenshots/run.png"
        assert process == "/api/assets/screenshots/code.png"

    def test_screenshot_fallback_accepts_json_string_and_dict_items(self):
        batch = _batch(
            works_image=None,
            process_image=None,
            run_screenshots='[{"url": "/api/assets/screenshots/run2.png"}]',
            code_screenshots='["/api/assets/screenshots/code2.png"]',
        )
        works, process = resolve_student_images(batch, 7)
        assert works == "/api/assets/screenshots/run2.png"
        assert process == "/api/assets/screenshots/code2.png"

    def test_explicit_default_beats_screenshot_fallback(self):
        batch = _batch(
            run_screenshots=["/api/assets/screenshots/run.png"],
            code_screenshots=["/api/assets/screenshots/code.png"],
        )
        works, process = resolve_student_images(batch, 7)
        assert works == "/api/assets/bg1.png"
        assert process == "/api/assets/bg2.png"

    def test_student_override_beats_screenshot_fallback(self):
        batch = _batch(
            works_image=None,
            process_image=None,
            student_works_images='{"7": "/api/assets/works/override.png"}',
            run_screenshots=["/api/assets/screenshots/run.png"],
            code_screenshots=["/api/assets/screenshots/code.png"],
        )
        works, process = resolve_student_images(batch, 7)
        assert works == "/api/assets/works/override.png"
        assert process == "/api/assets/screenshots/code.png"


class TestCheckExport:
    def test_passes_with_defaults_and_date(self):
        result = check_export(_batch(), [7])
        assert result.ok is True
        assert result.issues == []
        assert result.checked_students == [7]

    def test_blocks_missing_both_images(self):
        batch = _batch(works_image=None, process_image=None)
        result = check_export(batch, [7])
        assert result.ok is False
        codes = {i.code for i in result.issues}
        assert codes == {"missing_works_image", "missing_process_image"}
        assert "小明" in result.issues[0].message

    def test_passes_with_personal_images_and_no_defaults(self):
        """回归：个人图已设置时，默认图为空也应审查通过。"""
        batch = _batch(
            works_image=None,
            process_image=None,
            student_showcase_photos='{"7": "/api/assets/showcase/works.jpg"}',
            student_process_images='{"7": "/api/assets/process/p.jpg"}',
        )
        result = check_export(batch, [7])
        assert result.ok is True
        assert result.issues == []

    def test_passes_with_screenshot_fallback_and_date(self):
        """回归：上传了运行效果/代码截图但没设默认图时不应被拦截。"""
        batch = _batch(
            works_image=None,
            process_image=None,
            run_screenshots=["/api/assets/screenshots/run.png"],
            code_screenshots=["/api/assets/screenshots/code.png"],
        )
        result = check_export(batch, [7])
        assert result.ok is True
        assert result.issues == []

    def test_still_blocks_when_no_image_at_all(self):
        batch = _batch(
            works_image=None,
            process_image=None,
            run_screenshots=[],
            code_screenshots=[],
        )
        result = check_export(batch, [7])
        assert result.ok is False
        codes = {i.code for i in result.issues}
        assert codes == {"missing_works_image", "missing_process_image"}

    def test_blocks_missing_date(self):
        result = check_export(_batch(course_date=""), [7])
        assert result.ok is False
        assert any(i.code == "missing_date" for i in result.issues)

    def test_course_date_argument_overrides_batch(self):
        batch = _batch(course_date="")
        result = check_export(batch, [7], course_date="2026-12-20")
        assert result.ok is True

    def test_images_can_be_waived_for_stage_report(self):
        batch = _batch(works_image=None, process_image=None)
        result = check_export(batch, [7], require_images=False)
        assert result.ok is True

    def test_each_student_reported_separately(self):
        batch = _batch(
            works_image=None,
            student_works_images='{"8": "/api/assets/showcase/x.jpg"}',
            evaluations=(
                '{"7": {"name": "小明", "evaluation": ""},'
                ' "8": {"name": "小红", "evaluation": ""}}'
            ),
        )
        result = check_export(batch, [7, 8])
        assert result.ok is False
        missing_works = [i for i in result.issues if i.code == "missing_works_image"]
        assert [i.student_id for i in missing_works] == [7]

    def test_to_dict_shape(self):
        result = check_export(_batch(), [7])
        data = result.to_dict()
        assert data["ok"] is True
        assert data["issues"] == []
        assert data["checked_students"] == [7]
