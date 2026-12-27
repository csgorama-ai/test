"""Open the Chrome profile that is already signed in as the second LinkedIn account."""
import ctypes
import json
import os
import socket
import subprocess
import time
from ctypes import wintypes

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACCOUNT_PATH = os.path.join(PROJECT_DIR, "config", "account.json")
# Chrome refuses remote debugging on its real default profile folder. A junction
# keeps the same login data, but the path is not the default one Chrome blocks.
AUTOMATION_USER_DATA_LINK = os.path.join(PROJECT_DIR, "chrome_user_data")


def load_account(account_path=None):
    path = (
        account_path
        or os.environ.get("LINKEDIN_ACCOUNT_JSON")
        or ACCOUNT_PATH
    )
    with open(path, encoding="utf-8") as handle:
        account = json.load(handle)
    account["_account_json_path"] = os.path.abspath(path)
    if not os.path.isfile(account.get("chrome_exe") or ""):
        for candidate in (
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ):
            if os.path.isfile(candidate):
                account["chrome_exe"] = candidate
                break
    return account


def _profile_preferences_emails(user_data_dir, profile_directory):
    """Google account emails listed in that profile's Preferences file."""
    pref_path = os.path.join(user_data_dir, profile_directory, "Preferences")
    if not os.path.isfile(pref_path):
        return []
    try:
        with open(pref_path, encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        return []
    emails = []
    for entry in data.get("account_info") or []:
        email = (entry.get("email") or "").strip().lower()
        if email:
            emails.append(email)
    profile_user = ((data.get("profile") or {}).get("user_name") or "").strip().lower()
    if profile_user and profile_user not in emails:
        emails.append(profile_user)
    return emails


def resolve_chrome_profile(account):
    """Find the browser profile directory for this account.

    Prefer config chrome_profile_directory when set. Otherwise match Local State
    user_name, then each profile's Preferences account_info. A brand-new Brave
    user-data folder (first login) is allowed with Default.
    """
    user_data_dir = account["chrome_user_data_dir"]
    os.makedirs(user_data_dir, exist_ok=True)
    local_state_path = os.path.join(user_data_dir, "Local State")
    info_cache = {}
    if os.path.isfile(local_state_path):
        with open(local_state_path, encoding="utf-8") as handle:
            info_cache = json.load(handle).get("profile", {}).get("info_cache", {}) or {}
    wanted = account["email"].strip().lower()
    configured = (account.get("chrome_profile_directory") or "").strip() or "Default"
    browser_name = "Brave" if "brave" in (account.get("chrome_exe") or "").lower() else "Chrome"

    profile_path = os.path.join(user_data_dir, configured)
    if not os.path.isdir(profile_path):
        # Fresh automation profile — Brave/Chrome creates Default on first launch.
        print(f"Using new {browser_name} profile folder: {configured} (sign in after launch)")
        return configured, {"gaia_name": configured, "user_name": wanted}

    pref_emails = _profile_preferences_emails(user_data_dir, configured)
    meta = dict(info_cache.get(configured) or {})
    if wanted in pref_emails or not pref_emails:
        if not meta.get("user_name") and pref_emails:
            meta["user_name"] = pref_emails[0]
        if not meta.get("user_name"):
            meta["user_name"] = wanted
        if not meta.get("gaia_name") and not meta.get("name"):
            meta["gaia_name"] = configured
        print(f"Using configured {browser_name} profile: {configured}")
        return configured, meta

    for directory, cached in info_cache.items():
        if (cached.get("user_name") or "").strip().lower() == wanted:
            return directory, cached

    for directory in info_cache:
        pref_emails = _profile_preferences_emails(user_data_dir, directory)
        if wanted in pref_emails:
            meta = dict(info_cache.get(directory) or {})
            meta["user_name"] = wanted
            print(f"Matched {wanted} via Preferences in {directory}")
            return directory, meta

    # Profile exists but LinkedIn login not recorded yet — still launch for manual sign-in.
    print(
        f"{browser_name} profile {configured} is ready for login as {wanted} "
        f"(current Google emails: {', '.join(pref_emails) or 'none yet'})."
    )
    meta["user_name"] = wanted
    meta["gaia_name"] = configured
    return configured, meta


def _browser_image_name(account=None):
    exe = os.path.basename((account or {}).get("chrome_exe") or "chrome.exe").lower()
    if "brave" in exe:
        return "brave.exe"
    if "msedge" in exe or "edge" in exe:
        return "msedge.exe"
    return "chrome.exe"


def chrome_is_running(account=None):
    """True if the configured browser process is already running."""
    image = _browser_image_name(account)
    result = subprocess.run(
        ["tasklist", "/FI", f"IMAGENAME eq {image}", "/NH"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return image in (result.stdout or "").lower()


def chrome_window_titles():
    user32 = ctypes.windll.user32
    titles = []
    enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def _collect(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                titles.append(buffer.value)
        return True

    user32.EnumWindows(enum_proc(_collect), 0)
    return titles


def wait_for_window_title(predicate, timeout_seconds=25):
    deadline = time.time() + timeout_seconds
    last_titles = []
    while time.time() < deadline:
        last_titles = chrome_window_titles()
        match = next((title for title in last_titles if predicate(title)), None)
        if match:
            return match, last_titles
        time.sleep(1)
    return None, last_titles


def open_url_in_existing_chrome(account, profile_directory, url):
    subprocess.Popen(
        [
            account["chrome_exe"],
            f"--profile-directory={profile_directory}",
            "--new-window",
            url,
        ]
    )


def automation_user_data_dir(account):
    """Return a non-default path that still opens this Chrome profile."""
    real_dir = os.path.abspath(account["chrome_user_data_dir"])
    default_dir = os.path.abspath(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "User Data"))
    if os.path.normcase(real_dir) != os.path.normcase(default_dir):
        return real_dir
    if not os.path.isdir(AUTOMATION_USER_DATA_LINK):
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", AUTOMATION_USER_DATA_LINK, real_dir],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode != 0 or not os.path.isdir(AUTOMATION_USER_DATA_LINK):
            raise RuntimeError(
                "Could not prepare the Chrome profile for automation. "
                + (result.stdout or "") + (result.stderr or "")
            )
    return AUTOMATION_USER_DATA_LINK


def debugging_port_open(port):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.4)
            return sock.connect_ex(("127.0.0.1", int(port))) == 0
    except Exception:
        return False


def keep_browser_open(driver):
    """Stop Selenium from auto-closing the browser mid-run / on accidental quit.

    ChromeDriver's normal cleanup can kill the profile window too early during
    startup. We stub driver.quit for the apply cycle, then close explicitly via
    close_automation_browser() when the cycle is finished.
    """
    # Keep a real quit callable so close_automation_browser can bypass the stub.
    driver._automation_real_quit = type(driver).quit.__get__(driver, type(driver))

    def _leave_window_open(*_args, **_kwargs):
        return None

    driver.quit = _leave_window_open
    return driver


def _kill_browser_processes_on_debug_port(account, port):
    """Kill only browser processes launched with this remote-debugging-port.

    Port matching is intentional: it never touches a normal personal Chrome/Brave
    window that was not started for this automation session.
    """
    if not port:
        return 0
    image = _browser_image_name(account)
    needle = f"--remote-debugging-port={int(port)}"
    # Pass script via stdin to avoid quote-escaping bugs in -Command strings.
    ps = (
        f"$img = '{image}'\n"
        f"$needle = '{needle}'\n"
        "Get-CimInstance Win32_Process -Filter \"Name='$img'\" -ErrorAction SilentlyContinue |\n"
        "  Where-Object { $_.CommandLine -and $_.CommandLine.Contains($needle) } |\n"
        "  ForEach-Object {\n"
        "    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue\n"
        "    $_.ProcessId\n"
        "  }\n"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=45,
        )
    except Exception:
        return 0
    out = (result.stdout or "").strip()
    if not out:
        return 0
    return len([ln for ln in out.splitlines() if ln.strip().isdigit()])


def close_automation_browser(account, driver=None, wait_seconds=15):
    """Close the automation browser after Easy Apply finishes (success or fail).

    Steps:
      1) real Selenium quit (bypasses keep_browser_open stub)
      2) force-kill any leftover process still bound to this debug port
      3) wait until the debug port is closed (or timeout)
    Returns the number of processes force-killed in step 2.
    """
    browser = "Brave" if "brave" in ((account or {}).get("chrome_exe") or "").lower() else "Chrome"
    port = 0
    try:
        port = int((account or {}).get("remote_debugging_port") or 0)
    except Exception:
        port = 0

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

    killed = _kill_browser_processes_on_debug_port(account, port)

    # Confirm the automation port is gone; retry kill once if it lingers.
    deadline = time.time() + max(1, int(wait_seconds))
    while port and debugging_port_open(port) and time.time() < deadline:
        time.sleep(0.4)
        killed += _kill_browser_processes_on_debug_port(account, port)

    if port and debugging_port_open(port):
        print(
            f"WARNING: {browser} debug port {port} is still open after close attempt."
        )
    else:
        print(f"Closed {browser} after Easy Apply cycle.")
    return killed


def close_automation_browser_by_port(port, browser_image="chrome.exe"):
    """Bat/hard-stop helper: close automation browser by debug port only."""
    account = {"chrome_exe": browser_image, "remote_debugging_port": int(port)}
    return close_automation_browser(account, driver=None, wait_seconds=12)


def start_chrome(account, profile_directory, url):
    """Open LinkedIn in this Chrome profile and attach without owning the window.

    Chrome is started directly, with the LinkedIn address on its command line.
    Selenium only attaches afterwards. If attaching fails, the window stays open.
    """
    port = int(account["remote_debugging_port"])
    browser = "Brave" if "brave" in (account.get("chrome_exe") or "").lower() else "Chrome"
    if chrome_is_running(account) and not debugging_port_open(port):
        raise RuntimeError(
            f"{browser} is already open without automation. "
            f"Close every {browser} window, then run this again."
        )

    log_dir = os.path.join(PROJECT_DIR, "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, "chrome_launch.log")

    if not debugging_port_open(port):
        log_handle = open(log_path, "a", encoding="utf-8")
        log_handle.write(f"\n--- launching {browser} at {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        log_handle.flush()
        user_data_dir = automation_user_data_dir(account)
        print(f"Opening LinkedIn in {browser} for {account['email']}...")
        subprocess.Popen(
            [
                account["chrome_exe"],
                f"--user-data-dir={user_data_dir}",
                f"--profile-directory={profile_directory}",
                f"--remote-debugging-port={port}",
                "--remote-allow-origins=*",
                "--hide-crash-restore-bubble",
                "--no-first-run",
                "--no-default-browser-check",
                "--new-window",
                url,
            ],
            stdout=log_handle,
            stderr=log_handle,
        )
        deadline = time.time() + 30
        while time.time() < deadline:
            if debugging_port_open(port):
                break
            time.sleep(0.5)
        else:
            print(f"{browser} did not accept automation. The window is left open. Details: {log_path}")
            raise RuntimeError(
                f"{browser} stayed open but automation could not connect. "
                f"Details are in {log_path}"
            )

    title, _titles = wait_for_window_title(
        lambda text: "linkedin" in (text or "").lower(),
        timeout_seconds=25,
    )
    if title:
        print(f"LinkedIn window: {title}")
    else:
        print("Chrome is open. Waiting to attach and load LinkedIn.")

    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service

    options = Options()
    options.add_experimental_option("debuggerAddress", f"127.0.0.1:{port}")

    # Prefer an explicit chromedriver (needed for Brave, which lags Chrome stable).
    driver_path = (account.get("chromedriver_path") or "").strip()
    if not driver_path or not os.path.isfile(driver_path):
        # Fall back to Selenium cache for major version matching the browser.
        try:
            ver_out = subprocess.run(
                [account["chrome_exe"], "--version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            import re as _re
            m = _re.search(r"(\d+)\.(\d+)\.(\d+)\.(\d+)", (ver_out.stdout or "") + (ver_out.stderr or ""))
            if m:
                major = m.group(1)
                cache_root = os.path.join(
                    os.path.expanduser("~"), ".cache", "selenium", "chromedriver", "win64"
                )
                if os.path.isdir(cache_root):
                    matches = sorted(
                        (
                            os.path.join(cache_root, name, "chromedriver.exe")
                            for name in os.listdir(cache_root)
                            if name.startswith(major + ".")
                        ),
                        reverse=True,
                    )
                    for candidate in matches:
                        if os.path.isfile(candidate):
                            driver_path = candidate
                            break
                if driver_path:
                    print(f"Using cached ChromeDriver for {browser}: {driver_path}")
        except Exception:
            pass

    if driver_path and os.path.isfile(driver_path):
        print(f"Attaching with ChromeDriver: {driver_path}")
        service = Service(executable_path=driver_path)
        driver = keep_browser_open(webdriver.Chrome(service=service, options=options))
    else:
        print(f"No pinned ChromeDriver found; letting Selenium Manager pick one for {browser}.")
        driver = keep_browser_open(webdriver.Chrome(options=options))
    return wait_for_linkedin(driver, account, url)


def _is_google_sign_in(url):
    lowered = (url or "").lower()
    return any(token in lowered for token in (
        "accounts.google.com",
        "chrome://signin",
        "chrome://intro",
        "chrome://profile-picker",
        "signin.google.com",
    ))


def _is_linkedin_login_wall(url):
    lowered = (url or "").lower()
    return any(token in lowered for token in (
        "/login", "/signup", "/authwall", "uas/login", "checkpoint/lg",
        "/checkpoint/", "linkedin.com/uas/",
    ))


def _linkedin_has_session_cookie(driver):
    """True when the LinkedIn session cookie li_at is present."""
    try:
        for cookie in driver.get_cookies() or []:
            if (cookie.get("name") or "") == "li_at" and (cookie.get("value") or "").strip():
                return True
    except Exception:
        pass
    return False


def wait_for_linkedin(driver, account, url):
    """Wait until LinkedIn is open AND signed in (li_at cookie), allowing manual login.

    Chrome automation often opens LinkedIn without the everyday login. The user
    can sign in in the open window; that session is kept for later runs.
    """
    announced_google = False
    announced_linkedin = False
    navigated = False
    deadline = time.time() + 300
    target_path = url.split("?")[0].rstrip("/")
    while time.time() < deadline:
        try:
            current = driver.current_url or ""
        except Exception:
            current = ""

        if _is_google_sign_in(current):
            if not announced_google:
                browser = "Brave" if "brave" in (account.get("chrome_exe") or "").lower() else "Chrome"
                print(f"Sign in to Google as {account['email']} in the {browser} window.")
                print("LinkedIn opens after that. This sign-in is saved for the next run.")
                announced_google = True
            time.sleep(2)
            continue

        if "linkedin.com" in current.lower():
            if _is_linkedin_login_wall(current) or not _linkedin_has_session_cookie(driver):
                if not announced_linkedin:
                    browser = "Brave" if "brave" in (account.get("chrome_exe") or "").lower() else "Chrome"
                    print("LinkedIn is open but not signed in.")
                    print(f"Sign in to LinkedIn in this {browser} window (manual login is OK).")
                    print("Easy Apply continues automatically after the session cookie appears.")
                    announced_linkedin = True
                # Prefer landing on the jobs URL once signed in.
                if _is_linkedin_login_wall(current):
                    time.sleep(2)
                    continue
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
        f"in the Chrome window, then run this again."
    )
    return driver
