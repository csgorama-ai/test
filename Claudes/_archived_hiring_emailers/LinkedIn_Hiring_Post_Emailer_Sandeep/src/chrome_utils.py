# chrome_utils.py
# Browser helpers for LinkedIn_Hiring_Post_Emailer_Sandeep.
# Reuses the proven chrome_session.py from LinkedIn_JobsAutomation_Sandeep
# (same Chrome profile, same connection logic — no reinvention).
import sys
import time
import subprocess

sys.path.insert(0, r"E:\Claudes\LinkedIn_JobsAutomation_Sandeep\src")
import chrome_session

from Zhiring_config import logger

LINKEDIN_URL = "https://www.linkedin.com/feed/"

# Load account config — profile directory is taken directly from account.json
# (Profile 2 has no email stored in Chrome's Local State, so resolve_chrome_profile
# cannot match it; use the hardcoded directory from account.json instead).
_account     = chrome_session.load_account()
_profile_dir = _account.get("chrome_profile_directory", "Profile 2")

logger.info(f"  Chrome profile   : {_profile_dir} ({_account['email']})")
logger.info(f"  Remote debug port: {_account['remote_debugging_port']}")


def get_browser_for_task():
    """Launch Chrome with the Sandeep profile and attach Selenium.
    Returns (driver, None) — second value kept for API compatibility."""
    logger.info("  🚀 Starting Chrome (Sandeep — Profile 2) via chrome_session...")
    try:
        driver = chrome_session.start_chrome(_account, _profile_dir, LINKEDIN_URL)
        if not driver:
            logger.error("  ❌ chrome_session.start_chrome returned None")
            return None, None
        logger.info("  ✓ Chrome attached and LinkedIn loaded")
        return driver, None
    except RuntimeError as e:
        # chrome_session raises RuntimeError when Chrome is already open without
        # a debug port — instruct the user to close it first.
        logger.error(f"  ❌ {e}")
        logger.error("  ℹ️  Close all Chrome windows and run the bat again.")
        return None, None
    except Exception as e:
        logger.error(f"  ❌ Could not start Chrome: {e}")
        return None, None


def close_browser(driver, browser_win=None):
    """Close the Chrome window used for this session."""
    import socket as _socket
    orig = _socket.getdefaulttimeout()
    _socket.setdefaulttimeout(5.0)
    try:
        if driver:
            try:
                for handle in list(driver.window_handles):
                    try:
                        driver.switch_to.window(handle)
                        driver.close()
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                # chrome_session.keep_browser_open() replaced driver.quit with a no-op.
                # Call the real quit via the service to actually close the window.
                driver.service.stop()
                logger.info("  ✓ ChromeDriver service stopped")
            except Exception:
                pass

        # Terminate the Chrome process that owns the debugging port
        port = int(_account["remote_debugging_port"])
        if chrome_session.debugging_port_open(port):
            try:
                result = subprocess.run(
                    ["powershell", "-NoProfile", "-Command",
                     f"Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue"
                     f" | Select-Object -ExpandProperty OwningProcess"],
                    capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace"
                )
                pids = [p.strip() for p in result.stdout.splitlines() if p.strip().isdigit()]
                for pid in pids:
                    subprocess.run(["taskkill", "/PID", pid, "/T", "/F"],
                                   capture_output=True, timeout=10)
                    logger.info(f"  ✓ Chrome process terminated (PID {pid})")
            except Exception as e:
                logger.warning(f"  ⚠️ Could not terminate Chrome process: {e}")
        logger.info("  ✓ Chrome closed")
    finally:
        _socket.setdefaulttimeout(orig)


def cleanup_leftover_browsers():
    """Close any leftover Chrome session on the debug port."""
    port = int(_account["remote_debugging_port"])
    if chrome_session.debugging_port_open(port):
        logger.info("🧹 Closing leftover Chrome session...")
        close_browser(None)
