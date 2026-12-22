"""
Script 9, step 2 - run Campus Script 08 (move downloads, open LinkedIn posts and profiles, extract contacts)
with an Edge that repairs itself.

Script 08 is loaded unchanged. Only the InPrivate Edge it opens is replaced by ResilientEdge:
  - every RESTART_EVERY pages a fresh Edge is started, so one tab never builds up enough memory to crash
  - when the tab crashes ("Out of Memory" page, tab crashed, session lost), a fresh Edge is started and the
    same page is opened again, instead of every later post failing
Script 08's own resume is kept: posts already opened and profiles already saved are not opened again.

Arguments are passed on to Script 08 (e.g. --no-scrape, --max-posts N).
"""

from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
S08 = ROOT / "08_Move_Downloads_And_Extract_CSV" / "move_and_extract.py"
sys.path.insert(0, str(ROOT))

RESTART_EVERY = 10
BROWSER_LOST = ("tab crashed", "invalid session id", "session deleted", "not connected to devtools",
                "disconnected", "no such window", "not reachable", "target window already closed",
                "out of memory")
CRASH_PAGE = ("This page is having a problem", "Error code: Out of Memory")
PAGE_TEXT_JS = "return document.body ? document.body.innerText.slice(0, 600) : ''"


def browser_lost(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return any(m in text for m in BROWSER_LOST)


def short_error(exc: Exception) -> str:
    msg = (getattr(exc, "msg", None) or str(exc) or "").strip()
    return f"{type(exc).__name__}: {msg.splitlines()[0] if msg else ''}"


def make_resilient_edge(real_edge):
    class ResilientEdge:
        """Stands in for selenium's Edge driver; restarts the real one when it crashes."""

        def __init__(self, *args, **kwargs):
            self._args, self._kwargs = args, kwargs
            self._timeout = None
            self._gets = 0
            self._last_url = ""
            self._d = real_edge(*args, **kwargs)

        def _restart(self, why: str) -> None:
            print(f"    (fresh Edge: {why})", flush=True)
            try:
                self._d.quit()
            except Exception:  # noqa: BLE001
                pass
            time.sleep(3)
            self._d = real_edge(*self._args, **self._kwargs)
            if self._timeout is not None:
                self._d.set_page_load_timeout(self._timeout)

        def _open(self, url: str) -> None:
            try:
                self._d.get(url)
            except Exception as exc:  # noqa: BLE001
                if browser_lost(exc):
                    raise
                # a page-load timeout still leaves readable text; Script 08 expects it to pass
                raise _LoadTimeout(exc) from exc

        def _crash_page_shown(self) -> bool:
            try:
                text = self._d.execute_script(PAGE_TEXT_JS) or ""
            except Exception as exc:  # noqa: BLE001
                return browser_lost(exc)
            return any(m in text for m in CRASH_PAGE)

        def _recover(self, why: str) -> None:
            self._restart(why)
            if self._last_url:
                try:
                    self._d.get(self._last_url)
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(2)

        def set_page_load_timeout(self, seconds) -> None:
            self._timeout = seconds
            self._d.set_page_load_timeout(seconds)

        def get(self, url: str) -> None:
            self._gets += 1
            if self._gets > 1 and (self._gets - 1) % RESTART_EVERY == 0:
                self._restart(f"after {RESTART_EVERY} pages, to keep memory low")
            self._last_url = url
            timeout_exc = None
            for attempt in (1, 2):
                try:
                    self._open(url)
                except _LoadTimeout as t:
                    timeout_exc = t.original
                except Exception as exc:  # noqa: BLE001
                    if attempt == 1 and browser_lost(exc):
                        self._restart(f"Edge crashed ({short_error(exc)})")
                        continue
                    raise
                if self._crash_page_shown():
                    if attempt == 1:
                        self._restart("the tab crashed (out of memory)")
                        timeout_exc = None
                        continue
                break
            if timeout_exc is not None:
                raise timeout_exc

        def quit(self) -> None:
            try:
                self._d.quit()
            except Exception:  # noqa: BLE001
                pass

        def __getattr__(self, name):
            try:
                value = getattr(self._d, name)
            except Exception as exc:  # noqa: BLE001 - e.g. page_source on a crashed tab
                if not browser_lost(exc):
                    raise
                self._recover(f"Edge crashed ({short_error(exc)})")
                return getattr(self._d, name)
            if not callable(value):
                return value

            def call(*a, **k):
                try:
                    return value(*a, **k)
                except Exception as exc:  # noqa: BLE001
                    if not browser_lost(exc):
                        raise
                    self._recover(f"Edge crashed ({short_error(exc)})")
                    return getattr(self._d, name)(*a, **k)
            return call

    return ResilientEdge


class _LoadTimeout(Exception):
    def __init__(self, original: Exception):
        super().__init__(str(original))
        self.original = original


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    from selenium import webdriver
    webdriver.Edge = make_resilient_edge(webdriver.Edge)

    spec = importlib.util.spec_from_file_location("campus_script08", S08)
    s8 = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = s8
    spec.loader.exec_module(s8)
    sys.argv = [str(S08), *sys.argv[1:]]
    return s8.main()


if __name__ == "__main__":
    sys.exit(main())
