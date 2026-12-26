"""
Script 7 (Campus Hiring Drive) - Open campus / TPO Google searches in Edge and save with SingleFile.

Self-contained (no Script 1). Reuses the LinkedIn project's Edge profile and SingleFile download folder
so the download path is not changed.

  1. Uncovered days in the last 5 (excl. today), same window rule as the LinkedIn project.
  2. Opens campus-hiring query cards (page 1 only).
  3. Soft block: auto-reload a few times, then skip to the next query.
  4. When tabs are ready: right-click SingleFile > Save all tabs.
  5. Matching saves stay in the LinkedIn 07 downloads folder for Script 8 to move + extract CSV.

Setup once: RUN_07A (uses the existing LinkedIn 07 profile if already set up).
Daily: RUN_07B, then RUN_08.
Keys: S skip, R reload, E accept empty, Q quit, D stop waiting for save.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

try:
    import msvcrt          # Windows keyboard polling (S / R / Q keys)
except ImportError:        # pragma: no cover
    msvcrt = None

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from shared.common import (  # noqa: E402
    LINKEDIN_EDGE_PROFILE,
    SINGLEFILE_DOWNLOADS,
    connect_db,
    mark_dates_covered,
    new_run_id,
    now_iso,
    uncovered_dates,
    window_dates,
)
from campus_queries import CAMPUS_CARDS, build_search_url as campus_build_search_url  # noqa: E402

# Reuse the LinkedIn project's Edge profile + SingleFile download folder (do not change download path).
PROFILE_DIR = Path(os.environ.get("CAMPUS_07_PROFILE") or LINKEDIN_EDGE_PROFILE)
DEBUG_PORT = int(os.environ.get("CAMPUS_07_PORT") or os.environ.get("LINKEDIN_07_PORT") or 9333)
STAGING = Path(os.environ.get("CAMPUS_07_DOWNLOADS") or SINGLEFILE_DOWNLOADS)
REJECTED = HERE / "rejected"
LOG_DIR = HERE / "logs"
STATE_FILE = HERE / "run_state.json"
SETUP_MARKER = PROFILE_DIR / ".setup_done"

# ---- settings you may change -------------------------------------------------------------------------
PAGES_PER_CARD = 1                                  # first page only — enough for campus searches
TEST_CARDS = tuple(name for name, _ in CAMPUS_CARDS[:2])
DELAY_MIN, DELAY_MAX = 8, 20                        # seconds between queries (random, to look human)
SOFT_BLOCK_COOLDOWN = (15, 25)                      # pause after a soft block before the next query
RESULT_TIMEOUT = 600                                # seconds to wait for a results page (CAPTCHA etc.)
SOFT_BLOCK_AUTO_RELOADS = 1                         # one short reload, then move on to the next query
SOFT_BLOCK_RELOAD_WAIT = 5                          # seconds to wait before that one reload
SAVE_WAIT = 30                                      # seconds to wait for SingleFile before asking you to click it
SAVE_MANUAL_WAIT = 180                              # seconds to wait for your manual SingleFile click
BATCH_SAVE_WAIT = 900                               # seconds to wait for "Save all tabs" to deliver every file
# Open page N+1 only if page N had a Next link, or at least this many LinkedIn post links
MIN_RESULTS_FOR_NEXT_PAGE = 8
KEEP_REJECTED_DAYS = 14
# -------------------------------------------------------------------------------------------------------

EDGE_CANDIDATES = [
    Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),   # Mac (2026-12-21)
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]
SINGLEFILE_EDGE_URL = "https://microsoftedge.microsoft.com/addons/detail/efnbkdcfmcmnhlkaijjjmhjjgladedno"


class BrowserGone(Exception):
    """The Edge window / tab was closed while the script was working."""


# =====================================================================================
# logging / keyboard
# =====================================================================================
def log(msg: str) -> None:
    line = f"{datetime.now():%H:%M:%S}  {msg}"
    try:
        print(line, flush=True)
    except UnicodeEncodeError:   # console that cannot show the full-width colon in file names
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(line.encode(enc, errors="replace").decode(enc, errors="replace"), flush=True)
    try:
        LOG_DIR.mkdir(exist_ok=True)
        with (LOG_DIR / f"run_{date.today().isoformat()}.log").open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


# Physical key state (works even when Edge has focus). msvcrt alone only sees keys
# typed into the console window — which is why S / E looked "dead" during soft block.
_KEY_VK = {"s": 0x53, "e": 0x45, "q": 0x51, "r": 0x52, "d": 0x44}
_keys_held: set[int] = set()


def poll_key() -> str:
    """Return a one-shot control key: s / e / q / r / d, or ''."""
    if msvcrt and msvcrt.kbhit():
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):          # arrow / function key prefix — discard
            if msvcrt.kbhit():
                msvcrt.getwch()
            return ""
        ch = ch.lower()
        return ch if ch in _KEY_VK else ""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        # Ignore while Ctrl / Alt / Win held (browser or system shortcuts)
        if (user32.GetAsyncKeyState(0x11) & 0x8000) or (user32.GetAsyncKeyState(0x12) & 0x8000) or (
            user32.GetAsyncKeyState(0x5B) & 0x8000
        ) or (user32.GetAsyncKeyState(0x5C) & 0x8000):
            _keys_held.clear()
            return ""
        pressed = ""
        for ch, vk in _KEY_VK.items():
            down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
            was = vk in _keys_held
            if down and not was and not pressed:
                pressed = ch
            if down:
                _keys_held.add(vk)
            else:
                _keys_held.discard(vk)
        return pressed
    except Exception:
        return ""


def alert_beep(times: int = 1, gap: float = 0.35) -> None:
    """Audible alert when your attention is needed (soft block, CAPTCHA, Save all tabs, etc.)."""
    for i in range(max(1, times)):
        try:
            import winsound
            # Short system beep — more reliable on Windows than a lone \\a
            winsound.Beep(1200, 220)
        except Exception:
            print("\a", end="", flush=True)
        if i + 1 < times:
            time.sleep(gap)


# =====================================================================================
# plan
# =====================================================================================
def make_match_key(url: str) -> tuple[str, int]:
    """(search text, result offset) - identifies which query a saved page belongs to."""
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    q = " ".join((qs.get("q", [""])[0]).split())
    try:
        start = int(qs.get("start", ["0"])[0])
    except ValueError:
        start = 0
    return q, start


@dataclass
class Item:
    card: str
    page: int
    url: str

    @property
    def key(self) -> str:
        return f"{self.card}|{self.page}"

    @property
    def match(self) -> tuple[str, int]:
        return make_match_key(self.url)


def build_plan(after: date, before_excl: date, pages: int, only: str,
               only_cards: tuple[str, ...] = ()) -> tuple[list[Item], list[str]]:
    after_s, before_s = after.isoformat(), before_excl.isoformat()
    items: list[Item] = []
    notes: list[str] = []
    for name, _body in CAMPUS_CARDS:
        if only and only.lower() not in name.lower():
            continue
        if only_cards and name not in only_cards:
            continue
        base = campus_build_search_url(name, after_s, before_s)
        for page in range(1, pages + 1):
            url = base if page == 1 else f"{base}&start={(page - 1) * 10}"
            items.append(Item(name, page, url))
    return items, notes


# =====================================================================================
# run state (so an interrupted run resumes instead of repeating pages)
# =====================================================================================
class State:
    def __init__(self, window_key: str, fresh: bool = False) -> None:
        self.window_key = window_key
        self.done: dict[str, str] = {}
        if STATE_FILE.exists() and not fresh:
            try:
                data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
                if data.get("window") == window_key:
                    self.done = dict(data.get("done", {}))
            except (OSError, ValueError):
                pass

    def set(self, key: str, value: str) -> None:
        self.done[key] = value
        STATE_FILE.write_text(json.dumps({"window": self.window_key, "done": self.done}, indent=1), encoding="utf-8")

    def clear(self) -> None:
        STATE_FILE.unlink(missing_ok=True)


# =====================================================================================
# saved-file handling (staging folder -> project root)
# =====================================================================================
RESULT_LINK_RE = re.compile(r"href=[\"']?https://[a-z.]*linkedin\.com/posts/", re.I)


def read_header_url(path: Path) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as fh:
            head = fh.read(3000)
    except OSError:
        return ""
    m = re.search(r"\burl:\s*(\S+)", head)
    return m.group(1) if m else ""


def count_result_links(path: Path) -> int:
    try:
        return len(RESULT_LINK_RE.findall(path.read_text(encoding="utf-8", errors="ignore")))
    except OSError:
        return 0


def project_file_name(now: datetime | None = None) -> str:
    """Same naming as your SingleFile exports: LinkedIn-Post (2026-12-03 8：07：33 pm).html"""
    t = now or datetime.now()
    hour = t.strftime("%I").lstrip("0") or "12"
    return f"LinkedIn-Post ({t:%Y-%m-%d} {hour}：{t:%M}：{t:%S} {t.strftime('%p').lower()}).html"


def unique_target(folder: Path) -> Path:
    t = datetime.now()
    for _ in range(120):
        target = folder / project_file_name(t)
        if not target.exists():
            return target
        t += timedelta(seconds=1)
    return folder / f"LinkedIn-Post ({datetime.now():%Y%m%d-%H%M%S%f}).html"


def reject(path: Path, reason: str) -> None:
    dest_dir = REJECTED / reason
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / path.name
    if dest.exists():
        dest = dest_dir / f"{path.stem}__{datetime.now():%H%M%S}{path.suffix}"
    shutil.move(str(path), str(dest))


def scan_staging(staging: Path, by_match: dict, state: State, dest_root: Path, quiet: bool = False) -> list[str]:
    """Detect campus query pages SingleFile saved into the shared LinkedIn downloads folder.
    Matching files are left in place for Script 8 to move; non-campus files are left alone
    (so LinkedIn job-search downloads are not stolen)."""
    saved: list[str] = []
    # 2026-12-25 (user): on the Mac, SingleFile saves into ~/Downloads (no folder choice there). Move the pages of
    # THIS run's campus searches from ~/Downloads into the project folder; every other download is left alone.
    mac_dl = Path.home() / "Downloads"
    if mac_dl.is_dir() and mac_dl.resolve() != staging.resolve():
        staging.mkdir(parents=True, exist_ok=True)
        for f in sorted(mac_dl.glob("*.html")):
            try:
                if time.time() - f.stat().st_mtime < 2 or f.stat().st_size < 1000:
                    continue
            except OSError:
                continue
            u = read_header_url(f)
            if u and by_match.get(make_match_key(u)) is not None:
                dest = staging / f.name
                if dest.exists():
                    dest = staging / f"{f.stem}__{datetime.now():%H%M%S}{f.suffix}"
                shutil.move(str(f), str(dest))
                if not quiet:
                    log(f"moved from ~/Downloads into the project: {f.name}")
    if not staging.is_dir():
        return saved
    for f in sorted(staging.glob("*.html")):
        try:
            if time.time() - f.stat().st_mtime < 2 or f.stat().st_size < 1000:
                continue                      # still being written
        except OSError:
            continue
        url = read_header_url(f)
        if not url:
            continue
        item = by_match.get(make_match_key(url))
        if item is None:
            continue                          # LinkedIn job-search or other page — leave for that project
        if state.done.get(item.key) == "saved":
            continue
        if count_result_links(f) == 0:
            if not quiet:
                log(f"   {item.card}, page {item.page}: saved page had no LinkedIn results "
                    "(often a Google soft block) - left unfinished for retry")
            continue
        state.set(item.key, "saved")
        saved.append(item.key)
        if not quiet:
            log(f"   detected save in downloads\\ ({item.card}, page {item.page}) - "
                f"Script 8 will move {f.name}")
    return saved


def clean_old_rejected() -> None:
    if not REJECTED.is_dir():
        return
    cutoff = time.time() - KEEP_REJECTED_DAYS * 86400
    for f in REJECTED.rglob("*.html"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


# =====================================================================================
# browser
# =====================================================================================
def find_edge() -> Path:
    for p in EDGE_CANDIDATES:
        if p.exists():
            return p
    raise SystemExit("Microsoft Edge not found. Edit EDGE_CANDIDATES in run_search_and_save.py.")


def cdp_up() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json/version", timeout=2):
            return True
    except Exception:  # noqa: BLE001
        return False


def write_download_prefs() -> None:
    """Make this profile download into downloads\\ with no prompt. Only possible while Edge is not running."""
    prefs = PROFILE_DIR / "Default" / "Preferences"
    prefs.parent.mkdir(parents=True, exist_ok=True)
    data: dict = {}
    if prefs.exists():
        try:
            data = json.loads(prefs.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return                           # do not touch a file we cannot read
    STAGING.mkdir(exist_ok=True)
    dl = data.setdefault("download", {})
    dl["default_directory"] = str(STAGING)
    dl["prompt_for_download"] = False
    dl["directory_upgrade"] = True
    data.setdefault("savefile", {})["default_directory"] = str(STAGING)
    prefs.write_text(json.dumps(data), encoding="utf-8")


def start_edge(urls: tuple[str, ...] = ()) -> None:
    if not cdp_up():
        write_download_prefs()
        cmd = [str(find_edge()), f"--remote-debugging-port={DEBUG_PORT}", f"--user-data-dir={PROFILE_DIR}",
               "--no-first-run", "--no-default-browser-check", *urls]
        subprocess.Popen(cmd)
        for _ in range(40):
            if cdp_up():
                break
            time.sleep(0.5)
        else:
            raise SystemExit("Edge did not start with the remote-debugging port. Close every Edge window that uses "
                             f"the profile {PROFILE_DIR} and try again.")
    elif urls:
        subprocess.Popen([str(find_edge()), f"--user-data-dir={PROFILE_DIR}", *urls])


def attach():
    try:
        from selenium import webdriver
        from selenium.webdriver.edge.options import Options
    except ImportError:
        raise SystemExit("selenium is not installed. Run:  python -m pip install selenium")
    opts = Options()
    opts.debugger_address = f"127.0.0.1:{DEBUG_PORT}"
    driver = webdriver.Edge(options=opts)
    driver.set_page_load_timeout(60)
    return driver


PAGE_JS = """
const t = document.body ? document.body.innerText.slice(0, 4000) : '';
// Only real result links: the link itself must point to linkedin.com/posts/. Google's own links (Images, Videos,
// "try fewer keywords"...) also contain the search text "site:linkedin.com/posts/" but point to google.com.

function liPost(a) {   // 2026-12-22: Google may wrap result links (/url?q=..., data-href); unwrap before checking
  const cands = [a.href, a.getAttribute('data-href') || '', a.getAttribute('data-url') || ''];
  for (const c of cands) {
    let u; try { u = new URL(c, location.href); } catch (e) { continue; }
    if (/(^|\\.)google\\./i.test(u.hostname)) {
      const inner = u.searchParams.get('q') || u.searchParams.get('url') || '';
      try { u = new URL(inner); } catch (e) { continue; }
    }
    if (/(^|\\.)linkedin\\.com$/i.test(u.hostname) && u.pathname.startsWith('/posts/')) return u;
  }
  return null;
}
let posts = 0;
// 2026-12-24: Google now links results through an opaque /goto?url=<token>; a LinkedIn result is then a link with
// a title (h3) whose result box shows the source "LinkedIn · <name>".
const liGoto = a => /\\/goto\\?url=/.test(a.getAttribute('href') || '') && a.querySelector('h3') &&
  /^\\s*LinkedIn\\s*·/m.test(((a.closest('div.MjjYud, div.g, div[data-hveid], div[data-rpos]') || a.parentElement || {}).innerText) || '');
for (const a of document.querySelectorAll('a[href]')) { if (liPost(a) || liGoto(a)) posts++; }
return {url: location.href, ready: document.readyState, text: t,
        posts: posts,
        next: !!document.querySelector('#pnnext, a[aria-label="Next page"], a[aria-label="Next"]'),
        recaptcha: !!document.querySelector('iframe[src*="recaptcha"], #recaptcha, form#captcha-form')};
"""


def page_info(driver) -> dict:
    from selenium.common.exceptions import NoSuchWindowException, WebDriverException
    try:
        return driver.execute_script(PAGE_JS) or {}
    except NoSuchWindowException:
        raise BrowserGone()
    except WebDriverException as exc:
        text = str(exc).lower()
        if "no such window" in text or "disconnected" in text or "target window already closed" in text:
            raise BrowserGone()
        return {}


def classify(info: dict) -> str:
    url, text = (info.get("url") or "").lower(), (info.get("text") or "").lower()
    if "consent." in url:
        return "consent"
    if "/sorry/" in url or info.get("recaptcha") or "unusual traffic" in text or "not a robot" in text:
        return "captcha"
    # Google often shows the yeti / "did not match any documents" page when it is rate-limiting,
    # not when the query is truly empty. Treat that as a soft block and wait / retry.
    if "did not match any documents" in text or "no results found for" in text:
        return "soft_block"
    if info.get("posts", 0) > 0:
        return "results"
    if info.get("ready") != "complete":
        return "loading"
    return "unknown"


# =====================================================================================
# the run
# =====================================================================================
class Runner:
    def __init__(self, driver, items: list[Item], state: State, dest_root: Path, delay: tuple[float, float],
                 save_mode: str = "batch") -> None:
        self.driver, self.items, self.state, self.dest_root, self.delay = driver, items, state, dest_root, delay
        self.save_mode = save_mode
        self.by_match = {i.match: i for i in items}
        self.result: dict[str, str] = {}
        # card -> page number -> {posts, next, ...} from the live tab (used to skip page 2/3 when short)
        self.page_info_by_card: dict[str, dict[int, dict]] = {}
        self.saw_soft_block = False

    def close_old_tabs(self) -> None:
        """Close tabs left from earlier runs so "Save all tabs" saves only today's queries.
        One tab is kept, so the browser window (and Google's 'not a robot' approval) stays alive."""
        d = self.driver
        handles = list(d.window_handles)
        if len(handles) <= 1:
            return
        keep = handles[0]
        for h in handles[1:]:
            try:
                d.switch_to.window(h)
                d.close()
            except Exception:  # noqa: BLE001
                pass
        d.switch_to.window(keep)
        try:
            d.get("about:blank")
        except Exception:  # noqa: BLE001
            pass
        log(f"Closed {len(handles) - 1} tab(s) from an earlier run (the browser stays open).")

    def wait_for_batch(self, opened: list[Item]) -> None:
        """All query tabs are open: you click SingleFile > Save all tabs once; files are picked up as they arrive."""
        def pending() -> list[Item]:
            return [i for i in opened if self.state.done.get(i.key) not in ("saved", "empty")]
        self.scan()
        left = pending()
        if not left:
            return
        alert_beep(5)
        log(f">>> All {len(opened)} query tab(s) are open. Right-click the SingleFile button > 'Save all tabs'.")
        log("    I will pick up the files by myself.   [D] stop waiting   [Q] quit")
        deadline, last = time.time() + BATCH_SAVE_WAIT, 0.0
        while left and time.time() < deadline:
            self.scan()
            left = pending()
            key = poll_key()
            if key == "q":
                raise KeyboardInterrupt
            if key == "d":
                break
            if time.time() - last > 20:
                last = time.time()
                names = ", ".join(f"{i.card} p{i.page}" for i in left[:3]) + (" ..." if len(left) > 3 else "")
                log(f"   saved {len(opened) - len(left)} of {len(opened)} - still waiting for: {names}   [D] stop waiting")
            time.sleep(1)
        for i in opened:
            self.result[i.key] = self.state.done.get(i.key) if self.state.done.get(i.key) in ("saved", "empty") else "not saved"
        if left:
            log(f"   {len(left)} page(s) not saved - they will be opened again on the next run")

    def scan(self) -> list[str]:
        return scan_staging(STAGING, self.by_match, self.state, self.dest_root)

    def open_tab(self, first: bool) -> None:
        d = self.driver
        if first and (d.current_url.startswith(("about:", "edge://", "data:"))):
            return
        d.switch_to.new_window("tab")

    def _pause_interruptible(self, seconds: float, *, allow_empty: bool = False) -> str | None:
        """Sleep while still scanning staging and accepting S/R/Q/(E). Returns the key, or None."""
        end = time.time() + max(0.0, seconds)
        while time.time() < end:
            self.scan()
            key = poll_key()
            if key in ("s", "q", "r") or (allow_empty and key == "e"):
                return key
            time.sleep(0.5)
        return None

    def wait_for_results(self, item: Item) -> tuple[str, dict]:
        start, last_note = time.time(), 0.0
        soft_reloads = 0
        shown: str | None = None
        while True:
            self.scan()
            info = page_info(self.driver)
            kind = classify(info)
            if kind == "results":
                return "results", info
            if kind == "soft_block":
                self.saw_soft_block = True
                if soft_reloads < SOFT_BLOCK_AUTO_RELOADS:
                    soft_reloads += 1
                    log(f"   Google soft block (yeti / 'no documents') - one quick reload "
                        f"in {SOFT_BLOCK_RELOAD_WAIT}s, then move on if still blocked")
                    key = self._pause_interruptible(SOFT_BLOCK_RELOAD_WAIT, allow_empty=True)
                    if key == "s":
                        return "skip", info
                    if key == "e":
                        return "empty", info
                    if key == "q":
                        return "quit", info
                    self.driver.refresh()
                    key = self._pause_interruptible(3, allow_empty=True)
                    if key == "s":
                        return "skip", info
                    if key == "e":
                        return "empty", info
                    if key == "q":
                        return "quit", info
                    continue
                # Still blocked: leave unfinished and go to the next query (retried later)
                log("   soft block still there - moving on to the next query (will retry later)")
                return "skip", info
            elif kind in ("captcha", "consent") and shown != kind:
                shown = kind
                alert_beep(5)
                what = "tick the 'I'm not a robot' box" if kind == "captcha" else "accept / dismiss the Google consent page"
                log(f"   >>> Please {what} in the browser. I will carry on by myself.   [S] skip   [Q] quit")
            elif kind == "unknown" and time.time() - start > 60 and shown != "unknown":
                shown = "unknown"
                alert_beep(3)
                log("   >>> This tab is not a results page. Fix it in the browser if you can.   [S] skip   [R] reload   [Q] quit")
            key = poll_key()
            if key == "s":
                return "skip", info
            if key == "q":
                return "quit", info
            if key == "r":
                self.driver.refresh()
                shown = None
            if time.time() - start > RESULT_TIMEOUT:
                return "timeout", info
            if time.time() - last_note > 30 and kind in ("captcha", "consent", "unknown", "loading"):
                last_note = time.time()
                log(f"   waiting ({kind})... {int(time.time() - start)}s")
            time.sleep(1)

    def wait_for_save(self, item: Item) -> bool:
        deadline = time.time() + SAVE_WAIT
        while time.time() < deadline:
            if item.key in self.scan() or self.state.done.get(item.key) == "saved":
                return True
            time.sleep(1)
        log("   >>> SingleFile has not saved this page yet. Click the SingleFile button on this tab "
            "(or switch on its auto-save: right-click the button > Auto-save > all tabs).   [S] skip   [Q] quit")
        alert_beep(5)
        deadline = time.time() + SAVE_MANUAL_WAIT
        while time.time() < deadline:
            if item.key in self.scan() or self.state.done.get(item.key) == "saved":
                return True
            key = poll_key()
            if key in ("s", "q"):
                if key == "q":
                    raise KeyboardInterrupt
                return False
            time.sleep(1)
        return False

    def remember_page(self, item: Item, info: dict) -> None:
        self.page_info_by_card.setdefault(item.card, {})[item.page] = info

    def should_open_later_page(self, item: Item) -> tuple[bool, str]:
        """Page 2/3 only when the previous page looked like it had more results.
        Returns (open?, reason_if_skipped). Missing previous-page live info still opens
        (resume case); empty / n/a / short previous pages are skipped."""
        if item.page <= 1:
            return True, ""
        prev_page = item.page - 1
        prev_info = (self.page_info_by_card.get(item.card) or {}).get(prev_page)
        if prev_info is None:
            prev_status = self.state.done.get(f"{item.card}|{prev_page}")
            if prev_status in ("empty", "n/a"):
                return False, f"page {prev_page} was {prev_status}"
            # Previous page was saved in an earlier run (or not seen yet): try this page;
            # Google's empty response will stop further pages.
            return True, ""
        if prev_info.get("next") or prev_info.get("posts", 0) >= MIN_RESULTS_FOR_NEXT_PAGE:
            return True, ""
        posts = prev_info.get("posts", 0)
        return False, f"page {prev_page} was short ({posts} LinkedIn links, no Next)"

    def run(self) -> None:
        first_tab = True
        opened: list[Item] = []
        # soft-block / skip / timeout stay unfinished and are retried; only saved / empty / n/a are done
        todo = [i for i in self.items if self.state.done.get(i.key) not in ("saved", "n/a", "empty")]
        log(f"{len(todo)} page(s) to do, {len(self.items) - len(todo)} already done in an earlier run of this window")
        if todo:
            self.close_old_tabs()
        for n, item in enumerate(todo, 1):
            open_it, reason = self.should_open_later_page(item)
            if not open_it:
                log(f"[{n}/{len(todo)}] {item.card} page {item.page}: skipped ({reason})")
                self.state.set(item.key, "n/a")
                # Mark as short so page 3 is also skipped when page 2 was n/a
                self.remember_page(item, {"posts": 0, "next": False})
                continue
            log(f"[{n}/{len(todo)}] {item.card} - page {item.page}")
            self.open_tab(first_tab)
            first_tab = False
            from selenium.common.exceptions import TimeoutException
            try:
                self.driver.get(item.url)
            except TimeoutException:
                pass
            status, info = self.wait_for_results(item)
            if status == "quit":
                raise KeyboardInterrupt
            if status == "results":
                self.remember_page(item, info)
                if self.save_mode == "batch":
                    opened.append(item)
                    self.result[item.key] = "opened"
                    log(f"   results page ready ({info.get('posts', 0)} LinkedIn links"
                        f"{', has Next' if info.get('next') else ''}) - left open for 'Save all tabs'")
                elif self.wait_for_save(item):
                    self.result[item.key] = "saved"
                else:
                    self.result[item.key] = "not saved"
                    log("   not saved - it will be tried again on the next run")
            elif status == "empty":
                self.state.set(item.key, "empty")
                self.result[item.key] = "empty"
                self.remember_page(item, {"posts": 0, "next": False})
                log("   Accepted as genuinely empty"
                    + ("" if item.page == 1 else f" (page {item.page})")
                    + " - later pages for this card will be skipped")
            else:
                self.result[item.key] = status
                log(f"   skipped ({status}) - it will be tried again on the next run")
                # Soft-block / skip tabs are useless for "Save all tabs" — close them
                if status == "skip" and len(self.driver.window_handles) > 1:
                    try:
                        self.driver.close()
                        self.driver.switch_to.window(self.driver.window_handles[-1])
                    except Exception:  # noqa: BLE001
                        pass
            if n < len(todo):
                lo, hi = SOFT_BLOCK_COOLDOWN if self.saw_soft_block else self.delay
                pause = random.uniform(lo, hi)
                why = " (cooldown after soft block)" if self.saw_soft_block else ""
                log(f"   pause {pause:.0f}s{why}")
                end = time.time() + pause
                while time.time() < end:
                    self.scan()
                    if poll_key() == "q":
                        raise KeyboardInterrupt
                    time.sleep(1)
        if opened:
            self.wait_for_batch(opened)
        time.sleep(3)
        self.scan()                            # a last look for a late save


# =====================================================================================
# setup (one time)
# =====================================================================================
SETUP_TEXT = f"""
=== ONE-TIME SETUP of the campus automation browser ===
This reuses the LinkedIn project's Edge profile (download path is not changed).
Profile: {PROFILE_DIR}
Downloads (SingleFile): {STAGING}
In THAT Edge window:
  1. Sign in at google.com (optional).
  2. Install / confirm SingleFile, pin its button.
  3. Daily: right-click SingleFile > "Save all tabs" when Script 7 beeps.
  4. Downloads location must stay: {STAGING}
If the LinkedIn Script 7 profile is already set up, you can skip this.
"""


def setup_mode() -> int:
    start_edge((SINGLEFILE_EDGE_URL, "https://www.google.com"))
    print(SETUP_TEXT)
    input("Press Enter here when SingleFile is installed... ")
    log("Self-test: opening example.com - click the SingleFile button on that tab (not needed if auto-save is on).")
    STAGING.mkdir(exist_ok=True)
    before = {p.name for p in STAGING.glob("*.html")}
    driver = attach()
    driver.switch_to.new_window("tab")
    try:
        driver.get("https://example.com")
    except Exception:  # noqa: BLE001
        pass
    found = None
    downloads = Path(os.environ.get("USERPROFILE", "")) / "Downloads"
    dl_before = {p.name for p in downloads.glob("*.html")} if downloads.is_dir() else set()
    for _ in range(120):
        new = [p for p in STAGING.glob("*.html") if p.name not in before]
        if new:
            found = new[0]
            break
        time.sleep(1)
    if found:
        log(f"OK - SingleFile saved {found.name} into downloads\\. Setup is complete.")
        reject(found, "other_page")
        SETUP_MARKER.write_text(f"{datetime.now():%Y-%m-%d %H:%M}", encoding="utf-8")
        return 0
    stray = [p for p in downloads.glob("*.html") if p.name not in dl_before] if downloads.is_dir() else []
    if stray:
        log(f"SingleFile saved to your normal Downloads folder instead ({stray[0].name}). In Edge: Settings > Downloads > "
            f"Location, choose {STAGING}, then run this setup again.")
    else:
        log("No file appeared within 2 minutes. Check that SingleFile is installed and that you clicked its button on the "
            "example.com tab, then run this setup again.")
    if input("Continue anyway and mark setup as done? (y/N) ").strip().lower() == "y":
        SETUP_MARKER.write_text("manual", encoding="utf-8")
        return 0
    return 1


# =====================================================================================
# main
# =====================================================================================
def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="Campus hiring Google searches in Edge + SingleFile (no email send).")
    ap.add_argument("--setup", action="store_true", help="One-time browser setup (reuses LinkedIn 07 profile).")
    ap.add_argument("--dry-run", action="store_true", help="Show the plan only; open nothing.")
    ap.add_argument("--only", default="", help="Only cards whose name contains this text (for testing).")
    ap.add_argument("--pages", type=int, default=PAGES_PER_CARD, help="Result pages per card (default 1).")
    ap.add_argument("--no-record", action="store_true", help="Do not record the days as covered in the database.")
    ap.add_argument("--test", action="store_true",
                    help="Test run: only the first two campus cards; days are not recorded as covered.")
    ap.add_argument("--force", action="store_true", help="Ignore coverage and use the full 5-day window (testing; never records).")
    ap.add_argument("--reset", action="store_true", help="Forget progress of an interrupted run.")
    ap.add_argument("--mark-covered", action="store_true",
                    help="Mark today's uncovered search days as covered (no browser).")
    ap.add_argument("--save-mode", choices=("batch", "auto"), default="batch",
                    help="batch (default): open all tabs, then SingleFile > Save all tabs once.")
    ap.add_argument("--delay-min", type=float, default=DELAY_MIN)
    ap.add_argument("--delay-max", type=float, default=DELAY_MAX)
    args = ap.parse_args()

    if args.setup:
        return setup_mode()

    conn = connect_db()
    today = date.today()
    if args.force:
        dates = list(window_dates(today))
    else:
        dates = list(uncovered_dates(conn, today))
    if not dates:
        log("Nothing new to search: every day in the last 5 days is already covered.")
        return 0
    after, before_excl = dates[0], dates[-1] + timedelta(days=1)
    log(f"Days to search: {', '.join(d.strftime('%d %b') for d in dates)}  (after:{after} before:{before_excl})")
    log(f"SingleFile downloads folder (unchanged): {STAGING}")

    def record_days_covered(state: State | None = None) -> None:
        run_id = new_run_id()
        conn.execute(
            "INSERT INTO search_runs(run_id, created_at, after_date, before_date, dates_json) VALUES (?, ?, ?, ?, ?)",
            (run_id, now_iso(), after.isoformat(), before_excl.isoformat(),
             json.dumps([d.isoformat() for d in dates])),
        )
        conn.commit()
        mark_dates_covered(conn, dates, run_id)
        if state is not None:
            state.clear()
        else:
            State(f"{after}|{before_excl}").clear()
        log(f"Recorded {len(dates)} day(s) as covered. Next: run Script 8 to move downloads and extract CSV.")

    if args.mark_covered:
        if args.no_record or args.force or args.test:
            log("--mark-covered cannot be combined with --no-record / --force / --test.")
            return 1
        record_days_covered()
        return 0

    if args.test:
        log("TEST RUN: only " + ", ".join(TEST_CARDS) + " - the days will NOT be recorded as covered.")
    items, notes = build_plan(after, before_excl, max(1, args.pages), args.only,
                              TEST_CARDS if args.test else ())
    for n in notes:
        log(f"note: {n}")
    cards = list(dict.fromkeys(i.card for i in items))
    log(f"Cards: {len(cards)} | pages to open: up to {len(items)}")
    if args.dry_run:
        for c in cards:
            print("  -", c)
        print("\nFirst query:\n ", urllib.parse.unquote_plus(items[0].url) if items else "(none)")
        return 0
    if not items:
        log("No cards selected.")
        return 0
    if not SETUP_MARKER.exists():
        log("The automation browser has not been set up yet. Run RUN_07A_Setup_Browser.bat once "
            "(or use the LinkedIn project's already-set-up profile).")
        return 1

    STAGING.mkdir(parents=True, exist_ok=True)
    clean_old_rejected()
    state = State(f"{after}|{before_excl}", fresh=args.reset)
    start_edge()
    driver = attach()
    runner = Runner(driver, items, state, ROOT, (args.delay_min, args.delay_max), args.save_mode)
    interrupted = False
    try:
        runner.run()
    except KeyboardInterrupt:
        interrupted = True
        log("Stopped. What you already saved stays. The browser stays open.")
    except BrowserGone:
        interrupted = True
        log("The browser window was closed. What you already saved stays.")

    done = [i for i in items if state.done.get(i.key) in ("saved", "empty", "n/a")]
    saved = sum(1 for i in items if state.done.get(i.key) == "saved")
    left = [i for i in items if i not in done]
    print("\n" + "=" * 70)
    log(f"Finished: {saved} page(s) detected in downloads, "
        f"{sum(1 for i in items if state.done.get(i.key) == 'empty')} empty, {len(left)} not done")
    log(f"Next: RUN_08_Move_And_Extract_Campus_Contacts.bat (moves from {STAGING})")
    for i in left:
        print(f"   not done: {i.card} (page {i.page})")

    can_record = not (args.no_record or args.force or args.test)
    if not can_record:
        log("Days NOT recorded as covered (--no-record / --force / --test).")
        return 1 if interrupted else 0

    if interrupted or left:
        prompt = ("Stopped early. Mark these days as covered with what you have downloaded? "
                  "(Y/n) " if interrupted else
                  "Some pages are not done. Mark the days as covered anyway? (Y/n) ")
        answer = input(prompt).strip().lower()
        record = answer in ("", "y", "yes")
    else:
        record = True
    if record:
        record_days_covered(state)
    else:
        log("Days NOT recorded as covered. Run again to finish, or later: "
            "python run_search_and_save.py --mark-covered")
    return 1 if interrupted else 0


if __name__ == "__main__":
    sys.exit(main())
