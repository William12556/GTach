Created: 2026 December 7

# GTach Scheduled Daily Audit — 2026-12-07 (audit-3c272041)

---

## Table of Contents

- [1.0 Purpose](<#1.0 purpose>)
- [2.0 Method](<#2.0 method>)
- [3.0 Activity Summary](<#3.0 activity summary>)
- [4.0 Finding: Interrupted Tool Round Leaves Unanswered Tool Calls in the Session](<#4.0 finding: interrupted tool round leaves unanswered tool calls in the session>)
- [5.0 Finding: Context Route Does Not Convert ConfigError](<#5.0 finding: context route does not convert configerror>)
- [6.0 Observations](<#6.0 observations>)
- [7.0 Changes Reviewed Without Finding](<#7.0 changes reviewed without finding>)
- [8.0 Recommendations](<#8.0 recommendations>)
- [Version History](<#version history>)

---

## 1.0 Purpose

This report records the code review of commits on the default branch of William12556/GTach dated between 2026-12-06 02:05 UTC and 2026-12-07 02:05 UTC.

[Return to Table of Contents](<#table of contents>)

---

## 2.0 Method

- The GitHub MCP route was used for the commit list, commit metadata, tags and file contents.
- `get_commit` returned file statistics but no patches for 2aa64ba. The full patch of 2aa64ba was therefore read through the local git fallback (`git_show`, full SHA). All files of 2aa64ba listed below were reviewed via that fallback.
- `.gitignore` at 2aa64ba was read with `get_file_contents` to verify the `ai/chat/sessions/` entry named in the commit subject.
- Code-bearing paths (`*.py`, `*.yaml`) were read in full. JavaScript, CSS and HTML changes were read but not reviewed in depth. Markdown and log changes were counted only.
- Issues and pull requests were not consulted.

[Return to Table of Contents](<#table of contents>)

---

## 3.0 Activity Summary

| Commit | Date (UTC) | Subject | Files | Insertions | Deletions |
|---|---|---|---|---|---|
| d8388ba | 2026-12-06 15:07 | Doc Daily scheduled review | 2 | 126 | 0 |
| 2aa64ba | 2026-12-06 15:25 | chore(ai): update AI-G&O framework (web GUI to 2b1 planner chat, governance 12.16); webui.planner; ignore ai/chat/sessions/ | 15 | 2255 | 3 |
| **Total** | | 2 commits, no merge commits | 17 | 2381 | 3 |

New tags: none.

[Return to Table of Contents](<#table of contents>)

---

## 4.0 Finding: Interrupted Tool Round Leaves Unanswered Tool Calls in the Session

- Classification: Speculative. Severity: Medium.
- Location: `ai/webui/src/chat/runner.py`, `ChatService._run`; `ai/webui/src/chat/context.py`, `build`.

The assistant message carrying `tool_calls` is appended to the append-only session file before the tool results:

```python
if calls and offer:
    await self._append(session_id, {**base, "tool_calls": [...], "time": _now()})
    for call in calls:
        result = await toolset.dispatch(call.name, call.arguments)
        await self._append(session_id, {"type": "message", "role": "tool", ...})
```

`ChatService.close()` cancels running replies at application cleanup, and an MCP call can run for up to `DEFAULT_MCP_TIMEOUT = 120.0` seconds. A cancellation or a failed `_append` between the two appends leaves an assistant message whose tool calls have no tool messages. The session file is "never rewritten", and `context.build` replays history without checking call/result pairing. Every later request of that session then carries the unanswered calls. OpenAI-compatible servers that validate pairing reject such a request, so the session would fail on every subsequent reply. Whether the configured providers (oMLX) reject it is not observable from the patch.

[Return to Table of Contents](<#table of contents>)

---

## 5.0 Finding: Context Route Does Not Convert ConfigError

- Classification: Confirmed. Severity: Low.
- Location: `ai/webui/src/server.py`, `guarded`; `ai/webui/src/chat/runner.py`, `ChatService.window`.

`guarded` converts only `RequestError` and `ManifestError`:

```python
except RequestError as e:
    return _error(e.message, e.status, e.field)
except ManifestError as e:
    return _error(str(e), 500)
```

`GET /api/chat/context` reaches `ChatService.window`, which calls `self.providers.config()` and `binding.providers_config(config)`. Both raise `ConfigError` for an unreadable `ai/config.yaml` or a non-mapping `providers:`. That exception escapes `guarded`, and aiohttp returns a plain 500 response instead of the `{error, field?}` body of design §5.1. The other chat routes reach configuration through `Providers.planner()` and `Providers._list()`, which convert `ConfigError` to text.

[Return to Table of Contents](<#table of contents>)

---

## 6.0 Observations

- `OpenAICompatProvider.stream` assigns `index = len(calls)` when a tool-call delta has no `index`. A server that omits `index` on continuation deltas would split one call into several. The OpenAI streaming format always sends `index`; this is noted, not reported.
- `atomic._target_mode` reads the umask with `os.umask(0)` followed by a restore, which is process-wide and not thread-safe. `write_atomic` runs in worker threads via `asyncio.to_thread`, but the umask branch is taken only when `index.json` does not yet exist, so exposure is limited to its first creation.
- `ChatService._run` calls `self.providers.config()` and `self.entry()` on the event loop thread; both perform synchronous file reads. The cost is small and is noted only.
- `.gitignore` at 2aa64ba contains `ai/chat/sessions/`, so session transcripts are excluded from version control as the commit subject states.

[Return to Table of Contents](<#table of contents>)

---

## 7.0 Changes Reviewed Without Finding

- `ai/core/src/atomic.py`: temporary file in the target directory, `fsync`, mode preserved, `os.replace`, cleanup on any exception.
- `ai/core/src/providers.py`: `StreamEvent`, `stream_stats`, `OpenAICompatProvider.stream` (sampling key filter, redacted unchained `ProviderError`, tool-call assembly by index, `done` event); `AnthropicProvider.stream` raises, and `binding` marks anthropic providers unusable.
- `ai/webui/src/chat/binding.py`: planner binding resolution, provider instance cache keyed by configuration fingerprint, model list cached under an `asyncio.Lock` with a per-provider timeout and redacted errors.
- `ai/webui/src/chat/context.py`: window resolution, token estimate, summarisation loop that keeps the last user message and moves tool results with their call.
- `ai/webui/src/chat/profiles.py`: profile validation, `prompt_file` confined to the model folder via `realpath`/`commonpath`.
- `ai/webui/src/chat/sessions.py`: id validation by regex before any path is built, `RLock` around index updates, newline repair before append, index rebuild.
- `ai/webui/src/chat/tools.py`: dispatch refuses names outside the offered set, guide lookup by exact listed name only, results truncated, MCP client owned by one task.
- `ai/webui/src/chat/runner.py`: one reply per session (running flag set before any await and cleared on failure), round limit, redacted error events.
- `ai/webui/src/server.py`: chat routes, JSON body validation, cleanup hook.
- `ai/engine/config.template.yaml`: commented `webui.planner` example only.

[Return to Table of Contents](<#table of contents>)

---

## 8.0 Recommendations

1. Finding 4.0: in `context.build`, drop or close assistant tool calls that have no following tool message, for example by appending a synthetic tool result such as "Error: interrupted" for each unanswered call id.
2. Finding 5.0: add `ConfigError` to `guarded`, or catch it in `ChatService.context_use` and raise `RequestError`.

[Return to Table of Contents](<#table of contents>)

---

## Version History

| Version | Date | Description |
|---|---|---|
| 1.0 | 2026-12-07 | Initial scheduled audit report. |

---

Copyright (c) 2026 William Watson. MIT License.
