"""Tee stdout/stderr to a per-run log file under <data>/logs/."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path


class _Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, data: str) -> int:
        for s in self.streams:
            try:
                s.write(data)
                s.flush()
            except Exception:
                pass
        return len(data)

    def flush(self) -> None:
        for s in self.streams:
            try:
                s.flush()
            except Exception:
                pass


def start_run_log(data_dir: Path, prefix: str = "run") -> Path:
    """Begin tee to data_dir/logs/<prefix>_YYYYMMDD_HHMMSS.log. Returns path."""
    log_dir = Path(data_dir) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = log_dir / f"{prefix}_{stamp}.log"
    fh = path.open("a", encoding="utf-8")
    fh.write(f"=== {prefix} started {datetime.now().isoformat()} ===\n")
    fh.flush()
    sys.stdout = _Tee(sys.__stdout__, fh)  # type: ignore[assignment]
    sys.stderr = _Tee(sys.__stderr__, fh)  # type: ignore[assignment]
    print(f"[log] writing to {path}")
    return path
