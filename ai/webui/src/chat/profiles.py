"""
Chat profiles (design-7d400678 §10.4; requirements FR-03-08, DEP-05; change-e534ddb0).

A profile holds a system prompt and sampling values. Work item 2b1 offers
two: System Default (no system prompt, no sampling) and the governance
model's planner profile, <model_dir>/planner-profile.yaml:

    name: "..."            # non-empty string
    prompt: |              # string, or
    prompt_file: x.md      # a file inside the model folder
    sampling: {temperature: 0.3, top_p: 0.95}   # optional; keys of providers.SAMPLING_KEYS

The planner profile is read-only. An invalid file raises ProfileError naming
the file and the field; a missing file means no planner profile.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from typing import Any

import yaml

from providers import SAMPLING_KEYS

PROFILE_FILE = "planner-profile.yaml"
SYSTEM_DEFAULT = "System Default"


class ProfileError(Exception):
    """Invalid planner profile. The message names the file and the field."""


@dataclass
class Profile:
    name: str
    prompt: str | None = None
    sampling: dict[str, float | int] = field(default_factory=dict)
    read_only: bool = True   # 2b1 edits no profile; project profiles follow in 2b2
    kind: str = "system"     # system, planner

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def system_default() -> Profile:
    """System Default: no system prompt, no sampling values (the model's own settings)."""
    return Profile(name=SYSTEM_DEFAULT)


def _err(path: str, field_name: str, message: str) -> ProfileError:
    return ProfileError(f"{path}: {field_name}: {message}")


def _inside(folder: str, path: str) -> bool:
    folder = os.path.realpath(folder)
    target = os.path.realpath(path)
    return target != folder and os.path.commonpath([folder, target]) == folder


def load_profile(path: str, model_dir: str) -> Profile:
    """Read and validate one planner profile file."""
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        first = (str(e).splitlines() or [type(e).__name__])[0] or type(e).__name__
        raise _err(path, "file", f"cannot be read: {first}") from None
    if not isinstance(data, dict):
        raise _err(path, "file", "must be a mapping")

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise _err(path, "name", "must be a non-empty string")

    has_prompt, has_file = "prompt" in data, "prompt_file" in data
    if has_prompt and has_file:
        raise _err(path, "prompt", "give prompt or prompt_file, not both")
    if has_prompt:
        prompt = data["prompt"]
        if not isinstance(prompt, str):
            raise _err(path, "prompt", "must be a string")
    elif has_file:
        rel = data["prompt_file"]
        if not isinstance(rel, str) or not rel.strip():
            raise _err(path, "prompt_file", "must be a non-empty string")
        target = os.path.join(model_dir, rel)
        if os.path.isabs(rel) or not _inside(model_dir, target):
            raise _err(path, "prompt_file", f"must name a file inside {model_dir}")
        try:
            with open(target, encoding="utf-8") as f:
                prompt = f.read()
        except (OSError, UnicodeDecodeError) as e:
            raise _err(path, "prompt_file", f"cannot be read: {type(e).__name__}") from None
    else:
        raise _err(path, "prompt", "prompt or prompt_file is required")

    sampling_raw = data.get("sampling")
    sampling: dict[str, float | int] = {}
    if sampling_raw is not None:
        if not isinstance(sampling_raw, dict):
            raise _err(path, "sampling", "must be a mapping")
        for key, value in sampling_raw.items():
            if key not in SAMPLING_KEYS:
                raise _err(path, f"sampling.{key}",
                           f"not a sampling key; use {', '.join(SAMPLING_KEYS)}")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise _err(path, f"sampling.{key}", "must be a number")
            sampling[key] = value

    return Profile(name=name, prompt=prompt, sampling=sampling, read_only=True, kind="planner")


def planner_profile(manifest: Any) -> Profile | None:
    """The governance model's planner profile, or None when the file is missing."""
    path = os.path.join(manifest.model_dir, PROFILE_FILE)
    if not os.path.exists(path):
        return None
    return load_profile(path, manifest.model_dir)


def profiles(manifest: Any) -> list[Profile]:
    """[System Default, the planner profile if present]. Raises ProfileError."""
    out = [system_default()]
    planner = planner_profile(manifest)
    if planner is not None:
        out.append(planner)
    return out


def default_profile(available: list[Profile]) -> Profile:
    """The default of new sessions: the planner profile, else System Default."""
    return next((p for p in available if p.kind == "planner"), available[0])
