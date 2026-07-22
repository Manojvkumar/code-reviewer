"""LangGraph-based parallel review pipeline.

Graph topology:
    START ──► bug_detector ──┐
    START ──► security      ──┤
    START ──► style         ──┤
    START ──► performance   ──► merge ──► END
    START ──► best_practices ─┤
    START ──► test_coverage ──┤
    START ──► doc_reviewer  ──┘

All agent nodes run concurrently. The ``findings`` channel uses
``operator.add`` as its reducer so each agent's list is concatenated
into a single list.  Findings are sorted by severity after invocation.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Optional

from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from .models import Finding

load_dotenv()

ALL_CATEGORIES: list[str] = [
    "bugs",
    "security",
    "style",
    "performance",
    "best_practices",
    "tests",
    "docs",
]

SEVERITY_ORDER: dict[str, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}


class ReviewState(TypedDict):
    code: str
    language: str
    filename: str
    model: str
    categories: list[str]
    # Parallel branches all write here; operator.add concatenates the lists.
    findings: Annotated[list[Finding], operator.add]


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def _build_graph(categories: list[str]) -> Any:
    """Compile a LangGraph StateGraph for the given set of categories."""
    # Deferred imports avoid circular imports at module load time.
    from .agents.best_practices import best_practices_node
    from .agents.bug_detector import bug_detector_node
    from .agents.doc_reviewer import doc_reviewer_node
    from .agents.performance_analyzer import performance_analyzer_node
    from .agents.security_reviewer import security_reviewer_node
    from .agents.style_checker import style_checker_node
    from .agents.test_coverage import test_coverage_node

    _AGENT_NODES: dict[str, tuple[str, Any]] = {
        "bugs": ("bug_detector", bug_detector_node),
        "security": ("security_reviewer", security_reviewer_node),
        "style": ("style_checker", style_checker_node),
        "performance": ("performance_analyzer", performance_analyzer_node),
        "best_practices": ("best_practices", best_practices_node),
        "tests": ("test_coverage", test_coverage_node),
        "docs": ("doc_reviewer", doc_reviewer_node),
    }

    builder: StateGraph = StateGraph(ReviewState)

    # No-op fan-in node — waits for all parallel branches before END.
    builder.add_node("merge", lambda state: {})
    builder.add_edge("merge", END)

    active_nodes: list[str] = []
    for cat in categories:
        if cat in _AGENT_NODES:
            node_name, node_fn = _AGENT_NODES[cat]
            builder.add_node(node_name, node_fn)
            builder.add_edge(START, node_name)
            builder.add_edge(node_name, "merge")
            active_nodes.append(node_name)

    if not active_nodes:
        builder.add_edge(START, "merge")

    return builder.compile()


# Cache compiled graphs keyed by frozen category set.
_graph_cache: dict[frozenset[str], Any] = {}


def get_graph(categories: list[str]) -> Any:
    key = frozenset(categories)
    if key not in _graph_cache:
        _graph_cache[key] = _build_graph(categories)
    return _graph_cache[key]


def clear_graph_cache() -> None:
    """Clear the compiled-graph cache (useful in tests)."""
    _graph_cache.clear()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def review_code(
    code: str,
    filename: str,
    language: str,
    model: str = "gpt-4o",
    categories: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Run the parallel review pipeline on a single code snippet.

    Args:
        code: Source code string to review.
        filename: Filename (used for context in prompts).
        language: Language identifier (``python``, ``javascript``, ``typescript``).
        model: OpenAI model name.
        categories: Subset of review categories to activate. Defaults to all.

    Returns:
        Final ``ReviewState`` dict with ``findings`` sorted by severity.
    """
    active_categories = categories if categories is not None else ALL_CATEGORIES
    graph = get_graph(active_categories)

    initial_state: ReviewState = {
        "code": code,
        "language": language,
        "filename": filename,
        "model": model,
        "categories": active_categories,
        "findings": [],
    }

    result: dict[str, Any] = await graph.ainvoke(initial_state)

    # Sort findings most-severe-first after all parallel branches finish.
    result["findings"].sort(key=lambda f: SEVERITY_ORDER.get(f.severity, 5))
    return result
