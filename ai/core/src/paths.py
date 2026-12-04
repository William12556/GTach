"""
Engine state folder rule (design-7d400678 §13.0; change-12dc7ae4).

The engine keeps its run state in loop.state_dir of ai/config.yaml, else
ai/state. engine-mcp and the web GUI read the rule from here, so both agree
on where the state lives. The semantics are those of engine-mcp's former
_state_dir_from_config (change-793992ae, L-01): any exception reading or
parsing the file gives the default. This module imports no other framework
component (ai/core/README.md §2.0).
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml

DEFAULT_STATE_REL = "ai/state"
CONFIG_REL = "ai/config.yaml"


def state_dir_rel(config_path: str | os.PathLike) -> str:
    """loop.state_dir from the YAML file if a non-empty string, else 'ai/state'."""
    try:
        data = yaml.safe_load(Path(config_path).read_text()) or {}
        value = (data.get("loop") or {}).get("state_dir")
    except Exception:
        value = None
    return str(value) if isinstance(value, str) and value.strip() else DEFAULT_STATE_REL


def state_dir(project_root: str | os.PathLike) -> Path:
    """The absolute state folder of the project, from <project_root>/ai/config.yaml."""
    root = Path(project_root).absolute()
    return root / state_dir_rel(root / CONFIG_REL)
