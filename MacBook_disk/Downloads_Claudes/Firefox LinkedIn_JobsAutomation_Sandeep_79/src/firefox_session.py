"""Open a dedicated Firefox profile already signed in as the Sandeep LinkedIn account.

Login model matches Chrome/Brave:
  - No LinkedIn password is stored or typed by automation.
  - Session comes from cookies saved in firefox_user_data/ after a manual sign-in.
  - If LinkedIn shows a login wall, wait for you to sign in in the open window.
"""
import glob
import os
import socket
import subprocess
import time

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACCOUNT_PATH = os.path.join(PROJECT_DIR, "config", "account_firefox.json")

# Reuse Chrome helpers for login-wall / li_at checks (browser-agnostic).
from chrome_session import (  # noqa: E402
    _is_linkedin_login_wall,
    _linkedin_has_session_cookie,
    load_account as _load_account_json,
)


def load_account(account_path=None):
    path = (
        account_path
        or os.environ.get("LINKEDIN_ACCOUNT_JSON")
        or ACCOUNT_PATH
    )
    account = _load_account_json(path)
    if not os.path.isfile(account.get("firefox_exe") or ""):
        for candidate in (
            "/Applications/Firefox.app/Contents/MacOS/firefox",
            "/Applications/Firefox.app/Contents/MacOS/firefox-bin",
            r"C:\Program Files\Mozilla Firefox\firefox.exe",
            r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
        ):
            if os.path.isfile(candidate):
                account["firefox_exe"] = candidate
                break
    profile = (
        (account.get("firefox_user_data_dir") or "").strip()
        or (account.get("firefox_profile_dir") or "").strip()
    )
    if not profile:
        profile = os.path.join(PROJECT_DIR, "firefox_user_data")
    account["firefox_user_data_dir"] = profile
    os.makedirs(profile, exist_ok=True)
    return account


def marionette_port_open(port, timeout=0.4):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            return sock.connect_ex(("127.0.0.1", int(port))) == 0
    except Exception:
        return False


def detect_marionette_port():
    """Find Firefox's Marionette listen port (prefer 2828)."""
    try:
        if os.name == "nt":
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "netstat -ano | Select-String 'LISTENING'"],
                capture_output=True, text=True, timeout=10,
                encoding="utf-8", errors="replace",
            )
            pid_result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-Process firefox -ErrorAction SilentlyContinue | "
                 "Select-Object -ExpandProperty Id"],
                capture_output=True, text=True, timeout=10,
                encoding="utf-8", errors="replace",
            )
            firefox_pids = {
                p.strip() for p in (pid_result.stdout or "").splitlines() if p.strip()
            }
            if not firefox_pids:
                return None
            candidate_ports = []
            for line in (result.stdout or "").splitlines():
                parts = line.strip().split()
                if len(parts) < 5:
                    continue
                pid = parts[-1].strip()
                if pid not in firefox_pids:
                    continue
                addr = parts[1] if len(parts) >= 2 else ""
                if ":" not in addr:
                    continue
                try:
                    port_num = int(addr.rsplit(":", 1)[-1])
                except ValueError:
                    continue
                if 1024 <= port_num <= 65535:
                    candidate_ports.append(port_num)
        else:
            # macOS / Linux: listen ports owned by Firefox processes
            candidate_ports = []
            lsof = subprocess.run(
                ["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"],
                capture_output=True, text=True, timeout=10,
                encoding="utf-8", errors="replace",
            )
            for line in (lsof.stdout or "").splitlines():
                if "firefox" not in line.lower() and "geckodriver" not in line.lower():
                    continue
                parts = line.split()
                if len(parts) < 9:
                    continue
                addr = parts[8]
                if ":" not in addr:
                    continue
                try:
                    port_num = int(addr.rsplit(":", 1)[-1])
                except ValueError:
                    continue
                if 1024 <= port_num <= 65535:
                    candidate_ports.append(port_num)
        if not candidate_ports:
            return None
        if 2828 in candidate_ports:
            return 2828
        return sorted(candidate_ports)[0]
    except Exception:
        return None


def _profile_in_command_line(command_line, profile_dir):
    if not command_line:
        return False
    needle = os.path.normcase(os.path.abspath(profile_dir))
    hay = os.path.normcase(command_line.replace("\\", "/"))
    needle_slash = needle.replace("\\", "/")
    return (
        needle in hay
        or needle_slash in hay
        or os.path.normcase(profile_dir).replace("\\", "/") in hay
    )


def _firefox_command_lines():
    """Return (pid, ppid, command_line) for running Firefox-related processes."""
    rows = []
    try:
        if os.name == "nt":
            ps = (
                "Get-CimInstance Win32_Process -Filter "
                "\"Name='firefox.exe' OR Name='plugin-container.exe'\" "
                "-ErrorAction SilentlyContinue | "
                "ForEach-Object { '{0}`t{1}`t{2}' -f $_.ProcessId, $_.ParentProcessId, $_.CommandLine }\n"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=30,
            )
            for line in (result.stdout or "").splitlines():
                parts = line.split("\t", 2)
                if len(parts) < 3:
                    continue
                pid_s, ppid_s, cmd = parts[0].strip(), parts[1].strip(), parts[2]
                if pid_s.isdigit() and ppid_s.isdigit():
                    rows.append((int(pid_s), int(ppid_s), cmd))
        else:
            result = subprocess.run(
                ["ps", "-ax", "-o", "pid=", "-o", "ppid=", "-o", "command="],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=30,
            )
            for line in (result.stdout or "").splitlines():
                line = line.strip()
                if not line:
                    continue
                parts = line.split(None, 2)
                if len(parts) < 3 or not parts[0].isdigit() or not parts[1].isdigit():
                    continue
                cmd = parts[2]
                if "firefox" not in cmd.lower():
                    continue
                # Keep Firefox.app / firefox-bin / marionette / -profile helpers.
                if "/Firefox.app/" not in cmd and "firefox-bin" not in cmd and not cmd.rstrip().endswith("firefox"):
                    if "marionette" not in cmd.lower() and "-profile" not in cmd:
                        continue
                rows.append((int(parts[0]), int(parts[1]), cmd))
    except Exception:
        return []
    return rows


def _pids_using_firefox_profile(profile_dir):
    """PIDs that use this profile, including dock-launched parents (no -profile argv)."""
    profile = os.path.abspath(profile_dir)
    rows = _firefox_command_lines()
    by_pid = {pid: (ppid, cmd) for pid, ppid, cmd in rows}
    matched = set()
    for pid, ppid, cmd in rows:
        if _profile_in_command_line(cmd, profile):
            matched.add(pid)
            # Walk parents so a dock-launched firefox (no -profile in argv) is included.
            cur = ppid
            seen = set()
            while cur and cur not in seen:
                seen.add(cur)
                if cur not in by_pid:
                    break
                matched.add(cur)
                cur = by_pid[cur][0]
        elif "--marionette" in cmd or "-marionette" in cmd:
            matched.add(pid)
    return matched


def firefox_profile_running(account):
    """True if a Firefox process was started with this dedicated profile."""
    return bool(_pids_using_firefox_profile(account["firefox_user_data_dir"]))


def kill_geckodriver():
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/IM", "geckodriver.exe"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
    else:
        # 2026-12-23 (user: LinkedIn and Naukri run at the same time): only THIS script's geckodriver (a child of
        # this Python process) - a plain 'pkill -f geckodriver' also killed Naukri's.
        subprocess.run(
            ["pkill", "-P", str(os.getpid()), "-f", "geckodriver"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )


def kill_firefox_for_profile(account):
    """Kill only Firefox processes launched with this automation profile."""
    pids = _pids_using_firefox_profile(account["firefox_user_data_dir"])
    # 2026-12-23: no longer kills every Firefox with -marionette (that is also Naukri's Firefox, which now runs at
    # the same time). Only processes of this automation profile are stopped.
    killed = 0
    for pid in sorted(pids):
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/PID", str(pid)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                )
            else:
                subprocess.run(
                    ["kill", "-9", str(pid)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                )
            killed += 1
        except Exception:
            pass
    return killed


def _resolve_geckodriver():
    try:
        from webdriver_manager.firefox import GeckoDriverManager
        return GeckoDriverManager().install()
    except Exception:
        pass
    home = os.path.expanduser("~")
    wdm_roots = [
        os.path.join(home, ".wdm"),
        os.path.join(os.environ.get("USERPROFILE", r"C:\Users\HP"), ".wdm"),
    ]
    patterns = ("geckodriver", "geckodriver.exe")
    candidates = []
    for wdm_path in wdm_roots:
        if not os.path.isdir(wdm_path):
            continue
        for name in patterns:
            candidates.extend(
                glob.glob(os.path.join(wdm_path, "**", name), recursive=True)
            )
    candidates = sorted(
        [c for c in candidates if os.path.isfile(c) and not c.endswith(".zip")],
        key=os.path.getmtime,
        reverse=True,
    )
    if candidates:
        return candidates[0]
    return "geckodriver"


def keep_browser_open(driver):
    """Stub driver.quit so Selenium does not close Firefox mid-cycle."""
    driver._automation_real_quit = type(driver).quit.__get__(driver, type(driver))

    def _leave_window_open(*_args, **_kwargs):
        return None

    driver.quit = _leave_window_open
    return driver


def connect_to_existing_firefox(port=2828):
    """Attach Selenium to Firefox started with --marionette."""
    gecko = _resolve_geckodriver()

    def _try_connect(p):
        if not marionette_port_open(p):
            return None
        try:
            options = Options()
            options.set_preference("dom.webdriver.enabled", False)
            options.set_preference("useAutomationExtension", False)
            service = Service(
                gecko,
                service_args=["--marionette-port", str(p), "--connect-existing"],
            )
            driver = webdriver.Firefox(service=service, options=options)
            driver.set_page_load_timeout(60)
            try:
                driver.execute_script(
                    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
                )
            except Exception:
                pass
            return keep_browser_open(driver)
        except Exception as exc:
            print(f"Firefox attach on port {p} failed: {exc}")
            return None

    driver = _try_connect(int(port))
    if driver:
        return driver
    # 2026-12-23: no fallback to "any open Marionette port" - that can be Naukri's Firefox (port 2828), which now
    # runs at the same time. LinkedIn uses only its own port (config marionette_port, profile user.js).
    return None


def start_firefox(account, url, wait_for_login=True):
    """Launch dedicated Firefox profile with Marionette and attach Selenium.

    wait_for_login=True (default): block until LinkedIn session cookie exists
    (Easy Apply path). False: return as soon as Selenium attaches — used by
    Google One-Tap account-switch smoke so the script can drive the chooser.
    """
    port = int(account.get("marionette_port") or 2828)
    profile = os.path.abspath(account["firefox_user_data_dir"])
    os.makedirs(profile, exist_ok=True)
    ff_exe = account["firefox_exe"]
    if not os.path.isfile(ff_exe):
        raise RuntimeError(f"Firefox not found: {ff_exe}")

    kill_geckodriver()

    # If another Marionette Firefox is up (or our profile is already open),
    # restart only automation Firefox so we get a clean attach.
    if marionette_port_open(port) or firefox_profile_running(account):
        print("Closing previous automation Firefox (Marionette / this profile)...")
        kill_firefox_for_profile(account)
        time.sleep(2)
        kill_geckodriver()

    log_dir = os.path.join(PROJECT_DIR, "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, "firefox_launch.log")
    log_handle = open(log_path, "a", encoding="utf-8")
    log_handle.write(f"\n--- launching Firefox at {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
    log_handle.write(f"profile={profile}\nurl={url}\n")
    log_handle.flush()

    print(f"Opening LinkedIn in Firefox for {account['email']}...")
    print(f"Firefox profile: {profile}")
    subprocess.Popen(
        [
            ff_exe,
            "-no-remote",
            "-profile",
            profile,
            "--marionette",
            url,
        ],
        stdout=log_handle,
        stderr=log_handle,
    )

    deadline = time.time() + 45
    while time.time() < deadline:
        if marionette_port_open(port):          # own port only (2026-12-23)
            break
        time.sleep(0.5)
    else:
        raise RuntimeError(
            f"Firefox Marionette did not open. Details: {log_path}"
        )

    # Give LinkedIn a moment to paint before attaching.
    time.sleep(8)
    driver = connect_to_existing_firefox(port)
    if driver is None:
        raise RuntimeError(
            f"Firefox stayed open but automation could not attach. Details: {log_path}"
        )
    if wait_for_login:
        return wait_for_linkedin(driver, account, url)
    return driver


def wait_for_linkedin(driver, account, url):
    """Wait until LinkedIn is signed in (li_at), allowing one manual sign-in."""
    announced = False
    navigated = False
    deadline = time.time() + 300
    target_path = url.split("?")[0].rstrip("/")
    while time.time() < deadline:
        try:
            current = driver.current_url or ""
        except Exception:
            current = ""

        if "linkedin.com" in current.lower():
            if _is_linkedin_login_wall(current) or not _linkedin_has_session_cookie(driver):
                if not announced:
                    print("LinkedIn is open but not signed in.")
                    print(
                        f"Sign in as {account['email']} in this Firefox window "
                        "(save the password in Firefox if you want)."
                    )
                    print("Easy Apply continues automatically after the session cookie appears.")
                    announced = True
                time.sleep(2)
                continue

            if target_path not in current.rstrip("/") and "/jobs/search" not in current.lower():
                try:
                    driver.get(url)
                    time.sleep(2)
                except Exception:
                    pass
            print("LinkedIn session is ready (signed in).")
            return driver

        if current and not navigated:
            try:
                driver.get(url)
            except Exception:
                pass
            navigated = True
        time.sleep(1)

    print(
        f"LinkedIn did not finish signing in. Sign in as {account['email']} "
        "in the Firefox window, then run this again."
    )
    return driver


def close_automation_firefox(account, driver=None, wait_seconds=15):
    """Close Selenium attach, then kill this profile / Marionette Firefox."""
    if driver is not None:
        try:
            real_quit = getattr(driver, "_automation_real_quit", None)
            if callable(real_quit):
                real_quit()
            else:
                from selenium.webdriver.remote.webdriver import WebDriver
                WebDriver.quit(driver)
        except Exception:
            pass

    kill_geckodriver()
    killed = kill_firefox_for_profile(account)
    port = int(account.get("marionette_port") or 2828)
    deadline = time.time() + max(1, int(wait_seconds))
    while (marionette_port_open(port) or firefox_profile_running(account)) and time.time() < deadline:
        time.sleep(0.4)
        killed += kill_firefox_for_profile(account)
        kill_geckodriver()

    if marionette_port_open(port) or firefox_profile_running(account):
        print("WARNING: automation Firefox may still be open after close attempt.")
    else:
        print("Closed Firefox after Easy Apply cycle.")
    return killed
