# AI Code Reviewer

An AI-powered, multi-agent code reviewer built with **LangGraph** and **OpenAI GPT-4o**. It automatically reviews code for bugs, security vulnerabilities, style issues, performance problems, and more — from the CLI or as a GitHub Action PR bot.

---

## Features

- **7 specialized review agents** running in parallel via LangGraph fan-out
- **OpenAI GPT-4o** with structured (Pydantic) output per agent — no brittle text parsing
- **CLI** (`code-review file / dir / diff`) for local use
- **GitHub Action PR bot** that posts a Markdown review comment on every pull request
- **3 output formats**: rich terminal table, JSON, and GitHub-flavored Markdown
- **Configurable**: choose categories, severity threshold, model, and output format
- Supports **Python**, **JavaScript**, and **TypeScript**

---

## Review Categories

| Category | What it checks |
|---|---|
| `bugs` | Logic errors, null dereferences, off-by-one, resource leaks, uncaught exceptions |
| `security` | OWASP Top 10: SQL injection, XSS, hardcoded secrets, path traversal, prototype pollution |
| `style` | PEP 8 (Python), ESLint conventions (JS/TS), naming, magic numbers, nesting |
| `performance` | O(n²) loops, N+1 queries, blocking async, string concat in loops |
| `best_practices` | SOLID violations, DRY, mutable defaults, silent exception handling |
| `tests` | Untested paths, missing edge cases, test quality issues |
| `docs` | Missing docstrings / JSDoc, outdated comments, cryptic variable names |

---

## Architecture

```
code input
    │
    ▼
┌─────────────────────────────────────────────────────────┐
│                   LangGraph StateGraph                   │
│                                                          │
│  START ──► bug_detector    ──┐                           │
│  START ──► security        ──┤                           │
│  START ──► style           ──┤                           │
│  START ──► performance     ──► merge ──► END             │
│  START ──► best_practices  ──┤                           │
│  START ──► test_coverage   ──┤                           │
│  START ──► doc_reviewer    ──┘                           │
│                                                          │
│  All agents run concurrently.  findings[] uses           │
│  operator.add reducer — each agent's list is merged.    │
└─────────────────────────────────────────────────────────┘
    │
    ▼
 sorted by severity → report (Rich / JSON / Markdown)
```

Each agent calls `ChatOpenAI(...).with_structured_output(FindingOutput)` with a focused system prompt, returning a typed `list[Finding]`.

---

## Installation

**Requirements:** Python 3.11+

```bash
git clone https://github.com/manojvkumar/code-reviewer.git
cd code-reviewer
pip install -e .
```

Copy `.env.example` to `.env` and set your API key:

```bash
cp .env.example .env
# Edit .env and add:
# OPENAI_API_KEY=sk-...
```

---

## CLI Usage

### Review a single file

```bash
code-review file path/to/file.py
```

### Review a directory

```bash
code-review dir src/ --extensions py,ts
```

### Review a git diff

```bash
git diff HEAD~1 > changes.patch
code-review diff changes.patch
```

### Options

| Flag | Default | Description |
|---|---|---|
| `-o, --output` | `rich` | Output format: `rich`, `json`, `markdown` |
| `-f, --output-file` | — | Write report to a file instead of stdout |
| `-c, --categories` | all | Comma-separated categories to run |
| `-m, --model` | `gpt-4o` | OpenAI model: `gpt-4o`, `gpt-4.1`, `gpt-4o-mini` |
| `-s, --severity-threshold` | `info` | Minimum severity to include: `critical`, `high`, `medium`, `low`, `info` |
| `--recursive / --no-recursive` | `recursive` | (`dir` command) recurse into subdirectories |
| `-e, --extensions` | `py,js,ts` | (`dir` command) file extensions to include |

### Examples

```bash
# Only show high+ severity findings as JSON
code-review file app.py --output json --severity-threshold high

# Run only bug and security checks
code-review file app.py --categories bugs,security

# Save a Markdown report to file
code-review dir src/ --output markdown --output-file review.md

# Use a smaller, faster model
code-review file app.py --model gpt-4o-mini
```

### Sample output (Rich terminal)

```
Code Review: src/app.py

 ╭──────────┬──────────────┬──────┬──────────────────────────────────┬──────────────────────────────────╮
 │ Sev      │ Category     │ Line │ Issue                            │ Suggestion                       │
 ├──────────┼──────────────┼──────┼──────────────────────────────────┼──────────────────────────────────┤
 │ 🔴 critical │ security  │   12 │ Hardcoded API key in source      │ Move to environment variable     │
 │ 🟠 high  │ bugs         │   34 │ Division by zero when list empty │ Guard: if not numbers: return 0  │
 │ 🟡 medium│ performance  │   58 │ O(n²) nested loop over same list │ Use a set for O(n) lookup        │
 ╰──────────┴──────────────┴──────┴──────────────────────────────────┴──────────────────────────────────╯

Summary
  🔴 critical: 1
  🟠 high: 1
  🟡 medium: 1

  Total: 3 issue(s)
```

---

## GitHub Action — PR Auto-Review

Add `OPENAI_API_KEY` as a repository secret, then every pull request will automatically receive a review comment.

**Settings → Secrets and variables → Actions → New repository secret:**
- Name: `OPENAI_API_KEY`
- Value: your OpenAI API key

The workflow file is already included at [.github/workflows/code-review.yml](.github/workflows/code-review.yml). It triggers on `pull_request` (opened / synchronize / reopened) and posts a comment like:

> ## 🤖 AI Code Review
> *Powered by LangGraph + OpenAI GPT-4o*
>
> | Severity | Line | Issue | Suggestion |
> |---|---|---|---|
> | 🔴 critical | 12 | Hardcoded API key | Move to env var |

---

## Project Structure

```
├── src/code_reviewer/
│   ├── models.py            # Finding dataclass (shared)
│   ├── pipeline.py          # LangGraph StateGraph + review_code()
│   ├── code_parser.py       # File reader, diff parser, language detection
│   ├── report.py            # Rich / JSON / Markdown renderers
│   ├── cli.py               # Click CLI entry point
│   ├── github_bot.py        # GitHub PR integration
│   └── agents/
│       ├── base.py          # Shared call_review_agent() helper
│       ├── bug_detector.py
│       ├── security_reviewer.py
│       ├── style_checker.py
│       ├── performance_analyzer.py
│       ├── best_practices.py
│       ├── test_coverage.py
│       └── doc_reviewer.py
├── tests/
│   ├── fixtures/            # Intentionally buggy sample files
│   ├── test_agents.py
│   ├── test_pipeline.py
│   └── test_cli.py
├── .github/workflows/code-review.yml
├── pyproject.toml
└── .env.example
```

---

## Development

```bash
# Install with dev dependencies
pip install -e ".[dev]"

# Run tests
pytest tests/ -v

# Lint
ruff check src/ tests/
```

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `OPENAI_API_KEY` | Yes | Your OpenAI API key |
| `GITHUB_TOKEN` | GitHub Action only | Auto-provided by Actions |
| `OPENAI_MODEL` | No | Override model (default: `gpt-4o`) |

---

## License

MIT
