"""Short-lived cycle logs — clear to empty every 5000 lines; prune old cycle files."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

DEFAULT_LOG_DIR = Path(__file__).resolve().parent / "logs"
DEFAULT_KEEP = 10
DEFAULT_MAX_LINES = 5000
LOG_GLOB = "cycle_*.log"


def prune_cycle_logs(log_dir: Path | None = None, keep: int = DEFAULT_KEEP) -> list[Path]:
    """Delete oldest cycle_*.log files beyond `keep`. Returns deleted paths."""
    directory = Path(log_dir or DEFAULT_LOG_DIR)
    if not directory.is_dir():
        return []
    keep_n = max(0, int(keep))
    files = sorted(
        directory.glob(LOG_GLOB),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    deleted: list[Path] = []
    for old in files[keep_n:]:
        try:
            old.unlink()
            deleted.append(old)
        except OSError:
            pass
    return deleted


def start_cycle_log(
    log_dir: Path | None = None,
    *,
    keep: int = DEFAULT_KEEP,
    prefix: str = "cycle",
) -> Path:
    """Create logs/<prefix>_YYYYMMDD_HHMMSS_<ms>.log, prune older files, return path."""
    directory = Path(log_dir or DEFAULT_LOG_DIR)
    directory.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    stamp = now.strftime("%Y%m%d_%H%M%S") + f"_{now.microsecond // 1000:03d}"
    path = directory / f"{prefix}_{stamp}.log"
    n = 1
    while path.exists():
        path = directory / f"{prefix}_{stamp}_{n}.log"
        n += 1
    path.touch()
    prune_cycle_logs(directory, keep=keep)
    return path


class CycleLogWriter:
    """
    Append until `max_lines` (default 5000), then clear the file to 0 lines and
    start again. One truncate per chunk — no per-line rewrite overhead.
    """

    def __init__(self, path: Path | None, *, max_lines: int = DEFAULT_MAX_LINES):
        self.path = Path(path) if path else None
        self.max_lines = max(1, int(max_lines))
        self._lines_in_chunk = 0
        self._total_written = 0
        self._reset_count = 0
        self._fh = None
        if self.path:
            self._fh = open(self.path, "w", encoding="utf-8")

    def writeln(self, text: str = "") -> None:
        if not self.path:
            return

        if self._lines_in_chunk >= self.max_lines:
            self._reset_file()

        if not self._fh:
            try:
                self._fh = open(self.path, "a", encoding="utf-8")
            except Exception:
                return

        try:
            self._fh.write(text + "\n")
            self._fh.flush()
            self._lines_in_chunk += 1
            self._total_written += 1
        except Exception:
            pass

    def _reset_file(self) -> None:
        """Clear file to 0 lines and start a new chunk."""
        self._reset_count += 1
        try:
            if self._fh:
                self._fh.close()
                self._fh = None
            with open(self.path, "w", encoding="utf-8") as fh:
                fh.write(
                    f"# Log reset #{self._reset_count}: cleared after {self.max_lines} lines "
                    f"(total written this cycle: {self._total_written})\n"
                )
            self._fh = open(self.path, "a", encoding="utf-8")
            self._lines_in_chunk = 1  # header counts toward next cap? User said 0 lines then start writing.
            # Header is metadata — don't count it toward the 5000 content lines.
            self._lines_in_chunk = 0
        except Exception:
            self._fh = None
            self._lines_in_chunk = 0

    def flush(self) -> None:
        if self._fh:
            try:
                self._fh.flush()
            except Exception:
                pass

    def close(self) -> None:
        try:
            self.flush()
        finally:
            if self._fh:
                try:
                    self._fh.close()
                except Exception:
                    pass
                self._fh = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False
