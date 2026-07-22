"""File reading, language detection, diff parsing, and directory scanning."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

LANGUAGE_MAP: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
}

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(LANGUAGE_MAP)


@dataclass
class DiffHunk:
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    content: str = ""


@dataclass
class ChangedFile:
    filename: str
    language: str
    content: str
    hunks: list[DiffHunk] = field(default_factory=list)
    is_new: bool = False


def detect_language(path: str | Path) -> str:
    """Return the language identifier for a file, or 'unknown' if unsupported."""
    return LANGUAGE_MAP.get(Path(path).suffix.lower(), "unknown")


def read_file(path: str | Path) -> str:
    """Read and return the text content of a file."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def parse_diff(diff_text: str) -> list[ChangedFile]:
    """Parse a unified diff string into a list of ChangedFile objects.

    Reconstructs the *new* version of each changed file from the diff hunks
    (added lines + context lines, without removed lines).
    """
    files: list[ChangedFile] = []
    current_file: Optional[ChangedFile] = None
    current_hunk: Optional[DiffHunk] = None
    hunk_lines: list[str] = []

    for line in diff_text.splitlines(keepends=True):
        if line.startswith("diff --git"):
            # Finalise previous file before starting a new one
            if current_file is not None and current_hunk is not None:
                current_hunk.content = "".join(hunk_lines)
                current_file.hunks.append(current_hunk)
            if current_file is not None:
                _set_content(current_file)
                files.append(current_file)
            current_file = None
            current_hunk = None
            hunk_lines = []

        elif line.startswith("+++ b/"):
            filename = line[6:].strip()
            language = detect_language(filename)
            current_file = ChangedFile(filename=filename, language=language, content="")

        elif line.startswith("+++ /dev/null"):
            # Deleted file – skip
            current_file = None

        elif line.startswith("@@"):
            if current_file is not None and current_hunk is not None:
                current_hunk.content = "".join(hunk_lines)
                current_file.hunks.append(current_hunk)
                hunk_lines = []
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            if m and current_file is not None:
                current_hunk = DiffHunk(
                    old_start=int(m.group(1)),
                    old_count=int(m.group(2) or 1),
                    new_start=int(m.group(3)),
                    new_count=int(m.group(4) or 1),
                )
                hunk_lines = []

        elif current_hunk is not None:
            hunk_lines.append(line)

    # Finalise the last file
    if current_file is not None and current_hunk is not None:
        current_hunk.content = "".join(hunk_lines)
        current_file.hunks.append(current_hunk)
    if current_file is not None:
        _set_content(current_file)
        files.append(current_file)

    return [f for f in files if f.language != "unknown" and f.content.strip()]


def _set_content(file: ChangedFile) -> None:
    """Reconstruct file content from diff hunks (new + context lines only)."""
    added: list[str] = []
    for hunk in file.hunks:
        for hunk_line in hunk.content.splitlines():
            if hunk_line.startswith("+") and not hunk_line.startswith("+++"):
                added.append(hunk_line[1:])
            elif not hunk_line.startswith("-"):
                added.append(hunk_line)
    file.content = "\n".join(added)


def collect_files(
    path: str | Path,
    recursive: bool = True,
    extensions: Optional[list[str]] = None,
) -> list[ChangedFile]:
    """Collect all supported source files from a directory or a single file.

    Args:
        path: File or directory path to scan.
        recursive: Whether to recurse into subdirectories.
        extensions: File extensions to include (without leading dot).
                    Defaults to all supported extensions.
    """
    path = Path(path)
    allowed_exts: frozenset[str] = (
        frozenset(f".{e.lstrip('.')}" for e in extensions)
        if extensions
        else SUPPORTED_EXTENSIONS
    )

    if path.is_file():
        lang = detect_language(path)
        if lang != "unknown" and path.suffix.lower() in allowed_exts:
            return [ChangedFile(filename=str(path), language=lang, content=read_file(path))]
        return []

    glob = "**/*" if recursive else "*"
    result: list[ChangedFile] = []
    for fp in sorted(path.glob(glob)):
        if fp.is_file() and fp.suffix.lower() in allowed_exts:
            lang = detect_language(fp)
            if lang != "unknown":
                result.append(ChangedFile(filename=str(fp), language=lang, content=read_file(fp)))
    return result
