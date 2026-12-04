"""
Plugin loader of the web GUI server (design-7d400678 §11.0; change-12dc7ae4).

A plugin is a folder in ai/webui/src/plugins/ holding plugin.yaml:

    id: tests            # equals the folder name; ^[a-z][a-z0-9-]*$
    label: Tests         # non-empty string
    order: 60            # integer; sidebar position
    screen: screen.js    # ES module in the folder exporting render(api)
    routes: routes.py    # optional; defines register(app, ctx)
    help: {...}          # optional; ignored in work item 1b

An invalid plugin, or two plugins with one id, stops the server start with
PluginError naming the folder and the field, in one line (change-1577d969,
audit-12dc7ae4 F-01). The ids 'shell' and 'events' are reserved for the
server's own /api/shell and /api/events (change-1577d969). A plugin's routes are added to
its own sub-application mounted at /api/<id>/, so it cannot add routes
elsewhere; the security middleware covers them. Its static files are the
.js and .css files directly inside its folder.
"""

from __future__ import annotations

import asyncio
import importlib.util
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import yaml

import paths
from manifest import Manifest, load_manifest, locate_manifest

ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]*$")
RESERVED_IDS = ("shell", "events")  # change-1577d969: server routes /api/shell, /api/events
STATIC_SUFFIXES = (".js", ".css")
_FILE_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")


class PluginError(Exception):
    """Invalid plugin. The message names the folder and the field."""


@dataclass
class Plugin:
    id: str
    label: str
    order: int
    screen: str
    folder: Path
    register: Callable[[Any, "PluginContext"], None] | None = None

    def static_file(self, name: str) -> Path | None:
        """A .js or .css file directly inside the plugin folder, else None."""
        if not _FILE_NAME.match(name) or not name.endswith(STATIC_SUFFIXES):
            return None
        for entry in self.folder.iterdir():
            if entry.name == name and entry.is_file():
                return entry
        return None


class PluginContext:
    """Core services passed to register(app, ctx) (design §11.0)."""

    def __init__(self, project_root: Path, publish: Callable[[str, Any], None],
                 hub: Any = None) -> None:
        self.project_root = Path(project_root)
        # change-1577d969 (FR-05): the event hub; services compare hub.generation
        self.hub = hub
        self.ai_dir = self.project_root / "ai"
        self.write_lock = asyncio.Lock()  # design §3.2: one write lock per process
        self._publish = publish

    def state_dir(self) -> Path:
        """The engine state folder (ai/core/src/paths.py)."""
        return paths.state_dir(self.project_root)

    def manifest(self) -> Manifest:
        """The project's governance model manifest, loaded afresh."""
        return load_manifest(locate_manifest(str(self.ai_dir / "governance")))

    def publish(self, event_type: str, data: Any) -> None:
        """Send a typed event to every connected browser (FR-06)."""
        self._publish(event_type, data)


def _err(folder: Path, field: str, message: str) -> PluginError:
    return PluginError(f"plugin {folder}: {field}: {message}")


def _file_in_folder(folder: Path, field: str, value: Any, suffix: str) -> str:
    if not isinstance(value, str) or not _FILE_NAME.match(value) or not value.endswith(suffix):
        raise _err(folder, field, f"must name a {suffix} file in the plugin folder")
    if not (folder / value).is_file():
        raise _err(folder, field, f"file not found: {value}")
    return value


def _import_register(folder: Path, plugin_id: str, routes: str) -> Callable:
    module_name = "aigo_plugin_" + plugin_id.replace("-", "_") + "_routes"
    spec = importlib.util.spec_from_file_location(module_name, folder / routes)
    if spec is None or spec.loader is None:
        raise _err(folder, "routes", f"cannot be imported: {routes}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as e:
        raise _err(folder, "routes", f"cannot be imported: {type(e).__name__}: {e}") from e
    register = getattr(module, "register", None)
    if not callable(register):
        raise _err(folder, "routes", f"{routes} defines no register(app, ctx)")
    return register


def load_plugin(folder: Path, seen: dict[str, Path]) -> Plugin:
    """Read and validate one plugin folder."""
    try:
        data = yaml.safe_load((folder / "plugin.yaml").read_text())
    except Exception as e:  # noqa: BLE001 - OSError, YAMLError, RecursionError, ValueError, ...
        # change-1577d969 (audit-12dc7ae4 F-01): the first line of the error only
        first = (str(e).splitlines() or [type(e).__name__])[0] or type(e).__name__
        raise _err(folder, "plugin.yaml", f"cannot be read: {first}") from e
    if not isinstance(data, dict):
        raise _err(folder, "plugin.yaml", "must be a mapping")

    plugin_id = data.get("id")
    if not isinstance(plugin_id, str) or not ID_PATTERN.match(plugin_id):
        raise _err(folder, "id", f"must match {ID_PATTERN.pattern}")
    if plugin_id in RESERVED_IDS:  # change-1577d969
        raise _err(folder, "id", f"'{plugin_id}' is reserved")
    if plugin_id in seen:
        raise _err(folder, "id", f"'{plugin_id}' is also used by {seen[plugin_id]}")
    if plugin_id != folder.name:
        raise _err(folder, "id", f"'{plugin_id}' must equal the folder name '{folder.name}'")

    label = data.get("label")
    if not isinstance(label, str) or not label.strip():
        raise _err(folder, "label", "must be a non-empty string")
    order = data.get("order")
    if not isinstance(order, int) or isinstance(order, bool):
        raise _err(folder, "order", "must be an integer")
    screen = _file_in_folder(folder, "screen", data.get("screen"), ".js")

    register = None
    if data.get("routes") is not None:
        routes = _file_in_folder(folder, "routes", data.get("routes"), ".py")
        register = _import_register(folder, plugin_id, routes)

    return Plugin(id=plugin_id, label=label, order=order, screen=screen,
                  folder=folder, register=register)


def load_plugins(folder: Path) -> list[Plugin]:
    """Load every subfolder of `folder` holding plugin.yaml; sorted by order, then id."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    plugins: list[Plugin] = []
    seen: dict[str, Path] = {}
    for sub in sorted(p for p in folder.iterdir() if p.is_dir()):
        if not (sub / "plugin.yaml").is_file():
            continue
        plugin = load_plugin(sub, seen)
        seen[plugin.id] = sub
        plugins.append(plugin)
    return sorted(plugins, key=lambda p: (p.order, p.id))
