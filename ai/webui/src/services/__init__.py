"""
Services of the web GUI (design-7d400678 §7.0; change-1577d969).

Each service computes its result from project files without a model call
(NFR-06). Results are cached per project and recomputed only after the event
hub published a state event for workspace, engine or config (FR-05): the hub
counts such events in EventHub.generation, and Cache compares it.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable


class Cache:
    """The last result per project, valid while the hub's generation is unchanged."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[Any, int, Any]] = {}
        self._lock = threading.Lock()

    def get(self, project_root: str | Path, hub: Any, compute: Callable[[], Any]) -> Any:
        """The cached result for (project, hub, hub.generation), or compute() stored anew."""
        key = str(Path(project_root).absolute())
        with self._lock:
            generation = hub.generation  # read before computing: a later event recomputes
            entry = self._entries.get(key)
            if entry is not None and entry[0] is hub and entry[1] == generation:
                return entry[2]
            result = compute()
            self._entries[key] = (hub, generation, result)
            return result

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
