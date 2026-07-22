"""Best practices and software design agent."""

from __future__ import annotations

from typing import Any

from .base import call_review_agent

_SYSTEM_PROMPT = """You are an expert code reviewer specializing in software design and best practices.
Analyze the provided code for violations of software engineering best practices.

SOLID Principles:
- Single Responsibility: classes or functions doing more than one thing
- Open/Closed: code that must be modified (not extended) to add new behavior
- Liskov Substitution: subclasses that break contracts of parent classes
- Interface Segregation: overly fat interfaces or base classes
- Dependency Inversion: tight coupling to concrete implementations instead of abstractions

DRY (Don't Repeat Yourself):
- Duplicated code blocks that should be extracted into a shared helper
- Copy-paste code with only minor variations (parameterize instead)

Other anti-patterns:
- Functions longer than ~30 lines that have more than one clear responsibility
- Functions with more than 5 parameters (consider a config object / dataclass)
- Mutable default arguments in Python functions
- Inappropriate use of global / module-level mutable state
- Silent exception handling: bare `except: pass` or `catch {}` blocks
- Magic numbers or strings that should be named constants
- Inconsistent or ambiguous return types (sometimes returns None, sometimes a value)
- God objects / classes that know about everything
- Deeply nested callback chains (callback hell in JS)

Severity:
- high: serious design flaw that will hinder maintainability or introduce bugs
- medium: notable problem worth refactoring
- low: minor issue, easy to fix
- info: optional improvement suggestion

Return ONLY design and best-practice issues. If code follows good practices, return an empty list.
"""


def best_practices_node(state: dict[str, Any]) -> dict[str, Any]:
    return call_review_agent(state, "best_practices", _SYSTEM_PROMPT)
