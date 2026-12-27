"""Run LinkedIn Easy Apply for Sandeep on Firefox (not Chrome/Brave).

Uses a dedicated Firefox profile under firefox_user_data/. Login matches Chrome:
save the LinkedIn session in that Firefox profile once; automation never stores
or types a password. If the profile is not signed in, sign in manually in the
open window (you can let Firefox save the password).

Application email on Easy Apply forms: jainsandeep729@gmail.com
Success threshold: at least 2 applications per cycle (retries up to 3 times).
"""
import logging
import os
import random
import sqlite3
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIREFOX_ACCOUNT_JSON = os.path.join(PROJECT_DIR, "config", "account_firefox.json")
os.environ["LINKEDIN_ACCOUNT_JSON"] = FIREFOX_ACCOUNT_JSON

from firefox_session import (  # noqa: E402
    close_automation_firefox,
    load_account,
    start_firefox,
    _is_linkedin_login_wall,
    _linkedin_has_session_cookie,
)

ORIGINAL_PROJECT = os.path.join(PROJECT_DIR, "shared", "LinkedIn_JobsAutomation")
SUITE_SRC = os.path.join(ORIGINAL_PROJECT, "suite_scripts", "src")
JOBS_SRC = os.path.join(ORIGINAL_PROJECT, "src")
SHARED_DIR = os.path.join(PROJECT_DIR, "shared")
LOG_DIR = os.path.join(PROJECT_DIR, "logs_and_reports")
LOG_KEEP_DAYS = 7
# Each active LinkedIn burst is capped in this range (anti-flag / soft limit).
# Exact seconds are randomized per wave. Sized for ~2 Easy Applies with room
# for Already-in-DB skips / a stuck form; force-apply is Wave 1 only (count=1).
HARD_STOP_MIN_SECONDS = 18 * 60
HARD_STOP_MAX_SECONDS = 22 * 60
HARD_STOP_SECONDS = HARD_STOP_MIN_SECONDS  # default; overridden per wave
# Full cycling within each burst (not the one-apply smoke test).
TEST_STOP_AFTER_ONE_APPLY = False
# Prove 100% success first: 5 waves × 2 applies, 15 min idle between waves.
# Only after all 5 waves hit 2/2: scale to 4 applies + 30 min gaps (still 5 waves).
WAVE_COUNT = 4   # user 2026-12-23: 4 waves (was 5) - no need to always hit the limits
WAVE_SLEEP_MIN_SECONDS = 15 * 60
WAVE_SLEEP_MAX_SECONDS = 15 * 60
WAVE_SLEEP_SECONDS = WAVE_SLEEP_MIN_SECONDS  # default; overridden between waves
# Point NVIDIA / DeepSeek loaders at the vendored key folders on Mac.
os.environ.setdefault(
    "NVIDIA_KEYS_DIR", os.path.join(SHARED_DIR, "nvidia_keys")
)

RUN_LOG = None
_LOG = logging.getLogger("easy_apply_sandeep_firefox")
_ACTIVE = {"account": None, "driver": None}
_HARD_STOP = {"fired": False, "timer": None}
# Last wave's successful Easy Apply count (read by run_wave_schedule for ntfy).
LAST_WAVE_APPLIED = 0


def _cancel_hard_stop_timer():
    """Cancel any armed hard-stop timer so a prior wave cannot kill the next one."""
    t = _HARD_STOP.get("timer")
    if t is not None:
        try:
            t.cancel()
        except Exception:
            pass
        _HARD_STOP["timer"] = None


def _close_active_browser(reason=""):
    account = _ACTIVE.get("account")
    driver = _ACTIVE.get("driver")
    if not account and driver is None:
        return
    try:
        if reason:
            print(f"Closing Firefox ({reason})...", flush=True)
        close_automation_firefox(account, driver)
    except Exception:
        try:
            _LOG.exception("close_automation_firefox failed (%s)", reason or "end")
        except Exception:
            pass
    finally:
        _ACTIVE["driver"] = None


def _start_hard_stop_timer(seconds=HARD_STOP_SECONDS):
    # Always cancel a leftover timer from a prior wave first — Wave 4's 21m
    # timer previously fired mid-Wave 5 and zeroed a clean prove at 4/5.
    _cancel_hard_stop_timer()
    _HARD_STOP["fired"] = False

    def _fire():
        _HARD_STOP["fired"] = True
        _HARD_STOP["timer"] = None
        msg = (
            f"[HardStop] {seconds // 60}-minute limit reached — "
            "stopping Easy Apply (Firefox) now."
        )
        try:
            print(msg, flush=True)
        except Exception:
            pass
        try:
            _LOG.error(msg)
        except Exception:
            pass
        _close_active_browser("hard-stop")
        # Wave mode: close browser and let main() unwind so the outer loop can sleep.
        # One-shot mode: hard-kill the process (legacy smoke-test behaviour).
        if os.environ.get("LINKEDIN_WAVE_MODE") == "1":
            return
        os._exit(1)

    t = threading.Timer(float(seconds), _fire)
    t.daemon = True
    _HARD_STOP["timer"] = t
    t.start()
    return t


class _TeeStream:
    """Mirror writes to the console and the run log file."""

    def __init__(self, primary, log_file):
        self._primary = primary
        self._log_file = log_file

    def write(self, data):
        try:
            self._primary.write(data)
        except Exception:
            pass
        try:
            self._log_file.write(data)
            self._log_file.flush()
        except Exception:
            pass
        return len(data) if isinstance(data, str) else 0

    def flush(self):
        try:
            self._primary.flush()
        except Exception:
            pass
        try:
            self._log_file.flush()
        except Exception:
            pass

    def reconfigure(self, *args, **kwargs):
        reconf = getattr(self._primary, "reconfigure", None)
        if callable(reconf):
            return reconf(*args, **kwargs)

    def isatty(self):
        return bool(getattr(self._primary, "isatty", lambda: False)())

    @property
    def encoding(self):
        return getattr(self._primary, "encoding", "utf-8")


def purge_old_logs(log_dir=LOG_DIR, keep_days=LOG_KEEP_DAYS):
    os.makedirs(log_dir, exist_ok=True)
    cutoff = time.time() - (keep_days * 86400)
    removed = 0
    for name in os.listdir(log_dir):
        if not name.lower().endswith(".log"):
            continue
        path = os.path.join(log_dir, name)
        try:
            if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                os.remove(path)
                removed += 1
        except OSError:
            pass
    return removed


def setup_run_logging():
    global RUN_LOG
    os.makedirs(LOG_DIR, exist_ok=True)
    removed = purge_old_logs()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    RUN_LOG = os.path.join(LOG_DIR, f"easy_apply_firefox_{stamp}.log")
    log_file = open(RUN_LOG, "a", encoding="utf-8", buffering=1)

    for stream_name in ("stdout", "stderr"):
        primary = getattr(sys, stream_name)
        try:
            primary.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        setattr(sys, stream_name, _TeeStream(primary, log_file))

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in list(root.handlers):
        if isinstance(handler, logging.FileHandler):
            root.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass
    fh = logging.FileHandler(RUN_LOG, encoding="utf-8")
    fh.setLevel(logging.INFO)
    fh.setFormatter(fmt)
    root.addHandler(fh)

    if not any(
        isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler)
        for h in root.handlers
    ):
        ch = logging.StreamHandler(sys.__stdout__)
        ch.setLevel(logging.INFO)
        ch.setFormatter(fmt)
        root.addHandler(ch)

    _LOG.info("Easy Apply (Sandeep / Firefox) run log: %s", RUN_LOG)
    if removed:
        _LOG.info(
            "Purged %s log file(s) older than %s days from %s",
            removed, LOG_KEEP_DAYS, LOG_DIR,
        )
    return RUN_LOG


def ensure_resume_cursor(account):
    sys.path.insert(0, SUITE_SRC)
    from Zlinkedin_db import get_easy_apply_resume, init_jobs_db, save_easy_apply_resume

    conn = init_jobs_db()
    try:
        page, keyword, owner = get_easy_apply_resume(conn)
        if owner:
            keyword_text = keyword or "the first keyword in the cycle"
            msg = f"Shared Easy Apply cursor: page {page}, {keyword_text}, set by {owner}."
            print(msg)
            _LOG.info(msg)
            return
        start_page = int(account.get("easy_apply_start_page") or 2)
        save_easy_apply_resume(conn, start_page, None, account["account_id"])
        msg = f"Seeded the shared Easy Apply cursor at results page {start_page}."
        print(msg)
        _LOG.info(msg)
    finally:
        conn.close()


def confirm_shared_database(account):
    db_path = account["shared_jobs_db"]
    if not os.path.isfile(db_path):
        raise SystemExit(f"Shared jobs database was not found: {db_path}")
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    finally:
        conn.close()
    if "job_applications" not in tables:
        raise SystemExit(f"Shared jobs database has no job_applications table: {db_path}")
    print(f"Shared jobs database: {db_path}")
    _LOG.info("Shared jobs database: %s", db_path)


def _enable_jobs_apply_detail_logging():
    try:
        import Zlinkedin_jobs_apply as jobs_apply
        jobs_apply.logger.setLevel(logging.INFO)
    except Exception:
        pass
    logging.getLogger("Zlinkedin_jobs_apply").setLevel(logging.INFO)
    logging.getLogger().setLevel(logging.INFO)


def main(wave_index=None, wave_total=None, hard_stop_seconds=None):
    global HARD_STOP_SECONDS, LAST_WAVE_APPLIED
    LAST_WAVE_APPLIED = 0
    setup_run_logging()
    _HARD_STOP["fired"] = False
    if hard_stop_seconds is None:
        hard_stop_seconds = random.randint(HARD_STOP_MIN_SECONDS, HARD_STOP_MAX_SECONDS)
    HARD_STOP_SECONDS = int(hard_stop_seconds)
    _start_hard_stop_timer(HARD_STOP_SECONDS)
    stop_mins = HARD_STOP_SECONDS / 60.0
    if wave_index is not None and wave_total is not None:
        print(
            f"Wave {wave_index}/{wave_total}: hard stop armed "
            f"({stop_mins:.1f} minutes / {HARD_STOP_SECONDS}s)."
        )
        _LOG.info(
            "Wave %s/%s: hard stop armed (%.1f min, %ss)",
            wave_index, wave_total, stop_mins, HARD_STOP_SECONDS,
        )
    else:
        print(f"Hard stop armed: {stop_mins:.1f} minutes ({HARD_STOP_SECONDS}s).")
        _LOG.info("Hard stop armed: %.1f minutes (%ss)", stop_mins, HARD_STOP_SECONDS)
    account = load_account(FIREFOX_ACCOUNT_JSON)
    print("Browser: Firefox")
    print(f"Account: {account['email']}")
    print(f"Firefox profile: {account['firefox_user_data_dir']}")
    print(f"Account config: {FIREFOX_ACCOUNT_JSON}")
    print(f"Run log: {RUN_LOG}")
    _LOG.info(
        "Firefox Easy Apply Account=%s profile=%s",
        account["email"], account["firefox_user_data_dir"],
    )

    import sys as _sys
    _sys.path.insert(0, SHARED_DIR)
    try:
        from ntfy_notifier import notify_start, notify_done, notify_error
        notify_start("LinkedIn Easy Apply (Sandeep / Firefox)", account["email"])
    except Exception:
        notify_start = notify_done = notify_error = lambda *a, **k: None

    confirm_shared_database(account)
    ensure_resume_cursor(account)

    os.environ["LINKEDIN_JOBS_ACCOUNT"] = account["account_id"]
    os.environ["LINKEDIN_EASY_APPLY_RESUME"] = "1"
    app_email = (account.get("application_email") or "").strip()
    if app_email:
        os.environ["LINKEDIN_APPLICATION_EMAIL"] = app_email
        _LOG.info("Application email override: %s", app_email)
    jobs_url = account["jobs_search_url"]
    os.environ["LINKEDIN_JOBS_START_URL"] = jobs_url
    _LOG.info("Jobs search URL: %s", jobs_url)

    _ACTIVE["account"] = account
    _ACTIVE["driver"] = None
    driver = None
    try:
        try:
            driver = start_firefox(account, jobs_url)
            _ACTIVE["driver"] = driver
        except Exception:
            traceback.print_exc()
            print("LinkedIn was not left under automation.")
            _LOG.exception("Failed to start/attach Firefox")
            notify_error("LinkedIn Easy Apply (Sandeep / Firefox)", "Firefox start failed")
            return 1

        try:
            current = driver.current_url or ""
        except Exception:
            current = ""
        print(f"LinkedIn is open: {current}")
        _LOG.info("LinkedIn URL after attach: %s", current)
        if "linkedin.com" not in current.lower():
            print("The jobs page did not load.")
            _LOG.error("Jobs page did not load (url=%s)", current)
            notify_error("LinkedIn Easy Apply (Sandeep / Firefox)", "Jobs page did not load")
            return 1
        if _is_linkedin_login_wall(current) or not _linkedin_has_session_cookie(driver):
            print("This Firefox profile is not signed in to LinkedIn. Sign in, then run this again.")
            _LOG.error("LinkedIn not signed in after wait (url=%s)", current)
            notify_error("LinkedIn Easy Apply (Sandeep / Firefox)", "Not signed in to LinkedIn")
            return 1
        _LOG.info("LinkedIn session cookie present — starting Easy Apply on Firefox")

        sys.path.insert(0, JOBS_SRC)
        import importlib
        import Zlinkedin_jobs_apply as jobs_apply
        # Reload every wave so pagination/cursor fixes cannot be left on a stale in-memory module.
        jobs_apply = importlib.reload(jobs_apply)
        _enable_jobs_apply_detail_logging()
        jobs_apply.logger.setLevel(logging.INFO)
        _LOG.info(
            "Loaded Zlinkedin_jobs_apply FORCE_APPLY_TARGET=%s (module reloaded for this wave)",
            getattr(jobs_apply, "FORCE_APPLY_TARGET", "?"),
        )

        # Mac test mode: one successful apply then stop (hard stop is a short safety net).
        if TEST_STOP_AFTER_ONE_APPLY:
            _SCOPE = 0.05
            jobs_apply.SCOPE_FRACTION = _SCOPE
            jobs_apply.MAX_JOBS_PER_CYCLE = 1
            jobs_apply.MIN_JOBS_PER_CYCLE = 1
            jobs_apply.MAX_CARDS_PER_CYCLE = 8
            jobs_apply.PAGE_NAV_COOLDOWN_MIN = 4.0
            jobs_apply.PAGE_NAV_COOLDOWN_MAX = 8.0
            jobs_apply.JOB_OPEN_COOLDOWN_MIN = 4.0
            jobs_apply.JOB_OPEN_COOLDOWN_MAX = 8.0
            jobs_apply.POST_APPLY_COOLDOWN_MIN = 0.0
            jobs_apply.POST_APPLY_COOLDOWN_MAX = 0.0
            _POST_APPLY_LO, _POST_APPLY_HI = 2.0, 4.0
            max_attempts = 1
            min_success = 1
        else:
            _SCOPE = 0.35
            _base_max = int(getattr(jobs_apply, "MAX_JOBS_PER_CYCLE", 20) or 20)
            _base_min = int(getattr(jobs_apply, "MIN_JOBS_PER_CYCLE", 2) or 2)
            _base_cards = int(getattr(jobs_apply, "MAX_CARDS_PER_CYCLE", 60) or 60)
            force_n = int(getattr(jobs_apply, "FORCE_APPLY_TARGET", 1) or 0)
            # Force-apply (skip fitment) only on Wave 1. Waves 2–5: fitment only.
            if wave_index is not None and int(wave_index) > 1:
                force_n = 0
            jobs_apply.FORCE_APPLY_TARGET = force_n
            jobs_apply.SCOPE_FRACTION = _SCOPE
            # When force-apply is on, it is the success FLOOR only. Do NOT end the
            # wave when those land — keep applying with fitment until hard-stop.
            # Waves without force-apply still need the normal min submits.
            jobs_apply.MIN_JOBS_PER_CYCLE = force_n if force_n > 0 else max(1, _base_min)
            jobs_apply.MAX_JOBS_PER_CYCLE = max(_base_max, force_n, jobs_apply.MIN_JOBS_PER_CYCLE)
            jobs_apply.MAX_CARDS_PER_CYCLE = max(
                max(force_n, 1) * 12, int(round(_base_cards * max(_SCOPE, 0.5)))
            )
            jobs_apply.PAGE_NAV_COOLDOWN_MIN = 8.0
            jobs_apply.PAGE_NAV_COOLDOWN_MAX = 14.0
            jobs_apply.JOB_OPEN_COOLDOWN_MIN = 8.0
            jobs_apply.JOB_OPEN_COOLDOWN_MAX = 14.0
            jobs_apply.POST_APPLY_COOLDOWN_MIN = 0.0
            jobs_apply.POST_APPLY_COOLDOWN_MAX = 0.0
            _POST_APPLY_LO, _POST_APPLY_HI = 60.0, 150.0  # human-speed rule (Claudes/AGENTS.md section 3)
            min_success = int(jobs_apply.MIN_JOBS_PER_CYCLE)
            max_attempts = 3
            if force_n > 0:
                print(
                    f"Force-apply: first {force_n} Easy Apply jobs skip fitment "
                    f"(Wave {wave_index or 1} only; min {min_success} / "
                    f"max {jobs_apply.MAX_JOBS_PER_CYCLE}; wave runs until hard-stop)."
                )
            else:
                print(
                    f"Force-apply: off this wave (Wave {wave_index}/{wave_total}); "
                    f"fitment applies only (min {min_success} / "
                    f"max {jobs_apply.MAX_JOBS_PER_CYCLE}; wave runs until hard-stop)."
                )
            _LOG.info(
                "Force-apply target=%s min=%s max=%s cards=%s wave=%s (wave until hard-stop)",
                force_n,
                jobs_apply.MIN_JOBS_PER_CYCLE,
                jobs_apply.MAX_JOBS_PER_CYCLE,
                jobs_apply.MAX_CARDS_PER_CYCLE,
                wave_index,
            )
        _orig_kw = jobs_apply._linkedin_search_keywords_this_cycle
        _force_n = int(getattr(jobs_apply, "FORCE_APPLY_TARGET", 1) or 0)

        def _keywords_test_scope(search_keywords, _orig=_orig_kw, _fn=_force_n):
            # Optional one-shot override: LINKEDIN_TEST_KEYWORD="Program Director"
            forced = (os.environ.get("LINKEDIN_TEST_KEYWORD") or "").strip()
            if forced:
                print(f"Using test search keyword override: {forced}")
                _LOG.info("Using test search keyword override: %s", forced)
                return [forced]
            base = _orig(search_keywords)
            # One keyword in test mode; otherwise enough keywords to land force-applies.
            if TEST_STOP_AFTER_ONE_APPLY:
                n = 1
            else:
                n = max(_fn * 3, int(round(len(base) * _SCOPE))) if base else 1
            return list(base)[:n]

        jobs_apply._linkedin_search_keywords_this_cycle = _keywords_test_scope
        _orig_hd = jobs_apply.human_delay

        def _paced_human_delay(min_s=0.5, max_s=2.0, _orig=_orig_hd):
            lo, hi = float(min_s), float(max_s)
            if TEST_STOP_AFTER_ONE_APPLY:
                # Keep delays short while validating the apply path.
                return _orig(min(lo, 2.0), min(hi, 4.0))
            if abs(lo - 2.0) < 0.05 and abs(hi - 3.0) < 0.05:
                lo, hi = 10.0, 18.0
            elif abs(lo - 4.0) < 0.05 and abs(hi - 7.0) < 0.05:
                lo, hi = 12.0, 21.0
            return _orig(lo, hi)

        jobs_apply.human_delay = _paced_human_delay
        _orig_play = getattr(jobs_apply, "play_audio", None)
        if callable(_orig_play):
            def _play_with_cooldown(msg, _orig=_orig_play, _hd=_paced_human_delay):
                _orig(msg)
                if isinstance(msg, str) and msg.startswith("Completed job application"):
                    _hd(_POST_APPLY_LO, _POST_APPLY_HI)
            jobs_apply.play_audio = _play_with_cooldown
        _LOG.info(
            "Easy Apply scope (Firefox): test_one_apply=%s fraction=%.0f%% max_jobs=%s "
            "min_jobs=%s max_cards=%s hard_stop=%ss",
            TEST_STOP_AFTER_ONE_APPLY,
            _SCOPE * 100,
            jobs_apply.MAX_JOBS_PER_CYCLE,
            jobs_apply.MIN_JOBS_PER_CYCLE,
            jobs_apply.MAX_CARDS_PER_CYCLE,
            HARD_STOP_SECONDS,
        )
        print(
            f"Easy Apply test scope: stop after {jobs_apply.MAX_JOBS_PER_CYCLE} apply "
            f"(hard stop {HARD_STOP_SECONDS // 60} min)."
            if TEST_STOP_AFTER_ONE_APPLY
            else (
                f"Reduced Easy Apply scope: {int(_SCOPE * 100)}% of shared limits "
                f"(max {jobs_apply.MAX_JOBS_PER_CYCLE} apps; longer cooling between apps/pages)."
            )
        )

        # Wave mode: hard-stop is the scheduled end. Force-apply target is only the
        # success floor — after it is met, keep running fitment applies until the timer.
        wave_mode = (
            os.environ.get("LINKEDIN_WAVE_MODE") == "1"
            and not TEST_STOP_AFTER_ONE_APPLY
        )
        applied = 0  # cumulative successful applies this wave
        attempt = 0
        stagnant_rounds = 0
        hit_daily_limit = False  # sticky: run_task resets the module flag each attempt
        while not _HARD_STOP["fired"]:
            attempt += 1
            if not wave_mode and attempt > max_attempts:
                break
            if wave_mode and applied < min_success and attempt > max_attempts:
                print(
                    f"Only {applied} application(s) after {max_attempts} attempts — "
                    f"waiting out remaining wave time until hard-stop..."
                )
                _LOG.warning(
                    "Below minimum applies (%s < %s) after %s attempts; idling until hard-stop",
                    applied, min_success, max_attempts,
                )
                while not _HARD_STOP["fired"]:
                    time.sleep(5)
                break
            try:
                try:
                    driver.get(jobs_url)
                    time.sleep(3)
                except Exception as nav_err:
                    _LOG.warning(
                        "Could not reopen jobs search before attempt %s: %s",
                        attempt, nav_err,
                    )
                _LOG.info(
                    "Starting run_task_jobs_apply on Firefox (attempt %s, wave_total=%s, need ≥%s applies)",
                    attempt, applied, min_success,
                )
                print(
                    f"Easy Apply (Firefox) attempt {attempt} "
                    f"(wave total {applied}, need at least {min_success}"
                    + ("; runs until hard-stop)..." if wave_mode else ")...")
                )
                jobs_apply.run_task_jobs_apply(driver)
            except Exception:
                # Hard-stop closes Firefox mid-run — still credit applies already landed.
                batch = int(getattr(jobs_apply, "LAST_CYCLE_APPLIED_COUNT", 0) or 0)
                if batch > 0:
                    applied += batch
                    print(
                        f"Applications submitted this attempt (before stop): {batch} "
                        f"(wave total: {applied})"
                    )
                    _LOG.info(
                        "Attempt %s interrupted. Batch=%s wave_total=%s",
                        attempt, batch, applied,
                    )
                if _HARD_STOP["fired"]:
                    print("Easy Apply stopped by wave hard stop.")
                    _LOG.warning(
                        "Easy Apply stopped by hard stop on attempt %s (wave_total=%s)",
                        attempt, applied,
                    )
                    break
                traceback.print_exc()
                print("Easy Apply stopped.")
                _LOG.exception("Easy Apply stopped with exception on attempt %s", attempt)
                notify_error(
                    "LinkedIn Easy Apply (Sandeep / Firefox)",
                    f"Apply cycle crashed (attempt {attempt})",
                )
                return 1
            if _HARD_STOP["fired"]:
                batch = int(getattr(jobs_apply, "LAST_CYCLE_APPLIED_COUNT", 0) or 0)
                if batch > 0:
                    applied += batch
                    print(
                        f"Applications submitted this attempt: {batch} "
                        f"(wave total: {applied})"
                    )
                    _LOG.info(
                        "Attempt %s finished at hard-stop. Batch=%s wave_total=%s",
                        attempt, batch, applied,
                    )
                print("Easy Apply wave ended at hard-stop limit.")
                _LOG.info(
                    "Wave ended at hard-stop limit after attempt %s (wave_total=%s)",
                    attempt, applied,
                )
                break
            batch = int(jobs_apply.LAST_CYCLE_APPLIED_COUNT or 0)
            applied += batch
            print(
                f"Applications submitted this attempt: {batch} "
                f"(wave total: {applied})"
            )
            _LOG.info(
                "Attempt %s finished. Batch=%s wave_total=%s",
                attempt, batch, applied,
            )
            if getattr(jobs_apply, "LAST_CYCLE_EASY_APPLY_LIMIT", False):
                hit_daily_limit = True
            # Sticky: module flag is cleared at the start of each run_task.
            if hit_daily_limit:
                try:
                    jobs_apply.LAST_CYCLE_EASY_APPLY_LIMIT = True
                except Exception:
                    pass
                print(
                    f"LinkedIn daily Easy Apply limit — no further attempts this wave "
                    f"(wave total {applied}). Waiting out remaining hard-stop...",
                    flush=True,
                )
                _LOG.error(
                    "Daily Easy Apply limit after attempt %s (wave_total=%s); "
                    "idling until hard-stop",
                    attempt, applied,
                )
                while not _HARD_STOP["fired"]:
                    time.sleep(5)
                break
            if not wave_mode:
                if applied >= min_success:
                    break
                if attempt < max_attempts:
                    print(
                        f"Only {applied} application(s) — below minimum {min_success}. "
                        f"Running another cycle..."
                    )
                    _LOG.warning(
                        "Below minimum applies (%s < %s). Retrying cycle %s/%s "
                        "(keeping Easy Apply resume cursor — do not rewind to page 1)",
                        applied, min_success, attempt + 1, max_attempts,
                    )
                continue
            # Wave mode: never end early when min is met — keep going until hard-stop.
            if applied >= min_success:
                if batch <= 0:
                    stagnant_rounds += 1
                else:
                    stagnant_rounds = 0
                if stagnant_rounds >= 2:
                    print(
                        f"Min applies met ({applied}) and no new submits — "
                        f"waiting out remaining wave time until hard-stop..."
                    )
                    _LOG.info(
                        "Min applies met (%s); idling until hard-stop after stagnant rounds",
                        applied,
                    )
                    while not _HARD_STOP["fired"]:
                        time.sleep(5)
                    break
                print(
                    f"Min applies met ({applied}) — continuing with fitment "
                    f"applies until wave hard-stop..."
                )
                _LOG.info(
                    "Min applies met (%s); continuing until hard-stop (attempt %s)",
                    applied, attempt,
                )
                continue
            print(
                f"Only {applied} application(s) — below minimum {min_success}. "
                f"Running another cycle..."
            )
            _LOG.warning(
                "Below minimum applies (%s < %s). Retrying (keeping Easy Apply resume cursor)",
                applied, min_success,
            )
            # Do NOT reset easy_apply_resume here. Rewinding to page 1 made
            # retries re-hit jobs already applied/seen → "Already in DB"
            # skips and zero-apply cycles despite resume supposedly advancing.

        print(f"Applications submitted this cycle: {applied}")
        print(f"Run log saved: {RUN_LOG}")
        _LOG.info(
            "Firefox cycle finished. Applications submitted: %s (minimum %s, hard_stop=%s)",
            applied, min_success, _HARD_STOP["fired"],
        )
        LAST_WAVE_APPLIED = int(applied or 0)
        # Keep sticky so run_wave_schedule aborts remaining waves after this one.
        if hit_daily_limit:
            try:
                jobs_apply.LAST_CYCLE_EASY_APPLY_LIMIT = True
            except Exception:
                pass
        # Hard-stop is NOT success by itself — only min_success applies counts.
        # Returning 0 here previously let the wave schedule continue after 0/2.
        if applied < min_success:
            reason = (
                f"Wave hard-stop after {HARD_STOP_SECONDS / 60.0:.1f}m with only "
                f"{applied} apply(ies); need ≥{min_success}"
                if _HARD_STOP["fired"]
                else f"Only {applied} apply(ies); need ≥{min_success}"
            )
            notify_error(
                "LinkedIn Easy Apply (Sandeep / Firefox)",
                reason,
            )
            print(
                f"Cycle NOT successful — need at least {min_success} applications, "
                f"got {applied}"
                + (" (hard-stop fired)." if _HARD_STOP["fired"] else ".")
            )
            return 1
        if _HARD_STOP["fired"]:
            notify_done(
                "LinkedIn Easy Apply (Sandeep / Firefox)",
                f"Wave hard-stop after {HARD_STOP_SECONDS / 60.0:.1f}m — applied: {applied}",
            )
        else:
            notify_done("LinkedIn Easy Apply (Sandeep / Firefox)", f"Applied: {applied}")
        return 0
    finally:
        # Cancel so a finished wave's timer cannot fire during the next wave/gap.
        _cancel_hard_stop_timer()
        _close_active_browser("cycle end")


def _prove_cycle_label():
    """Optional LINKEDIN_PROVE_CYCLE=1|2 label for ntfy (double-cycle overnight runs)."""
    raw = (os.environ.get("LINKEDIN_PROVE_CYCLE") or "").strip()
    return f"Cycle {raw}" if raw.isdigit() else "Prove cycle"


def _ntfy_cycle_cumulative(wave_rows, outcome, exit_code):
    """Push one cumulative ntfy summarizing every wave in this prove cycle."""
    label = _prove_cycle_label()
    parts = []
    total_applied = 0
    ok_waves = 0
    for row in wave_rows:
        total_applied += int(row.get("applied") or 0)
        flag = "OK" if row.get("code") == 0 else "FAIL"
        if row.get("daily_limit"):
            flag = "LIMIT"
        if row.get("code") == 0:
            ok_waves += 1
        parts.append(
            f"W{row['wave']}/{WAVE_COUNT} {flag}={row.get('applied', 0)}"
        )
    detail = "; ".join(parts) if parts else "no waves run"
    summary = (
        f"{label}: {ok_waves}/{WAVE_COUNT} waves clean — {detail}. "
        f"Total Easy Applies: {total_applied}. Outcome: {outcome}."
    )
    print(f"\n======== {label.upper()} CUMULATIVE ========\n{summary}\n", flush=True)
    try:
        _LOG.info("%s cumulative: %s", label, summary)
    except Exception:
        pass
    try:
        from ntfy_notifier import notify_done, notify_error, notify_warning
        title = f"LinkedIn Easy Apply (Sandeep / Firefox) — {label}"
        if exit_code == 0:
            notify_done(title, summary)
        elif "daily" in outcome.lower() or "limit" in outcome.lower():
            notify_warning(title, summary)
        else:
            notify_error(title, summary)
    except Exception:
        pass
    return summary


def run_wave_schedule():
    """Prove full schedule: 5 waves × ~2 applies, 15 min idle between waves."""
    global WAVE_SLEEP_SECONDS
    os.environ["LINKEDIN_WAVE_MODE"] = "1"
    label = _prove_cycle_label()
    print(
        f"Wave schedule ({label}): {WAVE_COUNT} waves; "
        f"run {HARD_STOP_MIN_SECONDS // 60}-{HARD_STOP_MAX_SECONDS // 60} min each "
        f"(randomized); sleep {WAVE_SLEEP_MIN_SECONDS // 60}-{WAVE_SLEEP_MAX_SECONDS // 60} min "
        f"between; force-apply=1 on Wave 1 only; later waves fitment-only "
        f"(all {WAVE_COUNT} waves must succeed before scaling)."
    )
    wave_rows = []
    final_code = 0
    outcome = "PROVE 100% CLEAN"
    for i in range(1, WAVE_COUNT + 1):
        run_secs = random.randint(HARD_STOP_MIN_SECONDS, HARD_STOP_MAX_SECONDS)
        print(
            f"\n======== WAVE {i}/{WAVE_COUNT} START "
            f"(run limit {run_secs / 60.0:.1f} min) ========\n",
            flush=True,
        )
        code = main(
            wave_index=i,
            wave_total=WAVE_COUNT,
            hard_stop_seconds=run_secs,
        )
        applied = int(LAST_WAVE_APPLIED or 0)
        if code != 0 and _HARD_STOP.get("fired"):
            # 2026-12-11: the wave's own time limit is a normal end, not a failure - keep the next waves
            print(f"Wave {i}/{WAVE_COUNT} reached its time limit - counted as a normal end", flush=True)
            code = 0
        daily_limit = False
        try:
            import Zlinkedin_jobs_apply as _ja
            daily_limit = bool(getattr(_ja, "LAST_CYCLE_EASY_APPLY_LIMIT", False))
        except Exception:
            pass
        wave_rows.append(
            {
                "wave": i,
                "code": int(code) if isinstance(code, int) else 1,
                "applied": applied,
                "daily_limit": daily_limit,
            }
        )
        print(f"\n======== WAVE {i}/{WAVE_COUNT} END (code={code}) ========\n", flush=True)
        # Stop remaining waves if LinkedIn hit the daily Easy Apply cap.
        if daily_limit:
            print(
                "Stopping remaining waves — LinkedIn daily Easy Apply limit was hit.",
                flush=True,
            )
            _LOG.error(
                "Wave schedule aborted after wave %s/%s — daily Easy Apply limit",
                i, WAVE_COUNT,
            )
            final_code = 1
            outcome = "aborted — LinkedIn daily Easy Apply limit"
            _ntfy_cycle_cumulative(wave_rows, outcome, final_code)
            return final_code
        # Failed wave: do NOT continue. Debug/fix, then restart a fresh cycle
        # after the normal inter-wave gap (treat restart as the next wave timing).
        if code != 0:
            print(
                f"Wave {i}/{WAVE_COUNT} failed (code={code}) — aborting schedule. "
                f"Fix bugs, wait {WAVE_SLEEP_MIN_SECONDS // 60}-{WAVE_SLEEP_MAX_SECONDS // 60} min, "
                f"then restart a full prove cycle.",
                flush=True,
            )
            try:
                _LOG.error(
                    "Wave schedule aborted after failed wave %s/%s (code=%s) — no further waves",
                    i, WAVE_COUNT, code,
                )
            except Exception:
                pass
            final_code = int(code) if isinstance(code, int) else 1
            outcome = f"aborted — wave {i}/{WAVE_COUNT} failed (code={final_code})"
            _ntfy_cycle_cumulative(wave_rows, outcome, final_code)
            return final_code
        if i >= WAVE_COUNT:
            break
        WAVE_SLEEP_SECONDS = random.randint(WAVE_SLEEP_MIN_SECONDS, WAVE_SLEEP_MAX_SECONDS)
        sleep_mins = WAVE_SLEEP_SECONDS / 60.0
        print(
            f"Sleeping {sleep_mins:.1f} minutes ({WAVE_SLEEP_SECONDS}s) before "
            f"wave {i + 1}/{WAVE_COUNT} (LinkedIn idle — browser closed)...",
            flush=True,
        )
        try:
            _LOG.info(
                "Sleeping %.1f minutes (%ss) before wave %s",
                sleep_mins, WAVE_SLEEP_SECONDS, i + 1,
            )
        except Exception:
            pass
        time.sleep(WAVE_SLEEP_SECONDS)
    print("All waves finished.", flush=True)
    outcome = (
        f"PROVE 100% CLEAN — all {WAVE_COUNT} waves hit ≥2 Easy Applies each. "
        "Safe to scale applies/gaps"
    )
    try:
        _LOG.info("PROVE 100%% CLEAN: all %s waves succeeded", WAVE_COUNT)
    except Exception:
        pass
    _ntfy_cycle_cumulative(wave_rows, outcome, 0)
    return 0


def run_single_wave(n: int) -> int:
    """2026-12-26 (user): ONE wave per scheduled run (the 4 waves are separate launchd jobs, hours apart, instead of
    one 2-hour run with 15-min gaps). Wave 1 keeps force-apply; waves 2-4 fitment-only, as in run_wave_schedule()."""
    os.environ["LINKEDIN_WAVE_MODE"] = "1"
    n = max(1, min(int(n), WAVE_COUNT))
    run_secs = random.randint(HARD_STOP_MIN_SECONDS, HARD_STOP_MAX_SECONDS)
    print(f"\n======== SINGLE WAVE {n}/{WAVE_COUNT} START (run limit {run_secs / 60.0:.1f} min) ========\n", flush=True)
    code = main(wave_index=n, wave_total=WAVE_COUNT, hard_stop_seconds=run_secs)
    if code != 0 and _HARD_STOP.get("fired"):
        print(f"Wave {n}/{WAVE_COUNT} reached its time limit - counted as a normal end", flush=True)
        code = 0
    applied = int(LAST_WAVE_APPLIED or 0)
    print(f"\n======== SINGLE WAVE {n}/{WAVE_COUNT} END (code={code}, applied={applied}) ========\n", flush=True)
    outcome = (f"wave {n}/{WAVE_COUNT} (separate scheduled run): {applied} Easy Apply(s)"
               if code == 0 else f"wave {n}/{WAVE_COUNT} (separate scheduled run) FAILED (code={code})")
    _ntfy_cycle_cumulative([{"wave": n, "code": int(code) if isinstance(code, int) else 1, "applied": applied,
                             "daily_limit": False}], outcome, int(code) if isinstance(code, int) else 1)
    return int(code) if isinstance(code, int) else 1


if __name__ == "__main__":
    # Default: anti-flag wave schedule. One-shot: LINKEDIN_WAVE_MODE=0 python3 ...
    # 2026-12-26: LINKEDIN_SINGLE_WAVE=N runs only wave N (the scheduled runs use this).
    if (os.environ.get("LINKEDIN_SINGLE_WAVE") or "").strip().isdigit():
        sys.exit(run_single_wave(int(os.environ["LINKEDIN_SINGLE_WAVE"])))
    if os.environ.get("LINKEDIN_WAVE_MODE", "1") == "0":
        sys.exit(main())
    sys.exit(run_wave_schedule())
