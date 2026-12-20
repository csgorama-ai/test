# ig_mac_firefox.py
# macOS Firefox + Marionette helpers for the Instagram automations (same pattern as Twitter_Campaigns/x_poster.py
# and Naukri_Automation_37: dedicated profile folder, user.js marionette.port, -marionette -no-remote -profile,
# geckodriver --connect-existing). No network access in this module (geckodriver is taken from PATH / ~/.wdm cache).
import os
import glob
import time
import socket
import subprocess
import logging

logger = logging.getLogger("ig_mac_firefox")

FIREFOX_EXE = "/Applications/Firefox.app/Contents/MacOS/firefox"


def firefox_exe():
    return FIREFOX_EXE if os.path.exists(FIREFOX_EXE) else None


def write_user_js(profile_dir: str, port: int) -> None:
    """Pin Marionette to this project's port and keep Firefox quiet (no welcome tabs, no password prompt)."""
    os.makedirs(profile_dir, exist_ok=True)
    wanted = {
        "marionette.port": port,
        "browser.sessionstore.resume_from_crash": False,
        "browser.startup.page": 0,
        "browser.aboutwelcome.enabled": False,
        "startup.homepage_welcome_url": "",
        "browser.shell.checkDefaultBrowser": False,
        "signon.rememberSignons": False,        # no 'Save password?' bubble (Selenium cannot click it)
        "signon.autofillForms": False,
        "datareporting.policy.dataSubmissionEnabled": False,
    }
    user_js = os.path.join(profile_dir, "user.js")
    existing = open(user_js, encoding="utf-8").read().splitlines() if os.path.isfile(user_js) else []
    kept = [l for l in existing if not any(f'"{k}"' in l for k in wanted)]
    import json
    lines = kept + [f'user_pref("{k}", {json.dumps(v)});' for k, v in wanted.items()]
    with open(user_js, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def marionette_port_open(port: int, timeout: float = 1.5) -> bool:
    """Marionette answers instantly with JSON; a frozen Firefox keeps the port open but silent."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            data = sock.recv(128)
            return bool(data and b"applicationType" in data)
    except Exception:
        return False


def port_in_use_by_other(port: int) -> bool:
    """True when something listens on the port but does not speak Marionette."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.0):
            pass
    except Exception:
        return False
    return not marionette_port_open(port)


def launch_profile(profile_dir: str, port: int, url: str = "https://www.instagram.com/", wait_seconds: int = 60) -> bool:
    """Open Firefox on this profile with Marionette on `port` (if not already up). True when the port answers."""
    if marionette_port_open(port):
        return True
    exe = firefox_exe()
    if not exe:
        logger.error(f"  ❌ Firefox not found at {FIREFOX_EXE}")
        return False
    write_user_js(profile_dir, port)
    logger.info(f"  🚀 Launching Firefox (profile {profile_dir}, Marionette {port})...")
    subprocess.Popen([exe, "-marionette", "-no-remote", "-profile", profile_dir, url],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(wait_seconds // 2):
        time.sleep(2)
        if marionette_port_open(port):
            logger.info(f"  ✅ Marionette port {port} is up")
            return _stable(profile_dir, port, url, relaunched=False)
    logger.error(f"  ❌ Marionette port {port} not reachable after launch")
    return False


def _profile_running(profile_dir: str) -> bool:
    r = subprocess.run(["pgrep", "-f", "--", f"-profile {profile_dir}"], capture_output=True, text=True)
    return bool(r.stdout.strip())


def _stable(profile_dir: str, port: int, url: str, relaunched: bool) -> bool:
    """2026-12-15: the first start of a profile after a Firefox update (161 -> 162 on 14 Dec 18:52) restarts Firefox
    once; the port was open at 05:20:15 and closed at 05:20:20, and the run gave up. Now: the port must still answer
    after 10 s; if it closed, wait up to 60 s for Firefox's own restart; if Firefox is gone, launch it once more."""
    time.sleep(10)
    if marionette_port_open(port):
        return True
    logger.warning(f"  ⚠  Marionette port {port} closed again after start (Firefox restarting itself, e.g. after an "
                   f"update) - waiting up to 60 s")
    for _ in range(30):
        time.sleep(2)
        if marionette_port_open(port):
            logger.info(f"  ✅ Marionette port {port} is back after Firefox's restart")
            return True if relaunched else _stable(profile_dir, port, url, relaunched=True)   # one more check only
    if relaunched or _profile_running(profile_dir):
        logger.error(f"  ❌ Marionette port {port} did not come back")
        return False
    logger.info("  Firefox exited after start: launching it once more")
    subprocess.Popen([firefox_exe(), "-marionette", "-no-remote", "-profile", profile_dir, url],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(30):
        time.sleep(2)
        if marionette_port_open(port):
            logger.info(f"  ✅ Marionette port {port} is up (second launch)")
            return _stable(profile_dir, port, url, relaunched=True)
    logger.error(f"  ❌ Marionette port {port} not reachable after the second launch")
    return False


def find_geckodriver() -> str:
    """geckodriver from PATH, then the ~/.wdm cache; falls back to webdriver_manager (downloads) as a last resort."""
    from shutil import which
    found = which("geckodriver")
    if found:
        return found
    wdm = os.path.join(os.path.expanduser("~"), ".wdm")
    candidates = sorted(
        [g for g in glob.glob(os.path.join(wdm, "**", "geckodriver"), recursive=True) if os.path.isfile(g)],
        key=os.path.getmtime, reverse=True,
    )
    if candidates:
        return candidates[0]
    from webdriver_manager.firefox import GeckoDriverManager
    return GeckoDriverManager().install()


def attach(port: int, _retry: bool = True):
    """Attach Selenium to the running Firefox (geckodriver --connect-existing). Returns a driver or None.
    2026-12-14: geckodriver was killed at start (status -9) on 13 Dec 05:20: one retry after 10 s."""
    from selenium import webdriver
    from selenium.webdriver.firefox.options import Options
    from selenium.webdriver.firefox.service import Service
    if not marionette_port_open(port):
        logger.warning(f"  Port {port} is closed. Skipping geckodriver hang.")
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
            import time as _t
            logger.info("  retrying the connection once in 10 s")
            _t.sleep(10)
            return attach(port, _retry=False)
        return None


def close_profile(profile_dir: str, port: int) -> None:
    """Quit only the Firefox that uses this project's profile (never the user's other Firefox windows)."""
    subprocess.run(["pkill", "-f", "--", f"-profile {profile_dir}"], capture_output=True)
    subprocess.run(["pkill", "-f", f"geckodriver.*--marionette-port {port}"], capture_output=True)


def focus_firefox() -> None:
    try:
        subprocess.run(["osascript", "-e", 'tell application "Firefox" to activate'],
                       capture_output=True, timeout=10)
    except Exception:
        pass


def speak(text: str) -> None:
    try:
        subprocess.Popen(["say", text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def beep() -> None:
    try:
        subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
