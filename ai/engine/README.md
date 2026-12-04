Created: 2026 March 11

# Engine

---

## Table of Contents

- [1.0 Overview](#10-overview)
- [2.0 Worker/Reviewer Profiles](#20-workerreviewer-profiles)
- [3.0 Structure](#30-structure)
- [4.0 Requirements](#40-requirements)
- [5.0 Installation](#50-installation)
- [6.0 Configuration](#60-configuration)
- [7.0 Usage](#70-usage)
- [8.0 Recipes](#80-recipes)
- [9.0 Testing](#90-testing)
- [Version History](#version-history)

---

## 1.0 Overview

The engine orchestrator is a standalone Python tool loop implementing the loop pattern. It connects directly to MCP servers, sends tool definitions to the inference endpoint bound to each role (oMLX, an OpenAI-compatible API such as the Mistral API, or the Anthropic API; `src/providers.py`), parses model tool calls in both OpenAI and Mistral plain-text formats, dispatches tools, injects results into message history, and iterates until the model produces a response containing no tool calls.

This component replaces Goose as the engine for the oMLX/Devstral stack. It addresses the tool dispatch failure present in oMLX and other inference servers by owning the full tool loop externally.

[Return to Table of Contents](#table-of-contents)

---

## 2.0 Worker/Reviewer Profiles

Three worker/reviewer profiles are available. Engine is the primary profile; the others are manual alternatives.

| Aspect | Engine (Primary) | Claude Code | claude-omlx |
|---|---|---|---|
| Execution | Automated loop | Manual, human-directed | Manual, human-directed |
| Worker/Reviewer | Automated cycle | Single pass; human reviews | Single pass; human reviews |
| Inference | Per role: oMLX (local), Mistral API or Anthropic API | Anthropic API → Claude Sonnet | oMLX → Devstral via Claude Code CLI |
| Loop control | `orchestrator.py` | Human operator | Human operator |
| Context file | `config.yaml` | `CLAUDE.md` | `CLAUDE.md` |
| State directory | `ai/state/` | `.claude/` | `.claude/` |
| Profile | `mlx_*.md`, `mistral_api.md` | `claude-code.md` | `claude-omlx.md` |

See `ai/profiles/` for profile documents.

[Return to Table of Contents](#table-of-contents)

---

## 3.0 Structure

```
engine/
├── config.template.yaml  # Seeds <project>/ai/config.yaml: inference endpoint, MCP servers, loop control
├── requirements.txt      # Python dependencies (engine and engine-mcp)
├── doc/
│   └── guide-engine-operations.md  # planner operational reference
├── mcp/
│   └── server.py         # engine-mcp: start_engine, engine_status, reset_engine, work_status (Claude Desktop)
├── recipes/
│   ├── loop-work.yaml   # Standard worker role system prompt
│   └── loop-review.yaml # Standard reviewer role system prompt
└── src/
    ├── orchestrator.py     # Main loop and CLI entry point (--mode worker|reviewer|loop|reset); sole context-window resolver
    ├── gates.py            # Syntax gate and command gates
    ├── approve.py          # Operator command: record and commit an approval
    ├── linter.py            # Layer 1 governance linter: static validation of workspace documents (naming, structure, YAML fields, UUID coupling, internal links)
    └── protocol_checker.py  # Layer 2 protocol checker: multi-document workflow invariant validation (UUID chain integrity, bidirectional coupling, one-to-one constraints, status consistency, lifecycle placement, prompt self-containment)
```

The engine also uses the shared modules in `ai/core/src/` (`ai/core/README.md`): `providers.py` (provider interface: oMLX / OpenAI-compatible, Anthropic; role bindings), `manifest.py` (governance model manifest loader), `scope.py` (write-tool classification and worker write scope), `stages.py` (work-item stage derivation from documents and committed approvals), `mcp_client.py` (MCP stdio connection and tool dispatch) and `parser.py` (Mistral `[TOOL_CALLS]` plain-text parser). `orchestrator.py` and `approve.py` add `ai/core/src/` to the import path; the requirements of these modules are in `ai/core/requirements.txt`, which `requirements.txt` includes.

[Return to Table of Contents](#table-of-contents)

---

## 4.0 Requirements

- Python 3.11+
- oMLX running on `http://127.0.0.1:8000` for roles bound to oMLX
- An API key for roles bound to the Mistral API or the Anthropic API, read from the environment (`api_key_env`) or, on macOS, the login Keychain (`api_key_keychain`); see `doc/guide-engine-operations.md` §3.0
- MCP servers configured in `config.yaml`
- Local model: Devstral Small 2 (6bit or 8bit) — purpose-built for agentic coding and multi-file editing; the engine parser (`parser.py`) is tuned to Mistral's tool-call format, which Devstral uses natively. An optional distinct reviewer model (e.g. Magistral, same Mistral tool-call format) may be configured via `omlx.reviewer_model`

[Return to Table of Contents](#table-of-contents)

---

## 5.0 Installation

Install dependencies into the project virtual environment:

```bash
pip install -r ai/engine/requirements.txt
```

[Return to Table of Contents](#table-of-contents)

---

## 6.0 Configuration

Edit `ai/config.yaml`:

```yaml
omlx:
  base_url: "http://127.0.0.1:8000/v1"
  api_key: "local"
  default_model: "<worker-model-name>"
  reviewer_model: "<reviewer-model-name>"   # optional; falls back to default_model

mcp_servers:
  filesystem:
    command: "/usr/local/bin/npx"
    args:
      - "-y"
      - "@j0hanz/filesystem-mcp@2.5.0"
      - "<allowed-path>"
    env:
      PATH: "/opt/homebrew/opt/node@24/bin:/usr/local/bin:/usr/bin:/bin"

loop:
  max_iterations: 10
  state_dir: "ai/state"

execution:
  max_completion_tokens: null    # opt-in output cap; null = model default
  max_tool_result_chars: null    # opt-in tool-result truncation; null = none
  strict_tactical_brief: false   # true + engine profile: fail fast on missing brief

context:
  context_window: null           # null = per-model entry below, else try the live oMLX query
  budget_warn_pct: 0.80
  budget_abort_pct: 0.95
  model_context_windows:         # per-model entries, used before the live oMLX query
    "<worker-model-name>": 262144
    "<reviewer-model-name>": 131072
```

`orchestrator.py` is the sole context-window resolver: an explicit `context.context_window` override, else the per-model `context.model_context_windows` entry, else a live oMLX admin-API query, else unresolved (change-86c958dd). Set an entry for every API model and for any oMLX model whose live value should not be used.

[Return to Table of Contents](#table-of-contents)

---

## 7.0 Usage

```bash
# Single worker pass
python ai/engine/src/orchestrator.py --mode worker --task ai/workspace/prompt/prompt-abc123.md

# Single reviewer pass
python ai/engine/src/orchestrator.py --mode reviewer --task ai/workspace/prompt/prompt-abc123.md

# Full loop (worker + reviewer cycle)
python ai/engine/src/orchestrator.py --mode loop --task ai/workspace/prompt/prompt-abc123.md
python ai/engine/src/orchestrator.py --mode loop --task "implement the login module"

# Reset engine state after human acceptance
python ai/engine/src/orchestrator.py --mode reset
```

| Flag | Purpose |
|---|---|
| `--mode` | `worker` \| `reviewer` \| `loop` \| `reset` (default: `loop`) |
| `--task` | Task string or path to task file |
| `--model` | Model for all phases (overrides config default) |
| `--worker-model` | Model for work phase only (loop mode) |
| `--reviewer-model` | Model for review phase only (loop mode) |
| `--max-iterations` | Outer loop cycle limit override |
| `--duration` | Wall-clock time limit in hours (default: no limit) |
| `--config` | Path to config.yaml |

**`context-budget.md`** is written automatically by `orchestrator.py` at every startup (before the first phase); no separate invocation is required. It reports context window, thresholds, and recommended `tactical_brief` sizing. The planner reads `ai/state/context-budget.md` before authoring any engine-targeted T03 prompt.

[Return to Table of Contents](#table-of-contents)

---

## 8.0 Recipes

Recipes are YAML files providing role-specific system prompts. The `instructions` field is injected as the system prompt for each inference call.

| Recipe | Role | Purpose |
|---|---|---|
| `loop-work.yaml` | Worker | Makes incremental progress on a code generation task |
| `loop-review.yaml` | Reviewer | Evaluates work and outputs `SHIP` or `REVISE` |
| `audit-work.yaml` | Audit worker | Read-only codebase analysis; accumulates findings in `audit-report.md` |
| `audit-review.yaml` | Audit reviewer | Checks finding quality and coverage; outputs `SHIP` or `REVISE` |

The audit recipes belong to the software-engineering governance model (`ai/governance/software-engineering/recipes/`). The model's `manifest.yaml` maps each run type (`loop`, `audit`) to its recipe pair.

State files are written to `ai/state/` in the project root during loop execution. This directory is ephemeral and excluded from git.

[Return to Table of Contents](#table-of-contents)

---

## 9.0 Testing

Engine tests reside in `tests/engine/` at the framework repository root. Run them in the engine environment:

```bash
python3 -m pytest tests/engine -v
```

The tests use stub model and MCP clients; no oMLX endpoint is required.

[Return to Table of Contents](#table-of-contents)

---

## Version History

| Version | Date | Description |
|---|---|---|
| 1.0 | 2026-03-11 | Initial implementation; replaces Goose AEL; direct MCP + oMLX tool loop |
| 1.1 | 2026-03-11 | Merged ralph-loop.sh into orchestrator.py; added --mode worker\|reviewer\|loop; removed shell script |
| 1.2 | 2026-03-11 | Added tests/ directory: test_parser.py (unit), test_integration.py (Layers 2–4); added Testing section |
| 1.3 | 2026-03-20 | Added budget.py; added --mode reset; updated Configuration and Usage sections; context.models_dir note |
| 1.4 | 2026-03-25 | Added `format_tool_signatures()` to orchestrator.py: injects tool parameter signatures into `{{TOOLS}}` system prompt placeholder to prevent model tool-call hallucination |
| 1.5 | 2026-03-25 | Added `mcp-grep` server to `config.yaml` MCP server definitions |
| 1.6 | 2026-03-31 | Added Devstral model requirement with rationale to Requirements section |
| 1.7 | 2026-04-30 | Updated canonical model quantisation from Q8 to 6bit; memory constraints on M4 Mac Mini (64GB) preclude Q8 with adequate KV headroom |
| 1.8 | 2026-04-30 | Added Tactical Profiles section with comparison table |
| 1.9 | 2026-06-02 | Added audit-work.yaml and audit-review.yaml to Structure and Recipes; added `--duration` and `--max-iterations` to CLI flags table |
| 2.0 | 2026-06-14 | Relocated loop state to ai/state/ralph/ (config.yaml, profile table, usage examples); workspace/ → ai/workspace/ in command examples |
| 2.1 | 2026-06-16 | Updated Testing section: removed stale framework/ pytest paths; tests moved to deprecated/skel/; updated Configuration note |
| 2.2 | 2026-06-16 | Added linter.py and protocol_checker.py to §3.0 Structure; updated §2.0 profile filename reference: mlx_devstral_small_2_2512_Q8.md → mlx_devstral_small_2_2512_6bit.md; added section numbering throughout; added Created timestamp |
| 2.3 | 2026-07-02 | Rescoped §7.0 budget.py usage note to AEL-targeted T04 prompts only (issue-713437bc) |
| 2.4 | 2026-07-16 | Removed budget.py (retired, change-d42e64a9): §3.0 structure entry removed; §6.0 config example rewritten (reviewer_model, execution.* controls, model_context_windows, removed models_dir); §7.0 invocation and explanatory note replaced with the automatic context-budget.md write. §4.0: noted 8bit and optional reviewer_model |
| 2.5 | 2026-09-25 | change-5bcd46ad: layout and terminology migration (engine and governance paths; AEL → engine, Ralph Loop → loop, ael-mcp → engine-mcp) |
| 2.6 | 2026-09-29 | Profile file name corrected: claude.md → claude-code.md |
| 2.7 | 2026-10-01 | §3.0 structure: providers.py, manifest.py, gates.py added; audit recipes moved to the governance model; §8.0 run types (change-53c6f252, change-e58fd295) |
| 2.8 | 2026-10-01 | §3.0 structure: scope.py added (change-bdc6820f) |
| 2.9 | 2026-10-01 | §3.0 structure: stages.py and approve.py added (change-ee5357ec) |
| 2.10 | 2026-10-01 | §3.0: engine-mcp work_status (change-793992ae) |
| 2.11 | 2026-10-01 | Terminology: Strategic Domain → planner, Tactical Domain → worker and reviewer (change-155cc014) |
| 2.12 | 2026-10-01 | §2.0 heading: Worker/Reviewer Profiles (audit-14e05e35 M-03, change-82dbf16a) |
| 2.13 | 2026-10-14 | §1.0, §2.0, §4.0: per-role providers (oMLX, Mistral API, Anthropic API) replace the oMLX-only wording; API key sources (change-53c6f252, change-7d953510) |
| 2.14 | 2026-11-06 | §6.0: context-window order, per-model entry before the live query (change-86c958dd) |
| 2.15 | 2026-12-03 | §3.0 structure: six shared modules moved to `ai/core/src/` (change-3ea20c48) |

---

Copyright (c) 2026 William Watson. MIT License.
