# public_linkedin_browser.py
"""Logged-out LinkedIn post opener for Hiring Post Emailer (Sandeep).

Chrome Profile 2 (saved LinkedIn login) must only scan activity/search lists.
Individual post URLs open here in Edge InPrivate (dedicated empty user-data) —
same idea as protocoljobs public scrape: race the auth wall (~2–3s), never click
Sign in / Join / Confirm credentials.

Pattern adapted from E:\\Claudes\\protocoljobs\\src\\public_linkedin_browser.py
"""
from __future__ import annotations

import json
import logging
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

logger = logging.getLogger(__name__)

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(SCRIPT_DIR, "config", "public_linkedin_browser.json")

_AUTH_WALL_SNIPPETS = (
    "sign in to view more content",
    "create your free account or sign in",
    "continue with google",
    "sign in with email",
    "new to linkedin?",
)
_LINKEDIN_NON_POST_BITS = (
    "/signup", "/login", "/authwall", "cold-join", "/uas/", "/checkpoint/",
)


def load_public_browser_config(path: str | None = None) -> dict:
    cfg_path = path or CONFIG_PATH
    with open(cfg_path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid public browser config: {cfg_path}")

    browser = (data.get("browser") or "edge").strip().lower()
    data["browser"] = browser if browser in ("edge", "firefox") else "edge"
    data["private_mode"] = bool(data.get("private_mode", True))

    edge = (data.get("chrome_exe") or "").strip()
    if not edge or not os.path.isfile(edge):
        for candidate in (
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",  # Mac
        ):
            if os.path.isfile(candidate):
                data["chrome_exe"] = candidate
                break

    ff = (data.get("firefox_exe") or "").strip()
    if not ff or not os.path.isfile(ff):
        for candidate in (
            r"C:\Program Files\Mozilla Firefox\firefox.exe",
            r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
            "/Applications/Firefox.app/Contents/MacOS/firefox",  # Mac
        ):
            if os.path.isfile(candidate):
                data["firefox_exe"] = candidate
                break

    data["_config_path"] = os.path.abspath(cfg_path)
    return data


def debugging_port_open(port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.4)
            return sock.connect_ex(("127.0.0.1", int(port))) == 0
    except Exception:
        return False


def keep_browser_open(driver):
    def _leave(*_a, **_k):
        return None
    driver.quit = _leave
    return driver


def _kill_listeners_on_port(port: int) -> None:
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["lsof", "-nP", f"-iTCP:{int(port)}", "-sTCP:LISTEN", "-t"],
                                 capture_output=True, text=True, timeout=15).stdout or ""
            for pid in [p.strip() for p in out.splitlines() if p.strip().isdigit()]:
                subprocess.run(["kill", pid], capture_output=True, timeout=15)
                logger.info(f"  ✓ Stopped prior public-browser PID {pid} on port {port}")
        except Exception as e:
            logger.warning(f"  ⚠️ Could not clear port {port}: {e}")
        return
    try:
        result = subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                f"Get-NetTCPConnection -LocalPort {int(port)} -State Listen -ErrorAction SilentlyContinue"
                f" | Select-Object -ExpandProperty OwningProcess",
            ],
            capture_output=True, text=True, timeout=15, encoding="utf-8", errors="replace",
        )
        pids = [p.strip() for p in (result.stdout or "").splitlines() if p.strip().isdigit()]
        for pid in pids:
            subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True, timeout=15)
            logger.info(f"  ✓ Stopped prior public-browser PID {pid} on port {port}")
    except Exception as e:
        logger.warning(f"  ⚠️ Could not clear port {port}: {e}")


# LinkedIn "Share to X" opens these in a second Edge window — block at the network layer.
_BLOCKED_X_TWITTER_URL_PATTERNS = (
    "*://x.com/*",
    "*://www.x.com/*",
    "*://twitter.com/*",
    "*://www.twitter.com/*",
    "*://mobile.twitter.com/*",
    "*://t.co/*",
)


def block_x_twitter_urls(driver) -> bool:
    """CDP Network.setBlockedURLs so Edge cannot load X/Twitter share pages."""
    if not driver:
        return False
    try:
        driver.execute_cdp_cmd("Network.enable", {})
        driver.execute_cdp_cmd(
            "Network.setBlockedURLs",
            {"urls": list(_BLOCKED_X_TWITTER_URL_PATTERNS)},
        )
        logger.info(
            "  ✓ Edge CDP blocking X/Twitter URLs: "
            + ", ".join(_BLOCKED_X_TWITTER_URL_PATTERNS)
        )
        return True
    except Exception as e:
        logger.warning(f"  ⚠️ Could not enable Edge X/Twitter URL block: {e}")
        return False


def close_extra_edge_windows(driver) -> int:
    """
    Keep a single Edge window/tab for LinkedIn scraping; close every other one.
    Popups (share, signup, x.com, blank) are closed.
    """
    if not driver:
        return 0
    try:
        handles = list(driver.window_handles or [])
    except Exception:
        return 0
    if len(handles) <= 1:
        return 0

    keep = None
    try:
        current = driver.current_window_handle
    except Exception:
        current = None

    scored = []
    for h in handles:
        try:
            driver.switch_to.window(h)
            u = (driver.current_url or "").lower()
        except Exception:
            u = ""
        score = 0
        if "linkedin.com/posts/" in u or "linkedin.com/feed/update/" in u:
            score = 3
        elif "linkedin.com" in u and not any(
            bit in u for bit in ("/signup", "/login", "/authwall", "cold-join")
        ):
            score = 2
        elif u.startswith("about:") or not u:
            score = 0
        else:
            score = 1  # non-LinkedIn (e.g. x.com share)
        scored.append((score, h == current, h, u))

    scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
    for score, _is_cur, h, _u in scored:
        if score >= 2:
            keep = h
            break
    if keep is None:
        keep = current if current in handles else handles[0]

    closed = 0
    for h in handles:
        if h == keep:
            continue
        try:
            driver.switch_to.window(h)
            url_bit = ""
            try:
                url_bit = (driver.current_url or "")[:80]
            except Exception:
                pass
            driver.close()
            closed += 1
            logger.info(f"  ℹ️ Closed extra Edge window: {url_bit or h}")
        except Exception as e:
            logger.warning(f"  ⚠️ Could not close extra Edge window: {e}")

    try:
        driver.switch_to.window(keep)
    except Exception:
        try:
            leftover = list(driver.window_handles or [])
            if leftover:
                driver.switch_to.window(leftover[0])
        except Exception:
            pass

    if closed:
        logger.info(f"  ✓ Closed {closed} extra Edge window(s); one tab kept")
    return closed


def neutralize_x_twitter_links(driver) -> int:
    """Disable on-page Share-to-X / twitter / t.co anchors so they cannot spawn windows."""
    script = """
    let n = 0;
    const re = /x\\.com|twitter\\.com|t\\.co\\//i;
    for (const a of document.querySelectorAll('a[href]')) {
      const href = a.getAttribute('href') || '';
      if (!re.test(href)) continue;
      a.removeAttribute('target');
      a.setAttribute('href', '#');
      a.addEventListener('click', function (e) { e.preventDefault(); e.stopPropagation(); }, true);
      n += 1;
    }
    return n;
    """
    try:
        n = int(driver.execute_script(script) or 0)
    except Exception:
        n = 0
    if n:
        logger.info(f"  ℹ️ Neutralized {n} X/Twitter link(s) on page")
    return n


def _attach_edge(port: int):
    from selenium import webdriver
    from selenium.webdriver.edge.options import Options as EdgeOptions

    options = EdgeOptions()
    options.add_experimental_option("debuggerAddress", f"127.0.0.1:{port}")
    driver = keep_browser_open(webdriver.Edge(options=options))
    block_x_twitter_urls(driver)
    return driver


def _kill_edge_user_data(user_data: str) -> None:
    """Stop Edge processes already using this user-data-dir (blocks debug-port relaunch)."""
    if not user_data:
        return
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["pgrep", "-f", "--", f"--user-data-dir={user_data}"],
                                 capture_output=True, text=True, timeout=15).stdout or ""
            for pid in [p.strip() for p in out.splitlines() if p.strip().isdigit()]:
                subprocess.run(["kill", pid], capture_output=True, timeout=15)
                logger.info(f"  ✓ Stopped Edge PID {pid} using public user-data-dir")
        except Exception as e:
            logger.warning(f"  ⚠️ Could not clear Edge user-data processes: {e}")
        return
    needle = user_data.replace("/", "\\").lower()
    try:
        result = subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" -ErrorAction SilentlyContinue "
                "| Select-Object ProcessId, CommandLine | ConvertTo-Json -Compress",
            ],
            capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace",
        )
        raw = (result.stdout or "").strip()
        if not raw:
            return
        import json as _json
        rows = _json.loads(raw)
        if isinstance(rows, dict):
            rows = [rows]
        for row in rows or []:
            cmd = (row.get("CommandLine") or "").lower().replace("/", "\\")
            if needle not in cmd:
                continue
            pid = row.get("ProcessId")
            if not pid:
                continue
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=15)
            logger.info(f"  ✓ Stopped Edge PID {pid} using public user-data-dir")
    except Exception as e:
        logger.warning(f"  ⚠️ Could not clear Edge user-data processes: {e}")


def _launch_edge_inprivate(cfg: dict, start_url: str):
    exe = (cfg.get("chrome_exe") or "").strip()
    port = int(cfg.get("remote_debugging_port") or 9341)
    user_data = (cfg.get("chrome_user_data_dir") or "").strip()
    Path(user_data).mkdir(parents=True, exist_ok=True)
    # Prior Edge on this profile without --remote-debugging-port prevents port bind.
    if debugging_port_open(port):
        _kill_listeners_on_port(port)
        time.sleep(1.0)
    _kill_edge_user_data(user_data)
    time.sleep(1.0)
    args = [
        exe,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={user_data}",
        "--inprivate",
        "--no-first-run",
        "--no-default-browser-check",
        # Keep popup blocking ON so LinkedIn "Share to X" cannot spawn x.com windows.
        start_url or "about:blank",
    ]
    logger.info(
        f"  🚀 Launching Edge InPrivate for logged-out LinkedIn "
        f"(port={port}, user-data={user_data})"
    )
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 45
    while time.time() < deadline:
        if debugging_port_open(port):
            return _attach_edge(port)
        time.sleep(0.4)
    raise RuntimeError(f"Edge InPrivate did not open debug port {port}")


def _launch_firefox_private(cfg: dict, start_url: str):
    from selenium import webdriver
    from selenium.webdriver.firefox.options import Options as FirefoxOptions

    exe = (cfg.get("firefox_exe") or "").strip()
    if not exe or not os.path.isfile(exe):
        raise RuntimeError("Firefox exe not found for public LinkedIn scrape")

    profile_root = (cfg.get("firefox_user_data_dir") or "").strip()
    Path(profile_root).mkdir(parents=True, exist_ok=True)

    options = FirefoxOptions()
    options.binary_location = exe
    options.add_argument("-private-window")
    # Dedicated empty profile — never Chrome Profile 2 / never saved LinkedIn login.
    options.add_argument("-profile")
    options.add_argument(profile_root)
    logger.info(
        "  🚀 Launching Firefox private window for logged-out LinkedIn "
        f"(profile={profile_root}) — do NOT click Sign in / Confirm"
    )
    driver = keep_browser_open(webdriver.Firefox(options=options))
    try:
        driver.get(start_url or "about:blank")
    except Exception:
        pass
    return driver


def close_public_linkedin_browser(driver) -> None:
    """Actually close the public scrape browser (undo keep_browser_open no-op)."""
    if not driver:
        return
    try:
        # Restore real quit if we wrapped it; otherwise close windows + stop service.
        try:
            handles = list(driver.window_handles or [])
        except Exception:
            handles = []
        for h in handles:
            try:
                driver.switch_to.window(h)
                driver.close()
            except Exception:
                pass
        try:
            driver.service.stop()
        except Exception:
            pass
        if sys.platform == "darwin":
            # Mac Edge keeps running with no windows — stop the scrape profile's processes too.
            try:
                _kill_edge_user_data((load_public_browser_config().get("chrome_user_data_dir") or "").strip())
            except Exception:
                pass
        logger.info("  ✓ Public (logged-out) LinkedIn browser closed")
    except Exception as e:
        logger.warning(f"  ⚠️ Could not close public LinkedIn browser: {e}")


def get_public_linkedin_browser(start_url: str = "about:blank", force_relaunch: bool = False):
    """
    Launch Edge InPrivate (default) for LinkedIn post URLs.
    Never uses Chrome Profile 2 cookies / LinkedIn login.
    Never clicks credential confirm / Sign in.
    """
    cfg = load_public_browser_config()
    browser = (cfg.get("browser") or "edge").strip().lower()
    logger.info(
        f"  Public LinkedIn browser={browser} private_mode={cfg.get('private_mode')} "
        f"(logged-out scrape; Chrome Profile 2 untouched for post opens)"
    )

    if browser == "firefox":
        try:
            driver = _launch_firefox_private(cfg, start_url)
            logger.info("  ✓ Firefox private attached — stay logged out; never click Sign in")
            return driver
        except Exception as e:
            logger.error(f"  ❌ Firefox private launch failed: {e}")
            logger.info("  ℹ️ Falling back to Edge InPrivate...")
            browser = "edge"

    port = int(cfg.get("remote_debugging_port") or 9341)
    exe = (cfg.get("chrome_exe") or "").strip()
    if not exe or not os.path.isfile(exe):
        logger.error("  ❌ Edge exe not found for public LinkedIn browser")
        if browser != "firefox":
            logger.info("  ℹ️ Trying Firefox private as fallback...")
            try:
                driver = _launch_firefox_private(cfg, start_url)
                logger.info("  ✓ Firefox private attached — stay logged out; never click Sign in")
                return driver
            except Exception as e2:
                logger.error(f"  ❌ Firefox fallback also failed: {e2}")
        return None

    if force_relaunch and debugging_port_open(port):
        _kill_listeners_on_port(port)
        time.sleep(1.5)

    if debugging_port_open(port) and not force_relaunch:
        try:
            driver = _attach_edge(port)
            close_extra_edge_windows(driver)
            return driver
        except Exception as e:
            logger.warning(f"  ⚠️ Edge attach failed ({e}); relaunching InPrivate")
            _kill_listeners_on_port(port)
            time.sleep(1.5)

    try:
        driver = _launch_edge_inprivate(cfg, start_url)
        logger.info("  ✓ Edge InPrivate attached (stay logged out of LinkedIn)")
        close_extra_edge_windows(driver)
        return driver
    except Exception as e:
        logger.error(f"  ❌ Could not start Edge InPrivate for public LinkedIn: {e}")
        logger.info("  ℹ️ Falling back to Firefox private...")
        try:
            driver = _launch_firefox_private(cfg, start_url)
            logger.info("  ✓ Firefox private attached — stay logged out; never click Sign in")
            return driver
        except Exception as e2:
            logger.error(f"  ❌ Firefox fallback also failed: {e2}")
            return None


def is_linkedin_host(url: str) -> bool:
    low = (url or "").lower()
    return "linkedin.com" in low or "lnkd.in" in low


def left_linkedin(url: str) -> bool:
    low = (url or "").strip().lower()
    if not low or low.startswith("about:") or low.startswith("chrome:") or low.startswith("edge:"):
        return True
    return not is_linkedin_host(low)


def is_linkedin_non_post_page(url: str) -> bool:
    low = (url or "").lower()
    if not is_linkedin_host(low):
        return False
    return any(bit in low for bit in _LINKEDIN_NON_POST_BITS)


def is_linkedin_jobs_url(url: str) -> bool:
    low = (url or "").lower()
    return any(
        bit in low
        for bit in ("/jobs/view", "/jobs/collections", "/jobs/search", "linkedin.com/jobs/", "currentjobid=")
    )


def is_linkedin_group_post_url(url: str) -> bool:
    low = (url or "").lower()
    return "grouppost" in low or "urn:li:grouppost" in low


def _current_public_url(driver, fallback: str = "") -> str:
    try:
        return (driver.current_url or fallback or "").split("?")[0]
    except Exception:
        return (fallback or "").split("?")[0]


def dismiss_linkedin_guest_popups(driver, rounds: int = 3) -> int:
    """Close only safe guest UI (Dismiss / Not now / app promo X). Never Sign in / Join / Agree."""
    script = """
    const clicked = [];
    const allowExact = new Set([
      'dismiss', 'not now', 'no thanks', 'skip', 'close', 'maybe later',
      'continue without signing in', 'continue without', 'reject', 'got it'
    ]);
    const forbid = /sign\\s*in|join|agree|google|email|create|register|continue with|confirm/i;
    // Bottom-right "LinkedIn is better on the app" / Microsoft Store promo — close via X only.
    const promoRe = /better on the app|microsoft store|don't have the app|get the app/i;
    for (const root of document.querySelectorAll('div, section, aside, [role="dialog"]')) {
      const rootText = (root.innerText || '').slice(0, 400);
      if (!promoRe.test(rootText)) continue;
      if (!/open the app|microsoft store|better on the app/i.test(rootText)) continue;
      const closer = root.querySelector(
        'button[aria-label*="close" i], button[aria-label*="dismiss" i], ' +
        'button[aria-label="Dismiss"], .artdeco-modal__dismiss, [data-test-modal-close-btn], ' +
        'button'
      );
      if (!closer) continue;
      const cText = ((closer.getAttribute('aria-label') || '') + ' ' + (closer.innerText || '')).trim();
      const looksX = /close|dismiss|×|✕|^x$/i.test(cText) || (closer.innerText || '').trim().length <= 1;
      if (!looksX && closer !== root.querySelector('button')) continue;
      // Prefer an explicit close control inside the promo card.
      let target = null;
      for (const b of root.querySelectorAll('button, [role="button"], [aria-label]')) {
        const lab = ((b.getAttribute('aria-label') || '') + ' ' + (b.innerText || '')).replace(/\\s+/g, ' ').trim();
        if (/^(close|dismiss|×|✕|x)$/i.test(lab) || /close|dismiss/i.test(lab) && lab.length < 24) {
          if (/open the app|sign in|join|store/i.test(lab)) continue;
          target = b;
          break;
        }
      }
      if (!target) continue;
      try {
        target.click();
        clicked.push('app-promo:' + (target.getAttribute('aria-label') || target.innerText || 'x').slice(0, 40));
      } catch (e) {}
      break;
    }
    const nodes = [
      ...document.querySelectorAll(
        'button, [role="button"], a.artdeco-modal__dismiss, button.artdeco-modal__dismiss,' +
        ' [aria-label], [data-test-modal-close-btn], .artdeco-modal__dismiss'
      )
    ];
    for (const el of nodes) {
      if (!el || el.disabled) continue;
      const aria = (el.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim();
      const text = (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim();
      const label = (aria + ' ' + text).replace(/\\s+/g, ' ').trim().toLowerCase();
      if (!label) continue;
      if (forbid.test(label) && !/dismiss|close|not now|no thanks|skip|maybe later/i.test(label)) {
        continue;
      }
      const exact = allowExact.has(label) || allowExact.has(text.toLowerCase()) || allowExact.has(aria.toLowerCase());
      const isClose = (
        /^(close|dismiss|×|✕|x)$/i.test(text) ||
        /^(close|dismiss)\\b/i.test(aria) ||
        (/close|dismiss/i.test(label) && label.length < 40)
      );
      if (!(exact || isClose)) continue;
      try {
        el.click();
        clicked.push((aria || text || label).slice(0, 60));
        if (clicked.length >= 3) break;
      } catch (e) {}
    }
    return clicked;
    """
    total = 0
    for _ in range(max(1, rounds)):
        try:
            hits = driver.execute_script(script) or []
        except Exception:
            hits = []
        if not hits:
            break
        total += len(hits)
        for h in hits:
            logger.info(f"  ℹ️ Dismissed LinkedIn guest UI: {h}")
        time.sleep(0.35)
    return total


def strip_linkedin_auth_wall_dom(driver) -> bool:
    script = """
    let removed = 0;
    const markers = [
      'sign in to view more content',
      'create your free account or sign in',
      'continue with google',
      'sign in with email'
    ];
    const looksLikeWall = (el) => {
      const t = ((el && el.innerText) || '').toLowerCase();
      return markers.some(m => t.includes(m));
    };
    const kill = (el) => {
      try { el.remove(); removed += 1; } catch (e) {
        try { el.style.setProperty('display', 'none', 'important'); removed += 1; } catch (e2) {}
      }
    };
    for (const sel of [
      '[data-test-modal-id]', '.artdeco-modal', '.artdeco-modal-overlay',
      '[role="dialog"]', '.authentication-outlet__modal', '#public_post_sign_in_modal'
    ]) {
      for (const el of document.querySelectorAll(sel)) {
        if (looksLikeWall(el) || (el.className || '').toString().toLowerCase().includes('auth')) {
          kill(el);
        }
      }
    }
    return removed;
    """
    try:
        n = int(driver.execute_script(script) or 0)
    except Exception:
        n = 0
    if n:
        logger.info(f"  ℹ️ Removed LinkedIn auth-wall DOM node(s): {n}")
    return n > 0


def _looks_like_auth_wall_text(text: str) -> bool:
    low = (text or "").lower()
    return any(s in low for s in _AUTH_WALL_SNIPPETS)


def _clean_public_post_text(text: str) -> str:
    if not text:
        return ""
    lines = []
    skip_bits = (
        "sign in to view more content",
        "create your free account or sign in",
        "continue with google",
        "sign in with email",
        "new to linkedin?",
        "agree & join",
        "by clicking continue",
        "user agreement",
        "privacy policy",
        "cookie policy",
        "never miss a beat on the app",
        "don't have the app?",
        "get it in the microsoft store",
        "open the app",
        "skip to main content",
        "linkedin is better on the app",
        "sign in to continue",
        "confirm your identity",
    )
    for line in (text or "").splitlines():
        low = line.strip().lower()
        if not low:
            lines.append(line)
            continue
        if any(b in low for b in skip_bits):
            continue
        if low in ("sign in", "join now", "dismiss", "confirm"):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _early_body_snapshot(driver) -> str:
    script = """
    const sels = [
      '.update-components-text', '.feed-shared-inline-show-more-text',
      '.feed-shared-update-v2__description', '[class*="update-components-text"]',
      '[class*="commentary"]', '[data-test-id="main-feed-activity-card__commentary"]',
      'article', 'main', '[role="main"]'
    ];
    for (const sel of sels) {
      const el = document.querySelector(sel);
      if (!el) continue;
      const t = (el.innerText || el.textContent || '').trim();
      if (t.length >= 40) return t.slice(0, 12000);
    }
    const body = (document.body && document.body.innerText) || '';
    return body.trim().slice(0, 12000);
    """
    try:
        raw = driver.execute_script(script) or ""
    except Exception:
        raw = ""
    return _clean_public_post_text(raw)


def _fast_read_public_post(driver) -> tuple[str, list]:
    from Zhiring_config import JS_EXPAND_SEE_MORE, JS_FIND_POST_CARDS, JS_FIND_TEXT
    from Zhiring_tasks import find_job_links, _SOCIAL_BAR_RE
    from Zhiring_utils import js

    card = None
    try:
        cards = js(driver, JS_FIND_POST_CARDS) or []
        if cards:
            card = cards[0]
    except Exception:
        card = None

    try:
        if js(driver, JS_EXPAND_SEE_MORE, card):
            time.sleep(0.25)
    except Exception:
        pass

    text = ""
    try:
        text = ((js(driver, JS_FIND_TEXT, card) if card else "") or "").strip()
    except Exception:
        text = ""

    raw = ""
    try:
        raw = js(
            driver,
            "const r = arguments[0] || document.querySelector('main') || document.body;"
            " return (r && r.innerText || '').trim();",
            card,
        ) or ""
    except Exception:
        raw = ""

    try:
        m = _SOCIAL_BAR_RE.search(raw)
    except Exception:
        m = None
    if len(text) < 40:
        text = (raw[: m.start()] if m else raw[:8000]).strip()
    elif m and len(raw[: m.start()]) > len(text):
        longer = raw[: m.start()].strip()
        if len(longer) > len(text):
            text = longer

    text = _clean_public_post_text(text)
    try:
        job_links = find_job_links(driver, card, text)
    except Exception:
        job_links = []
    return text or "", list(job_links or [])


def scrape_linkedin_post_public(driver, permalink: str):
    """
    Open permalink in the logged-out browser and capture the post body ASAP —
    before LinkedIn's delayed Sign-in wall (~1–3 seconds). Never clicks Sign in /
    Join / Confirm credentials.

    Returns ((post_text, job_links), resolved_url).
    """
    url = (permalink or "").strip()
    if not url:
        return ("", []), ""

    if left_linkedin(url):
        logger.info(f"  ⏭ Outside LinkedIn — ignore post: {url[:90]}")
        return ("", []), url.split("?")[0]
    if is_linkedin_jobs_url(url):
        logger.info(f"  ⏭ LinkedIn Jobs URL — do not open: {url[:90]}")
        return ("", []), url.split("?")[0]
    if is_linkedin_group_post_url(url):
        logger.info(f"  ⏭ LinkedIn groupPost — ignore: {url[:90]}")
        return ("", []), url.split("?")[0]

    logger.info(f"  🌐 Public (logged-out) open: {url[:100]}")
    close_extra_edge_windows(driver)
    block_x_twitter_urls(driver)  # re-apply — LinkedIn Share-to-X must never load
    driver.get(url)
    close_extra_edge_windows(driver)
    neutralize_x_twitter_links(driver)

    def _abort_if_bad_destination() -> str:
        cur = _current_public_url(driver, url)
        if left_linkedin(cur):
            logger.info(f"  ⏭ Navigated outside LinkedIn — ignore post: {cur[:90]}")
            return cur
        if is_linkedin_jobs_url(cur):
            logger.info(f"  ⏭ Landed on LinkedIn Jobs — ignore: {cur[:90]}")
            return cur
        if is_linkedin_group_post_url(cur):
            logger.info(f"  ⏭ Landed on groupPost — ignore: {cur[:90]}")
            return cur
        return ""

    # Race the auth wall: LinkedIn often shows the post briefly before the login prompt.
    early = ""
    left_url = ""
    deadline = time.time() + 2.8
    while time.time() < deadline:
        close_extra_edge_windows(driver)
        left_url = _abort_if_bad_destination()
        if left_url:
            break
        snap = _early_body_snapshot(driver)
        if len(snap) >= 60 and not _looks_like_auth_wall_text(snap):
            early = snap
            logger.info(f"  ✓ Early public LinkedIn capture ({len(early)} chars) before auth wall")
            break
        if len(snap) > len(early) and not _looks_like_auth_wall_text(snap):
            early = snap
        dismiss_linkedin_guest_popups(driver, rounds=1)
        neutralize_x_twitter_links(driver)
        time.sleep(0.12)

    if left_url:
        return ("", []), left_url

    if _looks_like_auth_wall_text(_early_body_snapshot(driver)) or not early:
        strip_linkedin_auth_wall_dom(driver)
        dismiss_linkedin_guest_popups(driver, rounds=2)

    left_url = _abort_if_bad_destination()
    if left_url:
        return ("", []), left_url

    text, job_links = _fast_read_public_post(driver)
    dismiss_linkedin_guest_popups(driver, rounds=1)

    left_url = _abort_if_bad_destination()
    if left_url:
        return ("", []), left_url

    if len((text or "").strip()) < 40:
        snap = _early_body_snapshot(driver)
        if len(snap) > len(text or ""):
            text = snap

    if early and (
        len(early) > len(text or "")
        or _looks_like_auth_wall_text(text or "")
        or len(text or "") < 40
    ):
        text = early
        logger.info("  ℹ️ Using early pre-auth-wall snapshot for post body")

    text = _clean_public_post_text(text or "")
    resolved = _current_public_url(driver, url)

    if is_linkedin_non_post_page(resolved):
        if early and len(early) >= 40:
            logger.warning(
                f"  ⚠️ Public tab left the post ({resolved[:90]}) — "
                f"using early capture + original permalink"
            )
            resolved = url.split("?")[0]
            text = early
        else:
            logger.info(f"  ⏭ LinkedIn non-post page with no early body — ignore: {resolved[:90]}")
            return ("", []), resolved

    return (text or "", list(job_links or [])), resolved
