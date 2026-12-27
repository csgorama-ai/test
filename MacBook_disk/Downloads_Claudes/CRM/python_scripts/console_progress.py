"""Shared console progress: beep / terminal clear / spoken pending %."""

from __future__ import annotations

import logging
import sys
import threading
import time
from typing import Callable, Optional

BEEP_EVERY_RECORDS = 20
TERMINAL_CLEAR_LINES = 50
AUDIO_EVERY_LINES = 500  # speak pending % after this many console lines


def play_system_beep() -> None:
    """Short system beep (no speech)."""
    try:
        if sys.platform == "win32":
            import winsound

            winsound.Beep(1000, 120)
        elif sys.platform == "darwin":
            import subprocess

            subprocess.Popen(
                ["osascript", "-e", "beep"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            sys.stdout.write("\a")
            sys.stdout.flush()
    except Exception:
        pass


def clear_terminal() -> None:
    """Clear visible screen and scrollback (macOS Terminal / iTerm RAM fix)."""
    try:
        if not sys.stdout.isatty():
            return
        sys.stdout.write("\033[3J\033[H\033[2J")
        sys.stdout.flush()
    except Exception:
        pass


def speak_pending_pct(label: str, done: int, total: int) -> None:
    """Speak pending percentage only (2 decimal places)."""
    import subprocess

    if total <= 0:
        return
    pending_pct = 100.0 * max(0, total - done) / total
    msg = f"{label}, {pending_pct:.2f} percent pending"
    try:
        if sys.platform == "win32":
            safe = msg.replace("'", "''")
            subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Add-Type -AssemblyName System.Speech; "
                    f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe}')",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            subprocess.Popen(
                ["say", msg] if sys.platform == "darwin" else ["espeak", msg],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except Exception:
        pass


class ConsoleProgress:
    """
    Track records + console lines:
      - beep every BEEP_EVERY_RECORDS (while pending remains)
      - clear terminal every TERMINAL_CLEAR_LINES
      - speak pending % every AUDIO_EVERY_LINES
    """

    def __init__(
        self,
        total: int,
        *,
        label: str = "Scraper",
        beep_every: int = BEEP_EVERY_RECORDS,
        clear_every: int = TERMINAL_CLEAR_LINES,
        audio_every: int = AUDIO_EVERY_LINES,
        speak: bool = True,
    ) -> None:
        self.total = max(0, int(total))
        self.label = label
        self.beep_every = max(0, int(beep_every))
        self.clear_every = max(0, int(clear_every))
        self.audio_every = max(0, int(audio_every))
        self.speak = speak
        self.done = 0
        self._lines_since_clear = 0
        self._lines_since_audio = 0
        self._lock = threading.Lock()

    def record_done(self, n: int = 1) -> None:
        with self._lock:
            self.done += n
            if (
                self.beep_every
                and self.done < self.total
                and self.done % self.beep_every == 0
            ):
                play_system_beep()

    def note_lines(self, n: int = 1) -> None:
        """Call after printing n console lines."""
        if n <= 0:
            return
        with self._lock:
            self._lines_since_clear += n
            self._lines_since_audio += n
            if self.clear_every and self._lines_since_clear >= self.clear_every:
                clear_terminal()
                banner = (
                    f"{time.strftime('%Y-%m-%d %H:%M:%S')} "
                    f"=== {self.label} | console refreshed "
                    f"(every {self.clear_every} lines) | "
                    f"{self.done}/{self.total} ===\n"
                )
                try:
                    sys.stdout.write(banner)
                    sys.stdout.flush()
                except Exception:
                    pass
                self._lines_since_clear = 0
            if (
                self.speak
                and self.audio_every
                and self.total > 0
                and self._lines_since_audio >= self.audio_every
            ):
                pending_pct = 100.0 * max(0, self.total - self.done) / self.total
                try:
                    sys.stdout.write(
                        f"{time.strftime('%Y-%m-%d %H:%M:%S')} "
                        f"[Audio] {pending_pct:.2f}% pending "
                        f"({self.done}/{self.total})\n"
                    )
                    sys.stdout.flush()
                except Exception:
                    pass
                speak_pending_pct(self.label, self.done, self.total)
                self._lines_since_audio = 0

    def print(self, msg: str) -> None:
        """Print a message and account for its lines."""
        text = msg if msg.endswith("\n") else msg + "\n"
        sys.stdout.write(text)
        sys.stdout.flush()
        self.note_lines(text.count("\n"))


class ConsoleProgressLogHandler(logging.Handler):
    """Logging handler that feeds ConsoleProgress line accounting."""

    def __init__(self, progress: ConsoleProgress):
        super().__init__(level=logging.INFO)
        self.progress = progress
        self.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        )

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            sys.stdout.write(msg + "\n")
            sys.stdout.flush()
            self.progress.note_lines(1 + msg.count("\n"))
        except Exception:
            self.handleError(record)
