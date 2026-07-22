"""Shared base logic for all review agents.

Each agent calls ``call_review_agent`` with a category name and a
system prompt.  The LLM is asked to return structured output that
maps directly to a list of ``Finding`` objects.
"""

from __future__ import annotations

from typing import Any, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, field_validator

from ..models import Finding


class _FindingSchema(BaseModel):
    """Structured-output schema that the LLM fills in for each issue."""

    severity: str
    line_number: Optional[int] = None
    message: str
    suggestion: str

    @field_validator("severity", mode="before")
    @classmethod
    def _normalize(cls, v: str) -> str:
        v = v.lower().strip()
        return v if v in {"critical", "high", "medium", "low", "info"} else "info"


class _AgentOutput(BaseModel):
    findings: list[_FindingSchema]


def call_review_agent(
    state: dict[str, Any],
    category: str,
    system_prompt: str,
) -> dict[str, list[Finding]]:
    """Invoke the LLM with a focused system prompt and return findings.

    Returns an empty list without calling the LLM when *category* is not
    in ``state["categories"]``.
    """
    if category not in state.get("categories", []):
        return {"findings": []}

    code: str = state["code"]
    language: str = state["language"]
    filename: str = state["filename"]
    model_name: str = state.get("model", "gpt-4o")

    llm = ChatOpenAI(model=model_name, temperature=0)
    structured_llm = llm.with_structured_output(_AgentOutput)

    user_content = (
        f"Language: {language}\n"
        f"Filename: {filename}\n\n"
        f"```{language}\n{code}\n```"
    )

    try:
        result: _AgentOutput = structured_llm.invoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_content),
            ]
        )
        findings = [
            Finding(
                category=category,
                severity=f.severity,
                line_number=f.line_number,
                message=f.message,
                suggestion=f.suggestion,
            )
            for f in result.findings
        ]
    except Exception:
        # Degrade gracefully — don't crash the whole pipeline on a single agent error.
        findings = []

    return {"findings": findings}
