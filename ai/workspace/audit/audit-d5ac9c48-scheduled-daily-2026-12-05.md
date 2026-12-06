Created: 2026 December 5

# GTach Scheduled Daily Audit — 2026-12-05 (audit-d5ac9c48)

---

## Table of Contents

- [1.0 Purpose](<#1.0 purpose>)
- [2.0 Method](<#2.0 method>)
- [3.0 Activity Summary](<#3.0 activity summary>)
- [4.0 Finding F-01: Web GUI Port Bind Failure Is Unhandled](<#4.0 finding f-01: web gui port bind failure is unhandled>)
- [5.0 Observations](<#5.0 observations>)
- [6.0 Changes Reviewed Without Finding](<#6.0 changes reviewed without finding>)
- [7.0 Recommendations](<#7.0 recommendations>)
- [Version History](<#version history>)

---

## 1.0 Purpose

This audit reviews commits on the default branch of William12556/GTach dated between 2026-12-04 02:05 UTC and 2026-12-05 02:05 UTC for code defects.

[Return to Table of Contents](<#table of contents>)

---

## 2.0 Method

- Commits, commit metadata and tags were read through the GitHub MCP route (list_commits, get_commit, list_tags).
- get_commit returned the file list and statistics but no patches. All patches of commit 3a4d4f2 were therefore read through the fallback mcp__remote-devices__git__git_show on the local clone.
- Full patches were read for every changed *.py, *.yaml and *.toml file and for the shell script ai/webui/start. JavaScript, CSS, HTML and Markdown changes were counted but not reviewed.
- ai/engine/src/gates.py and the templates directory were read at the commit SHA with get_file_contents to check for orphaned imports of the moved modules. search_code was used once for references to the old stages.py path.
- The new manifest documents: block was validated by running ai/core/src/manifest.py `_load_documents` against manifest.yaml and the six referenced templates staged from the local clone. Validation passed.
- Issues and pull requests were not queried.

[Return to Table of Contents](<#table of contents>)

---

## 3.0 Activity Summary

| Commits | Files | Insertions | Deletions | New tags |
|---|---|---|---|---|
| 1 | 51 | 3497 | 112 | 0 |

| SHA | Author | Date (UTC) | Subject |
|---|---|---|---|
| 3a4d4f2 | William12556 | 2026-12-04 11:09 | chore(ai): update AI-G&O framework (web GUI 1a to 2a, governance 12.16); webui.planner; ignore ai/chat/sessions/ |

The commit changes only the vendored AI-G&O framework under ai/ and .gitignore. No GTach application code (src/, tests/, deployment files) changed.

[Return to Table of Contents](<#table of contents>)

---

## 4.0 Finding F-01: Web GUI Port Bind Failure Is Unhandled

- Classification: Speculative. Severity: Low.
- File: ai/webui/src/server.py, `main()` and `_serve()` (new file).

`main()` selects the port by probing and closing a socket, then binds it later in `web.run_app`. Only `StartError` and `PluginError` are handled before the bind, and only `KeyboardInterrupt` around it:

```python
port = choose_port(read_port(root), port_probe or port_free)
...
if not args.no_browser:
    webbrowser.open(url)
try:
    _serve(app, port)
except KeyboardInterrupt:
    pass
```

If another process binds the port between `port_free` and `run_app`, `run_app` raises `OSError`, which ends the process with a traceback instead of the one-line refusal the module defines (`StartError`: "the message is one line"). The browser has already been opened on the address at that point. The race window is short, so the defect depends on runtime conditions.

[Return to Table of Contents](<#table of contents>)

---

## 5.0 Observations

- ai/core/README.md states that tests for `paths.py`, `engine_control.py` and `docs.py` are in tests/core/. No test files were part of this commit. The framework tests may be kept in the framework's own repository; this was not verified.
- The commit moves six modules from ai/engine/src/ to ai/core/src/. The only remaining reference to the old path is the intended fallback in ai/engine/mcp/server.py (`_STAGES_RELS`).
- `paths.state_dir_rel` returns `str(value)` without stripping surrounding whitespace. This behaviour is carried over unchanged from the former engine-mcp function and is not a regression.

[Return to Table of Contents](<#table of contents>)

---

## 6.0 Changes Reviewed Without Finding

- Module move to ai/core/src/: orchestrator.py, approve.py and engine-mcp server.py insert ai/core/src into sys.path before importing the moved modules. gates.py imports none of them. `manifest.AI_DIR` and `ENGINE_DIR` are recomputed correctly for the new location.
- manifest.py documents: validation and manifest.yaml version 12.16: all six document kinds validate against their templates.
- engine_control.py: run-record validation, marker-age precedence and budget parsing are consistent with their docstrings. `pid_alive` handles non-positive and overflowing PIDs.
- linter.py and protocol_checker.py: closed documents are skipped for checks but remain indexed as reference targets; pair findings are reattributed to the active document or dropped when both are closed. Severities and messages are otherwise unchanged.
- webui security.py: Host allow-list, OPTIONS refusal, token-to-cookie exchange with constant-time comparison, cookie requirement on every request, X-AIGO-Token and Origin checks on unsafe methods, CSP and nosniff headers, removal of Access-Control headers.
- webui events.py: bounded per-client queues, drop on full or closed client, state-folder re-resolution after a config change, clean shutdown of streams and the poller.
- webui plugins.py and the three plugin route modules: id, label, order and file-name validation; reserved ids; routes confined to per-plugin sub-applications; blocking work run with asyncio.to_thread.
- webui services: generation-based cache; documents view restricted to listed paths; git read commands invoked with argument lists, no shell, `--no-optional-locks`; NUL-separated parsing of git log and git status output.
- ai/webui/start: `set -eu`, quoted expansions, interpreter selection via AIGO_PYTHON, webui.python or python3, and `exec` of the server.
- ai/config.yaml `webui.planner` entry: compatible with `read_port`, which defaults the port when `webui.port` is absent.

[Return to Table of Contents](<#table of contents>)

---

## 7.0 Recommendations

- F-01: Catch `OSError` around `_serve(app, port)` and print a one-line message naming the port, or bind the listening socket during port selection and pass it to aiohttp. Optionally open the browser only after the server has started (for example from an on_startup hook).

[Return to Table of Contents](<#table of contents>)

---

## Version History

| Version | Date | Description |
|---|---|---|
| 1.0 | 2026-12-05 | Initial scheduled daily audit |

---

Copyright (c) 2026 William Watson. MIT License.
