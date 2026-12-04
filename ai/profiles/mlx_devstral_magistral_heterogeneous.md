Created: 2026 July 16

# Implementation Profile: Apple Silicon + MLX (Heterogeneous — Devstral Worker / Magistral Reviewer)

---

## Table of Contents

- [1.0 Overview](#10-overview)
- [2.0 Placeholder Mappings](#20-placeholder-mappings)
- [3.0 Planner](#30-planner)
- [4.0 Worker and Reviewer](#40-worker-and-reviewer)
- [5.0 Tool-Calling Behaviour](#50-tool-calling-behaviour)
- [6.0 Engine](#60-engine)
- [7.0 Model Selection](#70-model-selection)
- [8.0 Project Setup](#80-project-setup)
- [Version History](#version-history)

---

## 1.0 Overview

This profile maps governance abstract placeholders to a heterogeneous Apple Silicon MLX setup: a Devstral worker and a Magistral reviewer, both served locally by oMLX and driven by the engine orchestrator. It requires Apple M-series hardware with sufficient unified memory to hold both models (see [7.0 Model Selection](#70-model-selection)).

| Concern | Implementation |
|---|---|
| Planner | Claude Desktop (preferred) |
| Worker | Devstral Small 2 2512 8bit via oMLX + engine |
| Reviewer | Magistral Small 2509 6bit via oMLX + engine |
| Engine mechanism | Engine orchestrator / loop |

Rationale: the worker performs synthesis (code generation, multi-file editing); the reviewer performs verification. Using a distinct reasoning model for review provides heterogeneity without changing the worker. Both models are Mistral-family (`mistral3`), so the engine parser applies to both.

[Return to Table of Contents](#table-of-contents)

---

## 2.0 Placeholder Mappings

| Placeholder | Resolved Value |
|---|---|
| `<tactical_context>` | `ai/context.md` |

`<tactical_config>/` and `<skills_dir>/` do not apply to this profile. Engine configuration is in `ai/config.yaml`; recipes are in `ai/engine/recipes/` and `ai/governance/<model>/recipes/`, mapped by the model's `manifest.yaml`.

[Return to Table of Contents](#table-of-contents)

---

## 3.0 Planner

**Preferred implementation:** Claude Desktop

Any frontier model with sufficient reasoning capability may substitute. The planner role requires: planning, governance interpretation, design creation, prompt authoring, and validation.

[Return to Table of Contents](#table-of-contents)

---

## 4.0 Worker and Reviewer

**Worker:** Devstral Small 2 2512 8bit via oMLX + engine orchestrator
**Reviewer:** Magistral Small 2509 6bit via oMLX + engine orchestrator

**Hardware requirement:** Apple M-series chip. Both models resident require approximately 43 GB; 64 GB unified memory is recommended. On 48 GB, oMLX TTL eviction reloads the inactive model each phase transition, adding reload latency.

**Inference server:**

```bash
omlx serve --model-dir /path/to/ai-models
```

The server exposes an OpenAI-compatible endpoint at `http://localhost:8000/v1`.

**Model downloads:**

```python
from huggingface_hub import snapshot_download
# Worker
snapshot_download(
    repo_id="mlx-community/mistralai_Devstral-Small-2-24B-Instruct-2512-MLX-8Bit",
    local_dir="/path/to/ai-models/mistralai_Devstral-Small-2-24B-Instruct-2512-MLX-8Bit"
)
# Reviewer
snapshot_download(
    repo_id="mlx-community/Magistral-Small-2509-MLX-6bit",
    local_dir="/path/to/ai-models/Magistral-Small-2509-MLX-6bit"
)
```

Use Python 3.11+. Confirm each repo id against the served id reported by oMLX `/v1/models` before relying on it.

**Engine config** (`ai/config.yaml`):

```yaml
omlx:
  base_url: http://127.0.0.1:8000/v1
  api_key: local
  default_model: mistralai_Devstral-Small-2-24B-Instruct-2512-MLX-8Bit
  reviewer_model: Magistral-Small-2509-MLX-6bit

context:
  model_context_windows:
    mistralai_Devstral-Small-2-24B-Instruct-2512-MLX-8Bit: 262144
    Magistral-Small-2509-MLX-6bit: 131072
```

The worker uses `default_model`; the reviewer uses `reviewer_model`. Per-role resolution precedence is: CLI flag (`--worker-model` / `--reviewer-model`) > config key (`worker_model` / `reviewer_model`) > `default_model`. Each model id must match the id reported by oMLX `/v1/models` exactly.

Setup guides: [Devstral](../../docs/setup-apple-silicon-mlx.md) (worker) and [Magistral](../../docs/setup-apple-silicon-mlx-magistral.md) (reviewer).

[Return to Table of Contents](#table-of-contents)

---

## 5.0 Tool-Calling Behaviour

Both models are Mistral-family (`mistral3`) and emit Mistral-format tool calls, which the engine parser (`ai/core/src/parser.py`) handles. The orchestrator owns the full tool dispatch loop; tool calls are parsed from model output and dispatched directly via the Python MCP SDK.

Reviewer verdict parsing was verified for Magistral (clean `SHIP` / `REVISE` leading token; reasoning not leaked into content despite `enable_thinking: true`). Native reviewer tool-calling (reading files; the verdict is the final response, the review phase cannot write) is expected on the `mistral3` family basis and should be confirmed on the first real review phase.

Name tools explicitly in recipe prompts; use imperative phrasing.

[Return to Table of Contents](#table-of-contents)

---

## 6.0 Engine

**Implementation:** engine orchestrator / loop

State directory: `ai/state/` (ephemeral, per-task)

**Prerequisites:**
- oMLX running on `localhost:8000` with both models available
- Engine dependencies installed: `pip install -r ai/engine/requirements.txt`
- `ai/config.yaml` configured with `default_model` and `reviewer_model`

**Invocation:**

```bash
python ai/engine/src/orchestrator.py --mode loop --task ai/workspace/prompt/prompt-<uuid>-<n>.md
```

The worker and reviewer models are resolved from config; no per-run model flags are required. Worker and reviewer roles differ by model here, not only by prompt engineering.

[Return to Table of Contents](#table-of-contents)

---

## 7.0 Model Selection

| Role | Model | Quantisation | Approx. Memory |
|---|---|---|---|
| Worker | Devstral Small 2 2512 | 8bit | ~23.5 GB |
| Reviewer | Magistral Small 2509 | 6bit | ~19.5 GB |
| Both resident | — | — | ~43 GB |

Context windows (forced via `model_context_windows`): Devstral 262144 (vendor-validated; overrides the unvalidated 393216 live RoPE ceiling); Magistral 131072 (model `config.json`).

[Return to Table of Contents](#table-of-contents)

---

## 8.0 Project Setup

**.gitignore additions:**

```
# MLX profile - Worker and Reviewer
ai/state/
```

**Setup guides:**
- [Apple Silicon + MLX Setup Guide (Devstral)](../../docs/setup-apple-silicon-mlx.md)
- [Apple Silicon + MLX Setup Guide (Magistral)](../../docs/setup-apple-silicon-mlx-magistral.md)

[Return to Table of Contents](#table-of-contents)

---

## Version History

| Version | Date | Description |
|---|---|---|
| 1.0 | 2026-07-16 | Initial document; heterogeneous Devstral (worker, 8bit) / Magistral (reviewer, 6bit) profile |
| 1.1 | 2026-09-23 | Setup-guide links corrected: ../../../docs/ → ../../docs/ |
| 1.2 | 2026-09-25 | change-5bcd46ad: layout and terminology migration (engine and governance paths; AEL → engine, Ralph Loop → loop, ael-mcp → engine-mcp) |
| 1.3 | 2026-10-01 | Recipe location: governance model recipes and manifest run types (change-e58fd295) |
| 1.4 | 2026-10-01 | Terminology: Strategic Domain → planner, Tactical Domain → worker and reviewer (change-155cc014) |
| 1.5 | 2026-10-01 | TOC anchor for §6.0 corrected (audit-14e05e35 L-05, change-82dbf16a); reviewer verdict wording (follow-up F-06) |
| 1.6 | 2026-12-03 | §5.0: parser path moved to `ai/core/src/` (change-3ea20c48) |

---

Copyright (c) 2026 William Watson. MIT License.
