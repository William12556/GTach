"""
Governance documents: the first YAML block and the title (design-7d400678
§7.1 v1.3, §13.0; change-1577d969).

A governance document is a Markdown file whose metadata is a fenced code
block with the info string yaml (the templates' layout). This module reads
it for the web GUI. It never raises for a document it cannot read or parse.

This module imports no other framework component (ai/core/README.md §2.0).
"""

from __future__ import annotations

import os
from typing import Any

import yaml

_FENCE = "```"


def _first_yaml_text(text: str) -> str | None:
    """The body of the first fenced block whose info string is yaml, or None."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith(_FENCE):
            info = stripped[len(_FENCE):].strip()
            body: list[str] = []
            i += 1
            while i < len(lines) and lines[i].strip() != _FENCE:
                body.append(lines[i])
                i += 1
            if info == "yaml":
                return "\n".join(body) + "\n"
        i += 1
    return None


def first_yaml_block(path: str | os.PathLike) -> dict[str, Any] | None:
    """
    The first fenced yaml block of a Markdown file, parsed with
    yaml.safe_load. None for no block, an unreadable file, a parse error of
    any kind (RecursionError included) or a top level that is not a mapping.
    """
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except (OSError, ValueError):
        return None
    block = _first_yaml_text(text)
    if block is None:
        return None
    try:
        data = yaml.safe_load(block)
    except Exception:  # noqa: BLE001 - any parse failure, RecursionError included
        return None
    return data if isinstance(data, dict) else None


def title(path: str | os.PathLike) -> str | None:
    """
    The document title: the first string 'title' of a top-level mapping
    whose key ends in '_info' (issue_info.title, change_info.title, ...), in
    file order; else a top-level string 'title'; else None.
    """
    data = first_yaml_block(path)
    if data is None:
        return None
    for key, value in data.items():
        if isinstance(key, str) and key.endswith("_info") and isinstance(value, dict):
            found = value.get("title")
            if isinstance(found, str):
                return found
    found = data.get("title")
    return found if isinstance(found, str) else None
