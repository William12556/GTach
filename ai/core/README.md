Created: 2026 October 23

# Core Component

---

## Table of Contents

- [1.0 Purpose](#10-purpose)
- [2.0 Rules](#20-rules)
- [Version History](#version-history)

---

## 1.0 Purpose

`ai/core/` holds code shared between framework components (`ai/engine/`, `ai/webui/`). Code moves here only when more than one component needs it.

Since change-3ea20c48 (2026-12-03), `src/` holds `providers.py`, `mcp_client.py`, `manifest.py`, `stages.py`, `parser.py` and `scope.py`, moved from `ai/engine/src/` for the web GUI (`design-7d400678` §13.0). Since change-12dc7ae4, `paths.py` holds the state folder rule (`loop.state_dir`, else `ai/state`), used by `engine-mcp` and the web GUI; its tests are in `tests/core/`. Since change-1577d969, `engine_control.py` holds the read-only engine status (run record `run.json`, context budget, state files), used by `engine-mcp` and the web GUI, and `docs.py` reads a document's first YAML block and title; their tests are in `tests/core/`. Their requirements are in `requirements.txt`. Their tests are in `tests/engine/`, because they also exercise the engine; `tests/core/` is for tests that use `ai/core/` alone.

[Return to Table of Contents](#table-of-contents)

---

## 2.0 Rules

1. Layout follows the other components: `src/`, optional `doc/`, `requirements.txt`, tests in `tests/core/`.
2. `core` imports no other framework component. `engine` and `webui` may import `core`.
3. `core` may locate other components' folders by path, as data, without importing their code: `manifest.py` resolves `ai/engine/recipes/` and `ai/governance/` from the `ai/` folder.

[Return to Table of Contents](#table-of-contents)

---

## Version History

| Version | Date | Description |
|---|---|---|
| 1.0 | 2026-10-23 | Initial document: folder reserved (change-14cf601f) |
| 1.1 | 2026-11-14 | Layout conformance with README.md v4.5: Table of Contents formatted as a bulleted list (dev/task.md work item 7a) |
| 1.2 | 2026-12-03 | §1.0: holds the six shared modules; §2.0 rule 3: other components located by path, not imported (change-3ea20c48) |
| 1.3 | 2026-12-03 | §1.0: `paths.py` (change-12dc7ae4) |
| 1.4 | 2026-12-03 | §1.0: `engine_control.py` and `docs.py` (change-1577d969) |

---

Copyright (c) 2026 William Watson. MIT License.
