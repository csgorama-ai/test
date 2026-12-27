"""Rolling terminal output — clear scrollback after N lines (macOS Terminal memory)."""

from __future__ import annotations

import sys
import time


def clear_terminal() -> None:
    try:
        if not sys.stdout.isatty():
            return
        sys.stdout.write("\033[3J\033[H\033[2J")
        sys.stdout.flush()
    except Exception:
        pass


class RollingConsole:
    def __init__(self, *, max_lines: int = 100, banner_fn=None, file_writer=None):
        self.max_lines = max(1, int(max_lines))
        self._lines = 0
        self._banner_fn = banner_fn
        self._file_writer = file_writer

    def writeln(self, text: str = "") -> None:
        try:
            sys.stdout.write(text + "\n")
            sys.stdout.flush()
        except Exception:
            pass
        if self._file_writer:
            try:
                self._file_writer.writeln(text)
            except Exception:
                pass
        self._lines += 1
        if self._lines >= self.max_lines:
            self.refresh()

    def refresh(self) -> None:
        clear_terminal()
        self._lines = 0
        if self._banner_fn:
            try:
                banner = self._banner_fn()
                if banner:
                    sys.stdout.write(banner)
                    if not banner.endswith("\n"):
                        sys.stdout.write("\n")
                    sys.stdout.flush()
                    self._lines += banner.count("\n") + 1
                    # Banner is terminal-only (file keeps full history without refresh noise).
            except Exception:
                pass
