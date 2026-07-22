"""Shared data models used across the pipeline and agents."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, field_validator


class Finding(BaseModel):
    """A single review finding produced by an agent."""

    category: str
    severity: Literal["critical", "high", "medium", "low", "info"]
    line_number: Optional[int] = None
    message: str
    suggestion: str

    @field_validator("severity", mode="before")
    @classmethod
    def normalize_severity(cls, v: str) -> str:
        normalized = v.lower().strip()
        return normalized if normalized in {"critical", "high", "medium", "low", "info"} else "info"
