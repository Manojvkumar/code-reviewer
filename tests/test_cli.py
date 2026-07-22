"""CLI integration tests using Click's test runner."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from click.testing import CliRunner

from code_reviewer.cli import cli
from code_reviewer.models import Finding
from code_reviewer.pipeline import clear_graph_cache

_BUG_FINDING = Finding(
    category="bugs",
    severity="high",
    line_number=3,
    message="Division by zero possible",
    suggestion="Add a guard: if b == 0: raise ValueError",
)
_INFO_FINDING = Finding(
    category="style",
    severity="info",
    message="Minor style note",
    suggestion="Consider renaming",
)

_MOCK_RESULT = {
    "code": "def f(a, b): return a / b",
    "language": "python",
    "filename": "sample.py",
    "model": "gpt-4o",
    "categories": ["bugs"],
    "findings": [_BUG_FINDING],
}


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    clear_graph_cache()
    yield
    clear_graph_cache()


class TestReviewFileCommand:
    def test_rich_output_exits_zero(self, tmp_path: Path) -> None:
        sample = tmp_path / "sample.py"
        sample.write_text("def f(a, b): return a / b\n")

        runner = CliRunner()
        with patch("code_reviewer.cli.review_code", new_callable=AsyncMock, return_value=_MOCK_RESULT):
            result = runner.invoke(cli, ["file", str(sample)])

        assert result.exit_code == 0

    def test_json_output_is_valid_json(self, tmp_path: Path) -> None:
        sample = tmp_path / "sample.py"
        sample.write_text("def f(a, b): return a / b\n")

        runner = CliRunner()
        with patch("code_reviewer.cli.review_code", new_callable=AsyncMock, return_value=_MOCK_RESULT):
            result = runner.invoke(cli, ["file", str(sample), "--output", "json"])

        assert result.exit_code == 0
        data = json.loads(result.output)
        assert "findings" in data
        assert data["summary"]["total"] == 1
        assert data["findings"][0]["category"] == "bugs"

    def test_markdown_output_contains_header(self, tmp_path: Path) -> None:
        sample = tmp_path / "sample.py"
        sample.write_text("def f(a, b): return a / b\n")

        runner = CliRunner()
        with patch("code_reviewer.cli.review_code", new_callable=AsyncMock, return_value=_MOCK_RESULT):
            result = runner.invoke(cli, ["file", str(sample), "--output", "markdown"])

        assert result.exit_code == 0
        assert "## Code Review" in result.output
        assert "bugs" in result.output.lower()

    def test_unsupported_file_type_exits_one(self, tmp_path: Path) -> None:
        txt_file = tmp_path / "notes.txt"
        txt_file.write_text("hello world")

        runner = CliRunner()
        result = runner.invoke(cli, ["file", str(txt_file)])

        assert result.exit_code == 1

    def test_severity_threshold_filters_findings(self, tmp_path: Path) -> None:
        sample = tmp_path / "sample.py"
        sample.write_text("def f(): pass\n")

        mock_result = {
            **_MOCK_RESULT,
            "findings": [_BUG_FINDING, _INFO_FINDING],
        }

        runner = CliRunner()
        with patch("code_reviewer.cli.review_code", new_callable=AsyncMock, return_value=mock_result):
            result = runner.invoke(
                cli,
                ["file", str(sample), "--output", "json", "--severity-threshold", "high"],
            )

        assert result.exit_code == 0
        data = json.loads(result.output)
        # Only 'high' and above should appear (info filtered out)
        for f in data["findings"]:
            assert f["severity"] in {"critical", "high"}

    def test_output_written_to_file(self, tmp_path: Path) -> None:
        sample = tmp_path / "sample.py"
        sample.write_text("def f(): pass\n")
        out_file = tmp_path / "report.json"

        runner = CliRunner()
        with patch("code_reviewer.cli.review_code", new_callable=AsyncMock, return_value=_MOCK_RESULT):
            result = runner.invoke(
                cli,
                ["file", str(sample), "--output", "json", "--output-file", str(out_file)],
            )

        assert result.exit_code == 0
        assert out_file.exists()
        data = json.loads(out_file.read_text())
        assert data["summary"]["total"] == 1

    def test_categories_option_passed_to_pipeline(self, tmp_path: Path) -> None:
        sample = tmp_path / "sample.py"
        sample.write_text("x = 1\n")

        runner = CliRunner()
        with patch(
            "code_reviewer.cli.review_code",
            new_callable=AsyncMock,
            return_value={**_MOCK_RESULT, "findings": []},
        ) as mock_fn:
            runner.invoke(cli, ["file", str(sample), "--categories", "bugs,security"])

        _, kwargs = mock_fn.call_args
        # categories is the 5th positional arg
        called_categories = mock_fn.call_args.args[4]
        assert set(called_categories) == {"bugs", "security"}


class TestReviewDirCommand:
    def test_dir_review_exits_zero(self, tmp_path: Path) -> None:
        (tmp_path / "a.py").write_text("def f(): pass\n")

        runner = CliRunner()
        mock_result = {**_MOCK_RESULT, "findings": []}
        with patch("code_reviewer.cli.review_code", new_callable=AsyncMock, return_value=mock_result):
            result = runner.invoke(cli, ["dir", str(tmp_path), "--output", "json"])

        assert result.exit_code == 0

    def test_empty_dir_exits_one(self, tmp_path: Path) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["dir", str(tmp_path)])
        assert result.exit_code == 1
