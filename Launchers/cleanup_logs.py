#!/usr/bin/env python3
"""Weekly log cleanup on both disks (Wednesday 04:00) (user 2026-12-26: "we need some cleanup process" - logs and screenshots pile up).

Runs with the weekly cache cleanup (cleanup_caches_daily.sh). Rules:
  1. Per-run log files (*.log, *.out, *.err) not changed for KEEP_DAYS days -> deleted.
  2. Growing logs (one file every run appends to) bigger than TRIM_AT_MB -> cut to their last KEEP_TAIL_MB
     (newest lines kept, a note at the top says when it was trimmed).
  3. Screenshots (*.png, *.jpg) inside log / shots / screenshots folders older than KEEP_DAYS days -> deleted.
Never touched: databases, CSV / Excel, data folders, code, READMEs, browser profiles, the GitHub mirror
(/Volumes/Seagate/MacBook_disk), anything outside the project folders, and files changed in the last 10 minutes.
    python3 cleanup_logs.py --dry-run     # only count
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOTS = [Path("/Volumes/Seagate/Claudes"), Path("/Volumes/Seagate/Launchers"), Path.home() / "Downloads" / "Claudes"]
SKIP_PARTS = {"MacBook_disk", ".git", ".git_local_history", "node_modules", ".venv", "venv", "__pycache__"}
KEEP_DAYS = 14
TRIM_AT_MB = 5
KEEP_TAIL_MB = 2
LOG_EXT = {".log", ".out", ".err"}
IMG_EXT = {".png", ".jpg", ".jpeg"}
IMG_DIR_HINTS = ("logs", "log", "shots", "screenshots", "logs_and_reports")
DRY = "--dry-run" in sys.argv


def is_profile(p: Path) -> bool:
    return any(x in part.lower() for part in p.parts for x in ("profile", "user_data"))


def in_log_folder(p: Path) -> bool:
    return any(part.lower() in IMG_DIR_HINTS or part.lower().startswith("logs") for part in p.parts[:-1])


def trim(p: Path, size: int) -> int:
    keep = KEEP_TAIL_MB * 1024 * 1024
    with open(p, "rb") as f:
        f.seek(max(0, size - keep))
        tail = f.read()
    nl = tail.find(b"\n")
    tail = tail[nl + 1:] if 0 <= nl < 4096 else tail
    head = f"--- trimmed {time.strftime('%Y-%m-%d %H:%M')} by Launchers/cleanup_logs.py: older lines removed, last {KEEP_TAIL_MB} MB kept ---\n".encode()
    if not DRY:
        with open(p, "wb") as f:
            f.write(head + tail)
    return size - len(tail)


def main() -> int:
    now = time.time()
    old_cut, busy_cut = now - KEEP_DAYS * 86400, now - 600
    n_del = n_img = n_trim = 0
    b_del = b_img = b_trim = 0
    for root in ROOTS:
        if not root.is_dir():
            continue
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP_PARTS and not x.startswith("._")]
            dp = Path(d)
            if is_profile(dp):
                dirs[:] = []
                continue
            for name in files:
                if name.startswith("._"):
                    continue
                p = dp / name
                ext = p.suffix.lower()
                try:
                    st = p.stat()
                except OSError:
                    continue
                if st.st_mtime > busy_cut:
                    continue
                try:
                    if ext in LOG_EXT:
                        if st.st_mtime < old_cut:
                            if not DRY:
                                p.unlink()
                            n_del += 1; b_del += st.st_size
                        elif st.st_size > TRIM_AT_MB * 1024 * 1024:
                            b_trim += trim(p, st.st_size); n_trim += 1
                    elif ext in IMG_EXT and in_log_folder(p) and st.st_mtime < old_cut:
                        if not DRY:
                            p.unlink()
                        n_img += 1; b_img += st.st_size
                except OSError as e:
                    print("skipped", p, e)
    mb = lambda b: b / 1048576
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {'DRY RUN - ' if DRY else ''}old logs deleted: {n_del} ({mb(b_del):.0f} MB); "
          f"growing logs trimmed: {n_trim} ({mb(b_trim):.0f} MB freed); old screenshots deleted: {n_img} ({mb(b_img):.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
