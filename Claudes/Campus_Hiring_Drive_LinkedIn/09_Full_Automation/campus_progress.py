#!/usr/bin/env python3
"""Live progress of a Campus run in the Terminal window (user 2027-01-01): follows the run log and prints each step
with an overall percentage. Started by Run_Campus_Script_OnDemand.command; stops when the run ends.

    python3 campus_progress.py <log file> <pid of the run>

Overall %: Step 1 Google searches 0-40 | Step 1b profiles on Google 40-55 | Step 2 LinkedIn posts 55-90 |
Step 3 report + files 90-100.
"""
from __future__ import annotations

import os
import re
import sys
import time

LOG, PID = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 0
BANDS = {"1": (0, 40), "1b": (40, 55), "2": (55, 90), "3": (90, 100)}
IGNORE = re.compile(r"VERBOSE|updater|mach_port|shared_memory|DevTools|^\[\d+:\d+:")
KEEP = re.compile(r"Step \d|\[\d+/\d+\]|\[profile \d+/\d+\]|\[saved \d+/\d+\]|quer\(ies\) to do|Searches finished|"
                  r"Google block|CAPTCHA|Switching|switched|hotspot|broadband|DeepSeek|Telegram:|Email:|clean:|"
                  r"company:|profile lookup|FAILED|error|hard stop|finished|Left out|summary", re.I)


def alive() -> bool:
    if not PID:
        return True
    try:
        os.kill(PID, 0)
        return True
    except OSError:
        return False


def main() -> int:
    while not os.path.exists(LOG):
        time.sleep(1)
    f = open(LOG, encoding="utf-8", errors="ignore")
    f.seek(0, 2)
    step, pct, last_pct = "1", 0, -1
    print("Campus run - live progress (the full log: " + LOG + ")", flush=True)
    while True:
        line = f.readline()
        if not line:
            if not alive():
                print(f"[100%] run ended", flush=True)
                return 0
            time.sleep(1)
            continue
        line = line.rstrip()
        if not line or IGNORE.search(line):
            continue
        if re.search(r"Step 1b|profile lookup on Google", line):
            step = "1b"
        elif re.search(r"--- Step 2|Step 2:", line) and "OK" not in line:
            step = "2"
        elif re.search(r"--- Step 3|Step 3:", line) and "OK" not in line:
            step = "3"
        lo, hi = BANDS[step]
        m = re.search(r"\[(?:profile |saved )?(\d+)/(\d+)\]", line)
        if m and int(m.group(2)):
            pct = max(pct, int(lo + (hi - lo) * int(m.group(1)) / int(m.group(2))))
        else:
            pct = max(pct, lo)
        if KEEP.search(line) or pct != last_pct:
            text = re.sub(r"^\S*\s*\[Script 9\]\s*", "", line)[:150]
            print(f"[{pct:3d}%] {text}", flush=True)
            last_pct = pct


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
