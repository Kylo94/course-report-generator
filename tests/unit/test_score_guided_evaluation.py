"""五维评分驱动课评生成的单元测试。

覆盖：
- _score_section 把评分转成委婉鼓励导向的 prompt 段落
- BatchGenerateRequest.scores 字段结构
"""
from __future__ import annotations

from backend.schemas.batch import BatchGenerateRequest
from backend.services.ai_conversation import _score_section


class TestScoreSection:
    def test_empty_scores_returns_empty(self):
        assert _score_section(None) == ""
        assert _score_section({}) == ""

    def test_high_score_tag(self):
        text = _score_section({"课堂专注力": 4.5})
        assert "课堂专注力" in text
        assert "表现突出" in text
        assert "4.5" in text

    def test_mid_score_tag(self):
        text = _score_section({"知识点掌握": 3.5})
        assert "掌握较好" in text

    def test_low_score_tag_is_growth_oriented(self):
        text = _score_section({"动手能力": 2.0})
        assert "有较大提升空间" in text
        # 低分段落本身不含负面标签词（委婉，保护感受）
        assert "差" not in text
        assert "薄弱" not in text

    def test_no_direct_score_leak_instruction(self):
        text = _score_section({"协作表达": 5.0})
        assert "不要直接写出分数" in text

    def test_invalid_value_skipped(self):
        text = _score_section({"动手能力": "abc"})
        assert "动手能力" not in text


class TestBatchGenerateScoresField:
    def test_scores_field_defaults_empty(self):
        body = BatchGenerateRequest(class_id=1)
        assert body.scores == {}

    def test_scores_field_accepts_nested_mapping(self):
        body = BatchGenerateRequest(
            class_id=1,
            scores={52: {1: 4.5, 2: 3.0}, 53: {1: 2.0}},
        )
        assert body.scores[52][1] == 4.5
        assert body.scores[53][1] == 2.0
