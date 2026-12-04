"""
Documents service (design-7d400678 §5.2 v1.5, §10.1; requirements FR-05-02;
change-b82c3087).

Lists the governance documents of the kinds declared in the manifest's
documents: block, in <ai/workspace>/<folder>/ and <folder>/closed/, and gives
a structured view of one listed document: the root's fields, with generated
fields marked, and the other top-level keys as groups. Only listed documents
are ever read for a view (no other path). Read-only; no model call (NFR-06).
"""

from __future__ import annotations

import datetime
import os
import re
from pathlib import Path
from typing import Any

import yaml

import docs
from services import Cache

WORKSPACE_REL = "ai/workspace"
GENERATED_GROUPS = ("version_history", "metadata")

_cache = Cache()


def _pattern(prefix: str) -> re.Pattern[str]:
    return re.compile(rf"^{re.escape(prefix)}-([0-9a-f]{{8}})-.+\.md$")


def _plain(value: Any) -> Any:
    """A parsed YAML value as JSON-serialisable data (dates as ISO strings)."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, (datetime.date, datetime.datetime, datetime.time)):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _files(folder: Path) -> list[os.DirEntry]:
    """Regular files directly in folder (symbolic links skipped); [] when it cannot be read."""
    try:
        with os.scandir(folder) as it:
            return [e for e in it if e.is_file(follow_symlinks=False)]
    except OSError:
        return []


def list_documents(project_root: str | Path, manifest) -> list[dict[str, Any]]:
    """
    Every document of a declared kind: {kind, uuid, path (project-relative),
    closed, status, title}, sorted by uuid, then the order of kinds in
    documents:, then path. status is the root's status value when the kind
    has a status field, else None.
    """
    root = Path(project_root)
    kinds = list(manifest.documents)
    found: list[dict[str, Any]] = []
    for kind, spec in manifest.documents.items():
        pattern = _pattern(spec.prefix)
        for closed, rel_folder in ((False, spec.folder), (True, f"{spec.folder}/closed")):
            for entry in _files(root / WORKSPACE_REL / rel_folder):
                m = pattern.match(entry.name)
                if not m:
                    continue
                status = None
                if "status" in spec.fields:
                    data = docs.first_yaml_block(entry.path)
                    info = data.get(spec.root) if data else None
                    status = _plain(info.get("status")) if isinstance(info, dict) else None
                found.append({"kind": kind, "uuid": m.group(1),
                              "path": f"{WORKSPACE_REL}/{rel_folder}/{entry.name}",
                              "closed": closed, "status": status, "title": docs.title(entry.path)})
    found.sort(key=lambda d: (d["uuid"], kinds.index(d["kind"]), d["path"]))
    return found


def _parse(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    """(top-level mapping, None) or (None, first line of the problem)."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return None, f"cannot be read: {e.strerror or e}"
    block = docs._first_yaml_text(text)
    if block is None:
        return None, "no yaml block"
    try:
        data = yaml.safe_load(block)
    except Exception as e:  # noqa: BLE001 - any parse failure, RecursionError included
        first = (str(e).strip().splitlines() or [type(e).__name__])[0]
        return None, first
    if not isinstance(data, dict):
        return None, "the yaml block is not a mapping"
    return data, None


def view(project_root: str | Path, manifest, path: str,
         listed: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """
    Structured view of a listed document, or None for any other path:
    {kind, uuid, path, closed, root, fields: [{name, value, generated}],
    groups: [{name, value, known, generated}], error}. listed is a result of
    list_documents (computed when None).
    """
    entries = list_documents(project_root, manifest) if listed is None else listed
    doc = next((d for d in entries if d["path"] == path), None)
    if doc is None:
        return None
    spec = manifest.documents[doc["kind"]]
    data, error = _parse(Path(project_root) / doc["path"])
    fields: list[dict[str, Any]] = []
    groups: list[dict[str, Any]] = []
    if data is not None:
        info = data.get(spec.root)
        if isinstance(info, dict):
            fields = [{"name": str(k), "value": _plain(v), "generated": k in spec.generated}
                      for k, v in info.items()]
        else:
            error = f"{spec.root}: missing or not a mapping"
        groups = [{"name": str(k), "value": _plain(v),
                   "known": k in spec.groups or k in GENERATED_GROUPS,
                   "generated": k in GENERATED_GROUPS}
                  for k, v in data.items() if k != spec.root]
    return {"kind": doc["kind"], "uuid": doc["uuid"], "path": doc["path"], "closed": doc["closed"],
            "root": spec.root, "fields": fields, "groups": groups, "error": error}


def _entry(project_root: str | Path, hub, manifest_fn) -> dict[str, Any]:
    def compute() -> dict[str, Any]:
        manifest = manifest_fn()
        return {"manifest": manifest, "documents": list_documents(project_root, manifest), "views": {}}
    return _cache.get(project_root, hub, compute)


def cached_documents(project_root: str | Path, hub, manifest_fn) -> list[dict[str, Any]]:
    """list_documents() cached until the hub's next state event for workspace, engine or config (FR-05)."""
    return _entry(project_root, hub, manifest_fn)["documents"]


def cached_view(project_root: str | Path, hub, manifest_fn, path: str) -> dict[str, Any] | None:
    """view() of a listed document, cached with the list."""
    entry = _entry(project_root, hub, manifest_fn)
    views = entry["views"]
    if path not in views:
        found = view(project_root, entry["manifest"], path, listed=entry["documents"])
        if found is None:
            return None  # unlisted paths are not cached
        views[path] = found
    return views[path]


def kinds(manifest) -> list[dict[str, Any]]:
    """The declared kinds in order, for the screen's kind filter."""
    return [{"kind": k, "root": s.root, "folder": s.folder, "prefix": s.prefix}
            for k, s in manifest.documents.items()]
