"""
Request messages of a planner reply (design-7d400678 §8.2; change-e534ddb0).

A request is assembled, without a model call (NFR-06), as:

1. the profile's system prompt (none for System Default);
2. a second system message, the context block: governance model name and
   version, ai/context.md if present (first CONTEXT_MD_CHARS characters),
   and for a work-item session the item's current stage, next action,
   missing entries and document paths from services/items;
3. the session's messages.

Size: tokens are estimated as characters / 4. The window is
context.model_context_windows[<model>] from ai/config.yaml, else the live
oMLX query for an omlx provider, else DEFAULT_WINDOW. When the estimate
exceeds LIMIT of the window, the oldest messages are replaced, oldest first,
by one line each ('<role> <time>: <first sentence>') in one system message;
the last user message and everything after it are never replaced. An
assistant message with tool calls is replaced together with its tool
results, so no tool result loses its call.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

import stages
from providers import query_omlx_context_window
from services import items as items_service

CONTEXT_MD_CHARS = 8000
DEFAULT_WINDOW = 32768
LIMIT = 0.8
SUMMARY_CHARS = 200
_SENTENCE = re.compile(r"(?<=[.!?])\s")


# --- window ---

def context_window(config: dict, model: str, kind: str | None, base_url: str | None,
                   query: Callable[[str, str], int | None] = query_omlx_context_window) -> int:
    """The context window of model: configured entry, live oMLX query, else DEFAULT_WINDOW."""
    windows = ((config.get("context") or {}) if isinstance(config.get("context"), dict) else {}
               ).get("model_context_windows")
    if isinstance(windows, dict):
        value = windows.get(model)
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value
    if kind == "omlx" and base_url:
        live = query(model, base_url)
        if isinstance(live, int) and live > 0:
            return live
    return DEFAULT_WINDOW


def estimate_tokens(messages: list[dict]) -> int:
    """Characters of content and tool calls / 4, rounded up."""
    chars = 0
    for m in messages:
        chars += len(m.get("content") or "")
        if m.get("tool_calls"):
            chars += len(json.dumps(m["tool_calls"]))
    return -(-chars // 4)


# --- context block ---

def item_status(project_root: str | Path, manifest: Any, uuid: str,
                hub: Any = None) -> dict[str, Any] | None:
    """The work item as services/items gives it, plus missing (stage report entries); None if unknown."""
    if hub is not None:
        found = items_service.find(items_service.cached_items(project_root, hub, lambda: manifest), uuid)
    else:
        found = items_service.item(project_root, manifest, uuid)
    if found is None:
        return None
    report = stages.scan(str(project_root), manifest)
    work_item = report.work_items.get(uuid)
    return {**found, "missing": list(work_item.missing) if work_item else []}


def _next_action_text(next_action: dict | None) -> str:
    if not next_action:
        return ""
    who, what = next_action.get("who") or "", next_action.get("what") or ""
    return f"{who}: {what}" if who else what


def context_block(project_root: str | Path, manifest: Any, item: dict | None) -> str:
    """The second system message (design §8.2 item 2)."""
    lines = ["Context computed by the GUI from the project files (no model call).",
             f"Governance model: {manifest.name} {manifest.version}"]
    context_md = Path(project_root) / "ai" / "context.md"
    if context_md.is_file():
        try:
            text = context_md.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        if text:
            lines += ["", "Project context (ai/context.md):", text[:CONTEXT_MD_CHARS]]
            if len(text) > CONTEXT_MD_CHARS:
                lines.append(f"[ai/context.md truncated after {CONTEXT_MD_CHARS} characters]")
    if item is not None:
        title = f" {item['title']}" if item.get("title") else ""
        lines += ["", f"Work item {item['uuid']}{title}",
                  f"Current stage: {item.get('current_stage') or 'complete'}",
                  f"Next action: {_next_action_text(item.get('next_action'))}"]
        if item.get("missing"):
            lines.append("Missing:")
            lines += [f"- {m}" for m in item["missing"]]
        if item.get("documents"):
            lines.append("Documents:")
            lines += [f"- {d['path']} ({d['stage']}{', closed' if d.get('closed') else ''})"
                      for d in item["documents"]]
    return "\n".join(lines)


# --- history ---

def to_openai(event: dict) -> dict | None:
    """One session message event as an OpenAI chat message; None for other events."""
    if event.get("type") != "message":
        return None
    role = event.get("role")
    if role == "user":
        return {"role": "user", "content": event.get("content") or ""}
    if role == "assistant":
        out: dict[str, Any] = {"role": "assistant", "content": event.get("content") or ""}
        calls = event.get("tool_calls") or []
        if calls:
            out["tool_calls"] = [{"id": c["id"], "type": "function",
                                  "function": {"name": c["name"],
                                               "arguments": json.dumps(c.get("arguments") or {})}}
                                 for c in calls]
        return out
    if role == "tool":
        return {"role": "tool", "tool_call_id": event.get("tool_call_id") or "",
                "content": event.get("content") or ""}
    return None


def first_sentence(text: str) -> str:
    line = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")
    sentence = _SENTENCE.split(line, maxsplit=1)[0]
    return sentence[:SUMMARY_CHARS] + ("…" if len(sentence) > SUMMARY_CHARS else "")


def summary_line(event: dict) -> str:
    """'<role> <time>: <first sentence>' for one message event."""
    role, stamp = event.get("role") or "?", event.get("time") or "?"
    text = first_sentence(event.get("content") or "")
    if not text and event.get("tool_calls"):
        text = "called " + ", ".join(c.get("name", "?") for c in event["tool_calls"])
    if role == "tool" and event.get("name"):
        text = f"{event['name']} result: {text}"
    return f"{role} {stamp}: {text}"


def build(system_prompt: str | None, block: str, events: list[dict], window: int) -> dict[str, Any]:
    """
    {messages, estimate, window, summarised}: the request messages within
    LIMIT of window where the history allows it.
    """
    head: list[dict] = []
    if system_prompt:
        head.append({"role": "system", "content": system_prompt})
    head.append({"role": "system", "content": block})
    history = [(e, m) for e in events if (m := to_openai(e)) is not None]
    last_user = max((i for i, (e, _) in enumerate(history) if e.get("role") == "user"), default=-1)

    def assemble(cut: int) -> list[dict]:
        out = list(head)
        if cut:
            lines = [summary_line(e) for e, _ in history[:cut]]
            out.append({"role": "system",
                        "content": "Earlier messages of this session, one line each:\n" + "\n".join(lines)})
        out += [m for _, m in history[cut:]]
        return out

    cut = 0
    messages = assemble(cut)
    while estimate_tokens(messages) > LIMIT * window and cut < last_user:
        cut += 1
        # a tool result is replaced with the call that produced it
        while cut < last_user and history[cut][0].get("role") == "tool":
            cut += 1
        messages = assemble(cut)
    return {"messages": messages, "estimate": estimate_tokens(messages), "window": window,
            "summarised": cut}
