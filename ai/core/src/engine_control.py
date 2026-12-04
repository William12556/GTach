"""
Read-only engine status (design-7d400678 §7.1 v1.3, §13.0, §14.0; change-1577d969).

Shared by engine-mcp and the web GUI. The engine status follows the engine's
run record run.json with the rules Overwatch applies (change-b8a6c445,
change-86c958dd); Overwatch keeps its own copy until its removal. The
context-budget reading follows Overwatch's _read_budget. engine-mcp uses
present_state_files, shipped and blocked; its liveness probe with process
handles stays in engine-mcp. Start, stop and reset follow in increment 3.

This module imports no other framework component (ai/core/README.md §2.0).
"""

from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path
from typing import Any, Callable

# change-1577d969: engine-mcp's list of state files reported by engine_status
STATE_FILES = [
    "task.md",
    "iteration.txt",
    "work-summary.txt",
    "work-complete.txt",
    "review-result.txt",
    "review-feedback.txt",
    ".complete",
    ".timeout",
    "BLOCKED.md",
    "awaiting-approval.md",
    "context-budget.md",
    "mcp-run.json",
]

RUN_RECORD = "run.json"
BUDGET_FILE = "context-budget.md"


def present_state_files(state_dir: str | os.PathLike) -> list[str]:
    """The names of STATE_FILES that exist in state_dir, in list order."""
    folder = Path(state_dir)
    return [f for f in STATE_FILES if (folder / f).exists()]


def shipped(state_dir: str | os.PathLike) -> bool:
    """True when .complete is a regular file, not a symlink (change-82dbf16a F4-01)."""
    marker = Path(state_dir) / ".complete"
    return marker.is_file() and not marker.is_symlink()


def blocked(state_dir: str | os.PathLike) -> bool:
    """True when BLOCKED.md exists."""
    return (Path(state_dir) / "BLOCKED.md").exists()


def pid_alive(pid: int) -> bool:
    """
    True if a process with pid exists (Overwatch's _pid_alive semantics).

    os.kill(pid, 0) sends no signal; it only checks the process exists.
    PermissionError means the process exists under another user. A pid of
    0 or below names a process group, not a process, and a pid outside the
    platform's range raises OverflowError; both are treated as not alive.
    """
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False
    return True


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip() if path.exists() else None
    except Exception:  # noqa: BLE001
        return None


def _valid_record(state_dir: Path) -> tuple[bool, dict | None]:
    """(run.json exists, the record if valid): pid an int (not bool), ended null or a string."""
    path = state_dir / RUN_RECORD
    if not path.exists():
        return False, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return True, None
    if (isinstance(data, dict)
            and isinstance(data.get("pid"), int) and not isinstance(data.get("pid"), bool)
            and (data.get("ended") is None or isinstance(data.get("ended"), str))):
        return True, data
    return True, None


def engine_state(state_dir: str | os.PathLike,
                 pid_alive: Callable[[int], bool] = pid_alive) -> dict[str, Any]:
    """
    The engine status of a state folder, with Overwatch's rules.

    Precedence, first match wins: valid record with ended null and a live pid
    → running; BLOCKED.md → blocked; .complete → ship; valid record otherwise
    → ended; invalid record, or task.md without run.json → unknown; otherwise
    → idle. With a valid record that is not live, BLOCKED.md and .complete
    count only when the marker's mtime is not earlier than the record's
    started time (whole seconds); an older marker gives ended. When started
    is absent or cannot be parsed, the precedence is unchanged.

    Returns status, iteration, task_ref, task_file, rc, blocked_detail and
    has_run_record. pid_alive is injectable for tests.
    """
    folder = Path(state_dir)
    out: dict[str, Any] = {"status": "idle", "iteration": None, "task_ref": None, "task_file": None,
                           "rc": None, "blocked_detail": None, "has_run_record": False}
    if not folder.is_dir():
        return out

    blocked_content = _read_text(folder / "BLOCKED.md")
    complete_content = _read_text(folder / ".complete")
    task_present = (folder / "task.md").exists()
    record_present, record = _valid_record(folder)
    live = record is not None and record.get("ended") is None and pid_alive(record["pid"])

    # change-1577d969 (Overwatch change-86c958dd): a marker older than the
    # record's start belongs to an earlier run. started_ts None: no check.
    started_ts: int | None = None
    if record is not None and not live:
        try:
            started_ts = int(datetime.datetime.fromisoformat(record["started"]).timestamp())
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            started_ts = None

    def current(name: str) -> bool:
        if started_ts is None:
            return True
        try:
            return int((folder / name).stat().st_mtime) >= started_ts
        except OSError:
            return True

    if live:
        status = "running"
    elif blocked_content is not None and current("BLOCKED.md"):
        status = "blocked"
    elif complete_content is not None and current(".complete"):
        status = "ship"
    elif record is not None:
        status = "ended"
    elif record_present or task_present:
        status = "unknown"
    else:
        status = "idle"

    iteration: int | None = None
    iter_txt = _read_text(folder / "iteration.txt")
    if iter_txt:
        try:
            iteration = int(iter_txt)
        except ValueError:
            pass

    task_file = task_ref = rc = None
    if record is not None:
        if isinstance(record.get("task_file"), str):
            task_file = record["task_file"]
        if isinstance(record.get("rc"), int) and not isinstance(record.get("rc"), bool):
            rc = record["rc"]
        task_ref = os.path.basename(task_file) if task_file else "text task"

    out.update(status=status, iteration=iteration, task_ref=task_ref, task_file=task_file, rc=rc,
               # an earlier run's BLOCKED.md is not shown while ended or running (change-d4f527e7)
               blocked_detail=blocked_content if status == "blocked" else None,
               has_run_record=record is not None)
    return out


def _percent(pattern: str, text: str) -> float | None:
    m = re.search(pattern, text)
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def read_budget(state_dir: str | os.PathLike) -> dict[str, Any]:
    """
    The context budget of context-budget.md, with Overwatch's rules.

    No file → present false, status unknown. An unreadable file → unknown.
    No initial-load percentage (a static report) → ok without a percentage.
    Otherwise abort when initial ≥ abort, warn when initial ≥ warn, else ok.
    """
    path = Path(state_dir) / BUDGET_FILE
    if not path.exists():
        return {"present": False, "status": "unknown", "initial_pct": None}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return {"present": True, "status": "unknown", "initial_pct": None}

    initial = _percent(r"Estimated tokens at task start:.*?\((\d+(?:\.\d+)?)%", text)
    if initial is None:
        return {"present": True, "status": "ok", "initial_pct": None}
    warn = _percent(r"Warn at:.*?\((\d+(?:\.\d+)?)%\)", text)
    abort = _percent(r"Abort at:.*?\((\d+(?:\.\d+)?)%\)", text)
    if abort is not None and initial >= abort:
        status = "abort"
    elif warn is not None and initial >= warn:
        status = "warn"
    else:
        status = "ok"
    return {"present": True, "status": status, "initial_pct": initial}
