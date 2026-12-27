#!/usr/bin/env python3
# Zlinkedin_suite.py
"""
LinkedIn Suite — Combined Bot (Z-edition) [Modularized Version]
"""
import os
import sys
import random
from datetime import datetime

from selenium import webdriver

import time
import subprocess
import threading

PORTAL_NAME = "LINKEDIN"
PORTAL_BANNER_EVERY_LINES = 5

class PortalBannerStream:
    """
    Console stream wrapper: prints the portal name after every PORTAL_BANNER_EVERY_LINES non-blank lines,
    so a glance at the terminal shows which job portal script is running. stdout and stderr share one count.
    Installed before Zlinkedin_config is imported, because its StreamHandler keeps the stream it was given.
    """
    lines_since_banner = 0
    at_line_start = True
    line_has_text = False
    lock = threading.Lock()

    def __init__(self, stream, portal):
        self._stream = stream
        self._banner = f"{'#' * 15}  {portal}  {'#' * 15}\n"

    def write(self, text):
        cls = PortalBannerStream
        with cls.lock:
            for piece in str(text).splitlines(keepends=True):
                if piece.strip() and cls.at_line_start and cls.lines_since_banner >= PORTAL_BANNER_EVERY_LINES:
                    self._stream.write(self._banner)
                    cls.lines_since_banner = 0
                self._stream.write(piece)
                cls.line_has_text = cls.line_has_text or bool(piece.strip())
                cls.at_line_start = piece.endswith(("\n", "\r"))
                if cls.at_line_start:
                    if cls.line_has_text:
                        cls.lines_since_banner += 1
                    cls.line_has_text = False
        return len(text)

    def __getattr__(self, name):
        return getattr(self._stream, name)

sys.stdout = PortalBannerStream(sys.stdout, PORTAL_NAME)
sys.stderr = PortalBannerStream(sys.stderr, PORTAL_NAME)

from Zlinkedin_config import (
    logger, SCRIPT_DIR, SUITE_LOG, _TOTAL_TASKS_TO_RUN, _COMPLETED_TASKS,
    _ai_keys_used, _ai_key_stats, get_task_subtask_limit, MARIONETTE_PORT, log_current_progress,
    get_angel_founder_networks_url, get_edtech_comment_search_url, get_exit_founders_url,
    get_founder_communities_url, get_hr_comment_search_url, get_india_startup_ecosystem_url,
    get_indian_founders_us_url, get_legal_comment_search_url, get_marketing_comment_search_url,
    get_product_comment_search_url, get_startup_india_comment_search_url,
    get_tech_ai_comment_search_url, get_top_vc_firms_url, get_uae_gulf_startup_url,
    get_usa_accelerators_url, get_usa_startup_media_url, get_venture_debt_comment_search_url,
    SEARCH_FAILURE_LOG, TASK_SEARCH_URLS, CURRENT_RUNNING_TASK_LABEL
)

from Zlinkedin_db import (
    init_comments_db, init_congrats_db, init_likes_db, init_connections_db,
    init_colleges_db
)

from Zlinkedin_utils import (
    speak_text, cleanup_leftover_browsers, find_suite_browser_window,
    connect_to_existing_firefox, verify_browser_session, close_browser,
    send_suite_summary_email, send_daily_legal_email,
    update_cumulative_nvidia_stats, send_nvidia_key_report_email,
    bring_window_to_front, detect_marionette_port, human_delay, is_fatal_driver_error
)

from Zlinkedin_prompts import log_ai_provider_config

from Zlinkedin_tasks import (
    run_task1_comment, run_task2_congratulate, run_task3_like, run_task4_post,
    run_task6_tpo_comment, run_task8_wrapper, run_task11_wrapper,
    run_comment_loop_wrapper, run_task_instagram, run_task32_connect,
    run_task34_placement_coordinator_comment, run_task38_hni_angel_comment,
    run_task40_colleges_list_comment, run_remote_staffing_loop_wrapper,
    run_task_sent_invites_comments, run_task43_vc_founders_comment,
    run_task44_connect_tpo, run_task45_pending_invite_comments,
    run_task46_group_connect_tpo, run_task47_message_connections,
    run_task48_instagram_colleges
)

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from LinkedIn_JobsAutomation.src.Zlinkedin_jobs_apply import run_task_jobs_apply

_any_actions_taken = False

def get_browser_for_task(browser_mode: str):
    """
    Ensure Firefox is running with Marionette enabled, find the window,
    bring it to front, connect Selenium, and verify the session.
    Returns (driver, browser_win) or (None, None).
    """
    # 1. Detect if Firefox is running
    ff_pids = []
    try:
        pid_result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process firefox -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
            capture_output=True, text=True, timeout=10
        )
        ff_pids = [p for p in pid_result.stdout.strip().split() if p]
    except Exception:
        pass

    marionette_ready = bool(detect_marionette_port())

    if ff_pids and not marionette_ready:
        logger.info("  ⏳ Firefox is running but Marionette port is not yet reachable. Waiting for startup...")
        for attempt in range(6):
            time.sleep(3)
            marionette_ready = bool(detect_marionette_port())
            if marionette_ready:
                logger.info("  ✅ Marionette connected!")
                break

    # If still not ready, or not running, launch it
    if not ff_pids or not marionette_ready:
        if ff_pids:
            logger.warning("  ⚠️  Firefox is running but Marionette is not reachable. Killing existing instances to relaunch...")
            try:
                subprocess.run(["taskkill", "/IM", "firefox.exe", "/F"], capture_output=True)
                time.sleep(2)
            except Exception as e:
                logger.error(f"  ❌ Failed to kill firefox: {e}")
        
        # Auto-launch Firefox with --marionette
        ff_exe = r"C:\Program Files\Mozilla Firefox\firefox.exe"
        if not os.path.exists(ff_exe):
            ff_exe = r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"
        
        if os.path.exists(ff_exe):
            logger.info(f"  🚀 Launching Firefox with --marionette...")
            url = "https://www.linkedin.com" if browser_mode == "linkedin" else "https://www.instagram.com"
            subprocess.Popen([ff_exe, "--marionette", url])
            logger.info("  ⏳ Waiting 12 seconds for Firefox to start...")
            time.sleep(12)
            marionette_ready = bool(detect_marionette_port())
            if not marionette_ready:
                logger.info("  ⏳ Marionette not yet detected — giving it more time...")
                time.sleep(8)
                marionette_ready = bool(detect_marionette_port())
        else:
            logger.error(f"  ❌ Firefox not found at '{ff_exe}'. Cannot auto-launch.")
            return None, None

    if not marionette_ready:
        logger.error("  ❌ Marionette port not reachable after launch.")
        return None, None

    # Find window
    browser_win, win_mode = find_suite_browser_window()
    if not browser_win:
        time.sleep(2)
        browser_win, win_mode = find_suite_browser_window()
        
    if not browser_win:
        logger.warning("  ⚠️ No Firefox window with 'LinkedIn' or 'Instagram' or 'firefox' in the title was found (proceeding in background mode).")

    # Bring to front
    if browser_win:
        bring_window_to_front(browser_win)

    # Attach Selenium
    actual_port = detect_marionette_port() or MARIONETTE_PORT
    logger.info(f"  🔌 Attaching Selenium to existing Firefox (Marionette port {actual_port})...")
    driver = connect_to_existing_firefox(actual_port)
    if not driver:
        logger.error("  ❌ Could not attach Selenium to the existing Firefox.")
        return None, None

    # Verify session
    if not verify_browser_session(driver, browser_mode):
        try:
            driver.quit()
        except Exception:
            pass
        return None, None

    return driver, browser_win






def run_isolated_task(_isolated_task_label_: str, run_flag: bool, browser_mode: str, task_fn, *args, **kwargs):
    """
    Runs a selected task in its own isolated browser session.
    Launches Firefox, connects Selenium, runs task_fn, and closes Firefox.
    Implements a fail-fast mechanism: if the browser connection/launch fails,
    or if a fatal driver error occurs, raises a RuntimeError to abort subsequent tasks.
    """
    global _COMPLETED_TASKS, _TOTAL_TASKS_TO_RUN, _any_actions_taken
    if not run_flag:
        return None

    import Zlinkedin_config
    # Sync local variables with config module namespace
    _COMPLETED_TASKS = Zlinkedin_config._COMPLETED_TASKS
    _TOTAL_TASKS_TO_RUN = Zlinkedin_config._TOTAL_TASKS_TO_RUN

    Zlinkedin_config.CURRENT_RUNNING_TASK_LABEL = _isolated_task_label_

    subtask_limit = get_task_subtask_limit(_isolated_task_label_)
    subtasks_before = _COMPLETED_TASKS

    # Print clean header
    logger.info("\n" + "=" * 60)
    logger.info(f"🚀 RUNNING: {_isolated_task_label_}")
    logger.info("=" * 60)
    log_current_progress()

    driver = None
    browser_win = None
    try:
        if browser_mode == "none":
            result = task_fn(*args, **kwargs)
            if result:
                is_empty_instagram = (isinstance(result, tuple) and len(result) == 2 and result == (0, 0))
                if not is_empty_instagram:
                    _any_actions_taken = True
            return result
        
        # 1. Get browser session
        driver, browser_win = get_browser_for_task(browser_mode)
        if not driver:
            msg = f"Fatal: Could not launch or connect Firefox for {_isolated_task_label_}."
            logger.error(f"❌ {msg}")
            raise RuntimeError(msg)

        # 2. Run the task function
        result = task_fn(driver, *args, **kwargs)
        if result:
            is_empty_instagram = (isinstance(result, tuple) and len(result) == 2 and result == (0, 0))
            if not is_empty_instagram:
                _any_actions_taken = True
        return result
    except Exception as e:
        logger.error(f"❌ Error in {_isolated_task_label_}: {e}")
        # Check if it's a fatal launch, driver, or session error
        is_launch_failure = (browser_mode != "none" and not driver)
        if is_launch_failure or (browser_mode != "none" and driver and is_fatal_driver_error(driver, e)):
            msg = f"Fatal: Browser connection/session failed or crashed during {_isolated_task_label_}."
            logger.error(f"❌ {msg}")
            raise RuntimeError(msg) from e
        if "instagram" in _isolated_task_label_.lower():
            return (0, 0)
        return f"Error: {str(e)[:100]}"
    finally:
        # 3. Clean up browser session
        if driver or browser_win:
            logger.info(f"🧹 Cleaning up and closing browser for {_isolated_task_label_}...")
            close_browser(driver, browser_win)
        
        # Sync from Zlinkedin_config since task_fn (in tasks.py) called increment_progress()
        import Zlinkedin_config
        _COMPLETED_TASKS = Zlinkedin_config._COMPLETED_TASKS
        _TOTAL_TASKS_TO_RUN = Zlinkedin_config._TOTAL_TASKS_TO_RUN

        completed_during_task = _COMPLETED_TASKS - subtasks_before
        shortfall = subtask_limit - completed_during_task
        if shortfall > 0:
            _COMPLETED_TASKS += shortfall
            Zlinkedin_config._COMPLETED_TASKS = _COMPLETED_TASKS
            
        log_current_progress(label=_isolated_task_label_)
        
        if "apply to jobs" in _isolated_task_label_.lower():
            # Jobs apply already announced the cycle close with the applied count.
            # Do not speak the generic "subtasks completed" line.
            speak_msg = None
        elif completed_during_task > 0:
            if _TOTAL_TASKS_TO_RUN > 0:
                percentage = int((_COMPLETED_TASKS / _TOTAL_TASKS_TO_RUN) * 100)
                speak_msg = f"{_COMPLETED_TASKS} out of {_TOTAL_TASKS_TO_RUN} subtasks completed. {percentage} percent complete."
            else:
                speak_msg = f"{_COMPLETED_TASKS} subtasks completed."
        else:
            if "comment" in _isolated_task_label_.lower():
                speak_msg = f"No posts found to comment for {_isolated_task_label_.replace('Task ', 'Task number ')}."
            elif "connection" in _isolated_task_label_.lower() or "connect" in _isolated_task_label_.lower():
                speak_msg = f"No profiles found to connect for {_isolated_task_label_.replace('Task ', 'Task number ')}."
            else:
                speak_msg = f"No actions taken for {_isolated_task_label_.replace('Task ', 'Task number ')}."
        
        if speak_msg:
            speak_text(speak_msg)
        
        # Settle delay
        human_delay(1.5, 3.0)


def pause_before_exit(seconds=30):
    """
    Give the user time to read the console before the window closes.
    Counts down visibly; also accepts Enter to close immediately.
    """
    import threading
    closed = threading.Event()

    def _wait_for_enter():
        try:
            input()
            closed.set()  # Only set closed if input was successful (Enter pressed)
        except Exception:
            pass

    t = threading.Thread(target=_wait_for_enter, daemon=True)
    t.start()

    print(f"\n  ⏳ Window closes in {seconds}s — press Enter to close now...")
    for i in range(seconds, 0, -1):
        if closed.is_set():
            break
        print(f"\r  ⏳ Closing in {i:2d}s (press Enter to close now)... ", end="", flush=True)
        time.sleep(1)
    print()
def run_log_diagnostics(log_path):
    import re
    if not log_path or not os.path.exists(log_path):
        return
        
    print("\n" + "=" * 60)
    print("🔍 RUN LOG DIAGNOSTICS & REMEDIES")
    print("=" * 60)
    
    errors = []
    warnings = []
    successes = []
    applications = []
    
    # Variables for job breakdown
    cards_evaluated = None
    jobs_on_page = None
    disposition_counts = None
    job_decision_lines = []
    page_screenshot = None
    skipped_jobs = None
    failed_jobs = None
    
    try:
        with open(log_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
            
        for line in lines:
            line_lower = line.lower()
            if " - error - " in line_lower or " - critical - " in line_lower or "traceback" in line_lower:
                errors.append(line.strip())
            elif " - warning - " in line_lower or " - warn - " in line_lower:
                warnings.append(line.strip())
                
            if any(x in line_lower for x in ["successfully submitted application #", "applied-easy", "applied-external"]) and not any(skip in line_lower for skip in ["screenshot", "debug", "failed", "successfully submitted applications:", "• successfully submitted applications"]):
                applications.append(line.strip())

            if any(x in line_lower for x in ["successfully submitted application #", "applied-easy", "applied-external", "posted", "verified", "sent", "✅"]) and not any(skip in line_lower for skip in ["screenshot", "debug", "failed", "successfully submitted applications:", "• successfully submitted applications", "✅ successfully submitted applications"]):
                successes.append(line.strip())
                
            # Extract job breakdown details
            if "jobs found on this page:" in line_lower:
                jobs_on_page = line.split(":")[-1].strip()
            elif "total cards evaluated in run:" in line_lower:
                cards_evaluated = line.split(":")[-1].strip()
            elif "disposition_counts:" in line_lower:
                # Parse: DISPOSITION_COUNTS: jobs_on_page=25 applied=0 already_in_db=7 ...
                disposition_counts = {}
                for token in line.split("DISPOSITION_COUNTS:", 1)[-1].strip().split():
                    if "=" in token:
                        k, v = token.split("=", 1)
                        try:
                            disposition_counts[k.strip()] = int(v.strip())
                        except ValueError:
                            disposition_counts[k.strip()] = v.strip()
            elif "job_decision:" in line_lower:
                # JOB_DECISION: #3|Software Eng…|Excluded keyword
                payload = line.split("JOB_DECISION:", 1)[-1].strip()
                parts = payload.split("|", 2)
                if len(parts) == 3:
                    job_decision_lines.append((parts[0].strip(), parts[1].strip(), parts[2].strip()))
            elif "page_screenshot:" in line_lower:
                page_screenshot = line.split("PAGE_SCREENSHOT:", 1)[-1].strip()
            elif "skipped jobs ('just apply'" in line_lower:
                skipped_jobs = line.split(":")[-1].strip()
            elif "failed applications (modal stuck" in line_lower:
                failed_jobs = line.split(":")[-1].strip()
                
        print(f"  • Total Warnings/Skips: {len(warnings)}")
        print(f"  • Total Errors: {len(errors)}")
        print(f"  • Total Successful Actions: {len(successes)}")
        print(f"  • Total Job Applications: {len(applications)}")
        if cards_evaluated is not None or disposition_counts is not None or jobs_on_page is not None:
            print("\n📊 JOB AUTOMATION BREAKDOWN:")
            page_total = None
            pagination_page = None
            if disposition_counts and "jobs_on_page" in disposition_counts:
                page_total = disposition_counts["jobs_on_page"]
                pagination_page = disposition_counts.get("pagination_page")
            elif jobs_on_page is not None:
                try:
                    page_total = int(jobs_on_page)
                except ValueError:
                    page_total = jobs_on_page
            if pagination_page is not None:
                print(f"  • LinkedIn Pagination Page: {pagination_page}")
            if page_total is not None:
                print(f"  • Jobs Found on This Page: {page_total}")
            if cards_evaluated is not None:
                print(f"  • Total Job Cards Evaluated (This Session): {cards_evaluated}")
            if page_screenshot:
                print(f"  • Page Screenshot: {page_screenshot}")
            
            # Fetch historical data and applied jobs
            try:
                import sqlite3
                from datetime import datetime, timedelta
                from Zlinkedin_config import JOBS_DB
                
                if os.path.exists(JOBS_DB):
                    conn = sqlite3.connect(JOBS_DB)
                    cursor = conn.cursor()
                    
                    # Total historical scanned
                    cursor.execute("SELECT COUNT(*) FROM job_applications")
                    total_scanned = cursor.fetchone()[0]
                    print(f"  • Total Jobs Scanned (Historical Database): {total_scanned}")
                    
                    session_start_time_utc = datetime.utcfromtimestamp(os.path.getctime(log_path)).strftime('%Y-%m-%d %H:%M:%S')

                    # Prefer explicit disposition counters from the apply script (sums to jobs on page).
                    if disposition_counts:
                        c_applied = disposition_counts.get("applied", 0)
                        c_already_applied = disposition_counts.get("already_in_db", 0)
                        c_dup_title = disposition_counts.get("duplicate_title", 0)
                        c_excluded = disposition_counts.get("excluded", 0)
                        c_promoted = disposition_counts.get("promoted", 0)
                        c_applied_badge = disposition_counts.get("already_applied_badge", 0)
                        c_ext_card = disposition_counts.get("external_card", 0)
                        c_ext_btn = disposition_counts.get("external_button", 0)
                        c_no_btn = disposition_counts.get("no_button", 0)
                        c_low_match = disposition_counts.get("low_match", 0)
                        c_failed = disposition_counts.get("failed", 0)
                        c_click_failed = disposition_counts.get("click_failed", 0)
                        c_not_evaluated = disposition_counts.get("not_evaluated", 0)
                        c_other = disposition_counts.get("other", 0)
                        c_total = disposition_counts.get("total", sum([
                            c_applied, c_already_applied, c_dup_title, c_excluded, c_promoted,
                            c_applied_badge, c_ext_card, c_ext_btn, c_no_btn, c_low_match,
                            c_failed, c_click_failed, c_not_evaluated, c_other
                        ]))
                    else:
                        # Legacy fallback: infer Already-in-DB from leftover DB writes.
                        cursor.execute("SELECT status, COUNT(*) FROM job_applications WHERE applied_at >= ? GROUP BY status", (session_start_time_utc,))
                        status_counts = dict(cursor.fetchall())
                        c_applied = status_counts.get('applied-easy', 0) + status_counts.get('applied-external', 0)
                        c_ext_card = status_counts.get('skipped-not-in-apply', 0)
                        c_ext_btn = status_counts.get('skipped-external', 0)
                        c_no_btn = status_counts.get('skipped-no-button', 0)
                        c_failed = status_counts.get('failed-easy', 0)
                        c_dup_title = status_counts.get('skipped-duplicate-title', 0)
                        c_excluded = c_promoted = c_applied_badge = c_low_match = 0
                        c_click_failed = c_not_evaluated = c_other = 0
                        total_recorded_this_run = sum(status_counts.values())
                        base = int(cards_evaluated) if cards_evaluated is not None else total_recorded_this_run
                        c_already_applied = max(0, base - total_recorded_this_run)
                        c_total = c_applied + c_already_applied + c_dup_title + c_ext_card + c_ext_btn + c_no_btn + c_failed
                    
                    print(f"\n  Detailed Session Disposition:")
                    print(f"    [✓] Successfully Applied       : {c_applied}")
                    print(f"    [⏭] Skipped (Already in DB)    : {c_already_applied}")
                    print(f"    [⏭] Skipped (Duplicate Title)  : {c_dup_title}")
                    print(f"    [⏭] Skipped (Excluded Keyword): {c_excluded}")
                    print(f"    [⏭] Skipped (Promoted)        : {c_promoted}")
                    print(f"    [⏭] Skipped (Applied Badge)   : {c_applied_badge}")
                    print(f"    [⏭] Skipped (External Card)    : {c_ext_card}")
                    print(f"    [⏭] Skipped (External Button)  : {c_ext_btn}")
                    print(f"    [⏭] Skipped (No Apply Button)  : {c_no_btn}")
                    print(f"    [⏭] Skipped (Low Match)       : {c_low_match}")
                    print(f"    [⏭] Skipped (Click Failed)    : {c_click_failed}")
                    print(f"    [⚠️] Failed (Form Error/Stuck) : {c_failed}")
                    print(f"    [•] Not Evaluated (Stopped)   : {c_not_evaluated}")
                    print(f"    [•] Other                     : {c_other}")
                    print(f"    [=] Disposition Total         : {c_total}" + (f" / {page_total} on page" if page_total is not None else ""))

                    if job_decision_lines:
                        pg = pagination_page if pagination_page is not None else "?"
                        print(f"\n  Per-Job Decisions (LinkedIn page {pg}):")
                        def _serial_key(item):
                            s = item[0].lstrip("#")
                            try:
                                return int(s)
                            except ValueError:
                                return 0
                        for serial, title, decision in sorted(job_decision_lines, key=_serial_key):
                            print(f"    {serial:<4} {title:<36} → {decision}")
                    
                    print("-" * 60)
                    
                    if applications:
                        print("\n✅ JOBS APPLIED IN THIS SESSION:")
                        cursor.execute('''
                            SELECT title, company FROM job_applications 
                            WHERE applied_at >= ? AND status IN ('applied-easy', 'applied-external')
                            ORDER BY applied_at ASC
                        ''', (session_start_time_utc,))
                        jobs = cursor.fetchall()
                        if jobs:
                            for idx, (title, comp) in enumerate(jobs, 1):
                                print(f"  {idx}. [{title}] at [{comp}]")
                        else:
                            print("  (No recent applications found in database)")
                    conn.close()
                else:
                    print(f"  • Skipped (Database not found)")
                    print("-" * 60)
                    if applications:
                        print("\n✅ JOBS APPLIED IN THIS SESSION:")
                        print(f"  (Database not found at {JOBS_DB})")
            except Exception as e:
                print(f"  • Error generating detailed breakdown: {e}")
                print("-" * 60)
                if applications:
                    print("\n✅ JOBS APPLIED IN THIS SESSION:")
                    print(f"  (Could not fetch job details: {e})")
        else:
            print("-" * 60)
        
        if errors:
            print("\n🚨 DETECTED ISSUES:")
            # De-duplicate error messages to keep output readable
            seen_errs = set()
            printed_errs = 0
            for err in errors:
                err_clean = re.sub(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} - [^-]+ - ', '', err)
                if err_clean not in seen_errs:
                    seen_errs.add(err_clean)
                    print(f"  ❌ {err}")
                    printed_errs += 1
                    if printed_errs >= 5:
                        break
                        
            print("\n💡 SUGGESTED REMEDIES:")
            err_text = "\n".join(errors).lower()
            remedies = []
            if "marionette" in err_text or "firefox" in err_text or "connection refused" in err_text or "failed to decode response" in err_text:
                remedies.append("👉 Firefox/Marionette Connection Error:\n   - Verify Firefox is open and not frozen.\n   - If frozen, close all Firefox processes manually and re-run.\n   - Ensure Firefox is started with '--marionette' option.")
            if "database" in err_text or "db" in err_text or "locked" in err_text:
                remedies.append("👉 Database Lock/Access Error:\n   - Check if you have the database open in a DB Browser or sqlite editor.\n   - Close any DB browsers or editor connections and re-run.")
            if "nvidia" in err_text or "nim" in err_text or "key" in err_text:
                remedies.append("👉 LLM API Key Error:\n   - Check your internet connection.\n   - Ensure your NVIDIA NIM API keys in 'E:\\Claudes\\nvidia_keys' are valid and active.")
            if "selector" in err_text or "element" in err_text or "could not locate" in err_text:
                remedies.append("👉 UI Selector Warning:\n   - LinkedIn may have updated their website layout.\n   - Contact your developer to update CSS class names and XPath selectors in tasks.py.")
            if not remedies:
                remedies.append("👉 General Error:\n   - Check the full logs at: " + log_path)
                
            for rem in remedies:
                print(rem)
                print()
        else:
            print("\n🎉 No errors detected in the execution logs! Everything ran cleanly.")
            
    except Exception as e:
        print(f"Failed to analyze log file: {e}")
        
    print("=" * 60 + "\n")


def main():
    import sys
    REPOST_WITH_THOUGHTS = "--repost-with-thoughts" in sys.argv
    suite_start_time_utc = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    logger.info("=" * 60)
    logger.info("🚀 LinkedIn Suite Starting  (Z-edition)")
    if REPOST_WITH_THOUGHTS:
        logger.info("  🔔 Repost with thoughts flag is ENABLED for Option 43")
    logger.info(f"   Log: {SUITE_LOG}")
    log_ai_provider_config()
    logger.info("=" * 60)

    # -- Pre-flight: Marionette check BEFORE showing the menu ----------------
    print("\n" + "=" * 50)
    print("  🔌 PRE-FLIGHT: Checking Firefox + Marionette...")
    print("=" * 50)

    ff_pids = []
    try:
        pid_result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process firefox -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
            capture_output=True, text=True, timeout=10
        )
        ff_pids = [p for p in pid_result.stdout.strip().split() if p]
    except Exception:
        pass

    marionette_ready = bool(detect_marionette_port())

    # If Firefox is running but Marionette is not ready, it might still be starting up.
    # Retry a few times before assuming there is a conflict.
    if ff_pids and not marionette_ready:
        print("  ⏳ Firefox is running but Marionette port is not yet reachable. Waiting for startup...")
        for attempt in range(6): # Retry for up to 18 seconds (6 * 3s)
            time.sleep(3)
            marionette_ready = bool(detect_marionette_port())
            if marionette_ready:
                print("  ✅ Marionette connected!")
                break

    if ff_pids and not marionette_ready:
        print()
        print("  ⚠️  Firefox IS running but Marionette is NOT reachable.")
        print("  This happens when Firefox was already open before you ran")
        print("  the --marionette command — the flag gets ignored.")
        print()
        print("  ✅ TO FIX:")
        print("     1. Close ALL Firefox windows right now")
        print("     2. Press Enter here — the script will launch Firefox")
        print("        with --marionette automatically for you")
        print("     3. Log in to LinkedIn in the new window")
        print("     4. Come back and press Enter again to continue")
        print()
        input("  Press Enter when ALL Firefox windows are closed... ")

        # Auto-launch Firefox with --marionette
        ff_exe = r"C:\Program Files\Mozilla Firefox\firefox.exe"
        if not os.path.exists(ff_exe):
            ff_exe = r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"
        if os.path.exists(ff_exe):
            print(f"\n  🚀 Launching Firefox with --marionette...")
            subprocess.Popen([ff_exe, "--marionette", "https://www.linkedin.com"])
            print("  ⏳ Waiting 10 seconds for Firefox to start...")
            time.sleep(10)
            marionette_ready = bool(detect_marionette_port())
            if marionette_ready:
                print("  ✅ Marionette detected! Log in to LinkedIn then press Enter.")
            else:
                print("  ⏳ Marionette not yet detected — giving it more time...")
                time.sleep(8)
                marionette_ready = bool(detect_marionette_port())
            print()
            input("  Press Enter once you are logged into LinkedIn... ")
        else:
            print(f"  ❌ Firefox not found at expected path. Please launch it manually with --marionette.")
            print(f'     "{ff_exe}" --marionette')
            input("  Press Enter once Firefox is open and you are logged into LinkedIn... ")

    elif not ff_pids:
        print()
        print("  ℹ️  Firefox is not running.")
        ff_exe = r"C:\Program Files\Mozilla Firefox\firefox.exe"
        if not os.path.exists(ff_exe):
            ff_exe = r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"
        if os.path.exists(ff_exe):
            print("  🚀 Launching Firefox with --marionette...")
            subprocess.Popen([ff_exe, "--marionette", "https://www.linkedin.com"])
            print("  ⏳ Waiting 12 seconds for Firefox to start...")
            time.sleep(12)
            print()
        input("  Press Enter once Firefox is open and you are logged into LinkedIn... ")
    else:
        print("  ✅ Firefox is running and Marionette is reachable. Good to go!")

    # -- Task selection menu (ask FIRST, before any Selenium work) ------------
    auto_task = None
    if "--auto-task" in sys.argv:
        try:
            idx = sys.argv.index("--auto-task")
            auto_task = sys.argv[idx + 1]
        except:
            pass
    if auto_task and auto_task in [str(x) for x in range(1, 50)] + ["99"]:
        choice = auto_task
        print(f"  Auto-selected choice: {choice}")
    else:
        def ask(prompt, valid):
            while True:
                try:
                    c = input(prompt).strip()
                except (EOFError, KeyboardInterrupt):
                    return "q"
                if c in valid: return c
                print(f"  Invalid — please enter one of: {', '.join(valid)}")


        if "--menu-vc" in sys.argv:
            while True:
                print("\n    >> INVESTORS & VC")
                print("    1  AI Comment on Fund Raising         (Task 8)")
                print("    2  Seed Funding                       (Task 11)")
                print("    3  Angel/Founder Networks             (Task 23)")
                print("    4  Top VC Firms                       (Task 29)")
                print("    5  Indian Founders (US)               (Task 31)")
                print("    6  VC Founders                        (Task 43)")
                print("    q  Quit")
                m3 = ask("    Choose [1-6, q]: ", ["1", "2", "3", "4", "5", "6", "q"])
                if m3 == "q":
                    choice = "q"
                    break
                choice = {"1":"8", "2":"11", "3":"23", "4":"29", "5":"31", "6":"43"}[m3]
                break
        else:
            choice = "99"
        
        while choice == "99":
            print("\n" + "="*70)
            print("  MAIN MENU (Max 6 options per menu)")
            print("-" * 70)
            print("  1  Posts, Feed & Instagram")
            print("  2  AI Commenting by Sector")
            print("  3  Placements & Networking")
            print("  4  Jobs, Invites & Profiles")
            print("  5  Multi-task Combos")
            print("  q  Quit")
            m1 = ask("  Choose [1-5, q]: ", ["1", "2", "3", "4", "5", "q"])
            if m1 == "q": 
                choice = "99"
                break
            
            if m1 == "1":
                while True:
                    print("\n  >> POSTS, FEED & INSTAGRAM")
                    print("  1  Post Creation")
                    print("  2  Feed Engagement")
                    print("  3  Instagram Automation")
                    print("  b  Back")
                    m2 = ask("  Choose [1-3, b]: ", ["1", "2", "3", "b"])
                    if m2 == "b": break
                    if m2 == "1":
                        print("\n    >> POST CREATION")
                        print("    1  Post (General AI)                  (Task 4)")
                        print("    2  Post (Startups in India)           (Task 12)")
                        print("    3  Post (EdTech Startups)             (Task 13)")
                        print("    4  Send Daily Legal Post Email        (Task 36)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-4, b]: ", ["1", "2", "3", "4", "b"])
                        if m3 == "b": continue
                        choice = {"1":"4", "2":"12", "3":"13", "4":"36"}[m3]
                        break
                    elif m2 == "2":
                        print("\n    >> FEED ENGAGEMENT")
                        print("    1  Congratulate (Feed)                (Task 2)")
                        print("    2  Likes (Feed)                       (Task 3)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-2, b]: ", ["1", "2", "b"])
                        if m3 == "b": continue
                        choice = {"1":"2", "2":"3"}[m3]
                        break
                    elif m2 == "3":
                        print("\n    >> INSTAGRAM AUTOMATION")
                        print("    1  Instagram Like & Comment           (Task 7)")
                        print("    2  Instagram Colleges Follow & Like   (Task 48)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-2, b]: ", ["1", "2", "b"])
                        if m3 == "b": continue
                        choice = {"1":"7", "2":"48"}[m3]
                        break
                if choice != "99": break

            elif m1 == "2":
                while True:
                    print("\n  >> AI COMMENTING BY SECTOR")
                    print("  1  Tech, SaaS & HR")
                    print("  2  Startups & Eco (Part 1)")
                    print("  3  Startups & Eco (Part 2)")
                    print("  4  Investors & VC")
                    print("  b  Back")
                    m2 = ask("  Choose [1-4, b]: ", ["1", "2", "3", "4", "b"])
                    if m2 == "b": break
                    
                    if m2 == "1":
                        print("\n    >> TECH, SAAS & HR")
                        print("    1  General Advocate                   (Task 1)")
                        print("    2  EdTech                             (Task 14)")
                        print("    3  HR/Recruiting                      (Task 15)")
                        print("    4  Product/SaaS                       (Task 16)")
                        print("    5  AI/Tech                            (Task 17)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-5, b]: ", ["1", "2", "3", "4", "5", "b"])
                        if m3 == "b": continue
                        choice = {"1":"1", "2":"14", "3":"15", "4":"16", "5":"17"}[m3]
                        break
                    elif m2 == "2":
                        print("\n    >> STARTUPS & ECO (PART 1)")
                        print("    1  Marketing/Branding                 (Task 18)")
                        print("    2  Indian Startups                    (Task 19)")
                        print("    3  Venture Debt                       (Task 20)")
                        print("    4  Remote/Staffing/PM                 (Task 21)")
                        print("    5  India Startup Eco                  (Task 22)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-5, b]: ", ["1", "2", "3", "4", "5", "b"])
                        if m3 == "b": continue
                        choice = {"1":"18", "2":"19", "3":"20", "4":"21", "5":"22"}[m3]
                        break
                    elif m2 == "3":
                        print("\n    >> STARTUPS & ECO (PART 2)")
                        print("    1  UAE/Gulf Startups                  (Task 24)")
                        print("    2  Exit Founders                      (Task 25)")
                        print("    3  USA Startup Media                  (Task 27)")
                        print("    4  USA Accelerators                   (Task 28)")
                        print("    5  Founder Communities                (Task 30)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-5, b]: ", ["1", "2", "3", "4", "5", "b"])
                        if m3 == "b": continue
                        choice = {"1":"24", "2":"25", "3":"27", "4":"28", "5":"30"}[m3]
                        break
                    elif m2 == "4":
                        print("\n    >> INVESTORS & VC")
                        print("    1  AI Comment on Fund Raising         (Task 8)")
                        print("    2  Seed Funding                       (Task 11)")
                        print("    3  Angel/Founder Networks             (Task 23)")
                        print("    4  Top VC Firms                       (Task 29)")
                        print("    5  Indian Founders (US)               (Task 31)")
                        print("    6  VC Founders                        (Task 43)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-6, b]: ", ["1", "2", "3", "4", "5", "6", "b"])
                        if m3 == "b": continue
                        choice = {"1":"8", "2":"11", "3":"23", "4":"29", "5":"31", "6":"43"}[m3]
                        break
                if choice != "99": break

            elif m1 == "3":
                while True:
                    print("\n  >> PLACEMENTS & NETWORKING")
                    print("  1  TPO Comments")
                    print("  2  Networking & Connections")
                    print("  3  College Target Comments")
                    print("  b  Back")
                    m2 = ask("  Choose [1-3, b]: ", ["1", "2", "3", "b"])
                    if m2 == "b": break
                    if m2 == "1":
                        print("\n    >> TPO COMMENTS")
                        print("    1  TPO Comment                        (Task 6)")
                        print("    2  Placement Coords Comment           (Task 34)")
                        print("    3  Placement Combined Combo           (Task 41)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-3, b]: ", ["1", "2", "3", "b"])
                        if m3 == "b": continue
                        choice = {"1":"6", "2":"34", "3":"41"}[m3]
                        break
                    elif m2 == "2":
                        print("\n    >> NETWORKING & CONNECTIONS")
                        print("    1  Propose Connection (Coords)        (Task 32)")
                        print("    2  Connect TPO (Colleges & Insts)     (Task 44)")
                        print("    3  Connect TPO (Group members)        (Task 46)")
                        print("    4  Message Connections (CSV)          (Task 47)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-4, b]: ", ["1", "2", "3", "4", "b"])
                        if m3 == "b": continue
                        choice = {"1":"32", "2":"44", "3":"46", "4":"47"}[m3]
                        break
                    elif m2 == "3":
                        print("\n    >> COLLEGE TARGET COMMENTS")
                        print("    1  JK Business School                 (Task 37)")
                        print("    2  Colleges List (DB)                 (Task 40)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-2, b]: ", ["1", "2", "b"])
                        if m3 == "b": continue
                        choice = {"1":"37", "2":"40"}[m3]
                        break
                if choice != "99": break

            elif m1 == "4":
                while True:
                    print("\n  >> JOBS, INVITES & PROFILES")
                    print("  1  Specific Profiles & Legal")
                    print("  2  Invites Follow-ups")
                    print("  3  Jobs Automation")
                    print("  b  Back")
                    m2 = ask("  Choose [1-3, b]: ", ["1", "2", "3", "b"])
                    if m2 == "b": break
                    if m2 == "1":
                        print("\n    >> SPECIFIC PROFILES & LEGAL")
                        print("    1  Legal Posts                        (Task 33)")
                        print("    2  Suneel Agarwal                     (Task 35)")
                        print("    3  HNI - Angel Investors              (Task 38)")
                        print("    4  Aled Davies Profile                (Task 39)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-4, b]: ", ["1", "2", "3", "4", "b"])
                        if m3 == "b": continue
                        choice = {"1":"33", "2":"35", "3":"38", "4":"39"}[m3]
                        break
                    elif m2 == "2":
                        print("\n    >> INVITES FOLLOW-UPS")
                        print("    1  Sent Invite Followup Comments      (Task 42)")
                        print("    2  Comment on Pending Sent Invites    (Task 45)")
                        print("    b  Back")
                        m3 = ask("    Choose [1-2, b]: ", ["1", "2", "b"])
                        if m3 == "b": continue
                        choice = {"1":"42", "2":"45"}[m3]
                        break
                    elif m2 == "3":
                        print("\n    >> JOBS AUTOMATION")
                        print("    1  Apply to Jobs (Jobs Page)          (Task 49)")
                        print("    b  Back")
                        m3 = ask("    Choose [1, b]: ", ["1", "b"])
                        if m3 == "b": continue
                        choice = {"1":"49"}[m3]
                        break
                if choice != "99": break

            elif m1 == "5":
                print("\n  >> MULTI-TASK COMBOS")
                print("  1  Everything                           (Task 5)")
                print("  2  Everything except Likes/Insta        (Task 26)")
                print("  3  All Comments, Insta & Invites        (Task 9)")
                print("  4  Comments on Startup/Funding          (Task 10)")
                print("  b  Back")
                m2 = ask("  Choose [1-4, b]: ", ["1", "2", "3", "4", "b"])
                if m2 == "b": continue
                choice = {"1":"5", "2":"26", "3":"9", "4":"10"}[m2]
                break

    if choice == "99":
        logger.info("👋 User chose to quit.")
        import sys
        sys.exit(0)

    run_t1  = choice in ("1","5","9","26")
    run_t1b = choice in ("5","6","9","26","41")
    run_t1c = choice in ("5","8","9","10","26")
    run_t1d = choice in ("5","9","10","11","26")
    run_t1e = choice in ("5","9","14","26")
    run_t1f = choice in ("5","9","15","26")
    run_t1g = choice in ("5","9","16","26")
    run_t1h = choice in ("5","9","17","26")
    run_t1i = choice in ("5","9","18","26")
    run_t1j = choice in ("5","9","10","19","26")
    run_t1k = choice in ("5","9","10","20","26")
    run_t1l = choice in ("5","9","21","26")
    run_t1m = choice in ("5","9","10","22","26")
    run_t1n = choice in ("5","9","10","23","26")
    run_t1o = choice in ("5","9","10","24","26")
    run_t1p = choice in ("5","9","10","25","26")
    run_t1q = choice in ("5","9","10","27","26")
    run_t1r = choice in ("5","9","10","28","26")
    run_t1s = choice in ("5","9","10","29","26")
    run_t1t = choice in ("5","9","10","30","26")
    run_t1u = choice in ("5","9","10","31","26")
    run_t1v = choice in ("5","9","33","26")
    run_t1w = choice in ("5","9","34","26","41")
    run_t1x = choice in ("5","9","35","26")
    run_t1y = choice in ("5","9","37","26")
    run_t1z = choice in ("5","9","38","26")
    run_t39 = choice in ("5","9","39","26")
    run_t40 = choice in ("5","9","40","26","41")
    run_t42 = choice in ("42", "41")
    run_t43 = choice in ("43", "5", "9", "26")
    run_t2  = choice in ("2","5","9","26")
    run_t3  = choice in ("3","5")
    run_t4  = choice in ("4","5","26")
    run_t4_india  = choice in ("12","26")
    run_t4_edtech = choice in ("13","26")
    run_t7  = choice in ("5","7","9")
    run_t32 = choice in ("32", "9", "41")
    run_t36 = choice in ("36",)
    run_t44 = choice in ("44", "5", "9", "41")
    run_t45 = choice in ("45", "5", "9", "26", "41")
    run_t46 = choice in ("46", "5", "9", "41")
    run_t47 = choice in ("47",)
    run_t48 = choice in ("48", "9")
    run_t49 = choice in ("49",)

    global _TOTAL_TASKS_TO_RUN, _COMPLETED_TASKS
    _TOTAL_TASKS_TO_RUN = 0
    if run_t1: _TOTAL_TASKS_TO_RUN += 8
    if run_t1b: _TOTAL_TASKS_TO_RUN += 8
    if run_t1c: _TOTAL_TASKS_TO_RUN += 8
    if run_t1d: _TOTAL_TASKS_TO_RUN += 4
    if run_t2: _TOTAL_TASKS_TO_RUN += 2
    if run_t3: _TOTAL_TASKS_TO_RUN += 2
    if run_t4: _TOTAL_TASKS_TO_RUN += 1
    if run_t4_india: _TOTAL_TASKS_TO_RUN += 1
    if run_t4_edtech: _TOTAL_TASKS_TO_RUN += 1
    if run_t1e: _TOTAL_TASKS_TO_RUN += 1
    if run_t1f: _TOTAL_TASKS_TO_RUN += 1
    if run_t1g: _TOTAL_TASKS_TO_RUN += 1
    if run_t1h: _TOTAL_TASKS_TO_RUN += 1
    if run_t1i: _TOTAL_TASKS_TO_RUN += 1
    if run_t1j: _TOTAL_TASKS_TO_RUN += 1
    if run_t1k: _TOTAL_TASKS_TO_RUN += 1
    if run_t1l: _TOTAL_TASKS_TO_RUN += 6
    if run_t1m: _TOTAL_TASKS_TO_RUN += 2
    if run_t1n: _TOTAL_TASKS_TO_RUN += 2
    if run_t1o: _TOTAL_TASKS_TO_RUN += 2
    if run_t1p: _TOTAL_TASKS_TO_RUN += 2
    if run_t1q: _TOTAL_TASKS_TO_RUN += 2
    if run_t1r: _TOTAL_TASKS_TO_RUN += 2
    if run_t1s: _TOTAL_TASKS_TO_RUN += 2
    if run_t1t: _TOTAL_TASKS_TO_RUN += 2
    if run_t1u: _TOTAL_TASKS_TO_RUN += 2
    if run_t1v: _TOTAL_TASKS_TO_RUN += 2
    if run_t1w: _TOTAL_TASKS_TO_RUN += 2
    if run_t1x: _TOTAL_TASKS_TO_RUN += 1
    if run_t1y: _TOTAL_TASKS_TO_RUN += 1
    if run_t1z: _TOTAL_TASKS_TO_RUN += 2
    if run_t39: _TOTAL_TASKS_TO_RUN += 1
    if run_t40: _TOTAL_TASKS_TO_RUN += 2
    if run_t42: _TOTAL_TASKS_TO_RUN += 2
    if run_t43: _TOTAL_TASKS_TO_RUN += 2
    if run_t7: _TOTAL_TASKS_TO_RUN += 10
    if run_t32: _TOTAL_TASKS_TO_RUN += 8
    if run_t36: _TOTAL_TASKS_TO_RUN += 1
    if run_t44: _TOTAL_TASKS_TO_RUN += 4
    if run_t45: _TOTAL_TASKS_TO_RUN += 2
    if run_t46: _TOTAL_TASKS_TO_RUN += 5
    if run_t47: _TOTAL_TASKS_TO_RUN += 10
    if run_t48: _TOTAL_TASKS_TO_RUN += 5
    if run_t49: _TOTAL_TASKS_TO_RUN += 2
    _COMPLETED_TASKS = 0

    import Zlinkedin_config
    Zlinkedin_config._TOTAL_TASKS_TO_RUN = _TOTAL_TASKS_TO_RUN
    Zlinkedin_config._COMPLETED_TASKS = _COMPLETED_TASKS

    logger.info(
        f"  Tasks selected: Comment={run_t1} TPO-Comment={run_t1b} "
        f"Fundraising-Comment={run_t1c} Seed-Funding-Comment={run_t1d} EdTech-Comment={run_t1e} "
        f"HR-Comment={run_t1f} Product-Comment={run_t1g} Tech-AI-Comment={run_t1h} "
        f"Marketing-Comment={run_t1i} Startup-India-Comment={run_t1j} Venture-Debt-Comment={run_t1k} "
        f"Remote-Staffing-Comment={run_t1l} India-Startup-Ecosystem-Comment={run_t1m} "
        f"Angel-Founder-Networks-Comment={run_t1n} UAE-Gulf-Startup-Comment={run_t1o} "
        f"Exit-Founders-Comment={run_t1p} USA-Startup-Media-Comment={run_t1q} "
        f"USA-Accelerators-Comment={run_t1r} Top-VC-Firms-Comment={run_t1s} "
        f"Founder-Communities-Comment={run_t1t} Indian-Founders-US-Comment={run_t1u} Legal-Comment={run_t1v} Placement-Coordinator-Comment={run_t1w} "
        f"Suneel-Comment={run_t1x} JK-Business-School-Comment={run_t1y} HNI-Angel-Comment={run_t1z} Aled-Davies-Comment={run_t39} Colleges-Comment={run_t40} Congratulate={run_t2} Likes={run_t3} Post={run_t4} Post-India={run_t4_india} Post-EdTech={run_t4_edtech} Instagram={run_t7} "
        f"Legal-Email={run_t36} Connect-TPO-NoNote={run_t44} Comment-Accepted-Invites={run_t45} Connect-TPO-Group={run_t46} Message-CSV={run_t47} Instagram-Colleges={run_t48} Jobs-Apply={run_t49}"
    )


    comments_conn = congrats_conn = likes_conn = connections_conn = colleges_conn = None
    try:
        # -- Initialize all databases ---------------------------------------------
        comments_conn = init_comments_db()
        congrats_conn = init_congrats_db()
        likes_conn    = init_likes_db()
        connections_conn = init_connections_db()
        colleges_conn = init_colleges_db()

        # -- Check weekly comment limit across all options ------------------------
        from Zlinkedin_db import check_weekly_comment_limit
        is_allowed, total_comments, weekly_limit = check_weekly_comment_limit()
        if not is_allowed:
            logger.warning(f"  ⚠️ Weekly comment limit has been reached ({total_comments}/{weekly_limit}). Skipping all comment tasks!")
            run_t1  = run_t1b = run_t1c = run_t1d = run_t1e = run_t1f = run_t1g = False
            run_t1h = run_t1i = run_t1j = run_t1k = run_t1l = run_t1m = run_t1n = False
            run_t1o = run_t1p = run_t1q = run_t1r = run_t1s = run_t1t = run_t1u = False
            run_t1v = run_t1w = run_t1x = run_t1y = run_t1z = False
            run_t39 = run_t40 = run_t42 = run_t43 = run_t45 = False

        results = {}

        try:
            # -- Task 1: AI Comment (Advocate) ------------------------------------
            results['comment'] = run_isolated_task(
                "Task 1: AI Comment (Advocate)", run_t1, "linkedin",
                run_task1_comment, comments_conn, comment_mode="advocate"
            )

            # -- Task 6: TPO Comment ---------------------------------------------
            results['tpo_comment'] = run_isolated_task(
                "Task 6: AI Comment (TPO)", run_t1b, "linkedin",
                run_task6_tpo_comment, comments_conn,
                max_comments=get_task_subtask_limit("Task 6: AI Comment (TPO)")
            )

            # -- Task 8: Fundraising Comment (funding required) --------------------
            results['fundraising_comment'] = run_isolated_task(
                "Task 8: AI Comment (Fundraise)", run_t1c, "linkedin",
                run_task8_wrapper, comments_conn
            )

            # -- Task 11: Seed Funding Comment --------------------------------------
            results['seed_funding_comment'] = run_isolated_task(
                "Task 11: AI Comment (Seed)", run_t1d, "linkedin",
                run_task11_wrapper, comments_conn
            )

            # -- Task 2: Congratulate ---------------------------------------------
            results['congratulate'] = run_isolated_task(
                "Task 2: Congratulate", run_t2, "linkedin",
                run_task2_congratulate, congrats_conn
            )

            # -- Task 3: Like -----------------------------------------------------
            results['likes'] = run_isolated_task(
                "Task 3: Likes", run_t3, "linkedin",
                run_task3_like, likes_conn
            )

            # -- Task 4: Post -----------------------------------------------------
            results['post'] = run_isolated_task(
                "Task 4: Post (AI)", run_t4, "linkedin",
                run_task4_post, post_type="ai"
            )

            # -- Task 12: Post about Startups in India -----------------------------
            results['post_india'] = run_isolated_task(
                "Task 12: Post (India Startups)", run_t4_india, "linkedin",
                run_task4_post, post_type="india"
            )

            # -- Task 13: Post about EdTech Startups -------------------------------
            results['post_edtech'] = run_isolated_task(
                "Task 13: Post (EdTech Startups)", run_t4_edtech, "linkedin",
                run_task4_post, post_type="edtech"
            )

            # -- Task 14: EdTech Comment --------------------------------------------
            results['edtech_comment'] = run_isolated_task(
                "Task 14: AI Comment (EdTech)", run_t1e, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_edtech_comment_search_url,
                "🎓 TASK 14: AI Comment on EdTech Posts", "edtech",
                max_success=get_task_subtask_limit("Task 14: AI Comment (EdTech)")
            )

            # -- Task 15: HR/Recruiting Comment -------------------------------------
            results['hr_comment'] = run_isolated_task(
                "Task 15: AI Comment (HR)", run_t1f, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_hr_comment_search_url,
                "👥 TASK 15: AI Comment on HR/Recruiting Posts", "hr",
                max_success=get_task_subtask_limit("Task 15: AI Comment (HR)")
            )

            # -- Task 16: Product/SaaS Comment --------------------------------------
            results['product_comment'] = run_isolated_task(
                "Task 16: AI Comment (Product/SaaS)", run_t1g, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_product_comment_search_url,
                "📦 TASK 16: AI Comment on Product/SaaS Posts", "product",
                max_success=get_task_subtask_limit("Task 16: AI Comment (Product/SaaS)")
            )

            # -- Task 17: AI/Tech Comment -------------------------------------------
            results['tech_ai_comment'] = run_isolated_task(
                "Task 17: AI Comment (AI/Tech)", run_t1h, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_tech_ai_comment_search_url,
                "💻 TASK 17: AI Comment on AI/Tech Posts", "tech_ai",
                max_success=get_task_subtask_limit("Task 17: AI Comment (AI/Tech)")
            )

            # -- Task 18: Marketing/Branding Comment --------------------------------
            results['marketing_comment'] = run_isolated_task(
                "Task 18: AI Comment (Marketing)", run_t1i, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_marketing_comment_search_url,
                "📢 TASK 18: AI Comment on Marketing/Branding Posts", "marketing",
                max_success=get_task_subtask_limit("Task 18: AI Comment (Marketing)")
            )

            # -- Task 19: Indian Startup Comment ------------------------------------
            results['startup_india_comment'] = run_isolated_task(
                "Task 19: AI Comment (Indian Startup)", run_t1j, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_startup_india_comment_search_url,
                "🇮🇳 TASK 19: AI Comment on Indian Startup Posts", "startup_india",
                max_success=get_task_subtask_limit("Task 19: AI Comment (Indian Startup)")
            )

            # -- Task 20: Venture Debt Comment --------------------------------------
            results['venture_debt_comment'] = run_isolated_task(
                "Task 20: AI Comment (Venture Debt)", run_t1k, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_venture_debt_comment_search_url,
                "🪙 TASK 20: AI Comment on Venture Debt Posts", "venture_debt",
                max_success=get_task_subtask_limit("Task 20: AI Comment (Venture Debt)")
            )

            # -- Task 21: Remote Job / Staffing / Outsourcing / PM Comment ----------
            results['remote_staffing_comment'] = run_isolated_task(
                "Task 21: AI Comment (Remote/Staffing/PM)", run_t1l, "linkedin",
                run_remote_staffing_loop_wrapper, comments_conn,
                "💼 TASK 21: AI Comment on Remote/Staffing/PM Posts", "remote_staffing"
            )

            # -- Task 22: India Startup Ecosystem Comment --------------------------
            results['india_startup_ecosystem_comment'] = run_isolated_task(
                "Task 22: AI Comment (India Startup Ecosystem)", run_t1m, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_india_startup_ecosystem_url,
                "🇮🇳 TASK 22: AI Comment on India Startup Ecosystem", "india_startup_ecosystem",
                max_success=get_task_subtask_limit("Task 22: AI Comment (India Startup Ecosystem)")
            )

            # -- Task 23: Angel Investor & Founder Networks Comment -----------------
            results['angel_founder_networks_comment'] = run_isolated_task(
                "Task 23: AI Comment (Angel/Founder Networks)", run_t1n, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_angel_founder_networks_url,
                "👼 TASK 23: AI Comment on Angel & Founder Networks", "angel_founder_networks",
                max_success=get_task_subtask_limit("Task 23: AI Comment (Angel/Founder Networks)")
            )

            # -- Task 24: UAE / Gulf Startup Ecosystem Comment ---------------------
            results['uae_gulf_startup_comment'] = run_isolated_task(
                "Task 24: AI Comment (UAE/Gulf Startup)", run_t1o, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_uae_gulf_startup_url,
                "🇦🇪 TASK 24: AI Comment on UAE & Gulf Startup Ecosystem", "uae_gulf_startup",
                max_success=get_task_subtask_limit("Task 24: AI Comment (UAE/Gulf Startup)")
            )

            # -- Task 25: Finding Exit Founders Comment ----------------------------
            results['exit_founders_comment'] = run_isolated_task(
                "Task 25: AI Comment (Exit Founders)", run_t1p, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_exit_founders_url,
                "🚪 TASK 25: AI Comment on Exit Founders", "exit_founders",
                max_success=get_task_subtask_limit("Task 25: AI Comment (Exit Founders)")
            )

            # -- Task 27: USA Startup Media Comment --------------------------------
            results['usa_startup_media_comment'] = run_isolated_task(
                "Task 27: AI Comment (USA Startup Media)", run_t1q, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_usa_startup_media_url,
                "📰 TASK 27: AI Comment on USA Startup Media", "usa_startup_media",
                max_success=get_task_subtask_limit("Task 27: AI Comment (USA Startup Media)")
            )

            # -- Task 28: USA Accelerators Comment ---------------------------------
            results['usa_accelerators_comment'] = run_isolated_task(
                "Task 28: AI Comment (USA Accelerators)", run_t1r, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_usa_accelerators_url,
                "🚀 TASK 28: AI Comment on USA Accelerators", "usa_accelerators",
                max_success=get_task_subtask_limit("Task 28: AI Comment (USA Accelerators)")
            )

            # -- Task 29: Top VC Firms Comment -------------------------------------
            results['top_vc_firms_comment'] = run_isolated_task(
                "Task 29: AI Comment (Top VC Firms)", run_t1s, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_top_vc_firms_url,
                "💰 TASK 29: AI Comment on Top VC Firms", "top_vc_firms",
                max_success=get_task_subtask_limit("Task 29: AI Comment (Top VC Firms)")
            )

            # -- Task 30: Founder Communities Comment ------------------------------
            results['founder_communities_comment'] = run_isolated_task(
                "Task 30: AI Comment (Founder Communities)", run_t1t, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_founder_communities_url,
                "👥 TASK 30: AI Comment on Founder Communities", "founder_communities",
                max_success=get_task_subtask_limit("Task 30: AI Comment (Founder Communities)")
            )

            # -- Task 31: Indian Founders in the US Comment ------------------------
            results['indian_founders_us_comment'] = run_isolated_task(
                "Task 31: AI Comment (Indian Founders in US)", run_t1u, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_indian_founders_us_url,
                "🇺🇸 TASK 31: AI Comment on Indian Founders in the US", "indian_founders_us",
                max_success=get_task_subtask_limit("Task 31: AI Comment (Indian Founders in US)")
            )

            # -- Task 33: AI Comment (Legal Posts) ---------------------------------
            results['legal_comment'] = run_isolated_task(
                "Task 33: AI Comment (Legal)", run_t1v, "linkedin",
                run_comment_loop_wrapper, comments_conn, get_legal_comment_search_url,
                "⚖️ TASK 33: AI Comment on Legal Posts", "legal",
                max_success=get_task_subtask_limit("Task 33: AI Comment (Legal)")
            )

            # -- Task 34: Placement Coordinator Comment ----------------------------
            results['placement_coordinator_comment'] = run_isolated_task(
                "Task 34: AI Comment (Placement Coordinators)", run_t1w, "linkedin",
                run_task34_placement_coordinator_comment, comments_conn,
                max_comments=get_task_subtask_limit("Task 34: AI Comment (Placement Coordinators)")
            )

            # -- Task 35: AI Comment (Suneel Agarwal Profile) ----------------------------
            run_t1x_final = run_t1x
            if run_t1x:
                today_str = datetime.now().strftime("%Y-%m-%d")
                try:
                    cursor = comments_conn.cursor()
                    cursor.execute(
                        "SELECT id FROM ai_commented_posts WHERE comment_mode = 'suneel_agarwal' AND date(commented_at) = ?",
                        (today_str,)
                    )
                    if cursor.fetchone():
                        logger.info("⏭️ Task 35: Already commented on a post from Suneel Agarwal's profile today. Skipping.")
                        results['suneel_comment'] = True
                        run_t1x_final = False
                except Exception as e:
                    logger.warning(f"Error checking daily comment cap for Suneel Agarwal: {e}")

            if run_t1x_final:
                results['suneel_comment'] = run_isolated_task(
                    "Task 35: AI Comment (Suneel Agarwal Profile)", run_t1x_final, "linkedin",
                    run_task1_comment, comments_conn,
                    search_url_override="https://www.linkedin.com/in/suneelagarwal/recent-activity/all/",
                    task_label="🗣️ TASK 35: AI Comment on Suneel Agarwal Profile",
                    comment_mode="suneel_agarwal",
                    max_comments=get_task_subtask_limit("Task 35: AI Comment (Suneel Agarwal Profile)")
                )

            # -- Task 37: AI Comment (JK Business School) ----------------------------
            run_t1y_final = run_t1y
            if run_t1y:
                today_str = datetime.now().strftime("%Y-%m-%d")
                try:
                    cursor = comments_conn.cursor()
                    cursor.execute(
                        "SELECT id FROM ai_commented_posts WHERE comment_mode = 'jk_business_school' AND date(commented_at) = ?",
                        (today_str,)
                    )
                    if cursor.fetchone():
                        logger.info("⏭️ Task 37: Already commented on a post from JK Business School today. Skipping.")
                        results['jk_business_school_comment'] = True
                        run_t1y_final = False
                except Exception as e:
                    logger.warning(f"Error checking daily comment cap for JK Business School: {e}")

            if run_t1y_final:
                results['jk_business_school_comment'] = run_isolated_task(
                    "Task 37: AI Comment (JK Business School)", run_t1y_final, "linkedin",
                    run_task1_comment, comments_conn,
                    search_url_override="https://www.linkedin.com/school/jk-business-school/posts/?feedView=all&viewAsMember=true",
                    task_label="🗣️ TASK 37: AI Comment on JK Business School Profile",
                    comment_mode="jk_business_school",
                    max_comments=get_task_subtask_limit("Task 37: AI Comment (JK Business School)")
                )

            # -- Task 38: AI Comment (HNI - Angel Investors) ------------------------
            if run_t1z:
                results['hni_angel_comment'] = run_isolated_task(
                    "Task 38: AI Comment (HNI - Angel Investors)", run_t1z, "linkedin",
                    run_task38_hni_angel_comment, comments_conn,
                    max_comments=get_task_subtask_limit("Task 38: AI Comment (HNI - Angel Investors)")
                )

            # -- Task 39: AI Comment (Aled Davies Profile) ----------------------------
            run_t39_final = run_t39
            if run_t39:
                today_str = datetime.now().strftime("%Y-%m-%d")
                try:
                    cursor = comments_conn.cursor()
                    cursor.execute(
                        "SELECT id FROM ai_commented_posts WHERE comment_mode = 'aled_davies' AND date(commented_at) = ?",
                        (today_str,)
                    )
                    if cursor.fetchone():
                        logger.info("⏭️ Task 39: Already commented on a post from Aled Davies' profile today. Skipping.")
                        results['aled_davies_comment'] = True
                        run_t39_final = False
                except Exception as e:
                    logger.warning(f"Error checking daily comment cap for Aled Davies: {e}")

            if run_t39_final:
                results['aled_davies_comment'] = run_isolated_task(
                    "Task 39: AI Comment (Aled Davies Profile)", run_t39_final, "linkedin",
                    run_task1_comment, comments_conn,
                    search_url_override="https://www.linkedin.com/in/aleddavies/recent-activity/all/",
                    task_label="🗣️ TASK 39: AI Comment on Aled Davies Profile",
                    comment_mode="aled_davies",
                    max_comments=get_task_subtask_limit("Task 39: AI Comment (Aled Davies Profile)")
                )


            # -- Task 40: AI Comment (Colleges List) ----------------------------------
            results['colleges_list_comment'] = run_isolated_task(
                "Task 40: AI Comment (Colleges List)", run_t40, "linkedin",
                run_task40_colleges_list_comment, comments_conn
            )

            # -- Task 42: Sent Invite Followup Comments ------------------------------
            results['sent_invite_followup'] = run_isolated_task(
                "Task 42: Sent Invite Followup Comments", run_t42, "linkedin",
                run_task_sent_invites_comments, comments_conn
            )

            # -- Task 43: AI Comment (VC Founders) -----------------------------------
            results['vc_founders_comment'] = run_isolated_task(
                "Task 43: AI Comment (VC Founders)", run_t43, "linkedin",
                run_task43_vc_founders_comment, comments_conn, REPOST_WITH_THOUGHTS
            )


            # -- Task 7: Instagram ------------------------------------------------
            results['instagram'] = run_isolated_task(
                "Task 7: Instagram Like & Comment", run_t7, "instagram",
                run_task_instagram
            )

            # -- Task 32: Propose Connection (Placement Coordinator) -----------
            results['propose_connection'] = run_isolated_task(
                "Task 32: Propose Connection (Placement Coordinator)", run_t32, "linkedin",
                run_task32_connect, connections_conn
            )

            # -- Task 44: Connect to TPO of colleges and institutes (without note) --
            # -- Task 44: Connect to TPO of colleges and institutes (without note) --
            results['connect_tpo'] = run_isolated_task(
                "Task 44: Connect to TPO (Colleges & Institutes)", run_t44, "linkedin",
                run_task44_connect_tpo, connections_conn
            )

            # -- Task 45: Comment on Pending Sent Invites ----------------------------
            results['comment_pending_invites'] = run_isolated_task(
                "Task 45: Comment on Pending Sent Invites", run_t45, "linkedin",
                run_task45_pending_invite_comments, connections_conn
            )

            # -- Task 46: Connect to TPO (Group members list) ------------------------
            results['group_connect_tpo'] = run_isolated_task(
                "Task 46: Connect to TPO (Group members list)", run_t46, "linkedin",
                run_task46_group_connect_tpo, connections_conn
            )

            # -- Task 47: Message Connections (CSV) --------------------------------
            results['message_connections_csv'] = run_isolated_task(
                "Task 47: Message Connections (CSV)", run_t47, "linkedin",
                run_task47_message_connections, connections_conn
            )

            # -- Task 48: Instagram Colleges Follow & Like -------------------------
            results['instagram_colleges'] = run_isolated_task(
                "Task 48: Instagram Colleges Follow & Like", run_t48, "instagram",
                run_task48_instagram_colleges
            )

            # -- Task 49: Apply to Jobs (Jobs Page) --------------------------------
            results['jobs_apply'] = run_isolated_task(
                "Task 49: Apply to Jobs (Jobs Page)", run_t49, "linkedin",
                run_task_jobs_apply
            )

            # -- Task 36: Send Daily Legal Post Email ----------------------------
            results['legal_email'] = run_isolated_task(
                "Task 36: Send Daily Legal Post Email", run_t36, "none",
                send_daily_legal_email, comments_conn
            )
        except RuntimeError as fatal_err:
            logger.error(f"\n⚠️  Suite execution aborted due to a fatal error: {fatal_err}")
            speak_text("LinkedIn suite aborted due to a fatal error.")
            # Mark all un-run selected tasks as failed in results to print in summary
            selected_keys = [
                ('comment', run_t1), ('tpo_comment', run_t1b), ('fundraising_comment', run_t1c),
                ('seed_funding_comment', run_t1d), ('congratulate', run_t2), ('likes', run_t3),
                ('post', run_t4), ('post_india', run_t4_india), ('post_edtech', run_t4_edtech),
                ('edtech_comment', run_t1e), ('hr_comment', run_t1f), ('product_comment', run_t1g),
                ('tech_ai_comment', run_t1h), ('marketing_comment', run_t1i),
                ('startup_india_comment', run_t1j), ('venture_debt_comment', run_t1k),
                ('remote_staffing_comment', run_t1l),
                ('india_startup_ecosystem_comment', run_t1m),
                ('angel_founder_networks_comment', run_t1n),
                ('uae_gulf_startup_comment', run_t1o),
                ('exit_founders_comment', run_t1p),
                ('usa_startup_media_comment', run_t1q),
                ('usa_accelerators_comment', run_t1r),
                ('top_vc_firms_comment', run_t1s),
                ('founder_communities_comment', run_t1t),
                ('indian_founders_us_comment', run_t1u),
                ('legal_comment', run_t1v),
                ('placement_coordinator_comment', run_t1w),
                ('suneel_comment', run_t1x),
                ('jk_business_school_comment', run_t1y),
                ('hni_angel_comment', run_t1z),
                ('aled_davies_comment', run_t39),
                ('colleges_list_comment', run_t40),
                ('sent_invite_followup', run_t42),
                ('vc_founders_comment', run_t43),
                ('legal_email', run_t36),
                ('instagram', run_t7), ('propose_connection', run_t32),
                ('connect_tpo', run_t44), ('comment_pending_invites', run_t45),
                ('group_connect_tpo', run_t46)
            ]
            for key, ran in selected_keys:
                if ran and key not in results:
                    results[key] = False if key != 'instagram' else (0, 0)

        # -- Summary --------------------------------------------------------------
        summary_lines = []
        def log_summary(msg):
            logger.info(msg)
            summary_lines.append(msg)

        log_summary("\n" + "=" * 60)
        log_summary("📋 SUITE SUMMARY")
        log_summary("=" * 60)

        tasks_definition = [
            ("Task 1", "AI Comment (Advocate)", "comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 2", "Congratulate", "congratulate", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 3", "Likes", "likes", ("like(s)", "❌ None", "⏭ Skipped")),
            ("Task 4", "Post", "post", ("✅ Published", "❌ None", "⏭ Skipped")),
            ("Task 6", "TPO Comment", "tpo_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 7", "Instagram", "instagram", ("activity", "❌ None", "⏭ Skipped")),
            ("Task 8", "AI Comment (Fundraise)", "fundraising_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 11", "AI Comment (Seed Fnd)", "seed_funding_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 12", "Post (India Startups)", "post_india", ("✅ Published", "❌ None", "⏭ Skipped")),
            ("Task 13", "Post (EdTech Startups)", "post_edtech", ("✅ Published", "❌ None", "⏭ Skipped")),
            ("Task 14", "AI Comment (EdTech)", "edtech_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 15", "AI Comment (HR/Rec)", "hr_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 16", "AI Comment (Prod/SaaS)", "product_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 17", "AI Comment (Tech/AI)", "tech_ai_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 18", "AI Comment (Mktg/Brnd)", "marketing_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 19", "AI Comment (India St)", "startup_india_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 20", "AI Comment (Vent Debt)", "venture_debt_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 21", "AI Comment (Rem/Staff)", "remote_staffing_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 22", "AI Comment (IN Startup)", "india_startup_ecosystem_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 23", "AI Comment (Angel/Fnd)", "angel_founder_networks_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 24", "AI Comment (UAE/Gulf)", "uae_gulf_startup_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 25", "AI Comment (Exit Fndr)", "exit_founders_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 27", "AI Comment (US Media)", "usa_startup_media_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 28", "AI Comment (US Accel)", "usa_accelerators_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 29", "AI Comment (Top VCs)", "top_vc_firms_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 30", "AI Comment (Fndr Comm)", "founder_communities_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 31", "AI Comment (IN US Fnd)", "indian_founders_us_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 32", "Propose Connection", "propose_connection", ("✅ Sent", "❌ None", "⏭ Skipped")),
            ("Task 33", "AI Comment (Legal)", "legal_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 34", "AI Comment (Placement)", "placement_coordinator_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 35", "AI Comment (Suneel P)", "suneel_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 37", "AI Comment (JK School)", "jk_business_school_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 38", "AI Comment (HNI/Angel)", "hni_angel_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 39", "AI Comment (Aled Davies)", "aled_davies_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 40", "AI Comment (Colleges)", "colleges_list_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 42", "Sent Invite Followup", "sent_invite_followup", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 43", "AI Comment (VC Founders)", "vc_founders_comment", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 44", "Connect to TPO (No Note)", "connect_tpo", ("✅ Sent", "❌ None", "⏭ Skipped")),
            ("Task 45", "Comment on Pending Invites", "comment_pending_invites", ("✅ Posted", "❌ None", "⏭ Skipped")),
            ("Task 46", "Connect to TPO (Group)", "group_connect_tpo", ("✅ Sent", "❌ None", "⏭ Skipped")),
            ("Task 47", "Message Connections (CSV)", "message_csv", ("✅ Sent", "❌ None", "⏭ Skipped")),
            ("Task 48", "Instagram Colleges", "instagram_colleges", ("activity", "❌ None", "⏭ Skipped")),
            ("Task 49", "Apply to Jobs", "jobs_apply", ("✅ Applied", "❌ None", "⏭ Skipped")),
            ("Task 36", "Send Daily Legal Email", "legal_email", ("✅ Sent", "❌ None", "⏭ Skipped")),
        ]

        # -- Query commented post URLs per mode since this suite execution started --
        today_str = datetime.now().strftime('%Y-%m-%d')
        mode_to_post_urls = {}
        mode_to_second_statuses = {}
        try:
            _url_cur = comments_conn.cursor()
            _url_cur.execute("PRAGMA table_info(ai_commented_posts)")
            columns = [r[1] for r in _url_cur.fetchall()]
            has_sec_col = "second_comment_status" in columns
            
            if has_sec_col:
                _url_cur.execute(
                    "SELECT comment_mode, post_url, second_comment_status, comment FROM ai_commented_posts WHERE commented_at >= ? ORDER BY commented_at DESC",
                    (suite_start_time_utc,)
                )
                rows = _url_cur.fetchall()
            else:
                _url_cur.execute(
                    "SELECT comment_mode, post_url, comment FROM ai_commented_posts WHERE commented_at >= ? ORDER BY commented_at DESC",
                    (suite_start_time_utc,)
                )
                rows = [ (r[0], r[1], None, r[2]) for r in _url_cur.fetchall() ]

            for _item in rows:
                _mode = _item[0]
                _url = _item[1]
                _sec_status = _item[2] if len(_item) > 2 else None
                _comment = _item[3] if len(_item) > 3 else None
                
                if _mode not in mode_to_post_urls:
                    mode_to_post_urls[_mode] = []
                if _url and not any(x[0] == _url for x in mode_to_post_urls[_mode]):
                    mode_to_post_urls[_mode].append((_url, _comment))
                
                if _mode not in mode_to_second_statuses:
                    mode_to_second_statuses[_mode] = []
                
                disp_status = "NA"
                if _sec_status == "posted":
                    disp_status = "Yes"
                elif _sec_status == "failed":
                    disp_status = "Failed"
                elif _sec_status == "skipped":
                    disp_status = "Skipped"
                elif _sec_status == "na":
                    disp_status = "NA"
                
                mode_to_second_statuses[_mode].append(disp_status)
        except Exception as _db_err:
            logger.warning(f"Could not query today's post URLs: {_db_err}")

        # Map result keys -> comment_mode name for URL lookup
        _key_to_mode = {
            'comment': 'advocate', 'tpo_comment': 'tpo', 'fundraising_comment': 'fundraising',
            'seed_funding_comment': 'seed_funding', 'edtech_comment': 'edtech', 'hr_comment': 'hr',
            'product_comment': 'product', 'tech_ai_comment': 'tech_ai', 'marketing_comment': 'marketing',
            'startup_india_comment': 'startup_india', 'venture_debt_comment': 'venture_debt',
            'remote_staffing_comment': 'remote_staffing', 'india_startup_ecosystem_comment': 'india_startup_ecosystem',
            'angel_founder_networks_comment': 'angel_founder_networks', 'uae_gulf_startup_comment': 'uae_gulf_startup',
            'exit_founders_comment': 'exit_founders', 'usa_startup_media_comment': 'usa_startup_media',
            'usa_accelerators_comment': 'usa_accelerators', 'top_vc_firms_comment': 'top_vc_firms',
            'founder_communities_comment': 'founder_communities', 'indian_founders_us_comment': 'indian_founders_us',
            'legal_comment': 'legal', 'placement_coordinator_comment': 'placement_coordinator',
            'suneel_comment': 'suneel_agarwal', 'jk_business_school_comment': 'jk_business_school',
            'hni_angel_comment': 'hni_angel', 'aled_davies_comment': 'aled_davies',
            'colleges_list_comment': 'school_directory',
            'sent_invite_followup': 'sent_invite_followup',
            'vc_founders_comment': 'vc_founders',
        }

        # -- Load / update task run history for failure rate tracking -------------
        import json as _json
        _history_path = os.path.join(SCRIPT_DIR, 'data', 'task_run_history.jsonl')
        _run_record = {'date': today_str, 'choice': choice, 'results': {}}
        for _td_num, _td_desc, _td_key, _td_labels in tasks_definition:
            _v = results.get(_td_key)
            if _v is None:
                _run_record['results'][_td_key] = 'skipped'
            elif _v:
                _run_record['results'][_td_key] = 'success'
            else:
                _run_record['results'][_td_key] = 'fail'
        try:
            with open(_history_path, 'a', encoding='utf-8') as _hf:
                _hf.write(_json.dumps(_run_record) + '\n')
        except Exception as _he:
            logger.warning(f"Could not write task_run_history.jsonl: {_he}")

        # -- Compute per-task failure rates from history --------------------------
        _task_fail_rates = {}  # key -> {'runs': int, 'fails': int, 'rate': float}
        _task_success_rates = {}  # key -> {'runs': int, 'successes': int, 'rate': float}
        try:
            _history_lines = []
            if os.path.exists(_history_path):
                with open(_history_path, encoding='utf-8') as _hf:
                    _history_lines = [_json.loads(l) for l in _hf if l.strip()]
            for _td_num, _td_desc, _td_key, _td_labels in tasks_definition:
                _runs, _fails, _successes = 0, 0, 0
                for _rec in _history_lines[-30:]:  # last 30 records for recent failure rate
                    _st = _rec.get('results', {}).get(_td_key)
                    if _st in ('success', 'fail'):
                        _runs += 1
                        if _st == 'fail':
                            _fails += 1
                if _runs >= 3:
                    _task_fail_rates[_td_key] = {'runs': _runs, 'fails': _fails, 'rate': _fails / _runs}

                # Cumulative success rate across ALL history
                _all_runs, _all_successes = 0, 0
                for _rec in _history_lines:  # ALL records
                    _st = _rec.get('results', {}).get(_td_key)
                    if _st in ('success', 'fail'):
                        _all_runs += 1
                        if _st == 'success':
                            _all_successes += 1
                if _all_runs >= 1:  # show rate as soon as any real run is recorded
                    _task_success_rates[_td_key] = {
                        'runs': _all_runs,
                        'successes': _all_successes,
                        'rate': _all_successes / _all_runs
                    }
        except Exception as _fe:
            logger.warning(f"Could not compute failure rates: {_fe}")

        # Tasks with >40% failure rate
        _high_fail_tasks = [(k, v) for k, v in _task_fail_rates.items() if v['rate'] >= 0.40]
        _high_fail_tasks.sort(key=lambda x: -x[1]['rate'])

        html_rows = []
        for task_num, desc, key, labels in tasks_definition:
            v = results.get(key)
            if v is None:
                status_text = "Skipped"
                display_status = "⏭ Skipped"
                details_text = f"Not included in execution choice {choice}"
                badge_class = "status-skipped"
            elif v == "not_logged_in":
                status_text = "None"
                display_status = "❌ None"
                badge_class = "status-none"
                details_text = "Failed: Not logged in (Session Expired)"
            elif isinstance(v, str) and v.startswith("Error:"):
                status_text = "Error"
                display_status = "❌ Error"
                badge_class = "status-none"
                details_text = v
            elif v == "no_posts_found":
                status_text = "None"
                display_status = "❌ None"
                badge_class = "status-none"
                details_text = "No post elements found on search page"
            elif v == "no_eligible_posts":
                status_text = "None"
                display_status = "❌ None"
                badge_class = "status-none"
                details_text = "Posts loaded but none matched criteria/keywords"
            elif v == "commenting_failed":
                status_text = "None"
                display_status = "❌ None"
                badge_class = "status-none"
                details_text = "Failed to type/submit comments on candidate posts"
            elif v:
                if key == 'likes':
                    status_text = "Active"
                    display_status = "✅ Active"
                    details_text = f"{v} like(s)"
                    badge_class = "status-success"
                elif key == 'instagram':
                    status_text = "Active"
                    display_status = "✅ Active"
                    details_text = f"{v[0]} like(s), {v[1]} comment(s)"
                    badge_class = "status-success"
                else:
                    status_text = labels[0].replace("✅ ", "")
                    display_status = labels[0]
                    details_text = "Completed successfully"
                    badge_class = "status-success"
            else:
                status_text = "None"
                display_status = "❌ None"
                badge_class = "status-none"
                if key == 'product_comment':
                    details_text = "No eligible posts found (search queries timed out)"
                elif key == 'placement_coordinator_comment':
                    details_text = "No eligible posts found or run halted"
                else:
                    details_text = "No eligible posts found during scans"

            # Build post link cell
            _mode_name = _key_to_mode.get(key)
            _post_details = mode_to_post_urls.get(_mode_name, []) if _mode_name else []
            if _post_details:
                _links_html_list = []
                for i, (_url, _comment_text) in enumerate(_post_details[:3]):
                    # Extract first 10 chars of comment
                    _snippet = ""
                    if _comment_text:
                        _clean_comment = _comment_text.replace("\n", " ").replace("\r", " ").strip()
                        if len(_clean_comment) > 10:
                            _snippet = f" ({_clean_comment[:10]}...)"
                        elif _clean_comment:
                            _snippet = f" ({_clean_comment})"
                    _links_html_list.append(
                        f'<a href="{_url}" style="color:#2563eb;font-size:12px;" target="_blank">View Post {i+1}{_snippet}</a>'
                    )
                link_cell = " &nbsp;·&nbsp; ".join(_links_html_list)
            elif v and key not in ('likes', 'instagram', 'legal_email', 'propose_connection'):
                link_cell = '<span style="color:#94a3b8;font-size:12px;">Link not captured</span>'
            else:
                # If no post URLs were captured, check if we had any search failures for this task
                # and display the search URL so the user can click/inspect it manually.
                _num_str = task_num.split()[-1]
                _matching_failures = [
                    entry for entry in SEARCH_FAILURE_LOG
                    if f"TASK {_num_str}:" in entry.get('task', '') or f"Task {_num_str}:" in entry.get('task', '')
                ]
                if _matching_failures:
                    # Create clickable search links
                    _fail_links = []
                    for _idx, _f in enumerate(_matching_failures):
                        _url_val = _f.get('url', '')
                        if _url_val:
                            _fail_links.append(
                                f'<a href="{_url_val}" style="color:#dc2626;font-size:12px;font-weight:bold;" target="_blank">Verify Search {_idx+1}</a>'
                            )
                    if _fail_links:
                        link_cell = " &nbsp;·&nbsp; ".join(_fail_links)
                    else:
                        link_cell = '<span style="color:#cbd5e1;font-size:12px;">—</span>'
                else:
                    link_cell = '<span style="color:#cbd5e1;font-size:12px;">—</span>'

            # Build second follow-up comment cell
            _statuses = mode_to_second_statuses.get(_mode_name, []) if _mode_name else []
            if _statuses:
                unique_statuses = []
                for s in _statuses:
                    if s not in unique_statuses:
                        unique_statuses.append(s)
                second_comment_cell = ", ".join(unique_statuses)
            else:
                second_comment_cell = '<span style="color:#94a3b8;font-size:12px;">NA</span>'

            # Failure rate badge (shown inline in task name cell)
            _fr = _task_fail_rates.get(key)
            if _fr and _fr['rate'] >= 0.40:
                _pct = int(_fr['rate'] * 100)
                fail_badge = f' <span style="background:#fee2e2;color:#991b1b;font-size:10px;font-weight:700;padding:2px 6px;border-radius:9999px;margin-left:4px;">{_pct}% fail</span>'
            else:
                fail_badge = ''

            # Build cumulative success rate cell
            _sr = _task_success_rates.get(key)
            if _sr:
                _spct = int(round(_sr['rate'] * 100))
                _sruns = _sr['runs']
                if _spct >= 75:
                    _sr_bg, _sr_color = '#dcfce7', '#166534'
                elif _spct >= 50:
                    _sr_bg, _sr_color = '#fef9c3', '#854d0e'
                else:
                    _sr_bg, _sr_color = '#fee2e2', '#991b1b'
                _limited_note = (
                    ' <span style="color:#94a3b8;font-size:10px;font-style:italic;">(limited data)</span>'
                    if _sruns < 5 else ''
                )
                success_rate_cell = (
                    f'<span style="background:{_sr_bg};color:{_sr_color};font-size:12px;'
                    f'font-weight:700;padding:3px 8px;border-radius:9999px;white-space:nowrap;">'
                    f'{_spct}%</span>'
                    f'<span style="color:#94a3b8;font-size:11px;margin-left:4px;">'
                    f'({_sr["successes"]}/{_sruns})</span>'
                    f'{_limited_note}'
                )
            elif v is None:
                success_rate_cell = '<span style="color:#cbd5e1;font-size:12px;">&#8212;</span>'

            # Build LinkedIn Search/Target URL cell
            _num_str = task_num.split()[-1]
            _matching_urls = []
            
            # Find any URL captured during open_new_tab for this task
            for _lbl, _urls in TASK_SEARCH_URLS.items():
                if _lbl.split(":")[0].strip() == task_num:
                    for _u in _urls:
                        if _u not in _matching_urls:
                            _matching_urls.append(_u)
            
            # Fallback to SEARCH_FAILURE_LOG if not found in TASK_SEARCH_URLS
            for entry in SEARCH_FAILURE_LOG:
                if f"TASK {_num_str}:" in entry.get('task', '') or f"Task {_num_str}:" in entry.get('task', ''):
                    _url_val = entry.get('url', '')
                    if _url_val and _url_val not in _matching_urls:
                        _matching_urls.append(_url_val)
            
            # Clean up duplicates
            if _matching_urls:
                _urls_html = " &nbsp;·&nbsp; ".join(
                    f'<a href="{u}" style="color:#2563eb;font-size:12px;font-weight:bold;" target="_blank">Open Search {i+1}</a>'
                    for i, u in enumerate(_matching_urls[:3])
                )
                target_url_cell = _urls_html
            else:
                target_url_cell = '<span style="color:#cbd5e1;font-size:12px;">—</span>'

            # Print to text log
            log_summary(f"  {task_num:<7} — {desc:<30}: {display_status:<12} | {details_text}")

            html_rows.append(f"""
            <tr>
                <td><strong>{task_num}</strong> — {desc}{fail_badge}</td>
                <td><span class="status-badge {badge_class}">{display_status}</span></td>
                <td>{details_text}</td>
                <td style="text-align:center;">{success_rate_cell}</td>
                <td>{second_comment_cell}</td>
                <td>{target_url_cell}</td>
                <td>{link_cell}</td>
            </tr>""")

        ai_calls = sum(stats.get('success', 0) + stats.get('fail', 0) for stats in _ai_key_stats.values())
        ai_fails = sum(stats.get('fail', 0) for stats in _ai_key_stats.values())
        if ai_calls > 0:
            ai_status = f"{ai_calls - ai_fails}/{ai_calls} Successful"
        else:
            ai_status = "Not Invoked (No Chatbots Encountered)"

        log_summary(f"  NVIDIA AI Usage       : {ai_status}")
        log_summary(f"  Log saved to          : {SUITE_LOG}")
        log_summary("=" * 60)

        # Jobs Apply Summary
        v49 = results.get('jobs_apply')
        jobs_summary_html = ""
        if v49 and isinstance(v49, str):
            # Convert text report to simple HTML
            v49_html = v49.replace('<', '&lt;').replace('>', '&gt;').replace('\n', '<br>').replace(' ', '&nbsp;')
            jobs_summary_html = f'''
        <div class="fail-panel" style="margin-top: 20px; background-color: #f0fdf4; border-left: 4px solid #16a34a;">
            <h2 class="fail-panel-title" style="color: #166534;">📝 Jobs Application Summary</h2>
            <div style="font-family: monospace; font-size: 12px; color: #166534; padding: 10px;">
                {v49_html}
            </div>
        </div>'''
        # Extract Task 25 status
        v25 = results.get('exit_founders_comment')
        if v25 is None:
            task25_status = "Skipped"
            task25_desc = f"Not included in execution choice {choice}"
            task25_class = "skipped"
            task25_status_class = "skipped"
        elif v25:
            task25_status = "Active / Posted"
            task25_desc = "Completed successfully"
            task25_class = "success"
            task25_status_class = "success"
        else:
            task25_status = "None"
            task25_desc = "No eligible exit founder posts found during search scans"
            task25_class = "none"
            task25_status_class = "none"

        # Extract Task 34 status
        v34 = results.get('placement_coordinator_comment')
        if v34 is None:
            task34_status = "Skipped"
            task34_desc = f"Not included in execution choice {choice}"
            task34_class = "skipped"
            task34_status_class = "skipped"
        elif v34:
            task34_status = "Active / Posted"
            task34_desc = "Completed successfully"
            task34_class = "success"
            task34_status_class = "success"
        else:
            task34_status = "None"
            task34_desc = "No eligible placement coordinator posts found during search scans"
            task34_class = "none"
            task34_status_class = "none"

        # Build persistent failures panel HTML
        if _high_fail_tasks:
            _key_to_label = {k: (t, d) for t, d, k, _ in tasks_definition}
            _fail_items_list = []
            for k, v in _high_fail_tasks:
                _tinfo = _key_to_label.get(k)
                if _tinfo:
                    _tnum, _tdesc = _tinfo
                    _label = f"<strong>{_tnum}</strong> — {_tdesc}"
                else:
                    _label = k
                _fail_items_list.append(
                    f'<li><span class="fail-pct">{int(v["rate"]*100)}%</span> {_label} &nbsp;<span style="color:#9a3412;font-size:11px;">({v["fails"]}/{v["runs"]} runs failed)</span></li>'
                )
            _fail_items_html = "".join(_fail_items_list)
            persistent_failures_html = f"""
        <div class="fail-panel">
            <h2 class="fail-panel-title">⚠️ Persistently Failing Tasks (across recent runs)</h2>
            <ul class="fail-list">
                {_fail_items_html}
            </ul>
            <p style="margin:10px 0 0 0;font-size:12px;color:#9a3412;">Tasks shown here have failed in 40%+ of recent executions. Consider checking search URLs, login state, or post availability for these modes.</p>
        </div>"""
        else:
            persistent_failures_html = ""  # no high-failure tasks yet

        # Build HTML summary card
        keys_str = ", ".join(sorted(_ai_keys_used)) if _ai_keys_used else "(none)"
        html_body = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <style>
        body {{ font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background-color: #f8fafc; color: #1e293b; padding: 20px; margin: 0; }}
        .container {{ max-width: 750px; margin: 0 auto; background: white; border-radius: 12px; border: 1px solid #e2e8f0; overflow: hidden; box-shadow: 0 4px 10px rgba(0,0,0,0.05); }}
        .header {{ background: linear-gradient(135deg, #1e3a8a, #3b82f6); color: white; padding: 30px 20px; text-align: center; }}
        .header h1 {{ margin: 0; font-size: 24px; font-weight: 700; letter-spacing: -0.5px; }}
        .header p {{ margin: 8px 0 0 0; font-size: 14px; opacity: 0.9; }}
        .metadata {{ padding: 20px; background: #f1f5f9; border-bottom: 1px solid #e2e8f0; font-size: 14px; }}
        .metadata-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
        .meta-item {{ display: flex; flex-direction: column; }}
        .meta-label {{ font-size: 11px; text-transform: uppercase; font-weight: 600; color: #64748b; margin-bottom: 2px; }}
        .meta-value {{ font-size: 14px; font-weight: 500; color: #0f172a; }}
        .highlight-box {{ padding: 20px; background: #faf5ff; border-bottom: 1px solid #e2e8f0; }}
        .highlight-title {{ margin: 0 0 12px 0; font-size: 14px; font-weight: 700; color: #6b21a8; text-transform: uppercase; letter-spacing: 0.5px; }}
        .highlight-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
        .highlight-item {{ padding: 14px; border-radius: 8px; border: 1px solid #e2e8f0; background: white; }}
        .highlight-item.success {{ border-left: 4px solid #16a34a; }}
        .highlight-item.skipped {{ border-left: 4px solid #ea580c; background: #fffaf0; }}
        .highlight-item.none {{ border-left: 4px solid #dc2626; background: #fef2f2; }}
        .highlight-label {{ display: block; font-size: 11px; font-weight: 600; color: #64748b; margin-bottom: 4px; text-transform: uppercase; }}
        .highlight-status {{ display: inline-block; font-size: 13.5px; font-weight: 700; margin-bottom: 2px; }}
        .highlight-status.success {{ color: #166534; }}
        .highlight-status.skipped {{ color: #9a3412; }}
        .highlight-status.none {{ color: #991b1b; }}
        .highlight-desc {{ display: block; font-size: 12px; color: #475569; margin-top: 4px; }}
        .table-container {{ padding: 20px; overflow-x: auto; }}
        table {{ width: 100%; border-collapse: collapse; text-align: left; font-size: 13.5px; }}
        th {{ padding: 12px 14px; font-weight: 600; color: #475569; border-bottom: 2px solid #e2e8f0; background: #f8fafc; }}
        td {{ padding: 12px 14px; border-bottom: 1px solid #e2e8f0; vertical-align: middle; color: #334155; }}
        .status-badge {{ display: inline-flex; align-items: center; padding: 4px 10px; border-radius: 9999px; font-size: 12px; font-weight: 600; white-space: nowrap; }}
        .status-success {{ background-color: #dcfce7; color: #166534; }}
        .status-none {{ background-color: #fee2e2; color: #991b1b; }}
        .status-skipped {{ background-color: #ffedd5; color: #9a3412; }}
        .footer {{ padding: 20px; text-align: center; font-size: 12px; color: #64748b; background: #f8fafc; border-top: 1px solid #e2e8f0; }}
        .fail-panel {{ padding: 20px; background: #fff7ed; border-bottom: 1px solid #fed7aa; }}
        .fail-panel-title {{ margin: 0 0 10px 0; font-size: 14px; font-weight: 700; color: #c2410c; text-transform: uppercase; letter-spacing: 0.5px; }}
        .fail-list {{ list-style: none; margin: 0; padding: 0; }}
        .fail-list li {{ display: flex; align-items: center; gap: 10px; padding: 6px 0; border-bottom: 1px solid #fed7aa; font-size: 13px; color: #7c2d12; }}
        .fail-list li:last-child {{ border-bottom: none; }}
        .fail-pct {{ font-weight: 700; background: #fee2e2; color: #991b1b; padding: 2px 8px; border-radius: 9999px; font-size: 12px; white-space: nowrap; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>LinkedIn Automation Suite Summary</h1>
            <p>Run completed successfully</p>
        </div>
        <div class="metadata">
            <div class="metadata-grid">
                <div class="meta-item">
                    <span class="meta-label">Execution Time</span>
                    <span class="meta-value">{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">Selected Choice</span>
                    <span class="meta-value">Option {choice}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">NVIDIA AI Usage</span>
                    <span class="meta-value" style="word-break: break-all;">{ai_status}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">Full Execution Log</span>
                    <span class="meta-value">Attached below ({os.path.basename(SUITE_LOG)})</span>
                </div>
            </div>
        </div>
        <div class="highlight-box">
            <h2 class="highlight-title">🎯 Priority Focus Tasks Status</h2>
            <div class="highlight-grid">
                <div class="highlight-item {task25_class}">
                    <span class="highlight-label">Task 25 — Exit Founders</span>
                    <span class="highlight-status highlight-status-{task25_status_class}">{task25_status}</span>
                    <span class="highlight-desc">{task25_desc}</span>
                </div>
                <div class="highlight-item {task34_class}">
                    <span class="highlight-label">Task 34 — Placement Coordinators</span>
                    <span class="highlight-status highlight-status-{task34_status_class}">{task34_status}</span>
                    <span class="highlight-desc">{task34_desc}</span>
                </div>

            </div>
        </div>
{persistent_failures_html}
{jobs_summary_html}
        <div class="table-container">
            <table>
                <thead>
                    <tr>
                        <th>Task &amp; Description</th>
                        <th>Status</th>
                        <th>Details / Skip Reason</th>
                        <th style="text-align:center;">Success Rate</th>
                        <th>Follow-up Comment</th>
                        <th>LinkedIn URL</th>
                        <th>Post Link(s)</th>
                    </tr>
                </thead>
                <tbody>
                    {"".join(html_rows)}
                </tbody>
            </table>
        </div>
        <div class="footer">
            <p>This is an automated notification from your LinkedIn Suite instance.</p>
        </div>
    </div>
</body>
</html>"""

        # Send the summary email
        try:
            summary_text = "\n".join(summary_lines)
            send_suite_summary_email(summary_text, SUITE_LOG, html_body=html_body)
        except Exception as mail_err:
            logger.error(f"❌ Failed to invoke send_suite_summary_email: {mail_err}")

        # Send separate NVIDIA key performance report email
        try:
            _run_ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            _cumulative = update_cumulative_nvidia_stats(_ai_key_stats, SCRIPT_DIR)
            send_nvidia_key_report_email(_ai_key_stats, _cumulative, _run_ts)
        except Exception as _nv_err:
            logger.error(f"❌ Failed to send NVIDIA key report email: {_nv_err}")

    except KeyboardInterrupt:
        logger.info("\n⚠️  Interrupted by user")
        speak_text("LinkedIn suite interrupted.")

    finally:
        # Close any leftover Firefox browser windows to free standard handles and allow prompt exit
        cleanup_leftover_browsers()
        for conn in (comments_conn, congrats_conn, likes_conn, connections_conn, colleges_conn):
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        
        # Flush logs and run diagnostics on the current log file
        try:
            import logging
            for handler in logging.root.handlers[:]:
                handler.flush()
            run_log_diagnostics(SUITE_LOG)
        except Exception as diag_err:
            logger.error(f"Diagnostics failed: {diag_err}")

    logger.info("👋 Suite finished. Goodbye!")
    
    # Auto-detect if any actions were taken today by querying databases directly
    any_today = False
    try:
        import sqlite3
        from Zlinkedin_config import COMMENTS_DB, CONNECTIONS_DB
        
        # Check comments posted today
        conn_comm = sqlite3.connect(COMMENTS_DB)
        c_comm = conn_comm.cursor()
        c_comm.execute("SELECT COUNT(*) FROM ai_commented_posts WHERE date(commented_at) = date('now')")
        comments_today = c_comm.fetchone()[0]
        conn_comm.close()
        
        # Check replies posted today
        conn_conn = sqlite3.connect(CONNECTIONS_DB)
        c_conn = conn_conn.cursor()
        c_conn.execute("SELECT COUNT(*) FROM sent_invite_comment_replies WHERE date(commented_at) = date('now')")
        replies_today = c_conn.fetchone()[0]
        
        # Check connections sent today
        c_conn.execute("SELECT COUNT(*) FROM sent_connections WHERE date(sent_at) = date('now')")
        conns_today = c_conn.fetchone()[0]
        conn_conn.close()
        # Check jobs applied today
        try:
            from Zlinkedin_config import JOBS_DB
            conn_jobs = sqlite3.connect(JOBS_DB)
            c_jobs = conn_jobs.cursor()
            c_jobs.execute("SELECT COUNT(*) FROM applied_jobs WHERE date(applied_at) = date('now')")
            jobs_today = c_jobs.fetchone()[0]
            conn_jobs.close()
        except:
            jobs_today = 0
            
        if comments_today > 0 or replies_today > 0 or conns_today > 0 or jobs_today > 0:
            any_today = True
    except Exception:
        pass

    global _any_actions_taken
    jobs_cycle_n = None
    try:
        from LinkedIn_JobsAutomation.src.Zlinkedin_jobs_apply import LAST_CYCLE_APPLIED_COUNT
        jobs_ran = False
        try:
            jobs_ran = results.get("jobs_apply") is not None
        except Exception:
            jobs_ran = False
        if jobs_ran:
            jobs_cycle_n = LAST_CYCLE_APPLIED_COUNT
    except Exception:
        jobs_cycle_n = None

    if jobs_cycle_n is not None:
        job_word = "job" if jobs_cycle_n == 1 else "jobs"
        speak_text(f"LinkedIn suite run complete. Applied to {jobs_cycle_n} {job_word}.")
        try:
            import sys as _sys; _sys.path.insert(0, r"E:\Claudes")
            from ntfy_notifier import notify_done
            notify_done("LinkedIn Jobs Suite", f"Applied: {jobs_cycle_n} {job_word}")
        except Exception:
            pass
    elif _any_actions_taken or any_today:
        speak_text("LinkedIn suite run complete. Tasks performed successfully.")
        try:
            from ntfy_notifier import notify_done
            notify_done("LinkedIn Jobs Suite", "Tasks completed")
        except Exception:
            pass
    else:
        speak_text("LinkedIn suite run complete. No new actions were performed.")
        try:
            from ntfy_notifier import notify_done
            notify_done("LinkedIn Jobs Suite", "No new actions")
        except Exception:
            pass
    pause_before_exit()


if __name__ == "__main__":
    main()

