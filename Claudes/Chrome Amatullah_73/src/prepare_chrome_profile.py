#!/usr/bin/env python3
"""Mark Chrome profile as clean exit so 'Restore pages?' does not appear."""
from __future__ import annotations

import json
import os
import sys


def clear_chrome_crash_restore(profile_dir: str) -> int:
    root = os.path.abspath(profile_dir)
    os.makedirs(root, exist_ok=True)
    default_dir = os.path.join(root, "Default")
    os.makedirs(default_dir, exist_ok=True)

    prefs_path = os.path.join(default_dir, "Preferences")
    prefs = {}
    if os.path.isfile(prefs_path):
        try:
            with open(prefs_path, "r", encoding="utf-8") as f:
                prefs = json.load(f) or {}
        except Exception:
            prefs = {}

    profile = prefs.setdefault("profile", {})
    profile["exit_type"] = "Normal"
    profile["exited_cleanly"] = True
    session = prefs.setdefault("session", {})
    session["restore_on_startup"] = 5  # New Tab — do not restore previous pages
    with open(prefs_path, "w", encoding="utf-8") as f:
        json.dump(prefs, f, separators=(",", ":"))

    local_state_path = os.path.join(root, "Local State")
    if os.path.isfile(local_state_path):
        try:
            with open(local_state_path, "r", encoding="utf-8") as f:
                local_state = json.load(f) or {}
            local_state.setdefault("profile", {})["exit_type"] = "Normal"
            with open(local_state_path, "w", encoding="utf-8") as f:
                json.dump(local_state, f, separators=(",", ":"))
        except Exception:
            pass

    for name in ("Last Session", "Last Tabs", "Current Session", "Current Tabs"):
        path = os.path.join(default_dir, name)
        try:
            if os.path.isfile(path):
                os.remove(path)
        except Exception:
            pass
    print(f"Chrome crash-restore cleared: {root}")
    return 0


if __name__ == "__main__":
    profile = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "chrome_profile"
    )
    raise SystemExit(clear_chrome_crash_restore(profile))
