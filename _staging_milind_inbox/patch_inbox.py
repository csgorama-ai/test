# One-off Mac port of LinkedIn_Inbox_Hiring_Emailer_PublicLI_68 + the archived Zhiring_* modules it imports.
import json
import shutil
from pathlib import Path

C = Path("/Volumes/Seagate/Claudes")
PROJ = C / "LinkedIn_Inbox_Hiring_Emailer_PublicLI_68"
HIRING = C / "_archived_hiring_emailers" / "LinkedIn_Hiring_Post_Emailer"
STAMP = ".bak_20261211"


def patch(p, pairs):
    bak = p.with_name(p.name + STAMP)
    if not bak.exists():
        shutil.copy2(p, bak)
    text = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
    for old, new in pairs:
        if text.count(old) != 1:
            raise SystemExit(f"{p.name}: expected 1 match, got {text.count(old)}: {old[:70]!r}")
        text = text.replace(old, new)
    p.write_text(text, encoding="utf-8")
    print(f"patched {p.name} ({len(pairs)} edits)")


# ---------------- Zhiring_utils.py ----------------
patch(HIRING / "src" / "Zhiring_utils.py", [
    ("import ctypes\nimport winsound\nimport smtplib\n",
     "import sys\nimport ctypes\ntry:\n    import winsound\nexcept ImportError:  # Mac\n    winsound = None\nimport smtplib\n"),
    ('    """Uses Windows built-in SpeechSynthesizer via PowerShell to speak text asynchronously in background."""\n',
     '    """Uses Windows built-in SpeechSynthesizer via PowerShell to speak text asynchronously in background."""\n'
     '    if sys.platform == "darwin":\n'
     '        # Mac: built-in text-to-speech\n'
     '        try:\n'
     '            subprocess.Popen(["say", text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n'
     '        except Exception:\n'
     '            pass\n'
     '        return\n'),
    ('    """Find and close any leftover Firefox browser window used by the run."""\n',
     '    """Find and close any leftover Firefox browser window used by the run."""\n'
     '    if sys.platform == "darwin":\n'
     '        # Mac: the public browser is closed by the suite itself; never touch other Firefox windows.\n'
     '        return\n'),
    ('def _read_clipboard():\n    try:\n',
     'def _read_clipboard():\n'
     '    if sys.platform == "darwin":\n'
     '        try:\n'
     '            return (subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5).stdout or "").strip()\n'
     '        except Exception:\n'
     '            return ""\n'
     '    try:\n'),
    ("    word = None\n    doc = None\n    try:\n        import win32com.client  # type: ignore\n",
     "    if sys.platform == \"darwin\":\n"
     "        return _mac_word_to_pdf(path, pdf_path)\n\n"
     "    word = None\n    doc = None\n    try:\n        import win32com.client  # type: ignore\n"),
    ("def _attach_cv(msg: MIMEMultipart,",
     "def _mac_word_to_pdf(path: str, pdf_path: str) -> str | None:\n"
     "    \"\"\"Mac: Microsoft Word (AppleScript) saves the .docx as PDF next to the source.\"\"\"\n"
     "    logger.info(f\"  📄 Converting CV to PDF via Word (Mac): {os.path.basename(path)}\")\n"
     "    script = [\n"
     "        'on run argv',\n"
     "        'set src to item 1 of argv',\n"
     "        'set dst to item 2 of argv',\n"
     "        'tell application \"Microsoft Word\"',\n"
     "        'set d to open (POSIX file src) read only true',\n"
     "        'save as d file name dst file format format PDF',\n"
     "        'close d saving no',\n"
     "        'end tell',\n"
     "        'end run',\n"
     "    ]\n"
     "    cmd = [\"osascript\"]\n"
     "    for line in script:\n"
     "        cmd += [\"-e\", line]\n"
     "    try:\n"
     "        res = subprocess.run(cmd + [path, pdf_path], capture_output=True, text=True, timeout=180)\n"
     "        if res.returncode != 0:\n"
     "            logger.error(f\"❌ Word PDF conversion failed: {(res.stderr or res.stdout).strip()[:300]}\")\n"
     "            return None\n"
     "        for _ in range(20):\n"
     "            if os.path.exists(pdf_path) and os.path.getsize(pdf_path) >= 100:\n"
     "                logger.info(f\"  ✓ CV PDF ready: {pdf_path}\")\n"
     "                return pdf_path\n"
     "            time.sleep(0.5)\n"
     "        logger.error(f\"❌ PDF conversion produced no usable file: {pdf_path}\")\n"
     "        return None\n"
     "    except Exception as e:\n"
     "        logger.error(f\"❌ Failed to convert CV to PDF: {e}\")\n"
     "        return None\n\n\n"
     "def _attach_cv(msg: MIMEMultipart,"),
])

# ---------------- Zhiring_tasks.py ----------------
patch(HIRING / "src" / "Zhiring_tasks.py", [
    ('_EXCLUSIONS_PATH = r"E:\\Claudes\\LinkedIn_JobsAutomation\\config\\exclusion_keywords.json"\n'
     '_INCLUSIONS_PATH = r"E:\\Claudes\\LinkedIn_JobsAutomation\\config\\common_keywords.json"\n',
     '_CLAUDES_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))\n'
     '_EXCLUSIONS_PATH = os.path.join(_CLAUDES_ROOT, "LinkedIn_JobsAutomation", "config", "exclusion_keywords.json")\n'
     '_INCLUSIONS_PATH = os.path.join(_CLAUDES_ROOT, "LinkedIn_JobsAutomation", "config", "common_keywords.json")\n'),
])

# ---------------- Zinbox_hiring_suite.py ----------------
patch(PROJ / "src" / "Zinbox_hiring_suite.py", [
    ("import os\nimport re\nimport sys\n", "import os\nimport random\nimport re\nimport sys\nimport time\n"),
    ("    _load_app_password, speak_text, send_summary_email, is_fatal_driver_error, human_delay,\n)",
     "    _load_app_password, speak_text, send_summary_email, is_fatal_driver_error, human_delay,\n"
     "    cleanup_leftover_browsers,\n)"),
    ('logger.info("  LinkedIn browser: Edge InPrivate (logged-out public scrape, port 9342)")\n',
     'logger.info("  LinkedIn browser: Edge InPrivate (logged-out public scrape, port 9342)")\n\n'
     "# Human-speed rule (Claudes/AGENTS.md section 3, 2026-12-09): 6-15 s between page loads / API reads,\n"
     "# 60-150 s between sent applications (Gmail and Brevo alike).\n"
     "HUMAN_PAGE_GAP = (6, 15)\n"
     "HUMAN_SEND_GAP = (60, 150)\n"
     "_LAST_SEND = {\"t\": 0.0}\n\n\n"
     "def _wait_human_send_gap():\n"
     "    \"\"\"Before a send: make sure 60-150 s have passed since the previous one.\"\"\"\n"
     "    if not _LAST_SEND[\"t\"]:\n"
     "        return\n"
     "    need = random.uniform(*HUMAN_SEND_GAP) - (time.time() - _LAST_SEND[\"t\"])\n"
     "    if need > 0:\n"
     "        logger.info(f\"  Human pace: waiting {need:.0f}s before the next application email\")\n"
     "        time.sleep(need)\n\n\n"
     "def _mark_sent():\n"
     "    _LAST_SEND[\"t\"] = time.time()\n"),
    # 6-15 s between public post opens (was 0.4-0.9 s)
    ("            if idx < len(feed_posts):\n                human_delay(0.4, 0.9)\n",
     "            if idx < len(feed_posts):\n                human_delay(*HUMAN_PAGE_GAP)\n"),
    # Gmail single-post applications: gap before each send
    ("                res = process_post(\n                    None, conn, permalink, \"inbox-email\", author, dry_run=dry_run,",
     "                if not dry_run:\n                    _wait_human_send_gap()\n"
     "                res = process_post(\n                    None, conn, permalink, \"inbox-email\", author, dry_run=dry_run,"),
    ("                all_results.append(res)\n                if res[\"status\"] in (\"applied\", \"dry_run\"):\n                    applied += 1\n                    cap_used += 1\n        except Exception as e:\n            logger.error(f\"  ❌ Error processing saved post: {e}\")",
     "                all_results.append(res)\n                if res[\"status\"] == \"applied\":\n                    _mark_sent()\n"
     "                if res[\"status\"] in (\"applied\", \"dry_run\"):\n                    applied += 1\n                    cap_used += 1\n        except Exception as e:\n            logger.error(f\"  ❌ Error processing saved post: {e}\")"),
    # 6-15 s between AI reads of saved posts
    ("        logger.info(f\"\\n  🔎 [{idx}/{len(records)}] Processing from file: {permalink}\")\n",
     "        if idx > 1:\n            human_delay(*HUMAN_PAGE_GAP)\n"
     "        logger.info(f\"\\n  🔎 [{idx}/{len(records)}] Processing from file: {permalink}\")\n"),
    # Brevo bulk: gap between addresses
    ("        ok = send_application_email_brevo(\n            to_email, subject, body, cv_path=cv_disk_path, attachment_name=cv_attach_name\n        )\n        if ok:\n",
     "        _wait_human_send_gap()\n"
     "        ok = send_application_email_brevo(\n            to_email, subject, body, cv_path=cv_disk_path, attachment_name=cv_attach_name\n        )\n"
     "        _mark_sent()\n        if ok:\n"),
    ('    import sys as _sys; _sys.path.insert(0, r"E:\\Claudes")\n',
     "    import sys as _sys; _sys.path.insert(0, str(_CLAUDES))\n"),
])

# ---------------- public_linkedin_browser.py ----------------
patch(PROJ / "src" / "public_linkedin_browser.py", [
    ("import subprocess\nimport time\n", "import subprocess\nimport sys\nimport time\n"),
    ('            r"C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",\n        ):',
     '            r"C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",\n'
     '            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",  # Mac\n        ):'),
    ('            r"C:\\Program Files (x86)\\Mozilla Firefox\\firefox.exe",\n        ):',
     '            r"C:\\Program Files (x86)\\Mozilla Firefox\\firefox.exe",\n'
     '            "/Applications/Firefox.app/Contents/MacOS/firefox",  # Mac\n        ):'),
    ("def _kill_listeners_on_port(port: int) -> None:\n    try:\n",
     "def _kill_listeners_on_port(port: int) -> None:\n"
     "    if sys.platform == \"darwin\":\n"
     "        try:\n"
     "            out = subprocess.run([\"lsof\", \"-nP\", f\"-iTCP:{int(port)}\", \"-sTCP:LISTEN\", \"-t\"],\n"
     "                                 capture_output=True, text=True, timeout=15).stdout or \"\"\n"
     "            for pid in [p.strip() for p in out.splitlines() if p.strip().isdigit()]:\n"
     "                subprocess.run([\"kill\", pid], capture_output=True, timeout=15)\n"
     "                logger.info(f\"  ✓ Stopped prior public-browser PID {pid} on port {port}\")\n"
     "        except Exception as e:\n"
     "            logger.warning(f\"  ⚠️ Could not clear port {port}: {e}\")\n"
     "        return\n"
     "    try:\n"),
    ('    needle = user_data.replace("/", "\\\\").lower()\n    try:\n',
     '    if sys.platform == "darwin":\n'
     '        try:\n'
     '            out = subprocess.run(["pgrep", "-f", f"--user-data-dir={user_data}"],\n'
     '                                 capture_output=True, text=True, timeout=15).stdout or ""\n'
     '            for pid in [p.strip() for p in out.splitlines() if p.strip().isdigit()]:\n'
     '                subprocess.run(["kill", pid], capture_output=True, timeout=15)\n'
     '                logger.info(f"  ✓ Stopped Edge PID {pid} using public user-data-dir")\n'
     '        except Exception as e:\n'
     '            logger.warning(f"  ⚠️ Could not clear Edge user-data processes: {e}")\n'
     '        return\n'
     '    needle = user_data.replace("/", "\\\\").lower()\n    try:\n'),
])

# ---------------- browser config: keep the Edge/Firefox scrape profiles inside this project ----------------
cfg_path = PROJ / "config" / "public_linkedin_browser.json"
cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
cfg["chrome_exe"] = "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
cfg["firefox_exe"] = "/Applications/Firefox.app/Contents/MacOS/firefox"
cfg["chrome_user_data_dir"] = str(PROJ / "public_linkedin_edge_user_data")
cfg["firefox_user_data_dir"] = str(PROJ / "public_linkedin_firefox_user_data")
cfg_path.write_text(json.dumps(cfg, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
print("updated public_linkedin_browser.json")
