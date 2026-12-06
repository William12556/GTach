"""
Chat sessions (design-7d400678 §9.1; requirements FR-03-03, FR-03-12, NFR-05;
change-e534ddb0).

Sessions live in <project>/ai/chat/sessions/, created on first write:

    <id>.jsonl   one JSON event per line, appended and flushed with os.fsync,
                 never rewritten
    index.json   {"sessions": [entry, ...]}, replaced with atomic.write_atomic

Ids: 'project' (always listed, created on first use), 'item-<uuid>' (one per
work item) and 'new-<8 hex>'. An entry holds id, kind (project, item, new),
uuid, title, profile, model ({provider, model}), created, last_use and
messages (the count of user and assistant messages).

Events:
    {type: message, role: user|assistant|tool, content, reasoning, tool_calls,
     tool_call_id, name, stats, model, profile, time}
    {type: error, text, time}

Reading skips a line that is not valid JSON (a truncated last line after a
crash) and reports it once in the session's warnings. An index that is
missing or invalid is rebuilt from the session files.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import secrets
import threading
from pathlib import Path

from atomic import write_atomic

SESSIONS_REL = Path("ai") / "chat" / "sessions"
INDEX = "index.json"
PROJECT = "project"
ID_PATTERN = re.compile(r"^(project|item-[0-9a-f]{8}|new-[0-9a-f]{8})$")
UUID_PATTERN = re.compile(r"^[0-9a-f]{8}$")
TITLES = {"project": "Project", "new": "New session"}
COUNTED_ROLES = ("user", "assistant")


def now_iso() -> str:
    """Local time with offset, to the second."""
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def kind_of(session_id: str) -> str:
    return session_id.split("-", 1)[0]


def item_id(uuid: str) -> str:
    return f"item-{uuid}"


def new_id() -> str:
    return f"new-{secrets.token_hex(4)}"


def valid_id(session_id: str) -> bool:
    return isinstance(session_id, str) and bool(ID_PATTERN.match(session_id))


def _counts(event: dict) -> bool:
    return event.get("type") == "message" and event.get("role") in COUNTED_ROLES


class SessionStore:
    """The sessions of one project. Thread-safe: services run in threads."""

    def __init__(self, project_root: str | Path) -> None:
        self.project_root = Path(project_root)
        self.folder = self.project_root / SESSIONS_REL
        self._lock = threading.RLock()

    # --- files ---

    def path(self, session_id: str) -> Path:
        if not valid_id(session_id):
            raise ValueError(f"invalid session id: {session_id!r}")
        return self.folder / f"{session_id}.jsonl"

    def read_events(self, session_id: str) -> tuple[list[dict], list[str]]:
        """(events in file order, warnings). A line that does not parse is skipped once."""
        path = self.path(session_id)
        events: list[dict] = []
        warnings: list[str] = []
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return events, warnings
        for number, line in enumerate(raw.split(b"\n"), start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                warnings.append(f"{path.name}: line {number} is not valid JSON and was skipped "
                                f"(an interrupted write)")
                continue
            if isinstance(event, dict):
                events.append(event)
            else:
                warnings.append(f"{path.name}: line {number} is not an event and was skipped")
        return events, warnings

    def _append_line(self, session_id: str, event: dict) -> None:
        path = self.path(session_id)
        self.folder.mkdir(parents=True, exist_ok=True)
        line = json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n"
        with open(path, "ab") as f:
            # a truncated last line (crash) gets its line end, so this event stays readable
            if f.tell() > 0:
                with open(path, "rb") as r:
                    r.seek(-1, os.SEEK_END)
                    if r.read(1) != b"\n":
                        line = b"\n" + line
            f.write(line)
            f.flush()
            os.fsync(f.fileno())

    # --- index ---

    def _read_index(self) -> list[dict] | None:
        try:
            data = json.loads((self.folder / INDEX).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        entries = data.get("sessions") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            return None
        for e in entries:
            if not isinstance(e, dict) or not valid_id(e.get("id")):
                return None
        return entries

    def _write_index(self, entries: list[dict]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        write_atomic(self.folder / INDEX,
                     json.dumps({"sessions": entries}, ensure_ascii=False, indent=1) + "\n")

    def rebuild_index(self) -> list[dict]:
        """Entries recomputed from the session files; written to index.json."""
        entries = []
        if self.folder.is_dir():
            for path in sorted(self.folder.glob("*.jsonl")):
                session_id = path.stem
                if not valid_id(session_id):
                    continue
                events, _ = self.read_events(session_id)
                entries.append(self._entry_from_events(session_id, events, path))
        if entries:
            self._write_index(entries)
        return entries

    def _entry_from_events(self, session_id: str, events: list[dict], path: Path) -> dict:
        kind = kind_of(session_id)
        uuid = session_id[len("item-"):] if kind == "item" else None
        times = [e["time"] for e in events if isinstance(e.get("time"), str)]
        if times:
            created, last_use = times[0], times[-1]
        else:
            stamp = datetime.datetime.fromtimestamp(path.stat().st_mtime).astimezone()
            created = last_use = stamp.isoformat(timespec="seconds")
        messages = [e for e in events if e.get("type") == "message"]
        last = messages[-1] if messages else {}
        return {"id": session_id, "kind": kind, "uuid": uuid,
                "title": uuid if kind == "item" else TITLES.get(kind, session_id),
                "profile": last.get("profile"), "model": last.get("model"),
                "created": created, "last_use": last_use,
                "messages": sum(1 for e in events if _counts(e))}

    def entries(self) -> list[dict]:
        """The index entries; the index is rebuilt when missing or invalid."""
        with self._lock:
            entries = self._read_index()
            if entries is None:
                entries = self.rebuild_index()
            return entries

    def get(self, session_id: str) -> dict | None:
        return next((e for e in self.entries() if e["id"] == session_id), None)

    def _put(self, entry: dict) -> None:
        entries = [e for e in self.entries() if e["id"] != entry["id"]]
        entries.append(entry)
        self._write_index(entries)

    # --- public API ---

    def project_placeholder(self, profile: str | None, model: dict | None) -> dict:
        """The project session's entry before its first use (listed, not written)."""
        return {"id": PROJECT, "kind": "project", "uuid": None, "title": TITLES["project"],
                "profile": profile, "model": model, "created": None, "last_use": None,
                "messages": 0}

    def create(self, session_id: str, *, title: str | None = None, profile: str | None = None,
               model: dict | None = None) -> tuple[dict, bool]:
        """(entry, created): the existing entry, or a new one with an empty session file."""
        with self._lock:
            existing = self.get(session_id)
            if existing is not None:
                return existing, False
            kind = kind_of(session_id)
            stamp = now_iso()
            entry = {"id": session_id, "kind": kind,
                     "uuid": session_id[len("item-"):] if kind == "item" else None,
                     "title": title or TITLES.get(kind, session_id),
                     "profile": profile, "model": model, "created": stamp, "last_use": stamp,
                     "messages": 0}
            self.folder.mkdir(parents=True, exist_ok=True)
            self.path(session_id).touch(exist_ok=True)
            self._put(entry)
            return entry, True

    def append(self, session_id: str, event: dict) -> dict:
        """Append one event (time added when absent); update the index entry. Returns the event."""
        with self._lock:
            event = dict(event)
            event.setdefault("time", now_iso())
            entry = self.get(session_id)
            if entry is None:
                entry, _ = self.create(session_id)
            self._append_line(session_id, event)
            entry = dict(entry)
            entry["last_use"] = event["time"]
            if _counts(event):
                entry["messages"] = int(entry.get("messages") or 0) + 1
            if event.get("type") == "message" and event.get("role") == "user":
                if event.get("model") is not None:
                    entry["model"] = event["model"]
                if event.get("profile") is not None:
                    entry["profile"] = event["profile"]
            self._put(entry)
            return event

    def list(self, query: str | None = None) -> list[dict]:
        """Entries sorted by last use, newest first; query filters by title or uuid (case-insensitive)."""
        entries = list(self.entries())
        q = (query or "").strip().lower()
        if q:
            entries = [e for e in entries
                       if q in str(e.get("title") or "").lower() or q in str(e.get("uuid") or "").lower()]
        return sorted(entries, key=lambda e: e.get("last_use") or "", reverse=True)
