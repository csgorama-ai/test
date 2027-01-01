"""Linux (VPS) Firefox helpers for the Instagram suites - same functions as ig_mac_firefox.py (2026-12-31).

Firefox is started as a normal browser on its own profile with Marionette on a fixed port, then Selenium attaches
through geckodriver --connect-existing (a browser started by Selenium itself is flagged as automated).
Display: the run scripts start a virtual screen (Xvfb, DISPLAY=:99). IG_HEADLESS=1 uses Firefox -headless instead.
Firefox binary: $FIREFOX_BIN, else firefox-esr / firefox on PATH. Never use the Snap Firefox (it breaks -profile).
"""
from __future__ import annotations

import glob
import json
import logging
import os
import shutil
import socket
import subprocess
import time

logger = logging.getLogger(__name__)


def firefox_exe():
    env = os.environ.get("FIREFOX_BIN", "").strip()
    if env and os.path.exists(env):
        return env
    for name in ("firefox-esr", "firefox"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _argv(profile_dir: str, url: str) -> list:
    argv = [firefox_exe(), "-marionette", "-no-remote", "-profile", profile_dir]
    if os.environ.get("IG_HEADLESS") == "1":
        argv.append("-headless")
    return argv + [url]


def write_user_js(profile_dir: str, port: int) -> None:
    """Pin Marionette to this profile's port and keep Firefox quiet (no welcome tabs, no password prompt)."""
    os.makedirs(profile_dir, exist_ok=True)
    wanted = {
        "marionette.port": port,
        "browser.sessionstore.resume_from_crash": False,
        "browser.startup.page": 0,
        "browser.aboutwelcome.enabled": False,
        "startup.homepage_welcome_url": "",
        "browser.shell.checkDefaultBrowser": False,
        "signon.rememberSignons": False,
        "signon.autofillForms": False,
        "datareporting.policy.dataSubmissionEnabled": False,
        "app.update.auto": False,
        "browser.cache.disk.capacity": 102400,      # 100 MB disk cache (small VPS disk)
    }
    user_js = os.path.join(profile_dir, "user.js")
    existing = open(user_js, encoding="utf-8").read().splitlines() if os.path.isfile(user_js) else []
    kept = [l for l in existing if not any(f'"{k}"' in l for k in wanted)]
    lines = kept + [f'user_pref("{k}", {json.dumps(v)});' for k, v in wanted.items()]
    with open(user_js, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def marionette_port_open(port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            data = sock.recv(128)
            return bool(data and b"applicationType" in data)
    except Exception:
        return False


def port_in_use_by_other(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.0):
            pass
    except Exception:
        return False
    return not marionette_port_open(port)


def _profile_running(profile_dir: str) -> bool:
    r = subprocess.run(["pgrep", "-f", "--", f"-profile {profile_dir}"], capture_output=True, text=True)
    return bool(r.stdout.strip())


def launch_profile(profile_dir: str, port: int, url: str = "https://www.instagram.com/", wait_seconds: int = 60) -> bool:
    if marionette_port_open(port):
        return True
    if not firefox_exe():
        logger.error("  ❌ Firefox not found (install firefox-esr / Mozilla's firefox, or set FIREFOX_BIN)")
        return False
    if os.environ.get("IG_HEADLESS") != "1" and not os.environ.get("DISPLAY"):
        logger.error("  ❌ No DISPLAY: start the run through linux/run_gptguru.sh (it starts Xvfb) or set IG_HEADLESS=1")
        return False
    write_user_js(profile_dir, port)
    logger.info(f"  🚀 Launching Firefox (profile {profile_dir}, Marionette {port})...")
    subprocess.Popen(_argv(profile_dir, url), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(wait_seconds // 2):
        time.sleep(2)
        if marionette_port_open(port):
            logger.info(f"  ✅ Marionette port {port} is up")
            return _stable(profile_dir, port, url, relaunched=False)
    logger.error(f"  ❌ Marionette port {port} not reachable after launch")
    return False


def _stable(profile_dir: str, port: int, url: str, relaunched: bool) -> bool:
    """The port must still answer after 10 s (Firefox may restart itself once after an update)."""
    time.sleep(10)
    if marionette_port_open(port):
        return True
    logger.warning(f"  ⚠  Marionette port {port} closed again after start - waiting up to 60 s")
    for _ in range(30):
        time.sleep(2)
        if marionette_port_open(port):
            return True if relaunched else _stable(profile_dir, port, url, relaunched=True)
    if relaunched or _profile_running(profile_dir):
        logger.error(f"  ❌ Marionette port {port} did not come back")
        return False
    logger.info("  Firefox exited after start: launching it once more")
    subprocess.Popen(_argv(profile_dir, url), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(30):
        time.sleep(2)
        if marionette_port_open(port):
            return _stable(profile_dir, port, url, relaunched=True)
    logger.error(f"  ❌ Marionette port {port} not reachable after the second launch")
    return False


def find_geckodriver() -> str:
    found = shutil.which("geckodriver")
    if found:
        return found
    wdm = os.path.join(os.path.expanduser("~"), ".wdm")
    cands = sorted([g for g in glob.glob(os.path.join(wdm, "**", "geckodriver"), recursive=True) if os.path.isfile(g)],
                   key=os.path.getmtime, reverse=True)
    if cands:
        return cands[0]
    from webdriver_manager.firefox import GeckoDriverManager
    return GeckoDriverManager().install()


def attach(port: int, _retry: bool = True):
    from selenium import webdriver
    from selenium.webdriver.firefox.options import Options
    from selenium.webdriver.firefox.service import Service
    if not marionette_port_open(port):
        logger.warning(f"  Port {port} is closed.")
        return None
    try:
        options = Options()
        options.set_preference("dom.webdriver.enabled", False)
        options.set_preference("useAutomationExtension", False)
        service = Service(find_geckodriver(), service_args=["--marionette-port", str(port), "--connect-existing"])
        driver = webdriver.Firefox(service=service, options=options)
        driver.set_page_load_timeout(60)
        try:
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        except Exception:
            pass
        logger.info(f"  ✓ Attached to existing Firefox (port {port})")
        return driver
    except Exception as e:
        logger.warning(f"  ⚠️  connect on port {port} failed: {e}")
        if _retry and "unexpectedly exited" in str(e):
            time.sleep(10)
            return attach(port, _retry=False)
        return None


def close_profile(profile_dir: str, port: int) -> None:
    subprocess.run(["pkill", "-f", "--", f"-profile {profile_dir}"], capture_output=True)
    subprocess.run(["pkill", "-f", f"geckodriver.*--marionette-port {port}"], capture_output=True)


def focus_firefox() -> None:      # no window manager on the VPS
    return


def speak(text: str) -> None:     # no speaker on the VPS
    return


def beep() -> None:
    return
