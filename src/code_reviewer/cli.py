"""Click CLI — entry point for the ``code-review`` command.

Commands:
  code-review file <path>         Review a single source file.
  code-review dir  <path>         Review all supported files in a directory.
  code-review diff <diff_file>    Review a unified diff (e.g., from ``git diff``).
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Optional

import click
from dotenv import load_dotenv

load_dotenv()

from .code_parser import ChangedFile, collect_files, detect_language, parse_diff, read_file
from .pipeline import ALL_CATEGORIES, review_code
from .report import get_reporter

_VALID_CATEGORIES = ALL_CATEGORIES
_VALID_OUTPUTS = ["rich", "json", "markdown"]
_VALID_MODELS = ["gpt-4o", "gpt-4.1", "gpt-4o-mini"]
_VALID_SEVERITIES = ["critical", "high", "medium", "low", "info"]
_SEVERITY_ORDER: dict[str, int] = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


def _filter_severity(findings: list, threshold: str) -> list:
    cutoff = _SEVERITY_ORDER.get(threshold, 4)
    return [f for f in findings if _SEVERITY_ORDER.get(f.severity, 5) <= cutoff]


def _emit(result: dict, filename: str, output: str, output_file: Optional[str]) -> None:
    reporter = get_reporter(output)
    if output == "rich":
        reporter.render(result, filename)
    else:
        rendered: str = reporter.render(result, filename)  # type: ignore[assignment]
        if output_file:
            Path(output_file).write_text(rendered, encoding="utf-8")
            click.echo(f"Report written to {output_file}")
        else:
            click.echo(rendered)


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------

@click.group()
def cli() -> None:
    """AI Code Reviewer — LangGraph-powered multi-agent code analysis."""


# ---------------------------------------------------------------------------
# review file
# ---------------------------------------------------------------------------

@cli.command("file")
@click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--output", "-o",
    type=click.Choice(_VALID_OUTPUTS), default="rich", show_default=True,
    help="Output format.",
)
@click.option("--output-file", "-f", default=None, help="Write report to this file.")
@click.option(
    "--categories", "-c",
    default=",".join(ALL_CATEGORIES), show_default=True,
    help="Comma-separated list of review categories.",
)
@click.option(
    "--model", "-m",
    type=click.Choice(_VALID_MODELS), default="gpt-4o", show_default=True,
    help="OpenAI model to use.",
)
@click.option(
    "--severity-threshold", "-s",
    type=click.Choice(_VALID_SEVERITIES), default="info", show_default=True,
    help="Minimum severity level to include in the report.",
)
def review_file(
    path: Path,
    output: str,
    output_file: Optional[str],
    categories: str,
    model: str,
    severity_threshold: str,
) -> None:
    """Review a single source file."""
    language = detect_language(path)
    if language == "unknown":
        click.echo(f"Unsupported file type: {path.suffix}", err=True)
        sys.exit(1)

    code = read_file(path)
    active = [c.strip() for c in categories.split(",") if c.strip() in _VALID_CATEGORIES]

    result = asyncio.run(review_code(code, str(path), language, model, active))
    result["findings"] = _filter_severity(result["findings"], severity_threshold)
    _emit(result, str(path), output, output_file)


# ---------------------------------------------------------------------------
# review dir
# ---------------------------------------------------------------------------

@cli.command("dir")
@click.argument("path", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--recursive/--no-recursive", default=True, show_default=True)
@click.option(
    "--extensions", "-e",
    default="py,js,ts", show_default=True,
    help="Comma-separated file extensions to include.",
)
@click.option(
    "--output", "-o",
    type=click.Choice(_VALID_OUTPUTS), default="rich", show_default=True,
)
@click.option("--output-file", "-f", default=None, help="Write combined report to this file.")
@click.option(
    "--categories", "-c",
    default=",".join(ALL_CATEGORIES), show_default=True,
)
@click.option(
    "--model", "-m",
    type=click.Choice(_VALID_MODELS), default="gpt-4o", show_default=True,
)
@click.option(
    "--severity-threshold", "-s",
    type=click.Choice(_VALID_SEVERITIES), default="info", show_default=True,
)
def review_dir(
    path: Path,
    recursive: bool,
    extensions: str,
    output: str,
    output_file: Optional[str],
    categories: str,
    model: str,
    severity_threshold: str,
) -> None:
    """Review all supported files in a directory."""
    ext_list = [e.strip() for e in extensions.split(",") if e.strip()]
    files: list[ChangedFile] = collect_files(path, recursive=recursive, extensions=ext_list)

    if not files:
        click.echo("No supported files found.", err=True)
        sys.exit(1)

    active = [c.strip() for c in categories.split(",") if c.strip() in _VALID_CATEGORIES]
    click.echo(f"Reviewing {len(files)} file(s)…", err=True)

    async def _run_all() -> list[dict]:
        return await asyncio.gather(
            *[review_code(f.content, f.filename, f.language, model, active) for f in files]
        )

    results = asyncio.run(_run_all())

    combined: list = []
    for res in results:
        combined.extend(_filter_severity(res["findings"], severity_threshold))

    _emit({"findings": combined}, str(path), output, output_file)


# ---------------------------------------------------------------------------
# review diff
# ---------------------------------------------------------------------------

@cli.command("diff")
@click.argument("diff_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--output", "-o",
    type=click.Choice(_VALID_OUTPUTS), default="rich", show_default=True,
)
@click.option("--output-file", "-f", default=None, help="Write report to this file.")
@click.option(
    "--categories", "-c",
    default=",".join(ALL_CATEGORIES), show_default=True,
)
@click.option(
    "--model", "-m",
    type=click.Choice(_VALID_MODELS), default="gpt-4o", show_default=True,
)
@click.option(
    "--severity-threshold", "-s",
    type=click.Choice(_VALID_SEVERITIES), default="info", show_default=True,
)
def review_diff(
    diff_file: Path,
    output: str,
    output_file: Optional[str],
    categories: str,
    model: str,
    severity_threshold: str,
) -> None:
    """Review a unified diff file (e.g., output of ``git diff``)."""
    diff_text = read_file(diff_file)
    changed: list[ChangedFile] = parse_diff(diff_text)

    if not changed:
        click.echo("No supported files found in diff.", err=True)
        sys.exit(1)

    active = [c.strip() for c in categories.split(",") if c.strip() in _VALID_CATEGORIES]
    click.echo(f"Reviewing {len(changed)} file(s) from diff…", err=True)

    async def _run_all() -> list[dict]:
        return await asyncio.gather(
            *[review_code(f.content, f.filename, f.language, model, active) for f in changed]
        )

    results = asyncio.run(_run_all())

    combined: list = []
    for res in results:
        combined.extend(_filter_severity(res["findings"], severity_threshold))

    _emit({"findings": combined}, str(diff_file), output, output_file)
