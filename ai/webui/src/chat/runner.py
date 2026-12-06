"""
Planner replies (design-7d400678 §8.0, §5.3; requirements FR-03; change-e534ddb0).

ChatService holds the chat state of one GUI process: the session store, the
providers and model list, the MCP client and the replies running. One reply:

1. the user message is appended to the session;
2. the request is built (context.py) and streamed (providers.stream); each
   event is published as chat.delta {session, reply, kind, text | tool_call};
3. tool calls are executed (tools.py) and the assistant message with its
   calls and the tool messages are appended; then the next round. After
   tools.MAX_ROUNDS rounds the model is asked for a final answer without tools;
4. the final assistant message is appended with its reasoning and statistics;
   chat.message {session, reply} is published.

A provider error or any exception appends an error event with redacted text
(NFR-02) and publishes chat.message. One reply per session at a time.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from pathlib import Path
from typing import Any, Callable

from manifest import load_manifest, locate_manifest
from providers import query_omlx_context_window
from services import items as items_service

from chat import binding, context, profiles, sessions, tools

log = logging.getLogger("webui.chat")
WINDOW_TTL = 60.0
ROUND_LIMIT_NOTE = ("\n\n[The tool round limit of {n} is reached. Give your final answer now; "
                    "no tools are available.]")


class RequestError(Exception):
    """A refused chat request: HTTP status, message and optional field (design §5.1)."""

    def __init__(self, status: int, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.field = field


def _now() -> str:
    return sessions.now_iso()


class ChatService:
    """The planner chat of one project."""

    def __init__(self, project_root: str | Path, publish: Callable[[str, Any], None],
                 hub: Any = None) -> None:
        self.project_root = Path(project_root)
        self.publish = publish
        self.hub = hub
        self.store = sessions.SessionStore(self.project_root)
        self.providers = binding.Providers(self.project_root)
        self.mcp = tools.MCPTools(self.project_root)
        self.window_query: Callable[[str, str], int | None] = query_omlx_context_window
        self.running: dict[str, str] = {}      # session id -> reply id
        self._tasks: set[asyncio.Task] = set()
        self._windows: dict[tuple[str, str], tuple[float, int]] = {}

    # --- project data ---

    def manifest(self) -> Any:
        return load_manifest(locate_manifest(str(self.project_root / "ai" / "governance")))

    def profiles(self) -> tuple[list[profiles.Profile], str | None]:
        """(available profiles, error text or None). An invalid planner profile leaves System Default."""
        try:
            return profiles.profiles(self.manifest()), None
        except profiles.ProfileError as e:
            return [profiles.system_default()], f"Planner profile: {e}"

    def defaults(self) -> tuple[str, dict | None]:
        """(default profile name, planner binding or None) for a new session."""
        available, _ = self.profiles()
        binding_, _ = self.providers.planner()
        return profiles.default_profile(available).name, binding_

    # --- sessions ---

    def list_sessions(self, query: str | None = None) -> list[dict]:
        """Index entries, newest first; the project session is always listed."""
        entries = self.store.list(query)
        if not any(e["id"] == sessions.PROJECT for e in self.store.entries()):
            profile, binding_ = self.defaults()
            placeholder = self.store.project_placeholder(profile, binding_)
            q = (query or "").strip().lower()
            if not q or q in placeholder["title"].lower():
                entries.append(placeholder)
        return entries

    def entry(self, session_id: str) -> dict | None:
        if not sessions.valid_id(session_id):
            return None
        found = self.store.get(session_id)
        if found is None and session_id == sessions.PROJECT:
            profile, binding_ = self.defaults()
            return self.store.project_placeholder(profile, binding_)
        return found

    def item_status(self, uuid: str) -> dict | None:
        return context.item_status(self.project_root, self.manifest(), uuid, self.hub)

    def open_item(self, uuid: str) -> tuple[dict, bool]:
        """The item session of a known work item, created on first use. RequestError 404 otherwise."""
        if not isinstance(uuid, str) or not sessions.UUID_PATTERN.match(uuid):
            raise RequestError(404, f"work item {uuid}: not found", "uuid")
        manifest = self.manifest()
        if self.hub is not None:
            found = items_service.find(
                items_service.cached_items(self.project_root, self.hub, lambda: manifest), uuid)
        else:
            found = items_service.item(self.project_root, manifest, uuid)
        if found is None:
            raise RequestError(404, f"work item {uuid}: not found", "uuid")
        profile, binding_ = self.defaults()
        title = f"{uuid} {found['title']}".strip()
        return self.store.create(sessions.item_id(uuid), title=title, profile=profile, model=binding_)

    def open_new(self) -> tuple[dict, bool]:
        profile, binding_ = self.defaults()
        return self.store.create(sessions.new_id(), profile=profile, model=binding_)

    def view(self, session_id: str) -> dict | None:
        """{session, events, warnings, status, reply} of one session, or None."""
        entry = self.entry(session_id)
        if entry is None:
            return None
        events, warnings = self.store.read_events(session_id)
        status = None
        if entry["kind"] == "item":
            found = self.item_status(entry["uuid"])
            status = ({"current_stage": found["current_stage"], "next_action": found["next_action"]}
                      if found else None)
        return {"session": entry, "events": events, "warnings": warnings, "status": status,
                "reply": self.running.get(session_id)}

    # --- model, profile, window ---

    async def models(self) -> dict[str, Any]:
        return await self.providers.models()

    async def window(self, provider_name: str, model: str) -> int:
        """The context window of a model (context.context_window), cached for WINDOW_TTL seconds."""
        key = (provider_name, model)
        cached = self._windows.get(key)
        if cached is not None and time.monotonic() - cached[0] < WINDOW_TTL:
            return cached[1]
        config = self.providers.config()
        pcfg = binding.providers_config(config).get(provider_name) or {}
        value = await asyncio.to_thread(context.context_window, config, model, pcfg.get("kind"),
                                        pcfg.get("base_url"), self.window_query)
        self._windows[key] = (time.monotonic(), value)
        return value

    def _profile(self, name: str | None, entry: dict) -> profiles.Profile:
        available, _ = self.profiles()
        by_name = {p.name: p for p in available}
        if name is not None:
            if name not in by_name:
                raise RequestError(400, f"profile '{name}' is not available", "profile")
            return by_name[name]
        return by_name.get(entry.get("profile")) or profiles.default_profile(available)

    async def _model(self, key: str | None, entry: dict) -> tuple[str, str]:
        if key is None:
            saved = entry.get("model") or self.providers.planner()[0]
            if not saved:
                raise RequestError(400, binding.NO_PLANNER, "model")
            key = binding.model_key(saved["provider"], saved["model"])
        if binding.find_model(await self.models(), key) is None:
            raise RequestError(400, f"model '{key}' is not available", "model")
        return binding.split_model_key(key)  # type: ignore[return-value]

    async def context_use(self, session_id: str, key: str | None) -> dict[str, int]:
        """{estimate, window} of the session's next request without a new message."""
        entry = self.entry(session_id)
        if entry is None:
            raise RequestError(404, f"session {session_id}: not found")
        if key is None:
            saved = entry.get("model") or self.providers.planner()[0]
            if not saved:
                raise RequestError(400, binding.NO_PLANNER, "model")
            provider_name, model = saved["provider"], saved["model"]
        else:
            parts = binding.split_model_key(key)
            if parts is None:
                raise RequestError(400, f"model '{key}': expected <provider>/<model>", "model")
            provider_name, model = parts
        profile = self._profile(None, entry)
        window = await self.window(provider_name, model)
        built = await asyncio.to_thread(self._build, session_id, entry, profile, window, None)
        return {"estimate": built["estimate"], "window": built["window"]}

    def _build(self, session_id: str, entry: dict, profile: profiles.Profile, window: int,
               manifest: Any) -> dict:
        manifest = manifest or self.manifest()
        item = None
        if entry["kind"] == "item":
            item = context.item_status(self.project_root, manifest, entry["uuid"], self.hub)
        events, _ = self.store.read_events(session_id)
        block = context.context_block(self.project_root, manifest, item)
        return context.build(profile.prompt, block, events, window)

    # --- replies ---

    async def start(self, session_id: str, content: Any, model: str | None = None,
                    profile: str | None = None) -> str:
        """Validate, append the user message and start the reply. Returns the reply id."""
        if not isinstance(content, str) or not content.strip():
            raise RequestError(400, "content: must be a non-empty string", "content")
        if model is not None and not isinstance(model, str):
            raise RequestError(400, "model: must be '<provider>/<model>'", "model")
        if profile is not None and not isinstance(profile, str):
            raise RequestError(400, "profile: must be a profile name", "profile")
        entry = self.entry(session_id)
        if entry is None:
            raise RequestError(404, f"session {session_id}: not found")
        if session_id in self.running:
            raise RequestError(409, f"session {session_id}: a reply is running")
        reply = secrets.token_hex(4)
        self.running[session_id] = reply  # before any await: one reply per session
        try:
            chosen = self._profile(profile, entry)
            provider_name, model_name = await self._model(model, entry)
            await asyncio.to_thread(self.store.append, session_id, {
                "type": "message", "role": "user", "content": content,
                "model": {"provider": provider_name, "model": model_name},
                "profile": chosen.name, "time": _now()})
        except BaseException:
            self.running.pop(session_id, None)
            raise
        task = asyncio.create_task(self._run(session_id, reply, provider_name, model_name, chosen))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return reply

    async def _append(self, session_id: str, event: dict) -> None:
        await asyncio.to_thread(self.store.append, session_id, event)

    async def _run(self, session_id: str, reply: str, provider_name: str, model: str,
                   profile: profiles.Profile) -> None:
        provider = None
        model_ref = {"provider": provider_name, "model": model}
        try:
            config = self.providers.config()
            provider = self.providers.provider(provider_name, config)
            manifest = await asyncio.to_thread(self.manifest)
            client = await self.mcp.ensure(config)
            notice = self.mcp.take_notice()
            if notice:
                await self._append(session_id, {"type": "error", "text": notice, "time": _now()})
            toolset = await asyncio.to_thread(tools.ToolSet, self.project_root, manifest, client, self.hub)
            window = await self.window(provider_name, model)
            entry = self.entry(session_id) or {"kind": sessions.kind_of(session_id)}
            rounds = 0
            while True:
                built = await asyncio.to_thread(self._build, session_id, entry, profile, window, manifest)
                messages = built["messages"]
                offer = toolset.offered if rounds < tools.MAX_ROUNDS else None
                if offer is None and messages and messages[-1].get("role") == "tool":
                    last = dict(messages[-1])
                    last["content"] = (last.get("content") or "") + ROUND_LIMIT_NOTE.format(n=tools.MAX_ROUNDS)
                    messages = messages[:-1] + [last]
                text, reasoning, calls, stats = await self._stream(
                    session_id, reply, provider, model, messages, offer, profile.sampling)
                base = {"type": "message", "role": "assistant", "content": text,
                        "reasoning": reasoning or None, "stats": stats, "model": model_ref,
                        "profile": profile.name}
                if calls and offer:
                    await self._append(session_id, {**base, "tool_calls": [
                        {"id": c.id, "name": c.name, "arguments": c.arguments} for c in calls],
                        "time": _now()})
                    for call in calls:
                        result = await toolset.dispatch(call.name, call.arguments)
                        await self._append(session_id, {
                            "type": "message", "role": "tool", "tool_call_id": call.id,
                            "name": call.name, "content": result, "time": _now()})
                    rounds += 1
                    continue
                await self._append(session_id, {**base, "time": _now()})
                break
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - every failure becomes an error event
            text = f"{type(e).__name__}: {e}"
            if provider is not None and hasattr(provider, "redact"):
                text = provider.redact(text)  # NFR-02
            log.warning("chat reply %s in session %s failed: %s", reply, session_id, text)
            try:
                await self._append(session_id, {"type": "error", "text": text, "time": _now()})
            except Exception:  # noqa: BLE001 - the event still ends the reply in the browser
                log.warning("chat reply %s: the error event could not be written", reply)
        finally:
            self.running.pop(session_id, None)
        self.publish("chat.message", {"session": session_id, "reply": reply})

    async def _stream(self, session_id: str, reply: str, provider: Any, model: str,
                      messages: list[dict], offer: list[dict] | None,
                      sampling: dict) -> tuple[str, str, list, dict | None]:
        text: list[str] = []
        reasoning: list[str] = []
        calls: list = []
        stats = None
        async for event in provider.stream(model, messages, offer, sampling=sampling or None):
            data: dict[str, Any] = {"session": session_id, "reply": reply, "kind": event.kind}
            if event.kind == "text":
                text.append(event.text)
                data["text"] = event.text
            elif event.kind == "reasoning":
                reasoning.append(event.text)
                data["text"] = event.text
            elif event.kind == "tool_call" and event.tool_call is not None:
                calls.append(event.tool_call)
                data["tool_call"] = {"id": event.tool_call.id, "name": event.tool_call.name,
                                     "arguments": event.tool_call.arguments}
            elif event.kind == "done":
                stats = event.stats
                continue
            else:
                continue
            self.publish("chat.delta", data)
        return "".join(text), "".join(reasoning), calls, stats

    async def close(self) -> None:
        """Cancel running replies and close the MCP client (application cleanup)."""
        for task in list(self._tasks):
            task.cancel()
        for task in list(self._tasks):
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        await self.mcp.close()

