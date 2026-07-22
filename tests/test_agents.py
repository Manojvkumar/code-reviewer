"""Unit tests for the review agents and base agent infrastructure."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from code_reviewer.agents.base import _AgentOutput, _FindingSchema, call_review_agent
from code_reviewer.models import Finding

_BASE_STATE: dict = {
    "code": "def foo():\n    x = 1 / 0\n    return x\n",
    "language": "python",
    "filename": "foo.py",
    "model": "gpt-4o",
    "categories": ["bugs", "security", "style", "performance", "best_practices", "tests", "docs"],
    "findings": [],
}


class TestCallReviewAgent:
    """Tests for the shared ``call_review_agent`` helper."""

    def test_skips_when_category_not_active(self) -> None:
        state = {**_BASE_STATE, "categories": ["security"]}
        result = call_review_agent(state, "bugs", "some prompt")
        assert result == {"findings": []}

    def test_returns_finding_objects_from_llm(self) -> None:
        mock_output = _AgentOutput(
            findings=[
                _FindingSchema(
                    severity="high",
                    line_number=2,
                    message="Division by zero possible",
                    suggestion="Guard against zero denominator",
                )
            ]
        )

        with patch("code_reviewer.agents.base.ChatOpenAI") as mock_cls:
            mock_llm = MagicMock()
            mock_cls.return_value = mock_llm
            mock_structured = MagicMock()
            mock_llm.with_structured_output.return_value = mock_structured
            mock_structured.invoke.return_value = mock_output

            result = call_review_agent(_BASE_STATE, "bugs", "find bugs")

        findings = result["findings"]
        assert len(findings) == 1
        f = findings[0]
        assert isinstance(f, Finding)
        assert f.category == "bugs"
        assert f.severity == "high"
        assert f.line_number == 2
        assert "zero" in f.message.lower()

    def test_returns_empty_list_on_llm_exception(self) -> None:
        with patch("code_reviewer.agents.base.ChatOpenAI") as mock_cls:
            mock_llm = MagicMock()
            mock_cls.return_value = mock_llm
            mock_structured = MagicMock()
            mock_llm.with_structured_output.return_value = mock_structured
            mock_structured.invoke.side_effect = Exception("API timeout")

            result = call_review_agent(_BASE_STATE, "bugs", "find bugs")

        assert result == {"findings": []}

    def test_uses_correct_model_from_state(self) -> None:
        state = {**_BASE_STATE, "model": "gpt-4.1"}
        mock_output = _AgentOutput(findings=[])

        with patch("code_reviewer.agents.base.ChatOpenAI") as mock_cls:
            mock_llm = MagicMock()
            mock_cls.return_value = mock_llm
            mock_structured = MagicMock()
            mock_llm.with_structured_output.return_value = mock_structured
            mock_structured.invoke.return_value = mock_output

            call_review_agent(state, "bugs", "find bugs")

        mock_cls.assert_called_once_with(model="gpt-4.1", temperature=0)


class TestFindingSchemaValidation:
    """Tests for the Pydantic severity normalizer on ``_FindingSchema``."""

    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("CRITICAL", "critical"),
            ("High", "high"),
            ("MEDIUM", "medium"),
            ("low", "low"),
            ("INFO", "info"),
            ("unknown_value", "info"),
            ("", "info"),
            ("  HIGH  ", "high"),
        ],
    )
    def test_severity_normalization(self, raw: str, expected: str) -> None:
        f = _FindingSchema(severity=raw, message="test", suggestion="fix")
        assert f.severity == expected


class TestBugDetectorNode:
    def test_delegates_to_call_review_agent(self) -> None:
        from code_reviewer.agents.bug_detector import bug_detector_node

        with patch("code_reviewer.agents.bug_detector.call_review_agent") as mock_fn:
            mock_fn.return_value = {"findings": []}
            result = bug_detector_node(_BASE_STATE)

        mock_fn.assert_called_once_with(_BASE_STATE, "bugs", mock_fn.call_args.args[2])
        assert result == {"findings": []}


class TestSecurityReviewerNode:
    def test_delegates_to_call_review_agent(self) -> None:
        from code_reviewer.agents.security_reviewer import security_reviewer_node

        with patch("code_reviewer.agents.security_reviewer.call_review_agent") as mock_fn:
            mock_fn.return_value = {"findings": []}
            security_reviewer_node(_BASE_STATE)

        assert mock_fn.called
        assert mock_fn.call_args.args[1] == "security"
