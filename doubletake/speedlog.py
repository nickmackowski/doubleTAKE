"""A small speed log for test builds: how long the slow things take on the tablet itself
(start-up, pictures made, exports, copies), to find the next slow spot from real use.

Written only in test builds (a version with "~test" in it), to <data dir>/timings.log, one
line each: the time, what, the seconds, and a detail. Kept under 1 MB (the older half goes).
"""

from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from pathlib import Path

from . import __version__

MAX_BYTES = 1_000_000
_lock = threading.Lock()
_file: Path | None = None


def on() -> bool:
    return "~test" in __version__


def start(data_dir) -> None:
    global _file
    _file = Path(data_dir) / "timings.log" if on() else None


def note(what: str, seconds: float, detail: str = "") -> None:
    if _file is None:
        return
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {what:<18} {seconds:8.3f} s  {detail}".rstrip() + "\n"
    with _lock:
        try:
            _file.parent.mkdir(parents=True, exist_ok=True)
            if _file.is_file() and _file.stat().st_size > MAX_BYTES:
                kept = _file.read_text(errors="replace")[-MAX_BYTES // 2:]
                _file.write_text(kept[kept.find("\n") + 1:])
            with _file.open("a") as fh:
                fh.write(line)
        except OSError:
            pass  # only a help: never in the way


@contextmanager
def timed(what: str, detail: str = ""):
    t0 = time.monotonic()
    try:
        yield
    finally:
        note(what, time.monotonic() - t0, detail)


def since_boot() -> float | None:
    """Seconds since the tablet was switched on (for start-up to ready)."""
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return None
