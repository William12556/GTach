"""
Read-only tools of the planner chat (design-7d400678 §8.3; requirements
FR-03-10, CON-08, CON-09; change-e534ddb0).

Offered tools:

    MCP       MCPClient.get_openai_tools(readonly=True) of one MCPClient per GUI
              process, built from ai/config.yaml mcp_servers with
              '{PROJECT_ROOT}' substituted in command, args and env values as
              the engine does; connected on first use and closed with the
              application.
    GUI       work_status, read_template, read_guide.

No write tool is ever offered, and dispatch() refuses at call time every name
that is not in the offered set (CON-09). No command is run on behalf of the
model. Results are truncated to MAX_RESULT_CHARS. A reply uses at most
MAX_ROUNDS tool rounds (runner.py). When mcp_servers is absent or fails to
connect, only the GUI tools are offered and the failure is reported once.
"""

from __future__ import annotations

import asyncio
import copy
import json
from pathlib import Path
from typing import Any, Callable

from providers import ConfigError, validate_timeout
from services import items as items_service

MAX_ROUNDS = 8
MAX_RESULT_CHARS = 20000
DEFAULT_MCP_TIMEOUT = 120.0
PLACEHOLDER = "{PROJECT_ROOT}"
GUI_TOOL_NAMES = ("work_status", "read_template", "read_guide")


def truncate(text: str, limit: int = MAX_RESULT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n[truncated: {len(text) - limit} of {len(text)} characters omitted]"


def substitute_project_root(servers: dict, project_root: str) -> dict:
    """A copy of mcp_servers with '{PROJECT_ROOT}' replaced in command, args and env values."""
    out = copy.deepcopy(servers)

    def sub(value: Any) -> Any:
        return value.replace(PLACEHOLDER, project_root) if isinstance(value, str) else value

    for definition in out.values():
        if not isinstance(definition, dict):
            continue
        if "command" in definition:
            definition["command"] = sub(definition["command"])
        if isinstance(definition.get("args"), list):
            definition["args"] = [sub(a) for a in definition["args"]]
        if isinstance(definition.get("env"), dict):
            definition["env"] = {k: sub(v) for k, v in definition["env"].items()}
    return out


def _default_mcp_factory(servers: dict, timeout_seconds: float) -> Any:
    from mcp_client import MCPClient  # imported on first use: the mcp package is heavy
    return MCPClient(servers, timeout_seconds=timeout_seconds)


class MCPTools:
    """
    The MCP client of one GUI process. connect() and close() of MCPClient must
    run in one task, so a dedicated owner task connects, waits for shutdown and
    closes; requests only call tools.
    """

    def __init__(self, project_root: str | Path,
                 factory: Callable[[dict, float], Any] = _default_mcp_factory) -> None:
        self.project_root = Path(project_root)
        self.factory = factory
        self.client: Any = None
        self.failure: str | None = None
        self._notice_pending = False
        self._started = False
        self._ready: asyncio.Event | None = None
        self._stop: asyncio.Event | None = None
        self._task: asyncio.Task | None = None

    async def ensure(self, config: dict) -> Any:
        """The connected client, or None (no mcp_servers, or no server connected)."""
        if not self._started:
            self._started = True
            self._ready, self._stop = asyncio.Event(), asyncio.Event()
            servers = config.get("mcp_servers")
            if not servers:
                self._ready.set()
            elif not isinstance(servers, dict):
                self._fail("mcp_servers: must be a mapping")
                self._ready.set()
            else:
                try:
                    timeout = (config.get("loop") or {}).get("mcp_timeout_seconds")
                    timeout = DEFAULT_MCP_TIMEOUT if timeout is None else validate_timeout(
                        timeout, "loop.mcp_timeout_seconds")
                except (ConfigError, AttributeError) as e:
                    self._fail(str(e))
                    self._ready.set()
                else:
                    servers = substitute_project_root(servers, str(self.project_root.absolute()))
                    self._task = asyncio.create_task(self._own(servers, timeout))
        await self._ready.wait()
        return self.client

    def _fail(self, text: str) -> None:
        self.failure = text
        self._notice_pending = True

    async def _own(self, servers: dict, timeout: float) -> None:
        client = None
        try:
            client = self.factory(servers, timeout)
            await client.connect()
            # MCPClient reports a server that failed only in its output; it has
            # no public list of connected servers, so its session table is read.
            connected = set(getattr(client, "_sessions", {}) or {})
            failed = [name for name in servers if name not in connected]
            if failed:
                self._fail("MCP servers not connected: " + ", ".join(failed)
                           + " (see the GUI's terminal output)")
            if connected:
                self.client = client
        except Exception as e:  # noqa: BLE001 - the chat continues with the GUI tools
            self._fail(f"MCP: {type(e).__name__}: {e}")
        finally:
            self._ready.set()
        try:
            await self._stop.wait()
        finally:
            if client is not None:
                await client.close()

    def take_notice(self) -> str | None:
        """The failure text the first time it is asked for after the failure, else None."""
        if self._notice_pending:
            self._notice_pending = False
            return f"Only the GUI tools are offered: {self.failure}"
        return None

    async def close(self) -> None:
        if self._stop is not None:
            self._stop.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, 10)
            except (asyncio.TimeoutError, Exception):  # noqa: BLE001 - shutdown continues
                self._task.cancel()


def _schema(properties: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": properties, "required": required}


def _choice(values: list[str]) -> dict:
    """A string parameter, limited to values when there are any."""
    return {"type": "string", "enum": values} if values else {"type": "string"}


def guide_files(project_root: str | Path, manifest: Any) -> dict[str, Path]:
    """name -> path of the .md guides in ai/governance/<model>/doc/ and ai/engine/doc/."""
    out: dict[str, Path] = {}
    for folder in (Path(manifest.model_dir) / "doc", Path(project_root) / "ai" / "engine" / "doc"):
        if not folder.is_dir():
            continue
        for entry in sorted(folder.iterdir()):
            if entry.suffix == ".md" and entry.is_file() and entry.name not in out:
                out[entry.name] = entry
    return out


class ToolSet:
    """The tools offered for one reply and their dispatcher."""

    def __init__(self, project_root: str | Path, manifest: Any, mcp_client: Any = None,
                 hub: Any = None) -> None:
        self.project_root = Path(project_root)
        self.manifest = manifest
        self.mcp = mcp_client
        self.hub = hub
        self.guides = guide_files(project_root, manifest)
        self.kinds = sorted(manifest.documents)
        self.offered: list[dict] = []
        if mcp_client is not None:
            self.offered += [t for t in mcp_client.get_openai_tools(readonly=True)
                             if t["function"]["name"] not in GUI_TOOL_NAMES]
        self.offered += self._gui_tools()
        self.names = frozenset(t["function"]["name"] for t in self.offered)

    def _gui_tools(self) -> list[dict]:
        def tool(name: str, description: str, parameters: dict) -> dict:
            return {"type": "function",
                    "function": {"name": name, "description": description, "parameters": parameters}}

        guides = ", ".join(self.guides) or "none"
        return [
            tool("work_status",
                 "Stage report of one work item (uuid) or of all open work items: current stage, "
                 "next action, stage chips, documents. Computed from the project files.",
                 _schema({"uuid": {"type": "string", "description": "8-hex work item id; omit for all open items"}}, [])),
            tool("read_template",
                 f"The governance template of one document kind. Kinds: {', '.join(self.kinds) or 'none'}.",
                 _schema({"kind": _choice(self.kinds)}, ["kind"])),
            tool("read_guide",
                 f"One guide by exact file name. Available: {guides}.",
                 _schema({"name": _choice(list(self.guides))}, ["name"])),
        ]

    async def dispatch(self, name: str, arguments: dict) -> str:
        """The result text of one call, truncated; a refused or failed call gives an error text."""
        # CON-09: checked at call time against the offered set, whatever the model asks for
        if name not in self.names:
            return f"Error: tool '{name}' is not offered to the planner; only the read-only tools listed are available."
        if not isinstance(arguments, dict):
            arguments = {}
        try:
            if name == "work_status":
                text = await asyncio.to_thread(self._work_status, arguments.get("uuid"))
            elif name == "read_template":
                text = await asyncio.to_thread(self._read_template, arguments.get("kind"))
            elif name == "read_guide":
                text = await asyncio.to_thread(self._read_guide, arguments.get("name"))
            else:
                text = await self.mcp.call_tool(name, arguments)
        except Exception as e:  # noqa: BLE001 - a tool error goes back to the model
            text = f"Error: {name}: {type(e).__name__}: {e}"
        return truncate(str(text))

    def _work_status(self, uuid: Any) -> str:
        if self.hub is not None:
            result = items_service.cached_items(self.project_root, self.hub, lambda: self.manifest)
        else:
            result = items_service.items(self.project_root, self.manifest)
        if uuid:
            found = items_service.find(result, str(uuid))
            if found is None:
                return f"Error: work item {uuid}: not found"
            return json.dumps(found, indent=1)
        open_items = [i for i in result["items"] if not i["closed"]]
        return json.dumps({"items": open_items, "warnings": result["warnings"]}, indent=1)

    def _read_template(self, kind: Any) -> str:
        spec = self.manifest.documents.get(kind) if isinstance(kind, str) else None
        if spec is None:
            return f"Error: unknown document kind {kind!r}; kinds: {', '.join(self.kinds)}"
        return Path(spec.template).read_text(encoding="utf-8", errors="replace")

    def _read_guide(self, name: Any) -> str:
        # only an exact listed name; no path is ever built from the argument
        path = self.guides.get(name) if isinstance(name, str) else None
        if path is None:
            return f"Error: unknown guide {name!r}; available: {', '.join(self.guides)}"
        return path.read_text(encoding="utf-8", errors="replace")

