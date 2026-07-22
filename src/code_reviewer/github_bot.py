"""GitHub PR bot — fetches a pull-request diff, runs the review pipeline,
and posts the findings as a Markdown comment on the PR.

Usage (GitHub Action):
    Set GITHUB_REPOSITORY, PR_NUMBER, OPENAI_API_KEY, GITHUB_TOKEN, then:
        python -m code_reviewer.github_bot
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import Optional

from dotenv import load_dotenv
from github import Github, GithubException

from .code_parser import ChangedFile, parse_diff
from .models import Finding
from .pipeline import ALL_CATEGORIES, review_code
from .report import MarkdownReporter

load_dotenv()


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _github_client(token: Optional[str] = None) -> Github:
    t = token or os.environ.get("GITHUB_TOKEN", "")
    if not t:
        raise ValueError("GITHUB_TOKEN is not set.")
    return Github(t)


def _build_diff_text(pr_files: list) -> str:
    """Reconstruct a minimal unified-diff string from PyGithub file objects."""
    lines: list[str] = []
    for pf in pr_files:
        if pf.patch:
            lines.append(f"diff --git a/{pf.filename} b/{pf.filename}")
            lines.append(f"+++ b/{pf.filename}")
            lines.append(pf.patch)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def fetch_pr_diff(
    repo_full_name: str,
    pr_number: int,
    token: Optional[str] = None,
) -> list[ChangedFile]:
    """Return ``ChangedFile`` objects for all supported files changed in the PR."""
    g = _github_client(token)
    repo = g.get_repo(repo_full_name)
    pr = repo.get_pull(pr_number)
    pr_files = list(pr.get_files())
    diff_text = _build_diff_text(pr_files)
    return parse_diff(diff_text)


def post_review_comment(
    repo_full_name: str,
    pr_number: int,
    findings: list[Finding],
    pr_title: str = "",
    token: Optional[str] = None,
) -> None:
    """Post the review as a single summary comment on the PR."""
    g = _github_client(token)
    repo = g.get_repo(repo_full_name)
    pr = repo.get_pull(pr_number)

    reporter = MarkdownReporter()
    body = reporter.render({"findings": findings}, pr_title or f"PR #{pr_number}")
    header = (
        "## 🤖 AI Code Review\n\n"
        "_Powered by [code-reviewer](https://github.com) · LangGraph + OpenAI GPT-4o_\n\n"
        "---\n\n"
    )
    pr.create_issue_comment(header + body)


async def run_pr_review(
    repo_full_name: str,
    pr_number: int,
    model: str = "gpt-4o",
    categories: Optional[list[str]] = None,
    token: Optional[str] = None,
) -> None:
    """Full pipeline: fetch diff → review all changed files → post comment."""
    active_categories = categories or ALL_CATEGORIES

    print(f"Fetching diff for PR #{pr_number} in {repo_full_name}…")
    changed_files = fetch_pr_diff(repo_full_name, pr_number, token)

    if not changed_files:
        print("No supported files found in PR diff — skipping review.")
        return

    print(f"Reviewing {len(changed_files)} file(s)…")
    results = await asyncio.gather(
        *[
            review_code(f.content, f.filename, f.language, model, active_categories)
            for f in changed_files
        ]
    )

    all_findings: list[Finding] = []
    for res in results:
        all_findings.extend(res.get("findings", []))

    # Sort combined findings by severity
    sev_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    all_findings.sort(key=lambda f: sev_order.get(f.severity, 5))

    print(f"Posting review comment ({len(all_findings)} finding(s))…")
    post_review_comment(repo_full_name, pr_number, all_findings, token=token)
    print("Done.")


# ---------------------------------------------------------------------------
# Entry point (used by GitHub Action)
# ---------------------------------------------------------------------------

def main() -> None:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    pr_number_str = os.environ.get("PR_NUMBER") or os.environ.get("GITHUB_PR_NUMBER", "")
    model = os.environ.get("OPENAI_MODEL", "gpt-4o")

    if not repo:
        print("Error: GITHUB_REPOSITORY is not set.", file=sys.stderr)
        sys.exit(1)
    if not pr_number_str:
        print("Error: PR_NUMBER is not set.", file=sys.stderr)
        sys.exit(1)

    asyncio.run(run_pr_review(repo, int(pr_number_str), model=model))


if __name__ == "__main__":
    main()
