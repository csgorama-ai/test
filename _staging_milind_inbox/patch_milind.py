# One-off Mac port of Milind_62 (same changes the Gomathy_72 Mac port got).
import shutil
from pathlib import Path

SRC = Path("/Volumes/Seagate/Claudes/Milind_62/src")
STAMP = ".bak_20261211"


def patch(name, pairs):
    p = SRC / name
    bak = p.with_name(p.name + STAMP)
    if not bak.exists():
        shutil.copy2(p, bak)
    text = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
    for old, new in pairs:
        n = text.count(old)
        if n == 0:
            raise SystemExit(f"{name}: not found: {old[:70]!r}")
        text = text.replace(old, new)
    p.write_text(text, encoding="utf-8")
    print(f"patched {name} ({len(pairs)} edits)")


CLAUDES_LINE = (
    'CLAUDES_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))'
    "  # parent of this project: E:\\Claudes on Windows, /Volumes/Seagate/Claudes on Mac\n"
)

# ---------------- naukri_db.py ----------------
patch("naukri_db.py", [
    ("import sqlite3\nimport os\n", "import sqlite3\nimport os\n" + CLAUDES_LINE, ),
    ('db_path = r"E:\\Claudes\\CRM\\Configs\\common_exclusions.db"',
     'db_path = os.path.join(CLAUDES_ROOT, "CRM", "Configs", "common_exclusions.db")'),
])

# ---------------- naukri_ai_gatekeeper.py ----------------
patch("naukri_ai_gatekeeper.py", [
    ("import os, re, json\nimport time\n", "import os, re, json\n" + CLAUDES_LINE + "import time\n"),
    ("import sys; sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'Script_to_run_all_LinkedIn_Instagram_scripts', 'src')))",
     "import sys\n"
     "_SUITE_SRC = os.path.join(CLAUDES_ROOT, 'Script_to_run_all_LinkedIn_Instagram_scripts', 'src')\n"
     "if not os.path.isdir(_SUITE_SRC):\n"
     "    # Mac: the same Zlinkedin modules live in the shared LinkedIn suite\n"
     "    _SUITE_SRC = os.path.join(CLAUDES_ROOT, 'LinkedIn_JobsAutomation', 'suite_scripts', 'src')\n"
     "sys.path.insert(0, os.path.abspath(_SUITE_SRC))"),
    ('db_path = r"E:\\Claudes\\CRM\\Configs\\common_exclusions.db"',
     'db_path = os.path.join(CLAUDES_ROOT, "CRM", "Configs", "common_exclusions.db")'),
    ("            try:\n                safe = clean_text.replace(\"'\", \"''\")\n                cmd = (",
     "            try:\n"
     "                if sys.platform == \"darwin\":\n"
     "                    # Mac: built-in text-to-speech\n"
     "                    _CURRENT_AUDIO_PROC = subprocess.Popen([\"say\", clean_text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
     "                    _CURRENT_AUDIO_PROC.wait()\n"
     "                    continue\n"
     "                safe = clean_text.replace(\"'\", \"''\")\n                cmd = ("),
])

# ---------------- naukri_apply_jobs.py ----------------
patch("naukri_apply_jobs.py", [
    ("import os\nimport socket\n", "import os\n" + CLAUDES_LINE + "import socket\nimport random\n"),
    ("FIREFOX_MARIONETTE_PORT = 2828\n",
     "# Own Marionette port on Mac: 2828 Sandeep Naukri/LinkedIn, 2829 Gomathy, 2830 Twitter,\n"
     "# 2831 Instagram/Excis -> 2832 Milind, so runs can never attach to each other.\n"
     "FIREFOX_MARIONETTE_PORT = 2832\n"),
    ('    r"C:\\Program Files (x86)\\Mozilla Firefox\\firefox.exe",\n]',
     '    r"C:\\Program Files (x86)\\Mozilla Firefox\\firefox.exe",\n'
     '    "/Applications/Firefox.app/Contents/MacOS/firefox",  # Mac\n]'),
    # human-speed constants (Claudes/AGENTS.md section 3), same as Gomathy
    ("logger = logging.getLogger(__name__)\nlogger.setLevel(logging.INFO)\n",
     "logger = logging.getLogger(__name__)\n\n\n"
     "# ---------------------------------------------------------------------------------------------------\n"
     "# Human-speed rule (Claudes/AGENTS.md section 3, 2026-12-09): every network action at human pace.\n"
     "# 60-150 s between applications, 6-15 s per page load (constants below).\n"
     "HUMAN_GAP_AFTER_APPLY = (60, 150)\n"
     "HUMAN_PAGE_LOAD = (6, 15)\n"
     "_last_applied_seen = {\"n\": 0}\n\n\n"
     "def human_page_wait():\n"
     "    time.sleep(random.uniform(*HUMAN_PAGE_LOAD))\n\n\n"
     "def human_gap_before_next_job(jobs_applied_now):\n"
     "    \"\"\"Before opening the next job: a long human pause if the previous job was an application.\"\"\"\n"
     "    if jobs_applied_now > _last_applied_seen[\"n\"]:\n"
     "        secs = random.uniform(*HUMAN_GAP_AFTER_APPLY)\n"
     "        logger.info(f\"Human pace: waiting {secs:.0f}s before the next job (after an application)\")\n"
     "        time.sleep(secs)\n"
     "    _last_applied_seen[\"n\"] = jobs_applied_now\n\n\n"
     "def human_type(el, text):\n"
     "    \"\"\"Type key by key (60-140 ms per key).\"\"\"\n"
     "    for ch in str(text or \"\"):\n"
     "        el.send_keys(ch)\n"
     "        time.sleep(random.uniform(0.06, 0.14))\n"
     "logger.setLevel(logging.INFO)\n"),
    # Mac speech
    ("            safe = clean_text.replace(\"'\", \"''\")\n            # CREATE_NO_WINDOW",
     "            if sys.platform == \"darwin\":\n"
     "                # Mac: built-in text-to-speech\n"
     "                _last_audio_proc = subprocess.Popen([\"say\", clean_text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
     "                return\n"
     "            safe = clean_text.replace(\"'\", \"''\")\n            # CREATE_NO_WINDOW"),
    # geckodriver cache on Mac
    ('wdm_path = os.path.join(os.environ.get("USERPROFILE", r"C:\\Users\\HP"), ".wdm")',
     'wdm_path = os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), ".wdm")'),
    ('glob.glob(os.path.join(wdm_path, "**", "geckodriver.exe"), recursive=True)',
     'glob.glob(os.path.join(wdm_path, "**", "geckodriver.exe" if os.name == "nt" else "geckodriver"), recursive=True)'),
    # pin the Marionette port in the profile, then launch
    ("    os.makedirs(FIREFOX_PROFILE_DIR, exist_ok=True)\n    start_url = start_url or os.environ.get(\"NAUKRI_URL\")",
     "    _ensure_firefox_marionette_port(FIREFOX_PROFILE_DIR)\n    start_url = start_url or os.environ.get(\"NAUKRI_URL\")"),
    ("def connect_to_firefox(start_url):\n",
     "def _ensure_firefox_marionette_port(profile_dir=None):\n"
     "    \"\"\"Pin this profile's Marionette port (user.js) so it never collides with the other projects.\"\"\"\n"
     "    root = profile_dir or FIREFOX_PROFILE_DIR\n"
     "    os.makedirs(root, exist_ok=True)\n"
     "    user_js = os.path.join(root, \"user.js\")\n"
     "    line = f'user_pref(\"marionette.port\", {FIREFOX_MARIONETTE_PORT});'\n"
     "    try:\n"
     "        existing = open(user_js, \"r\", encoding=\"utf-8\").read() if os.path.isfile(user_js) else \"\"\n"
     "        if line not in existing:\n"
     "            kept = [l for l in existing.splitlines() if \"marionette.port\" not in l]\n"
     "            with open(user_js, \"w\", encoding=\"utf-8\") as f:\n"
     "                f.write(\"\\n\".join(kept + [line]) + \"\\n\")\n"
     "    except Exception as e:\n"
     "        logger.warning(f\"Could not set Marionette port in user.js: {e}\")\n\n\n"
     "def connect_to_firefox(start_url):\n"),
    # E:\Claudes -> CLAUDES_ROOT
    ('import sys as _sys; _sys.path.insert(0, r"E:\\Claudes")',
     'import sys as _sys; _sys.path.insert(0, CLAUDES_ROOT)'),
    ("base_claudes = r'E:\\Claudes'", "base_claudes = CLAUDES_ROOT"),
    ("suite_path = r'E:\\Claudes\\Script_to_run_all_LinkedIn_Instagram_scripts'",
     'suite_path = os.path.join(CLAUDES_ROOT, "Script_to_run_all_LinkedIn_Instagram_scripts")'),
    ('if r"E:\\Claudes" not in sys.path: sys.path.append(r"E:\\Claudes")',
     'if CLAUDES_ROOT not in sys.path: sys.path.append(CLAUDES_ROOT)'),
    # key-by-key login typing
    ("                        visible_email.clear()\n                        visible_email.send_keys(email)",
     "                        visible_email.clear()\n                        human_type(visible_email, email)"),
    ("                        visible_pass.clear()\n                        visible_pass.send_keys(password)",
     "                        visible_pass.clear()\n                        human_type(visible_pass, password)"),
    # human pace: search pages and job pages
    ("                driver.get(current_page_url)\n                time.sleep(5)\n",
     "                driver.get(current_page_url)\n                human_page_wait()\n"),
    ("                    play_audio(f\"Opening Job Page: {url}\")\n                    driver.get(url)\n                    time.sleep(4)\n",
     "                    play_audio(f\"Opening Job Page: {url}\")\n                    human_gap_before_next_job(jobs_applied)\n"
     "                    driver.get(url)\n                    human_page_wait()\n"),
])
