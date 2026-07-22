"""Integration tests for the LangGraph review pipeline."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from code_reviewer.models import Finding
from code_reviewer.pipeline import ALL_CATEGORIES, clear_graph_cache, review_code

_SAMPLE_CODE = "def divide(a, b):\n    return a / b\n"

_AGENT_PATCH_TARGETS = [
    "code_reviewer.agents.bug_detector.call_review_agent",
    "code_reviewer.agents.security_reviewer.call_review_agent",
    "code_reviewer.agents.style_checker.call_review_agent",
    "code_reviewer.agents.performance_analyzer.call_review_agent",
    "code_reviewer.agents.best_practices.call_review_agent",
    "code_reviewer.agents.test_coverage.call_review_agent",
    "code_reviewer.agents.doc_reviewer.call_review_agent",
]


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    """Ensure each test compiles a fresh graph so patches apply correctly."""
    clear_graph_cache()
    yield
    clear_graph_cache()


def _patch_all_empty():
    """Context manager that silences all agents (returns no findings)."""
    patches = [patch(t, return_value={"findings": []}) for t in _AGENT_PATCH_TARGETS]
    from contextlib import ExitStack
    stack = ExitStack()
    mocks = [stack.enter_context(p) for p in patches]
    return stack, mocks


class TestReviewCodeReturnShape:
    @pytest.mark.asyncio
    async def test_returns_expected_keys(self) -> None:
        stack, _ = _patch_all_empty()
        with stack:
            result = await review_code(_SAMPLE_CODE, "test.py", "python")

        assert "findings" in result
        assert "code" in result
        assert result["code"] == _SAMPLE_CODE
        assert result["language"] == "python"
        assert result["filename"] == "test.py"
        assert isinstance(result["findings"], list)

    @pytest.mark.asyncio
    async def test_empty_findings_when_all_agents_silent(self) -> None:
        stack, _ = _patch_all_empty()
        with stack:
            result = await review_code(_SAMPLE_CODE, "test.py", "python")
        assert result["findings"] == []


class TestFindingAggregation:
    @pytest.mark.asyncio
    async def test_findings_from_multiple_agents_are_combined(self) -> None:
        bug = Finding(category="bugs", severity="high", message="bug", suggestion="fix bug")
        sec = Finding(category="security", severity="critical", message="vuln", suggestion="patch")

        patches_empty = {t: {"findings": []} for t in _AGENT_PATCH_TARGETS}
        patches_empty["code_reviewer.agents.bug_detector.call_review_agent"] = {"findings": [bug]}
        patches_empty["code_reviewer.agents.security_reviewer.call_review_agent"] = {"findings": [sec]}

        context_managers = [patch(t, return_value=v) for t, v in patches_empty.items()]
        from contextlib import ExitStack
        with ExitStack() as stack:
            for cm in context_managers:
                stack.enter_context(cm)
            result = await review_code(_SAMPLE_CODE, "test.py", "python")

        assert len(result["findings"]) == 2
        categories = {f.category for f in result["findings"]}
        assert categories == {"bugs", "security"}

    @pytest.mark.asyncio
    async def test_findings_sorted_critical_first(self) -> None:
        findings = [
            Finding(category="style", severity="info", message="style note", suggestion="s"),
            Finding(category="bugs", severity="critical", message="crash", suggestion="fix"),
            Finding(category="security", severity="high", message="vuln", suggestion="patch"),
            Finding(category="performance", severity="medium", message="slow", suggestion="opt"),
        ]

        patches_map = {t: {"findings": []} for t in _AGENT_PATCH_TARGETS}
        patches_map["code_reviewer.agents.bug_detector.call_review_agent"] = {"findings": [findings[1]]}
        patches_map["code_reviewer.agents.security_reviewer.call_review_agent"] = {"findings": [findings[2]]}
        patches_map["code_reviewer.agents.style_checker.call_review_agent"] = {"findings": [findings[0]]}
        patches_map["code_reviewer.agents.performance_analyzer.call_review_agent"] = {"findings": [findings[3]]}

        from contextlib import ExitStack
        with ExitStack() as stack:
            for t, rv in patches_map.items():
                stack.enter_context(patch(t, return_value=rv))
            result = await review_code(_SAMPLE_CODE, "test.py", "python")

        severities = [f.severity for f in result["findings"]]
        assert severities == ["critical", "high", "medium", "info"]


class TestCategoryFiltering:
    @pytest.mark.asyncio
    async def test_only_requested_categories_are_active(self) -> None:
        bug = Finding(category="bugs", severity="high", message="b", suggestion="s")

        with patch(
            "code_reviewer.agents.bug_detector.call_review_agent",
            return_value={"findings": [bug]},
        ) as mock_bug:
            result = await review_code(
                _SAMPLE_CODE, "test.py", "python", categories=["bugs"]
            )

        # Bug agent ran; result has the finding
        assert mock_bug.called
        assert len(result["findings"]) == 1
        assert result["findings"][0].category == "bugs"

    @pytest.mark.asyncio
    async def test_inactive_category_node_not_built(self) -> None:
        """Graph built with only 'security' should not call bug_detector."""
        with (
            patch(
                "code_reviewer.agents.security_reviewer.call_review_agent",
                return_value={"findings": []},
            ),
            patch("code_reviewer.agents.bug_detector.bug_detector_node") as mock_bug_node,
        ):
            await review_code(_SAMPLE_CODE, "test.py", "python", categories=["security"])

        mock_bug_node.assert_not_called()
