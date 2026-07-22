"""Three output renderers: Rich (terminal), JSON, and Markdown."""

from __future__ import annotations

import json
from itertools import groupby
from typing import Any

from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from .models import Finding

SEVERITY_COLORS: dict[str, str] = {
    "critical": "bold red",
    "high": "red",
    "medium": "yellow",
    "low": "cyan",
    "info": "blue",
}

SEVERITY_ICONS: dict[str, str] = {
    "critical": "🔴",
    "high": "🟠",
    "medium": "🟡",
    "low": "🔵",
    "info": "ℹ️ ",
}


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _to_dicts(findings: list[Finding]) -> list[dict[str, Any]]:
    return [
        {
            "category": f.category,
            "severity": f.severity,
            "line_number": f.line_number,
            "message": f.message,
            "suggestion": f.suggestion,
        }
        for f in findings
    ]


def _summary(findings: list[Finding]) -> dict[str, Any]:
    by_sev: dict[str, int] = {s: 0 for s in ["critical", "high", "medium", "low", "info"]}
    by_cat: dict[str, int] = {}
    for f in findings:
        by_sev[f.severity] = by_sev.get(f.severity, 0) + 1
        by_cat[f.category] = by_cat.get(f.category, 0) + 1
    return {"by_severity": by_sev, "by_category": by_cat, "total": len(findings)}


# ---------------------------------------------------------------------------
# Renderers
# ---------------------------------------------------------------------------

class RichReporter:
    """Renders a colored, tabulated report to the terminal using Rich."""

    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console()

    def render(self, result: dict[str, Any], filename: str = "") -> None:
        findings: list[Finding] = result.get("findings", [])
        summary = _summary(findings)

        header = f"[bold]Code Review:[/bold] {filename}" if filename else "[bold]Code Review[/bold]"
        self.console.print(f"\n{header}\n")

        if not findings:
            self.console.print("[bold green]✓ No issues found![/bold green]\n")
            return

        table = Table(box=box.ROUNDED, show_header=True, header_style="bold magenta", expand=False)
        table.add_column("Sev", width=10)
        table.add_column("Category", width=14)
        table.add_column("Line", width=6, justify="right")
        table.add_column("Issue", min_width=40, no_wrap=False)
        table.add_column("Suggestion", min_width=40, no_wrap=False)

        for f in findings:
            sev_label = Text(
                f"{SEVERITY_ICONS.get(f.severity, '')} {f.severity}",
                style=SEVERITY_COLORS.get(f.severity, "white"),
            )
            line_str = str(f.line_number) if f.line_number is not None else "—"
            table.add_row(sev_label, f.category, line_str, f.message, f.suggestion)

        self.console.print(table)
        self.console.print("\n[bold]Summary[/bold]")
        for sev, count in summary["by_severity"].items():
            if count > 0:
                icon = SEVERITY_ICONS.get(sev, "")
                self.console.print(
                    f"  {icon} {sev}: {count}",
                    style=SEVERITY_COLORS.get(sev, "white"),
                )
        self.console.print(f"\n  [bold]Total:[/bold] {summary['total']} issue(s)\n")


class JsonReporter:
    """Renders findings as a structured JSON string."""

    def render(self, result: dict[str, Any], filename: str = "") -> str:
        findings: list[Finding] = result.get("findings", [])
        output = {
            "filename": filename,
            "summary": _summary(findings),
            "findings": _to_dicts(findings),
        }
        return json.dumps(output, indent=2)


class MarkdownReporter:
    """Renders findings as GitHub-flavored Markdown (suitable for PR comments)."""

    def render(self, result: dict[str, Any], filename: str = "") -> str:
        findings: list[Finding] = result.get("findings", [])
        summary = _summary(findings)
        lines: list[str] = []

        title = f"## Code Review: `{filename}`" if filename else "## Code Review Results"
        lines.append(title)
        lines.append("")

        if not findings:
            lines.append("✅ **No issues found.**")
            return "\n".join(lines)

        # Severity summary row
        sev_parts: list[str] = []
        for sev, count in summary["by_severity"].items():
            if count > 0:
                icon = SEVERITY_ICONS.get(sev, "").strip()
                sev_parts.append(f"{icon} **{sev}**: {count}")
        lines.append(" &nbsp;|&nbsp; ".join(sev_parts))
        lines.append(f"\n**Total findings:** {summary['total']}")
        lines.append("")

        # Group findings by category
        sorted_findings = sorted(findings, key=lambda f: f.category)
        for category, group_iter in groupby(sorted_findings, key=lambda f: f.category):
            group = list(group_iter)
            lines.append(f"### {category.replace('_', ' ').title()}")
            lines.append("")
            lines.append("| Severity | Line | Issue | Suggestion |")
            lines.append("|----------|------|-------|------------|")
            for f in group:
                icon = SEVERITY_ICONS.get(f.severity, "").strip()
                line_str = str(f.line_number) if f.line_number is not None else "—"
                msg = f.message.replace("|", "\\|").replace("\n", " ")
                sug = f.suggestion.replace("|", "\\|").replace("\n", " ")
                lines.append(f"| {icon} {f.severity} | {line_str} | {msg} | {sug} |")
            lines.append("")

        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def get_reporter(output_format: str) -> RichReporter | JsonReporter | MarkdownReporter:
    """Return the appropriate reporter for the requested output format."""
    if output_format == "json":
        return JsonReporter()
    if output_format == "markdown":
        return MarkdownReporter()
    return RichReporter()
