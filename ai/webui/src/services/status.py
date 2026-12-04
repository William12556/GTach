"""
Status service of the Dashboard (design-7d400678 §7.1; requirements FR-08-01
to FR-08-04, read-only part; change-1577d969).

Engine and context budget from ai/core/src/engine_control.py, git counts
from git read commands (git status, git rev-list), and the Waiting for you
list, pipeline counts and notices from the work items service. No model
call (NFR-06), no write. Only what work item 1c can compute is returned:
no planner card, activity or proposals (operator decision 2026-12-03).
"""

from __future__ import annotations

import datetime
import time
from pathlib import Path
from typing import Any

import engine_control
import paths
from services import Cache
from services import items as items_service

BUDGET_NOTICE_PCT = 80

_cache = Cache()


def git_info(project_root: str | Path) -> dict[str, Any]:
    """{repository, changed (git status --porcelain entries), unpushed (@{upstream}..HEAD or None)}."""
    proc = items_service.run_git(project_root, "rev-parse", "--is-inside-work-tree")
    if proc is None or proc.returncode != 0 or proc.stdout.strip() != "true":
        return {"repository": False, "changed": 0, "unpushed": None}
    status = items_service.run_git(project_root, "status", "--porcelain")
    changed = len([ln for ln in status.stdout.splitlines() if ln.strip()]) \
        if status is not None and status.returncode == 0 else 0
    ahead = items_service.run_git(project_root, "rev-list", "--count", "@{upstream}..HEAD")
    unpushed = None
    if ahead is not None and ahead.returncode == 0 and ahead.stdout.strip().isdigit():
        unpushed = int(ahead.stdout.strip())
    return {"repository": True, "changed": changed, "unpushed": unpushed}


def _label(item: dict[str, Any]) -> str:
    return f"{item['uuid']} {item['title']}".rstrip()


def _days_since(iso: str, now: float) -> int:
    return int((now - datetime.datetime.fromisoformat(iso).timestamp()) // 86400)


def dashboard(project_root: str | Path, manifest, work: dict[str, Any] | None = None,
              now: float | None = None) -> dict[str, Any]:
    """
    Engine, budget, git, waiting, pipeline and notices. work is a result of
    items_service.items(); computed when not given.
    """
    now = time.time() if now is None else now
    work = items_service.items(project_root, manifest) if work is None else work
    state_dir = paths.state_dir(project_root)
    engine = engine_control.engine_state(state_dir)
    budget = engine_control.read_budget(state_dir)
    git = git_info(project_root)
    all_items = work["items"]
    # change-b572aa29: closed items add no Waiting for you entry and no notice.
    open_items = [it for it in all_items if not it["closed"]]

    waiting: list[dict[str, Any]] = []
    for it in open_items:
        na = it["next_action"]
        if na["who"] == "You" and na["what"].startswith("approve "):
            stage = na["what"][len("approve "):]
            waiting.append({"kind": "approval", "uuid": it["uuid"],
                            "text": f"Approve {stage} of {_label(it)}"})
    for it in open_items:
        na = it["next_action"]
        if na["who"] == "Engine" and na["what"] == "run the loop":
            waiting.append({"kind": "ready", "uuid": it["uuid"], "text": f"Ready to run: {_label(it)}"})
    if engine["status"] == "blocked":
        # without a run record no task is named (engine_control: task_ref None)
        ref = f": {engine['task_ref']}" if engine["task_ref"] else ""
        waiting.append({"kind": "blocked", "text": f"Engine run BLOCKED{ref}"})
    if git["changed"] > 0:
        waiting.append({"kind": "uncommitted", "text": f"{git['changed']} uncommitted changes"})
    if git["unpushed"]:
        waiting.append({"kind": "unpushed", "text": f"{git['unpushed']} commits not pushed"})

    pipeline = [{"stage": st.id, "count": sum(1 for it in open_items if it["current_stage"] == st.id)}
                for st in manifest.stages]
    pipeline.append({"stage": "complete",
                     "count": sum(1 for it in open_items if it["current_stage"] is None)})

    notices: list[str] = []
    pct = budget["initial_pct"]
    if pct is not None and pct >= BUDGET_NOTICE_PCT:
        notices.append(f"Engine context budget at {pct:g} %")
    for it in open_items:
        if it["inactive"] and it["last_activity"]:
            notices.append(f"{_label(it)}: no activity for {_days_since(it['last_activity'], now)} days")
    for it in open_items:
        notices.extend(it["anomalies"])
    notices.extend(work["warnings"])

    return {"engine": engine, "budget": budget, "git": git, "waiting": waiting,
            "pipeline": pipeline, "notices": notices}


def cached_dashboard(project_root: str | Path, hub, manifest_fn) -> dict[str, Any]:
    """dashboard() cached until the hub's next state event for workspace, engine or config (FR-05)."""
    def compute() -> dict[str, Any]:
        manifest = manifest_fn()
        work = items_service.cached_items(project_root, hub, lambda: manifest)
        return dashboard(project_root, manifest, work)
    return _cache.get(project_root, hub, compute)
