"""
Atomic file replacement (design-7d400678 §9.1, NFR-05; change-e534ddb0).

write_atomic() writes a temporary file beside the target and moves it into
place with os.replace, so a reader sees the previous content or the new
content, never a partial file. It follows the rules of the engine's own
helper (orchestrator._write_atomic, change-d4f527e7 and change-f68d51c2),
which stays unchanged: an exclusive temporary name from tempfile.mkstemp, the
permission bits of an existing regular target kept, 0o666 masked by the
umask for a new file, and the temporary file removed on any failure.
"""

from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path


def _target_mode(path: str) -> int:
    """The bits of an existing regular file at path (lstat), else 0o666 & ~umask."""
    try:
        st = os.lstat(path)
    except OSError:
        st = None
    if st is not None and stat.S_ISREG(st.st_mode):
        return stat.S_IMODE(st.st_mode)
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


def write_atomic(path: str | Path, data: str | bytes) -> None:
    """
    Replace path with data (change-e534ddb0, FR-04).

    A str is written as UTF-8. The temporary file is created in the target's
    directory with prefix '.<name>.' and suffix '.tmp'; on any exception it
    is removed and the exception re-raised. A symlink at path is replaced,
    not followed.
    """
    path = os.fspath(path)
    payload = data.encode("utf-8") if isinstance(data, str) else bytes(data)
    fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(path) or ".",
                                    prefix=f".{os.path.basename(path)}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_path, _target_mode(path))
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise
