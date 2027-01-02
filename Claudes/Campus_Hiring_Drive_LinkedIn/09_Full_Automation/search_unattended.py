"""
Script 9, step 1 - run the campus Google searches with nobody at the PC.

Campus Script 07 is loaded unchanged; only its helpers are used (plan, days to search, the automation Edge,
page check, detection of saved files). For each campus query (page 1):
  - it is opened in the automation Edge (the LinkedIn project's profile; the SingleFile download folder
    is unchanged)
  - SingleFile auto-save saves the results page. If no file arrives within AUTOSAVE_WAIT seconds
    (auto-save off), this script saves the results page itself in the same folder, in a form Script 08
    reads the same way - so nothing depends on clicking "Save all tabs"
  - "no results": a control search that always has results tells a real empty search from a Google block
  - Google block / CAPTCHA that does not clear: the query is dropped for this run and the run moves on
Progress is kept in run_state.json, so a restart carries on with the queries not done yet.
At the end the days are marked covered in the campus database (not with --force / --no-record / --only).

Exit codes: 0 done, 3 stopped on purpose (see the log), anything else = crash (the supervisor restarts it).
"""

from __future__ import annotations

import argparse
import html
import importlib.util
import json
import os
import random
import re
import socket
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote_plus

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
C07_DIR = ROOT / "07_Automated_Search_Launcher"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(C07_DIR))

spec = importlib.util.spec_from_file_location("campus_script07", C07_DIR / "run_search_and_save.py")
c7 = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = c7
spec.loader.exec_module(c7)

c7.STATE_FILE = HERE / "run_state.json"     # own progress file; Script 07's attended runs are not affected
c7.LOG_DIR = HERE / "logs"
log = c7.log

QUERY_GAP = (60, 120)           # seconds between queries (random); 2026-12-26 user: 1-2 min (was 20-45 s)
RESULT_WAIT = 90                # seconds for a results page to appear
CAPTCHA_WAIT = 20               # Mac: short (README_MAC: never hang on a block); then the run stops Google
AUTOSAVE_WAIT = 40              # seconds for SingleFile auto-save before this script saves the page itself
BLOCK_REST = (180, 300)         # (Windows only - not used on the Mac: a block stops Google for the run)
GOOGLE_COOLDOWN_MIN = 45        # (no longer used for a single block - see BLOCK_REOPEN_WAIT)
BLOCK_REOPEN_WAIT = 300         # user 2026-12-22 (this project only): on a CAPTCHA / block close the browser, wait 5 min,
                                # reopen and go on with the NEXT query - every time, 5 min (no 45-min stop)
COOLDOWN_FILE = HERE / "google_block_until.txt"
OTHER_RUN_WAIT = 10 * 3600      # wait at most this long for LinkedIn Script 7 / 9 / 10 or Campus 07
OTHER_RUN_SCRIPTS = ("run_search_and_save.py", "run_split_title_search.py", "run_split_title_hiring_batched.py")
EXIT_STOPPED = 3

RESULTS_JS = r"""
const out = [], seen = new Set();

function liPost(a) {   // 2026-12-22: Google may wrap result links (/url?q=..., data-href); unwrap before checking
  const cands = [a.href, a.getAttribute('data-href') || '', a.getAttribute('data-url') || ''];
  for (const c of cands) {
    let u; try { u = new URL(c, location.href); } catch (e) { continue; }
    if (/(^|\.)google\./i.test(u.hostname)) {
      const inner = u.searchParams.get('q') || u.searchParams.get('url') || '';
      try { u = new URL(inner); } catch (e) { continue; }
    }
    if (/(^|\.)linkedin\.com$/i.test(u.hostname) && u.pathname.startsWith('/posts/')) return u;
  }
  return null;
}
const liGoto = a => /\/goto\?url=/.test(a.getAttribute('href') || '') && a.querySelector('h3') &&
  /^\s*LinkedIn\s*·/m.test(((a.closest('div.MjjYud, div.g, div[data-hveid], div[data-rpos]') || a.parentElement || {}).innerText) || '');
for (const a of document.querySelectorAll('a[href]')) {
  if (!liPost(a) && liGoto(a)) {          // 2026-12-24: resolved to the LinkedIn address in Python (one 302 each)
    if (seen.has(a.href)) continue;
    seen.add(a.href);
    const box = a.closest('div.MjjYud, div.g, div[data-hveid], div[data-rpos]');
    const sn = box ? box.querySelector('.VwiC3b') : null;
    out.push({href: a.href, goto: true, title: (a.querySelector('h3').innerText || '').trim(), snippet: sn ? sn.innerText.trim() : ''});
    continue;
  }
  const u = liPost(a);
  if (!u) continue;
  const href = 'https://www.linkedin.com' + u.pathname;
  if (seen.has(href)) continue;
  seen.add(href);
  const h3 = a.querySelector('h3');
  const box = a.closest('div.g, div.MjjYud, div[data-hveid]');
  const sn = box ? box.querySelector('.VwiC3b') : null;
  out.push({href: href, title: (h3 ? h3.innerText : a.innerText || '').trim(),
            snippet: sn ? sn.innerText.trim() : ''});
}
return out;
"""

CONSENT_JS = r"""
for (const b of document.querySelectorAll('button, input[type=submit]')) {
  const t = (b.innerText || b.value || '').trim().toLowerCase();
  if (t === 'reject all' || t === 'accept all' || t === 'i agree') { b.click(); return true; }
}
return false;
"""


def internet_ok() -> bool:
    for host in ("www.google.com", "1.1.1.1"):
        try:
            socket.create_connection((host, 443), timeout=5).close()
            return True
        except OSError:
            continue
    return False


def other_runs() -> list[str]:
    """LinkedIn Script 7 / 9 / 10 or Campus Script 07 running = the same Edge profile is in use."""
    try:                                                     # Mac: pgrep instead of PowerShell
        out = subprocess.run(["pgrep", "-fl", "python"], capture_output=True, text=True, timeout=30).stdout
        out = "\n".join(f"{ln.split(' ', 1)[0]}|{ln.split(' ', 1)[1] if ' ' in ln else ''}"
                        for ln in out.splitlines())
    except Exception:  # noqa: BLE001
        return []
    found = []
    for line in out.splitlines():
        pid, _, cmd = line.partition("|")
        if pid.strip().isdigit() and int(pid) != os.getpid():
            found += [s for s in OTHER_RUN_SCRIPTS if s in cmd]
    return found


def wait_for_other_runs() -> None:
    start, last = time.time(), 0.0
    while True:
        running = other_runs()
        if not running:
            return
        if time.time() - start > OTHER_RUN_WAIT:
            log(f"!!! {', '.join(running)} still running after {OTHER_RUN_WAIT // 3600} h - stopping")
            raise SystemExit(EXIT_STOPPED)
        if time.time() - last > 300:
            last = time.time()
            log(f"waiting: {', '.join(sorted(set(running)))} is using the automation Edge "
                f"({(time.time() - start) / 60:.0f} min so far)")
        time.sleep(60)


def notify(title: str, body: str, shot: str = "") -> None:
    """Telegram (user 2026-12-22): only when a Google CAPTCHA / block could NOT be handled. No token in the code."""
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram, telegram_photo
        if shot and Path(shot).exists():
            telegram_photo(shot, f"{title}\n{body}"[:1000])
        else:
            _telegram(title, body)
    except Exception as e:  # noqa: BLE001
        log(f"   Telegram not sent: {e}")


def google_bounds(dates: list[date]) -> tuple[date, date]:
    """Google after: and before: are both exclusive."""
    return dates[0] - timedelta(days=1), dates[-1] + timedelta(days=1)


def control_url(after: date, before: date) -> str:
    return "https://www.google.com/search?q=" + quote_plus(
        f"site:linkedin.com/posts/ \"campus placement\" after:{after.isoformat()} before:{before.isoformat()}")   # 2026-12-25 user: campus word (was plain hiring)


class Searcher:
    def __init__(self, items, state, after: date, before: date) -> None:
        self.items, self.state, self.after, self.before = items, state, after, before
        self.by_match = {i.match: i for i in items}
        self.driver = None
        self.blocks = 0
        self.stopped_by_block = False
        self.block_shots, self.block_kinds = [], []
        self.reopen_pending = False

    # ---- browser ------------------------------------------------------------------------------------
    @staticmethod
    def _ensure_open_page() -> None:
        """2027-01-01: Edge can be running (debug port up) with NO open page, e.g. after the previous step closed its
        last tab. selenium then fails ("unable to discover open pages") or window_handles is empty. Open one blank tab
        through the debug port first."""
        import urllib.request
        base = f"http://127.0.0.1:{c7.DEBUG_PORT}"
        for _ in range(5):
            try:
                with urllib.request.urlopen(base + "/json/list", timeout=5) as r:
                    pages = [t for t in json.loads(r.read().decode("utf-8")) if t.get("type") == "page"]
                if pages:
                    return
                req = urllib.request.Request(base + "/json/new?about:blank", method="PUT")
                with urllib.request.urlopen(req, timeout=5):
                    pass
                log("   Edge had no open window - opened a blank tab")
            except Exception:  # noqa: BLE001
                pass
            time.sleep(1.5)

    def start(self) -> None:
        c7.start_edge()
        self._ensure_open_page()
        last_exc: Exception | None = None
        for _ in range(3):
            try:
                self.driver = c7.attach()
                break
            except Exception as exc:  # noqa: BLE001  (e.g. SessionNotCreatedException right after a tab change)
                last_exc = exc
                time.sleep(3)
                self._ensure_open_page()
        else:
            raise last_exc  # type: ignore[misc]
        d = self.driver
        if not d.window_handles:
            try:
                d.switch_to.new_window("tab")
            except Exception:  # noqa: BLE001
                d.execute_cdp_cmd("Target.createTarget", {"url": "about:blank"})
        handles = list(d.window_handles)
        for h in handles[1:]:
            try:
                d.switch_to.window(h)
                d.close()
            except Exception:  # noqa: BLE001
                pass
        d.switch_to.window(d.window_handles[0])

    def close_browser(self) -> None:
        try:
            self.driver.execute_cdp_cmd("Browser.close", {})
        except Exception:  # noqa: BLE001
            pass
        for _ in range(30):
            if not c7.cdp_up():
                break
            time.sleep(1)
        self.driver = None

    def load(self, url: str) -> None:
        from selenium.common.exceptions import TimeoutException
        try:
            self.driver.get(url)
        except TimeoutException:
            pass

    def scan(self) -> list[str]:
        return c7.scan_staging(c7.STAGING, self.by_match, self.state, ROOT, quiet=True)

    def wait_page(self) -> tuple[str, dict]:
        """results / soft_block / captcha / timeout"""
        start, consent_tries, saw_captcha = time.time(), 0, False
        while True:
            info = c7.page_info(self.driver)
            kind = c7.classify(info)
            if kind == "captcha" and not saw_captcha:
                saw_captcha = True
                log(f"   Google CAPTCHA shown - waiting up to {CAPTCHA_WAIT}s for it to clear")
            if kind in ("results", "soft_block"):
                if saw_captcha:
                    log("   CAPTCHA cleared - carrying on (handled, no Telegram)")
                return kind, info
            if kind == "consent" and consent_tries < 3:
                consent_tries += 1
                try:
                    if self.driver.execute_script(CONSENT_JS):
                        log("   Google consent page dismissed")
                except Exception:  # noqa: BLE001
                    pass
            limit = CAPTCHA_WAIT if kind == "captcha" else RESULT_WAIT
            if time.time() - start > limit:
                return ("captcha" if kind == "captcha" else "timeout"), info
            time.sleep(2)

    # ---- saving -------------------------------------------------------------------------------------
    def wait_for_autosave(self, item) -> bool:
        end = time.time() + AUTOSAVE_WAIT
        while time.time() < end:
            if item.key in self.scan() or self.state.done.get(item.key) == "saved":
                return True
            time.sleep(2)
        return False

    def resolve_goto(self, results: list) -> list:
        """2026-12-24: Google's /goto?url=<token> links -> the LinkedIn post address, from the 302 'Location' of ONE
        request each (the redirect is not followed, LinkedIn is not loaded). 2-5 s apart (human pace)."""
        import urllib.error, urllib.request
        if not any(r.get("goto") for r in results):
            return results
        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        opener = urllib.request.build_opener(_NoRedirect)
        ua = self.driver.execute_script("return navigator.userAgent")
        cookies = "; ".join(f"{c['name']}={c['value']}" for c in self.driver.get_cookies())
        ref = self.driver.current_url
        out, n = [], 0
        for r in results:
            if not r.get("goto"):
                out.append(r); continue
            if n:
                time.sleep(random.uniform(2, 5))
            n += 1
            loc = ""
            try:
                req = urllib.request.Request(r["href"], headers={"User-Agent": ua, "Cookie": cookies, "Referer": ref})
                opener.open(req, timeout=20)
            except urllib.error.HTTPError as e:
                loc = e.headers.get("Location") or ""
            except Exception as e:  # noqa: BLE001
                log(f"   could not resolve a Google link ({str(e)[:60]})")
            m = re.match(r"https?://([a-z]+\.)?linkedin\.com(/posts/[^?#\s]+)", loc)
            if m:
                out.append({"href": "https://www.linkedin.com" + m.group(2), "title": r["title"], "snippet": r["snippet"]})
        log(f"   {len(out)} LinkedIn post link(s) resolved from {n} Google link(s)")
        return out

    def save_page_myself(self, item) -> bool:
        """SingleFile did not save the page: write the results in the form Script 08 reads."""
        results = self.driver.execute_script(RESULTS_JS) or []
        results = self.resolve_goto(results)
        if not results:
            return False
        rows = "\n".join(
            f'<div class=g><a class=zReHs href={html.escape(r["href"], quote=True)}>'
            f'<h3 class=LC20lb>{html.escape(r["title"])}</h3></a>'
            f'<div class=VwiC3b>{html.escape(r["snippet"])}</div></div>'
            for r in results)
        now = datetime.now()
        page = (f"<!--\n Page saved by Campus Script 9 (SingleFile auto-save did not save it)\n"
                f" url: {item.url}\n saved date: {now:%a %b %d %Y %H:%M:%S}\n-->\n"
                f"<!DOCTYPE html><html><head><meta charset=utf-8><title>{html.escape(item.card)}</title></head>"
                f"<body>\n{rows}\n</body></html>\n")
        page += "<!--" + " " * max(0, 1100 - len(page)) + "-->\n"    # Script 07 ignores files under 1000 bytes
        c7.STAGING.mkdir(parents=True, exist_ok=True)
        target = c7.STAGING / f"Campus-Search ({now:%Y-%m-%d %H-%M-%S}).html"
        target.write_text(page, encoding="utf-8")
        time.sleep(3)
        self.scan()
        if self.state.done.get(item.key) == "saved":
            log(f"   saved by this script ({len(results)} LinkedIn results) -> {target.name}")
            return True
        return False

    # ---- one query ----------------------------------------------------------------------------------
    def control_has_results(self) -> bool:
        self.load(control_url(self.after, self.before))
        kind, _ = self.wait_page()
        return kind == "results"

    def keep_results(self, item, info: dict) -> None:
        log(f"   results page ready ({info.get('posts', 0)} LinkedIn links)")
        if self.wait_for_autosave(item):
            log("   saved by SingleFile auto-save")
        elif not self.save_page_myself(item):
            self.state.set(item.key, "blocked")
            log("   !!! the page could not be saved - dropped for this run")

    def process(self, item) -> None:
        self.load(item.url)
        kind, info = self.wait_page()
        if kind == "results":
            self.keep_results(item, info)
            return
        # 2026-12-26 (user): no reload and no second load of the same search - fewer Google page loads per search.
        if kind == "soft_block":
            log("   'no results' page - checking with a control search")
            time.sleep(random.uniform(6, 15))          # human pace before the next page load
            if self.control_has_results():
                self.state.set(item.key, "empty")
                log("   control search works, so this search is genuinely empty")
                return
        self.state.set(item.key, "blocked")
        self.blocks += 1
        shot = ""
        try:
            shot = str(c7.LOG_DIR / f"google_block_{datetime.now():%Y%m%d_%H%M%S}.png")
            self.driver.save_screenshot(shot)
        except Exception:  # noqa: BLE001
            shot = ""
        self.block_shots.append(shot)
        self.block_kinds.append(kind)
        log(f"   Google block ({kind}) - this query is dropped for the run (the next run searches the day again); "
            f"closing the browser, waiting {BLOCK_REOPEN_WAIT // 60} min, then reopening for the next query")
        self.reopen_pending = True

    def run(self) -> None:
        todo = [i for i in self.items if self.state.done.get(i.key) not in ("saved", "empty", "blocked")]
        log(f"{len(todo)} quer(ies) to do, {len(self.items) - len(todo)} already done in an earlier session")
        if not todo:
            return
        self.start()
        for n, item in enumerate(todo, 1):
            if not internet_ok():
                log("   the internet is down - waiting for it to come back (up to 1 h)")
                start = time.time()
                while not internet_ok():
                    if time.time() - start > 3600:
                        log("!!! no internet for 1 hour - stopping")
                        raise SystemExit(EXIT_STOPPED)
                    time.sleep(30)
            log(f"[{n}/{len(todo)}] {item.card}")
            self.process(item)
            if self.reopen_pending:
                self.reopen_pending = False
                if n < len(todo):
                    self.close_browser()
                    time.sleep(BLOCK_REOPEN_WAIT)
                    log("   reopening the browser")
                    self.start()
                continue
            if n < len(todo):
                pause = random.uniform(*QUERY_GAP)
                log(f"   pause {pause:.0f}s")
                end = time.time() + pause
                while time.time() < end:
                    self.scan()
                    time.sleep(1)
        time.sleep(3)
        self.scan()
        d = self.driver
        try:
            for h in list(d.window_handles)[1:]:
                d.switch_to.window(h)
                d.close()
            d.switch_to.window(d.window_handles[0])
            d.get("about:blank")
        except Exception:  # noqa: BLE001
            pass


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="Campus Script 9 step 1: unattended campus Google searches.")
    ap.add_argument("--dry-run", action="store_true", help="Show the plan only; open nothing.")
    ap.add_argument("--only", default="", help="Only cards whose name contains this text (test).")
    ap.add_argument("--force", action="store_true", help="Search the full 5-day window even if covered (never records).")
    ap.add_argument("--no-record", action="store_true", help="Do not mark the days as covered.")
    ap.add_argument("--reset", action="store_true", help="Forget the progress of an interrupted run.")
    ap.add_argument("--today", default="", help="Search as if today were this day (YYYY-MM-DD).")
    args = ap.parse_args()

    today = date.fromisoformat(args.today) if args.today else date.today()
    conn = c7.connect_db()
    dates = list(c7.window_dates(today)) if args.force else list(c7.uncovered_dates(conn, today))
    if not dates:
        log("Nothing new to search: every day in the last 5 days is already covered.")
        return 0
    after, before = google_bounds(dates)
    log(f"Days to search: {', '.join(d.strftime('%d %b') for d in dates)}  "
        f"(after:{after} before:{before})")
    items, _ = c7.build_plan(after, before, 1, args.only)
    if not items:
        log("No campus cards selected.")
        return 0
    for i in items:
        log(f"  - {i.card}")
    if args.dry_run:
        log(f"Dry run: {len(items)} quer(ies); nothing opened.")
        return 0
    if not c7.SETUP_MARKER.exists():
        # Mac 2026-12-22: not a stop any more - this script saves the results pages itself (SingleFile only
        # saves them sooner). One-time setup still advised: RUN_1_Setup_Browser.command (Google sign-in).
        log("note: the automation Edge has no SingleFile setup - results pages are saved by this script")
        global AUTOSAVE_WAIT
        AUTOSAVE_WAIT = 0

    try:
        until = float(COOLDOWN_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        until = 0.0
    if time.time() < until:
        log(f"Google cool-down after a block until {datetime.fromtimestamp(until):%H:%M} - no searches this run "
            "(extraction, report and Telegram still run).")
        return 0
    wait_for_other_runs()
    state = c7.State(f"{after}|{before}", fresh=args.reset)
    searcher = Searcher(items, state, after, before)
    searcher.run()

    done = state.done
    saved = [i for i in items if done.get(i.key) == "saved"]
    empty = [i for i in items if done.get(i.key) == "empty"]
    dropped = [i for i in items if done.get(i.key) == "blocked"]
    log(f"Searches finished: {len(saved)} saved, {len(empty)} genuinely empty, {len(dropped)} dropped (Google block)")
    if dropped and not saved and not empty:
        # Not handled: every search was blocked even with close / 5-min wait / reopen (user: Telegram only then)
        kinds = ", ".join(sorted(set(searcher.block_kinds))) or "block"
        notify("❗ IMPORTANT\nCampus hiring drive: Google CAPTCHA / block NOT handled",
               f"All {len(dropped)} searches were blocked ({kinds}), even after closing the browser, waiting "
               f"{BLOCK_REOPEN_WAIT // 60} min and reopening each time. The run goes on with pages already saved; "
               "the next run searches these days again.", next((x for x in reversed(searcher.block_shots) if x), ""))
    for i in dropped:
        log(f"   dropped: {i.card}")
    if dropped and not (args.force or args.no_record or args.only):
        log("Days NOT recorded as covered: Google blocked this run, so the next run searches them again.")
        state.clear()
    elif args.force or args.no_record or args.only:
        log("Days NOT recorded as covered (--force / --no-record / --only).")
        if not args.only:
            state.clear()           # a later --force run searches these days again
    else:
        run_id = c7.new_run_id()
        conn.execute(
            "INSERT INTO search_runs(run_id, created_at, after_date, before_date, dates_json) VALUES (?, ?, ?, ?, ?)",
            (run_id, c7.now_iso(), after.isoformat(), before.isoformat(), json.dumps([d.isoformat() for d in dates])),
        )
        conn.commit()
        c7.mark_dates_covered(conn, dates, run_id)
        state.clear()
        log(f"Recorded {len(dates)} day(s) as covered.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
