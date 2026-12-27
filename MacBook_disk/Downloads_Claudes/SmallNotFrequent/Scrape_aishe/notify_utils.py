"""Audible cues for long-running batch jobs (Windows SAPI; no extra pip packages)."""

from __future__ import annotations

import sys


def stage_beep() -> None:
    """Short cue when an intermediate pipeline stage finishes."""
    try:
        if sys.platform == "win32":
            import winsound

            winsound.Beep(880, 150)
        else:
            sys.stdout.write("\a")
            sys.stdout.flush()
    except Exception:
        pass


def pipeline_complete_beep() -> None:
    """Longer audible cue when a daily send run finishes."""
    try:
        if sys.platform == "win32":
            import winsound

            winsound.Beep(523, 800)
            winsound.Beep(659, 1000)
        else:
            sys.stdout.write("\a\a")
            sys.stdout.flush()
    except Exception:
        pass


def speak_message(message: str) -> None:
    """Speak a short message (Windows SAPI; no extra pip packages)."""
    text = (message or "").strip()
    if not text:
        return
    try:
        if sys.platform == "win32":
            import subprocess

            safe = text.replace("'", "''")
            ps = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.Speak('{safe}')"
            )
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                check=False,
                timeout=60,
                creationflags=flags,
            )
        else:
            import shutil
            import subprocess as sp

            if shutil.which("espeak"):
                sp.run(["espeak", text], check=False, timeout=60)
    except Exception:
        pass


def pipeline_complete_voice(message: str) -> None:
    """Alias for speak_message (kept for callers expecting completion naming)."""
    speak_message(message)
