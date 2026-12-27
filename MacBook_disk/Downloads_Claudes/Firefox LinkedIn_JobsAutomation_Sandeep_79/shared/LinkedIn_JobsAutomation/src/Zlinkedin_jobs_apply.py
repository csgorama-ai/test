import os, re
import time
import random
import fitz # PyMuPDF
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

import sys; sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'suite_scripts', 'src')))
# Windows cp1252 consoles raise UnicodeEncodeError on emoji status lines and abort the card.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import logging
from Zlinkedin_config import logger, SCRIPT_DIR
logger.setLevel(logging.WARNING)
from Zlinkedin_db import init_jobs_db, already_applied, already_applied_by_title, record_job_application, get_next_page, advance_page, get_faq_answer, get_all_faq_questions, save_faq_answer, init_faq_db, get_easy_apply_resume, save_easy_apply_resume
from Zlinkedin_utils import human_delay
from Zlinkedin_prompts import suite_nvidia_chat

# This file lives in LinkedIn_JobsAutomation (not the suite SCRIPT_DIR).
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
JOBS_PAGE_SCREENSHOT_DIR = os.path.join(PROJECT_DIR, "jobs_page_screenshots")

# Set at end of each apply cycle so the suite closing audio can announce the count.
LAST_CYCLE_APPLIED_COUNT = 0
# Set True when LinkedIn shows "You reached today's Easy Apply limit".
LAST_CYCLE_EASY_APPLY_LIMIT = False
PAGES_PER_CYCLE = 1  # Halved from 2 pages per keyword after a LinkedIn warning
# LinkedIn results go sparse/empty past early pages — never dig deeper than this.
MAX_SEARCH_PAGE = 10
MAX_JOBS_PER_CYCLE = 20  # LinkedIn is showing a limit warning; stop the cycle at 20 successful applications
MIN_JOBS_PER_CYCLE = 2  # Cycle counts as successful only with at least this many submits
# Per cycle: first N Easy Apply jobs skip fitment/suitability (proof applies).
# Only a successful submit consumes a slot; no-button / external / dropdown-skip do not.
FORCE_APPLY_TARGET = 1  # Wave 1 only (Firefox runner zeroes this for waves 2–5)
# Optional pacing (callers like Sandeep set these before run_task_jobs_apply).
# SCOPE_FRACTION shrinks keywords / category caps / card scan relative to the
# already-reduced cycle (keyword half-list). 1.0 = unchanged.
SCOPE_FRACTION = 1.0
MAX_CARDS_PER_CYCLE = 60
PAGE_NAV_COOLDOWN_MIN = 2.0  # after search-results page / keyword navigation
PAGE_NAV_COOLDOWN_MAX = 3.0
POST_APPLY_COOLDOWN_MIN = 0.0  # after each successful Easy Apply (0 = none)
POST_APPLY_COOLDOWN_MAX = 0.0
JOB_OPEN_COOLDOWN_MIN = 4.0  # after clicking a job card / opening dedicated view settle
JOB_OPEN_COOLDOWN_MAX = 7.0


import threading
import queue

_AUDIO_QUEUE = queue.Queue(maxsize=20)
_AUDIO_WORKER_THREAD = None
_AUDIO_LOCK = threading.Lock()
_CURRENT_AUDIO_PROC = None

def _audio_worker_loop():
    global _CURRENT_AUDIO_PROC
    import subprocess
    while True:
        try:
            clean_text = _AUDIO_QUEUE.get()
            if clean_text is None:
                break
            try:
                import winsound
                winsound.Beep(880, 120)
                winsound.Beep(1175, 140)
            except Exception:
                pass

            try:
                safe = clean_text.replace("'", "''")
                cmd = (
                    "Add-Type -AssemblyName System.Speech; "
                    f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    f"$s.Rate = 1; "
                    f"$s.Speak('{safe}')"
                )
                _CURRENT_AUDIO_PROC = subprocess.Popen(
                    ["powershell", "-NoProfile", "-Command", cmd],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                _CURRENT_AUDIO_PROC.wait()
            except Exception:
                pass
            finally:
                _CURRENT_AUDIO_PROC = None
                try:
                    _AUDIO_QUEUE.task_done()
                except Exception:
                    pass
        except Exception:
            pass

def _ensure_audio_worker():
    global _AUDIO_WORKER_THREAD
    with _AUDIO_LOCK:
        if _AUDIO_WORKER_THREAD is None or not _AUDIO_WORKER_THREAD.is_alive():
            _AUDIO_WORKER_THREAD = threading.Thread(target=_audio_worker_loop, daemon=True, name="LinkedInAudioWorker")
            _AUDIO_WORKER_THREAD.start()

def play_audio(action_desc="Action Alert"):
    """
    Queue speech alert to play sequentially in a single worker thread.
    Prevents concurrent speech processes, eliminating audio echo / overlapping voice.
    """
    try:
        logger.info(f"🔊 VERBAL AUDIO ALERT: {action_desc}")
        clean_text = re.sub(r'https?://\S+', '', action_desc)
        clean_text = re.sub(r'[/_:-]+', ' ', clean_text).strip()
        if not clean_text:
            clean_text = "Action Alert"

        _ensure_audio_worker()

        # If backlog accumulated, drop older items to keep only fresh alerts
        while _AUDIO_QUEUE.qsize() > 2:
            try:
                _AUDIO_QUEUE.get_nowait()
                _AUDIO_QUEUE.task_done()
            except Exception:
                break

        _AUDIO_QUEUE.put_nowait(clean_text)
    except Exception as e:
        logger.warning(f"Audio playback error: {e}")


def _jobs_applied_phrase(n):
    word = "job" if n == 1 else "jobs"
    return f"Applied to {n} {word}."

def extract_cv_text():
    # Priority 1: Clean September 2026 text file
    txt_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CV", "Profile_Sandeep_Sep26.txt")
    if os.path.exists(txt_path):
        try:
            with open(txt_path, "r", encoding="utf-8-sig") as f:
                content = f.read().strip()
                if content: return content
        except Exception:
            pass

    # Priority 2: Direct docx extraction
    _shared = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    docx_path = os.path.join(_shared, "Job_Application_FAQs", "Profile Sandeep Sep26.docx")
    if not os.path.exists(docx_path):
        docx_path = r"E:\Claudes\Job_Application_FAQs\Profile Sandeep Sep26.docx"
    if os.path.exists(docx_path):
        try:
            import zipfile, xml.etree.ElementTree as ET
            with zipfile.ZipFile(docx_path) as z:
                xml_content = z.read("word/document.xml")
                tree = ET.fromstring(xml_content)
                texts = [node.text for node in tree.iter() if node.tag.endswith("}t") and node.text]
                return "\n".join(texts).strip()
        except Exception:
            pass

    # Priority 3: Fallback to PDF
    cv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CV", "Profile SandeepJain.pdf")
    if not os.path.exists(cv_path):
        logger.error(f"CV not found at {cv_path}")
        return ""
    try:
        doc = fitz.open(cv_path)
        text = ""
        for page in doc:
            text += page.get_text()
        return text
    except Exception as e:
        logger.error(f"Error reading CV: {e}")
        return ""

_TITLE_SUITABILITY_CACHE = {}

def _kw_matches(kw, text):
    if not kw or not text:
        return False
    kw_clean = kw.strip().lower()
    if not kw_clean:
        return False
    # Safeguard: Do not treat 'associate' as an exclusion if the role is an executive title
    # (e.g. 'Associate Director', 'Associate Vice President', 'AVP')
    if kw_clean == "associate" and re.search(r'\bassociate\s+(?:director|vp|vice\s+president)\b', text, re.IGNORECASE):
        return False
    # Safeguard: Do not treat 'executive' as an exclusion if the role is 'Chief Executive Officer'
    if kw_clean == "executive" and re.search(r'\bchief\s+executive\b', text, re.IGNORECASE):
        return False
    # Use boundary matching so short words like 'rf' or 'chip' don't match substrings like 'transformational'
    pattern = r'(?<![a-zA-Z0-9])' + re.escape(kw_clean) + r'(?![a-zA-Z0-9])'
    return bool(re.search(pattern, text.lower()))

def _get_gatekeeper_keywords():
    import json
    import os
    _lja = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    _shared = os.path.abspath(os.path.join(_lja, ".."))
    config_path = os.path.join(_lja, "config", "common_keywords.json")
    exclusions_path = os.path.join(_lja, "config", "exclusion_keywords.json")
    if not os.path.exists(config_path):
        config_path = r"e:\Claudes\LinkedIn_JobsAutomation\config\common_keywords.json"
    if not os.path.exists(exclusions_path):
        exclusions_path = r"e:\Claudes\LinkedIn_JobsAutomation\config\exclusion_keywords.json"
    exclusions = []
    inclusions = []
    excluded_companies = []
    try:
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8-sig") as _cf:
                _c = json.load(_cf)
                inclusions = _c.get("included_keywords", [])
                
        if os.path.exists(exclusions_path):
            with open(exclusions_path, "r", encoding="utf-8-sig") as _ef:
                _e = json.load(_ef)
                exclusions = _e.get("excluded_keywords", [])
    except Exception as e:
        logger.warning(f"Could not load keywords config: {e}")

    try:
        import sqlite3
        db_path = os.path.join(_shared, "CRM", "Configs", "common_exclusions.db")
        if not os.path.exists(db_path):
            db_path = r"E:\Claudes\CRM\Configs\common_exclusions.db"
        if os.path.exists(db_path):
            with sqlite3.connect(db_path) as conn:
                cur = conn.cursor()
                cur.execute("SELECT company_name FROM excluded_companies")
                excluded_companies = [row[0] for row in cur.fetchall()]
    except Exception as e:
        logger.warning(f"Could not load excluded companies from DB: {e}")

    default_exclusions = [
        "insurance", "manufacturing", "gaming", "creative", "creative director", "art director", "graphic", "animation", "animator", "video", "vfx",
            "audio", "copywriter", "content writer", "ui/ux", "visual designer", "fashion", "game designer",
            "game artist", "3d artist", "producer", "semiconductor", "vlsi", "hardware", "embedded", "firmware",
            "mechatronics", "mechanical", "civil", "structural", "electronics", "electrical", "chip", "asic",
            "fpga", "dft", "eda", "rf", "rtl", "pcb", "cad", "physical design", "sales", "sales director",
            "business development", "bde", "account executive", "inside sales", "lead generation", "pre-sales",
            "telemarketing", "customer support", "customer care", "bpo", "call center", "telecaller", "recruiter",
            "talent acquisition", "hr generalist", "hr manager", "hrbp", "payroll", "human resources", "hcm",
            "people operations", "accountant", "chartered accountant", "accounts payable", "accounts receivable",
            "tax", "taxation", "auditor", "financial", "financial analyst", "equity research", "trader", "investment banker",
            "underwriter", "medical", "doctor", "physician", "nurse", "clinical", "pharma", "pharmacist",
            "biotech", "biotechnology", "hospitality", "hotel", "restaurant", "chef", "food", "beverage",
            "aviation", "pilot", "cabin crew", "flight", "maritime", "shipping operations", "education",
            "teacher", "lecturer", "professor", "principal", "dean", "tutor", "academic", "pastoral",
            "legal", "lawyer", "advocate", "paralegal", "counsel", "compliance officer", "supply chain manager",
            "logistics manager", "warehouse manager", "procurement specialist", "buyer", "inventory manager",
            "real estate", "property manager", "broker", "leasing", "intern", "internship", "trainee",
            "entry level", "fresher", "junior developer", "graduate trainee", "apprentice", "sap",
            "architect", "executive", "architecture", "java", "engineer", "erp", "python", "bank", "banking", "fund", "accounting", "engineering", "institute", "operations"
        ]
    exclusions.extend(default_exclusions)

    if not inclusions:
        inclusions = [
            "delivery director", "director - delivery", "director of delivery", "head of delivery",
            "global delivery manager", "global delivery director", "service delivery director",
            "account delivery director", "program director", "director - program management",
            "director of program management", "director - project management", "director of project management",
            "senior program manager", "technical program management director", "head of pmo",
            "portfolio director", "head of operations", "director - operations", "director of operations",
            "chief operating officer", "coo", "vp operations", "general manager - operations",
            "head of gcc", "gcc director", "head of india operations", "offshore delivery head",
            "telecom delivery", "oss/bss delivery", "billing transformation director", "practice head"
        ]

    return exclusions, inclusions, excluded_companies

def _parse_ai_decision(res):
    """'SUITABLE', 'PARTIAL', 'UNSUITABLE' or 'UNCLEAR' from the gatekeeper AI reply."""
    res_upper = (res or "").upper()
    m = re.search(r'DECISION\s*:\s*\[?\s*(UNSUITABLE|SUITABLE|PARTIAL)', res_upper)
    if m:
        return m.group(1)
    for decision in ("UNSUITABLE", "PARTIAL", "SUITABLE"):
        if decision in res_upper:
            return decision
    return "UNCLEAR"

def is_job_suitable(title, cv_text=None, job_description="", company_name=""):
    """
    Evaluates whether a job is suitable for Sandeep Jain based strictly on his resume.
    NEVER relies on LinkedIn's internal match algorithm ('Job match is high' / 'Job match is low'),
    which is frequently inaccurate (e.g. marking entry-level sales as high match).
    Strictly relies on our own 3-tier AI gatekeeper.
    
    Architecture (3 Tiers):
    1. Definite Exclusion: Excluded keywords for instant rejection (0ms, bypasses AI).
    2. Definite Inclusion: Included keywords for instant acceptance (0ms, bypasses AI).
    3. The Rest -> AI Analysis: All other jobs are analyzed by our own AI (NVIDIA NIM / DeepSeek)
       using both the job title and job description snippet against Sandeep Jain's resume.
       Whenever in doubt we apply: only a clear UNSUITABLE skips the job; SUITABLE, PARTIAL (gray zone),
       unclear replies and AI errors are all applied to.
    """
    if not title or title.strip().lower() in ["unknown", "unknown title", ""]:
        # If title is unknown, but job description is present, evaluate description
        if job_description and len(job_description.strip()) > 50:
            logger.info("Gatekeeper: Title is unknown, but job description is present -> evaluating with AI...")
            title_clean = "Unknown Title"
        else:
            return False, "Unknown title and no description available"
    else:
        title_clean = title.strip()

    title_lower = title_clean.lower()

    exclusions, inclusions, excluded_companies = _get_gatekeeper_keywords()

    if company_name:
        company_lower = company_name.strip().lower()
        for exc_comp in excluded_companies:
            if exc_comp.lower() in company_lower:
                res = (False, f"Company Excluded: '{exc_comp}'")
                logger.info(f"Gatekeeper [Company Exclusion]: '{company_name}' rejected due to '{exc_comp}'")
                return res

        try:
            import sqlite3
            import os
            _shared = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
            db_path = os.path.join(_shared, "CRM", "Configs", "common_exclusions.db")
            if not os.path.exists(db_path):
                db_path = r"E:\Claudes\CRM\Configs\common_exclusions.db"
            if os.path.exists(db_path):
                with sqlite3.connect(db_path) as conn:
                    cur = conn.cursor()
                    cur.execute("SELECT apply_count FROM company_apply_counts WHERE company_name COLLATE NOCASE = ?", (company_name.strip(),))
                    row = cur.fetchone()
                    if row and row[0] >= 3:
                        res = (False, f"Company Apply Limit Reached ({row[0]} times)")
                        logger.info(f"Gatekeeper [Company Limit]: '{company_name}' rejected (applied {row[0]} times)")
                        return res
        except Exception as e:
            logger.warning(f"Could not check company apply counts: {e}")

    if title_lower in _TITLE_SUITABILITY_CACHE and not job_description:
        return _TITLE_SUITABILITY_CACHE[title_lower]


    # GenAI Override: Never exclude GenAI / Gen AI / Generative AI jobs regardless of other keywords
    GENAI_OVERRIDE_TERMS = ["gen ai", "genai", "generative ai", "gen-ai"]
    is_genai_job = any(term in title_lower for term in GENAI_OVERRIDE_TERMS)
    if is_genai_job:
        logger.info(f"Gatekeeper [GenAI Override]: '{title_clean}' contains GenAI keyword — skipping all exclusions.")

    # Tier 1: Definite Exclusion (Instant rejection) — skipped for GenAI jobs
    if title_clean != "Unknown Title" and not is_genai_job:
        for excl in exclusions:
            if _kw_matches(excl, title_clean):
                res = (False, f"Definite Exclusion: '{excl}'")
                logger.info(f"Gatekeeper [Definite Exclusion]: '{title_clean}' rejected due to '{excl}'")
                _TITLE_SUITABILITY_CACHE[title_lower] = res
                return res

    # Tier 2: Definite Inclusion (Instant acceptance)
    if title_clean != "Unknown Title":
        for inc in inclusions:
            if _kw_matches(inc, title_clean):
                res = (True, f"Definite Inclusion: '{inc}'")
                logger.info(f"Gatekeeper [Definite Inclusion]: '{title_clean}' accepted due to '{inc}'")
                _TITLE_SUITABILITY_CACHE[title_lower] = res
                return res

    # Tier 3: The Rest -> Analyzed by OUR OWN AI against Resume
    logger.info(f"Gatekeeper [Our AI Analysis]: '{title_clean}' -> evaluating with our own AI against CV...")
    try:
        from Zlinkedin_prompts import suite_nvidia_chat
        if not cv_text:
            cv_text = extract_cv_text()

        desc_snippet = ""
        if job_description:
            clean_desc = " ".join(job_description.split())
            desc_snippet = f"\n\nJob Description Snippet:\n{clean_desc[:1500]}"

        prompt = (
            f"Job Title: {title_clean}"
            f"{desc_snippet}\n\n"
            f"Is this job suitable for Sandeep Jain to apply to based on his career background in the resume?"
        )
        sys_prompt = (
            f"You are an expert executive recruitment gatekeeper for Sandeep Jain.\n"
            f"You MUST decide whether a job is suitable for Sandeep Jain based STRICTLY on his resume below.\n"
            f"Do NOT rely on or assume any match score from LinkedIn or third-party platforms; evaluate independently.\n\n"
            f"Resume:\n{cv_text}\n\n"
            f"EVALUATION CRITERIA:\n"
            f"- SUITABLE: Senior leadership roles aligned with Sandeep Jain's 25+ years in IT Delivery Management, Telecom OSS/BSS, Program Management, IT Operations, GCC Operations, PMP, and Digital/Cloud Transformation (e.g. Director, Head of Delivery, Program Director, VP Operations, Senior PMO, etc.).\n"
            f"- PARTIAL: Gray-zone roles that overlap with part of his background but not all of it (e.g. adjacent domain or function, seniority one level off, some listed skills missing). Applying costs nothing, so WHENEVER IN DOUBT choose PARTIAL, not UNSUITABLE.\n"
            f"- UNSUITABLE (only when CLEARLY a mismatch): Junior, entry-level, non-leadership roles (e.g. Sales Associate, Intern, Developer, Junior Analyst), or domains outside his career experience (e.g. Retail Sales, Culinary/Chef, Hospitality, Fashion, Civil/Mechanical, Aviation, Medical, Creative Art, etc.).\n"
            f"- UNSUITABLE: Roles that primarily require deep technical platform/tooling expertise NOT present in Sandeep Jain's resume — specifically roles demanding hands-on experience with Snowflake, Databricks, dbt, Spark, GCP BigQuery, Azure Synapse, AWS Redshift/SageMaker, LLM fine-tuning, MLOps pipelines, or data engineering/AI research. If the JD requires 5+ years of any such platform as a core requirement, mark UNSUITABLE even if the title sounds like leadership (e.g. 'Enterprise AI Strategy Sr. Manager', 'Data Platform Head', 'Chief Data Architect').\n"
            f"- Reply strictly in the format: DECISION: [SUITABLE, PARTIAL or UNSUITABLE] followed by 1 concise reason sentence."
        )
        res_tuple = suite_nvidia_chat(prompt, system_prompt=sys_prompt)
        res = res_tuple[0] if isinstance(res_tuple, tuple) else res_tuple
        
        # Parse decision: only a clear UNSUITABLE skips the job; SUITABLE, PARTIAL and unclear replies are applied to
        decision = _parse_ai_decision(res)
        is_suit = decision != "UNSUITABLE"

        # Clean reason string
        reason_lines = [l.strip() for l in res.splitlines() if l.strip() and not l.strip().upper().startswith("DECISION:")]
        reason_summary = reason_lines[0] if reason_lines else res.strip()
        reason_summary = (reason_summary[:100] + '...') if len(reason_summary) > 100 else reason_summary

        res_pair = (is_suit, f"AI Decision ({decision}): {reason_summary}")
        logger.info(f"Gatekeeper [Our AI Result]: '{title_clean}' -> {decision} ({reason_summary})")
        if not job_description:
            _TITLE_SUITABILITY_CACHE[title_lower] = res_pair
        return res_pair
    except Exception as e:
        logger.warning(f"NVIDIA API failed for '{title_clean}': {e}. Falling back to DeepSeek...")
        try:
            import requests, json
            _shared = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
            _ds = os.path.join(_shared, "keysai", "deepseek_key.json")
            if not os.path.exists(_ds):
                _ds = r"E:\Claudes\keysai\deepseek_key.json"
            with open(_ds, "r", encoding="utf-8-sig") as f:
                ds_data = json.load(f)
            api_key = ds_data.get("api_key", "").strip()
            base_url = ds_data.get("base_url", "https://api.deepseek.com/v1").strip()
            model = ds_data.get("model", "deepseek-chat").strip()
            
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.1
            }
            headers = {"Authorization": f"Bearer {api_key}"}
            endpoint = f"{base_url.rstrip('/')}/chat/completions" if not base_url.endswith("/chat/completions") else base_url
            
            resp = requests.post(endpoint, headers=headers, json=payload, timeout=30)
            data = resp.json()
            if "choices" in data and len(data["choices"]) > 0:
                res = data["choices"][0]["message"]["content"].strip()
                decision = _parse_ai_decision(res)
                is_suit = decision != "UNSUITABLE"
                
                reason_lines = [l.strip() for l in res.splitlines() if l.strip() and not l.strip().upper().startswith("DECISION:")]
                reason_summary = reason_lines[0] if reason_lines else res.strip()
                reason_summary = (reason_summary[:100] + '...') if len(reason_summary) > 100 else reason_summary
                
                res_pair = (is_suit, f"DeepSeek Decision ({decision}): {reason_summary}")
                logger.info(f"Gatekeeper [DeepSeek Fallback Result]: '{title_clean}' -> {decision} ({reason_summary})")
                if not job_description:
                    _TITLE_SUITABILITY_CACHE[title_lower] = res_pair
                return res_pair
            else:
                # No AI verdict means the AI did not rule the job out: apply (exclusion keywords already passed)
                logger.error(f"DeepSeek API returned no choices: {data}")
                return (True, f"DeepSeek check error: No choices (applying, not ruled out)")
        except Exception as ds_e:
            logger.error(f"DeepSeek fallback also failed for '{title_clean}': {ds_e}")
            res_pair = (True, f"AI check error (applying, not ruled out): {e} | DeepSeek error: {ds_e}")
            return res_pair

def _linkedin_search_keywords_list_index(day=None):
    """Map calendar day → rotating list index 0..2 (day 1→0, 2→1, 3→2, 4→0, …)."""
    import datetime
    if day is None:
        day = datetime.date.today().day
    return (int(day) - 1) % 3


def _load_linkedin_search_keywords_from_config(config_data):
    """Pick today's rotating search list (3 lists by day-of-month).

    search_keywords_lists[0/1/2] rotate so consecutive days use different
    search criteria (reduces repeated job cards). Falls back to flat
    search_keywords when the lists are missing. Naukri and other portals
    still use the full search_keywords union from the same JSON.
    """
    lists = config_data.get("search_keywords_lists") or []
    valid = (
        isinstance(lists, list)
        and len(lists) >= 3
        and all(isinstance(x, list) and x for x in lists[:3])
    )
    if valid:
        import datetime
        day = datetime.date.today().day
        idx = _linkedin_search_keywords_list_index(day)
        chosen = list(lists[idx])
        logger.info(
            f"LinkedIn keyword rotation: day {day} → list {idx + 1}/3 "
            f"({len(chosen)} keywords)."
        )
        print(
            f"LinkedIn keyword rotation: day {day} → list {idx + 1}/3 "
            f"({len(chosen)} keywords)."
        )
        return chosen
    return list(config_data.get("search_keywords") or [])


def _linkedin_search_keywords_this_cycle(search_keywords):
    """Apply SCOPE_FRACTION to today's already-rotated keyword list.

    Day-of-month rotation is done in _load_linkedin_search_keywords_from_config
    (list 1/2/3). This only shrinks the active list when SCOPE_FRACTION < 1.0.
    """
    base = list(search_keywords or [])
    if SCOPE_FRACTION < 1.0 and base:
        n = max(1, int(round(len(base) * SCOPE_FRACTION)))
        return base[:n]
    return base


def run_task_jobs_apply(driver):
    import datetime
    session_start_time_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    session_start_time_utc = datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    global LAST_CYCLE_APPLIED_COUNT, LAST_CYCLE_EASY_APPLY_LIMIT
    LAST_CYCLE_APPLIED_COUNT = 0
    LAST_CYCLE_EASY_APPLY_LIMIT = False
    submitted_count = 0
    # First FORCE_APPLY_TARGET Easy Apply submits this cycle skip fitment (proof applies).
    force_apply_remaining = max(0, int(FORCE_APPLY_TARGET or 0))
    force_apply_done = 0
    logger.info(
        f"Starting Job Application Task (force-apply first {force_apply_remaining}; "
        f"success needs ≥{MIN_JOBS_PER_CYCLE} applies this cycle)"
    )
    play_audio("Starting LinkedIn Jobs Apply")
    cv_text = extract_cv_text()
    if not cv_text:
        logger.error("No CV text available. Cannot generate AI answers. Aborting.")
        play_audio("Jobs apply aborted. No CV found.")
        return False
        
    conn = init_jobs_db()

    # Ensure we are on a LinkedIn jobs tab (search or detail).
    found_jobs_tab = False
    logger.debug(f'Window handles: {driver.window_handles}')
    for handle in driver.window_handles:
        driver.switch_to.window(handle)
        cur = (driver.current_url or "").lower()
        logger.debug(f'Switched to window {handle}, current URL: {driver.current_url}')
        if "linkedin.com" in cur and ("/jobs/" in cur or "jobs/search" in cur):
            found_jobs_tab = True
            break

    if not found_jobs_tab:
        # Recover instead of aborting — retries often land off the jobs search URL.
        recover_url = (
            os.environ.get("LINKEDIN_JOBS_START_URL")
            or "https://www.linkedin.com/jobs/search/?f_LF=f_AL&f_AL=true&geoId=102713980&sortBy=DD"
        )
        logger.warning(f"No jobs tab found — navigating to {recover_url}")
        try:
            if driver.window_handles:
                driver.switch_to.window(driver.window_handles[0])
            driver.get(recover_url)
            human_delay(3, 4)
            found_jobs_tab = "linkedin.com" in (driver.current_url or "").lower()
        except Exception as e:
            logger.error(f"Jobs tab recovery failed: {e}")
            found_jobs_tab = False

    if not found_jobs_tab:
        logger.error("Could not find a tab with jobs search open.")
        play_audio("Jobs apply aborted. Jobs search tab not found.")
        return False

    # -- PAGE NAVIGATION ------------------------------------------------------
    import re as _re
    import urllib.parse as _urlparse

    start_page = 1 # get_next_page(conn)
    jobs_processed = 0
    pages_visited = []
    cards_scanned = 0
    serial_base = 0
    job_decisions = []
    # Defaults so an empty first page / all-continue path cannot UnboundLocalError
    # at end-of-cycle report / page advance.
    jobs_on_page = 0
    pagination_page_ui = None
    screenshot_path = None
    navigation_confirmed = False
    target_page = start_page
    unique_cards = []
    disp = {
        "applied": 0,
        "already_in_db": 0,
        "duplicate_title": 0,
        "excluded": 0,
        "promoted": 0,
        "already_applied_badge": 0,
        "external_card": 0,
        "external_button": 0,
        "no_button": 0,
        "low_match": 0,
        "failed": 0,
        "click_failed": 0,
        "other": 0,
        "not_evaluated": 0,
    }

    import json
    search_keywords = []
    try:
        _kw = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "config", "common_keywords.json"
        )
        _kw = os.path.abspath(_kw)
        if not os.path.exists(_kw):
            _kw = r'e:\Claudes\LinkedIn_JobsAutomation\config\common_keywords.json'
        with open(_kw, 'r', encoding='utf-8-sig') as f:
            _kw_data = json.load(f)
        search_keywords = _load_linkedin_search_keywords_from_config(_kw_data)
    except Exception as e:
        logger.warning(f"Could not load search_keywords from common config: {e}")
        category_limits = {}
    full_keyword_count = len(search_keywords)
    search_keywords = _linkedin_search_keywords_this_cycle(search_keywords)
    if search_keywords and full_keyword_count != len(search_keywords):
        keyword_list = ", ".join(search_keywords)
        reduce_note = f"list scope {SCOPE_FRACTION:.0%}"
        print(
            f"LinkedIn search reduced ({reduce_note}): {len(search_keywords)} of "
            f"{full_keyword_count} keywords this cycle ({keyword_list})."
        )
        logger.warning(
            f"LinkedIn search reduced ({reduce_note}): {len(search_keywords)} of "
            f"{full_keyword_count} keywords this cycle: {search_keywords}"
        )
    category_limits = {}
    try:
        _cl = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "config", "category_limits.json"
        )
        _cl = os.path.abspath(_cl)
        if not os.path.exists(_cl):
            _cl = r'e:\Claudes\LinkedIn_JobsAutomation\config\category_limits.json'
        with open(_cl, 'r', encoding='utf-8-sig') as f:
            category_limits = json.load(f)
    except Exception as e:
        logger.warning(f"Could not load category_limits from config: {e}")
        category_limits = {}

    category_jobs_applied = {}
    jobs_account = (os.environ.get("LINKEDIN_JOBS_ACCOUNT") or "primary").strip() or "primary"
    resume_requested = os.environ.get("LINKEDIN_EASY_APPLY_RESUME", "").strip().lower() in ("1", "true", "yes")
    start_keyword = None
    if resume_requested:
        saved_page, saved_keyword, saved_by = get_easy_apply_resume(conn)
        start_page = saved_page or 1
        start_keyword = saved_keyword
        print(
            f"Resuming Easy Apply for {jobs_account} at results page {start_page}"
            f"{', keyword ' + start_keyword if start_keyword else ', from the first keyword in this cycle'}"
            f" (cursor last set by {saved_by or 'nobody'})."
        )
    else:
        print(f"Easy Apply for {jobs_account} starts at results page {start_page}.")

    # Clamp stale deep cursors (e.g. page 51) back into the allowed window.
    max_page = max(1, int(MAX_SEARCH_PAGE or 10))
    if start_page > max_page:
        msg = (
            f"Resume page {start_page} exceeds MAX_SEARCH_PAGE={max_page} — "
            f"wrapping to page 1 with the next keyword."
        )
        print(msg, flush=True)
        logger.warning(msg)
        if start_keyword and start_keyword in search_keywords:
            _idx = search_keywords.index(start_keyword)
            start_keyword = (
                search_keywords[_idx + 1] if _idx + 1 < len(search_keywords) else None
            )
        else:
            start_keyword = None
        start_page = 1
        try:
            save_easy_apply_resume(conn, start_page, start_keyword, jobs_account)
        except Exception:
            pass

    total_pages = len(search_keywords) * PAGES_PER_CYCLE
    
    last_announced_percent = 0
    resume_page = start_page
    resume_keyword = start_keyword
    capped = False
    last_finished_keyword = None
    # Per-keyword page cursor: each keyword walks pages 1..MAX_SEARCH_PAGE, then
    # the next keyword starts again at page 1 (never dig past max_page).
    keyword_page = {kw: start_page if (start_keyword and kw == start_keyword) else 1
                    for kw in search_keywords}
    if not start_keyword:
        # Fresh cycle: first keyword continues from start_page; others from 1.
        if search_keywords:
            keyword_page[search_keywords[0]] = start_page
    pending_start = (start_keyword or "").strip()
    if pending_start and not any(k.lower() == pending_start.lower() for k in search_keywords):
        print(
            f"Saved keyword '{pending_start}' is not in this cycle's search list. "
            f"Starting at the first keyword on page {start_page}."
        )
        pending_start = ""
        resume_keyword = None
        if search_keywords:
            keyword_page[search_keywords[0]] = min(start_page, max_page)

    def _resume_after_page(finished_page, finished_keyword):
        """Next cursor: next page on same keyword, or page 1 on the next keyword.

        Never returns a page deeper than MAX_SEARCH_PAGE.
        """
        page = int(finished_page or 1)
        if finished_keyword and finished_keyword in search_keywords:
            idx = search_keywords.index(finished_keyword)
            if page < max_page:
                return page + 1, finished_keyword
            # Exhausted this keyword's depth — next keyword from page 1.
            if idx + 1 < len(search_keywords):
                return 1, search_keywords[idx + 1]
            # End of keyword list — wrap to first keyword, page 1.
            return 1, search_keywords[0] if search_keywords else None
        if page < max_page:
            return page + 1, None
        return 1, search_keywords[0] if search_keywords else None

    for cycle_index in range(total_pages):
        keyword_index = cycle_index // PAGES_PER_CYCLE
        page_offset = cycle_index % PAGES_PER_CYCLE
        current_keyword = search_keywords[keyword_index]
        if pending_start:
            if current_keyword.lower() != pending_start.lower():
                print(f"Resume: skipping '{current_keyword}' until '{pending_start}'.")
                continue
            pending_start = ""        
        matched_limit = None
        if category_limits:
            for key, limit in category_limits.items():
                if key.lower() in current_keyword.lower():
                    matched_limit = limit
                    break
        
        # If no limit specified, default to 10 for other categories
        if matched_limit is None:
            matched_limit = 10
        if SCOPE_FRACTION < 1.0:
            matched_limit = max(1, int(round(matched_limit * SCOPE_FRACTION)))

        if category_jobs_applied.get(current_keyword, 0) >= matched_limit:
            logger.info(f"Skipping page for category '{current_keyword}' as it reached limit of {matched_limit}.")
            continue

        # This keyword's next page (clamped). If already past max, skip to next keyword @ page 1.
        target_page = int(keyword_page.get(current_keyword) or 1)
        if target_page > max_page:
            msg = (
                f"Keyword '{current_keyword}' already past page {max_page} — "
                f"moving to next keyword at page 1."
            )
            print(msg, flush=True)
            logger.info(msg)
            next_page, next_keyword = _resume_after_page(max_page, current_keyword)
            resume_page, resume_keyword = next_page, next_keyword
            if next_keyword:
                keyword_page[next_keyword] = next_page
            try:
                save_easy_apply_resume(conn, next_page, next_keyword, jobs_account)
            except Exception:
                pass
            continue

        target_page = max(1, min(target_page, max_page))
        resume_page = target_page
        resume_keyword = current_keyword
        start_offset = (target_page - 1) * 25
        page_slot_consumed = False

        def _consume_this_page_slot(stay_on_page=False, force_next_keyword=False):
            """Advance keyword page cursor and checkpoint resume (idempotent)."""
            nonlocal page_slot_consumed, resume_page, resume_keyword
            if page_slot_consumed:
                return
            page_slot_consumed = True
            try:
                advance_page(conn, max_page=max_page)
            except Exception:
                pass
            if stay_on_page:
                keyword_page[current_keyword] = target_page
                save_easy_apply_resume(conn, target_page, current_keyword, jobs_account)
                msg = (
                    f"Easy Apply cursor checkpoint: STAY page {target_page}, "
                    f"keyword '{current_keyword}' (quota/cap)."
                )
            else:
                if force_next_keyword:
                    # Empty/exhausted page: do not dig deeper on this keyword.
                    next_page, next_keyword = _resume_after_page(max_page, current_keyword)
                    msg_reason = "empty/exhausted → next keyword @ page 1"
                else:
                    next_page, next_keyword = _resume_after_page(target_page, current_keyword)
                    msg_reason = f"ADVANCE page {target_page} → {next_page}"
                resume_page, resume_keyword = next_page, next_keyword
                keyword_page[current_keyword] = max_page + 1 if next_keyword != current_keyword else next_page
                if next_keyword:
                    keyword_page[next_keyword] = next_page
                save_easy_apply_resume(conn, next_page, next_keyword, jobs_account)
                msg = (
                    f"Easy Apply cursor checkpoint: {msg_reason}, "
                    f"next keyword '{next_keyword or 'first keyword in the cycle'}' "
                    f"(max_page={max_page})."
                )
            print(msg, flush=True)
            logger.info(msg)

        logger.info(f"\n============================================================")
        logger.info(
            f"PROCESSING KEYWORD '{current_keyword}' | PAGE {page_offset+1} OF {PAGES_PER_CYCLE} "
            f"(Target: {target_page}/{max_page}, Start: {start_offset})"
        )
        logger.info(f"============================================================\n")
        print(
            f"Search page: keyword '{current_keyword}' → results page {target_page}/{max_page}",
            flush=True,
        )
        play_audio(f"Processing page {page_offset+1} of {PAGES_PER_CYCLE} for keyword {current_keyword}")


        def get_page_from_url(drv):
            try:
                parsed = _urlparse.urlparse(drv.current_url)
                params = dict(_urlparse.parse_qsl(parsed.query))
                start = int(params.get("start", 0))
                return (start // 25) + 1
            except Exception:
                return None

        def get_page_from_indicator(drv):
            for xpath in [
                "//button[@aria-current='page']",
                "//li[contains(@class,'selected')]//button[contains(@aria-label,'Page')]",
                "//button[contains(@class,'selected') and contains(@aria-label,'Page')]",
                "//button[contains(@class,'active') and contains(@aria-label,'Page')]",
                "//button[@aria-current='true' and contains(@aria-label,'Page')]",
            ]:
                try:
                    els = drv.find_elements(By.XPATH, xpath)
                    for el in els:
                        label = el.get_attribute("aria-label") or el.text or ""
                        nums = _re.findall(r'\d+', label)
                        if nums:
                            return int(nums[0])
                except Exception:
                    pass
            return None

        def _jobs_search_base_url():
            """Search-results URL to recover when Chrome is stuck on /jobs/view/..."""
            try:
                cur = driver.current_url or ""
            except Exception:
                cur = ""
            if "/jobs/search" in cur.lower():
                p = _urlparse.urlparse(cur)
                q = dict(_urlparse.parse_qsl(p.query))
                for drop in ("currentJobId", "start", "keywords", "position", "pageNum",
                             "refId", "trackingId", "eBP", "alternateChannel"):
                    q.pop(drop, None)
                return _urlparse.urlunparse(
                    p._replace(path="/jobs/search/", query=_urlparse.urlencode(q))
                )
            return "https://www.linkedin.com/jobs/search/?f_LF=f_AL&f_AL=true&geoId=102713980&sortBy=DD"

        navigation_confirmed = False

        # Always land on /jobs/search/ (never rebuild query onto a stuck /jobs/view/ URL).
        for attempt in range(4):
            current_url = driver.current_url
            parsed = _urlparse.urlparse(current_url)
            path_l = (parsed.path or "").lower()
            on_job_detail = "/jobs/view/" in path_l or "/jobs/collections/" in path_l
            params = dict(_urlparse.parse_qsl(parsed.query))
            needs_nav = False

            if on_job_detail:
                base = _urlparse.urlparse(_jobs_search_base_url())
                params = dict(_urlparse.parse_qsl(base.query))
                parsed = base._replace(path="/jobs/search/")
                needs_nav = True
                logger.warning(
                    f"  Stuck on job-detail URL — recovering to jobs search "
                    f"(was: {current_url[:120]})"
                )

            if "currentJobId" in params:
                del params["currentJobId"]
                needs_nav = True

            if "f_E" in params:
                del params["f_E"]
                needs_nav = True

            # Escape LinkedIn's AI job-search redirect which drops Easy Apply controls.
            if params.get("infoNotice") or params.get("keywords", "").lower() == "jobs":
                params.pop("infoNotice", None)
                needs_nav = True

            # Keep Easy Apply filter on (legacy + current LinkedIn params).
            if params.get("f_LF") != "f_AL" or params.get("f_AL", "").lower() != "true":
                params["f_LF"] = "f_AL"
                params["f_AL"] = "true"
                needs_nav = True

            current_start = int(params.get("start", 0) or 0)
            if current_start != start_offset:
                params["start"] = str(start_offset)
                needs_nav = True

            if params.get("keywords", "") != current_keyword:
                params["keywords"] = current_keyword
                needs_nav = True

            if "/jobs/search" not in (parsed.path or "").lower():
                parsed = parsed._replace(path="/jobs/search/")
                needs_nav = True

            if needs_nav:
                new_query = _urlparse.urlencode(params)
                target_url = _urlparse.urlunparse(parsed._replace(query=new_query))
                logger.info(f"  Navigating to fresh URL (attempt {attempt+1}): {target_url}")
                driver.get(target_url)

                try:
                    def _search_url_ok(d):
                        u = (d.current_url or "").lower()
                        if "/jobs/view/" in u:
                            return False
                        if "/jobs/search" not in u:
                            return False
                        # LinkedIn often drops start=0 from the URL; only require start when > 0.
                        if start_offset > 0 and f"start={start_offset}" not in u:
                            return False
                        return True
                    WebDriverWait(driver, 10).until(_search_url_ok)
                except Exception:
                    logger.warning(f"  Navigation check timed out. URL might be dirty: {driver.current_url}")
                    human_delay(1, 2)
            else:
                break  # URL is clean

        human_delay(PAGE_NAV_COOLDOWN_MIN, PAGE_NAV_COOLDOWN_MAX)
    
        url_page = get_page_from_url(driver)
        ind_page = get_page_from_indicator(driver)
    
        # Soft warning if currentJobId is still here, but don't fail navigation
        if "currentJobId" in driver.current_url:
            logger.warning(f"  Note: currentJobId is present in URL, but proceeding: {driver.current_url}")
        
        if target_page == 1:
            navigation_confirmed = (url_page is None or url_page == 1)
            logger.info(f"  Target is page 1. Confirmed={navigation_confirmed}")
        else:
            logger.info(f"  URL page={url_page} | Indicator page={ind_page} | Target={target_page}")
            if url_page == target_page or ind_page == target_page:
                navigation_confirmed = True
            else:
                logger.warning(f"  Navigation NOT confirmed. url={url_page}, ind={ind_page}, target={target_page}")
        # -------------------------------------------------------------------------

        logger.info("Verifying job cards are loaded in the DOM...")

        # Wait for job links to load
        try:
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.XPATH, "//a[contains(@href, '/jobs/view/')]"))
            )
            
            logger.info(f"Job cards loaded. '{current_keyword}' keyword is already in the URL.")
                
        except Exception:
            logger.error(
                "Could not find any job links. Saving screenshot for debugging. "
                "Moving to next keyword (will not stick on this empty page)."
            )
            try:
                driver.save_screenshot(os.path.join(SCRIPT_DIR, "logs_and_reports", "jobs_failure.png"))
                with open(os.path.join(SCRIPT_DIR, "logs_and_reports", "jobs_failure.html"), "w", encoding="utf-8-sig") as f:
                    f.write(driver.page_source)
            except Exception:
                pass
            # Empty page: do not dig deeper — jump to next keyword at page 1.
            jobs_on_page = 0
            pagination_page_ui = ind_page
            last_finished_keyword = current_keyword
            pages_visited.append(target_page)
            _consume_this_page_slot(stay_on_page=False, force_next_keyword=True)
            continue

        screenshot_path = None
        pagination_page_ui = ind_page  # refreshed after scrolling to bottom

        # Must pick a node that actually scrolls (scrollHeight > clientHeight).
        # Never prefer .scaffold-layout__list just because the class matches — that wrapper
        # often has equal heights and blocks scrolling (the 7-job bug).
        # New LinkedIn often drops classic /jobs/view/ hrefs on left-rail cards and uses
        # data-job-id / data-occludable-job-id / currentJobId instead — harvest those too.
        _FIND_PANE_JS = r"""
            function findPane() {
                var seed = document.querySelector(
                    '[data-occludable-job-id], [data-job-id], a[href*="/jobs/view/"], a[href*="currentJobId="]'
                );
                var node = seed ? seed.parentElement : null;
                var fallback = null;
                while (node && node !== document.body) {
                    var st = window.getComputedStyle(node);
                    var oy = (st.overflowY || '');
                    var gap = node.scrollHeight - node.clientHeight;
                    var styled = (oy === 'auto' || oy === 'scroll' || oy === 'overlay');
                    if (styled && gap > 40) {
                        return node;
                    }
                    if (gap > 80 && node.clientHeight > 120) {
                        if (!fallback || gap > (fallback.scrollHeight - fallback.clientHeight)) {
                            fallback = node;
                        }
                    }
                    node = node.parentElement;
                }
                if (fallback) return fallback;
                var sels = ['.jobs-search-results-list', '.scaffold-layout__list-container',
                            '.jobs-search-results-list__wrapper', '.scaffold-layout__list'];
                for (var s = 0; s < sels.length; s++) {
                    var els = document.querySelectorAll(sels[s]);
                    for (var i = 0; i < els.length; i++) {
                        if (els[i].scrollHeight > els[i].clientHeight + 40) return els[i];
                    }
                }
                return null;
            }
        """
        # Job-card harvest JS (JSON-encoded to avoid Python/JS escape fights).
        _HARVEST_JOBS_JS = "\n            function phJunkTitle(t) {\n              t = (t || '').replace(/\\s+/g, ' ').trim().toLowerCase();\n              if (!t) return true;\n              if (t === 'more' || t === 'show more' || t === 'see more' || t === 'applied' ||\n                  t === 'viewed' || t === 'promoted' || t.indexOf('easy apply') === 0 ||\n                  t === 'save' || t === 'dismiss') return true;\n              return false;\n            }\n            function phJobTitle(node) {\n              if (!node) return '';\n              var tEl = node.querySelector(\n                '.job-card-list__title, .artdeco-entity-lockup__title, strong, a[href*=\"jobs\"]'\n              );\n              var cand = '';\n              if (tEl && tEl.innerText) {\n                cand = tEl.innerText.trim().split('\\n').map(function(s){return s.trim();}).filter(Boolean)[0] || '';\n              }\n              if (phJunkTitle(cand)) {\n                var raw = (node.innerText || node.textContent || '').trim();\n                var lines = raw.split('\\n').map(function(s){return s.trim();}).filter(Boolean);\n                for (var i = 0; i < lines.length; i++) {\n                  if (!phJunkTitle(lines[i]) && lines[i].length > 3) { cand = lines[i]; break; }\n                }\n              }\n              return phJunkTitle(cand) ? '' : cand.slice(0, 120);\n            }\n            function phAddId(seen, out, id, title) {\n              id = (id || '').toString();\n              if (!/^\\d{8,}$/.test(id) || seen[id]) return;\n              seen[id] = true;\n              out.push({id: id, title: (title || '').toString().trim()});\n            }\n            function phIdsFromString(s, found) {\n              if (!s) return;\n              s = String(s);\n              var m;\n              var reUrn = new RegExp('jobPosting[:\\\\-](\\\\d{8,})', 'g');\n              var reView = new RegExp('/jobs/view/(?:[^/?#]*-)?(\\\\d{8,})(?:[/?#]|$)', 'g');\n              var reQ = new RegExp('(?:currentJobId|jobId|jobID)=(\\\\d{8,})', 'g');\n              while ((m = reUrn.exec(s))) found.push(m[1]);\n              while ((m = reView.exec(s))) found.push(m[1]);\n              while ((m = reQ.exec(s))) found.push(m[1]);\n              if (/^\\d{10,12}$/.test(s)) found.push(s);\n            }\n            function phHarvestJobs() {\n              var scopes = [\n                document.querySelector('.jobs-search-results-list'),\n                document.querySelector('.scaffold-layout__list'),\n                document.querySelector('.scaffold-layout__list-container'),\n                document.querySelector('div.scaffold-layout__list > div'),\n                document.querySelector('main'),\n                document\n              ].filter(Boolean);\n              var out = [];\n              var seen = {};\n              for (var si = 0; si < scopes.length; si++) {\n                var scope = scopes[si];\n                var all = scope.querySelectorAll('*');\n                for (var i = 0; i < all.length && i < 4000; i++) {\n                  var n = all[i];\n                  var found = [];\n                  if (n.getAttribute) {\n                    var attrs = n.getAttributeNames ? n.getAttributeNames() : [];\n                    for (var a = 0; a < attrs.length; a++) {\n                      var an = attrs[a];\n                      var av = n.getAttribute(an) || '';\n                      if (/job/i.test(an) || /urn/i.test(an) || /href/i.test(an)) {\n                        phIdsFromString(av, found);\n                      }\n                    }\n                  }\n                  if (n.tagName === 'A') {\n                    phIdsFromString(n.href || n.getAttribute('href') || '', found);\n                  }\n                  if (!found.length) continue;\n                  var title = phJobTitle(n.closest('li') || n);\n                  for (var f = 0; f < found.length; f++) phAddId(seen, out, found[f], title);\n                }\n                if (out.length >= 5 && si <= 2) break;\n              }\n              return out;\n            }\n        "

        # Scroll left list in SMALL steps and accumulate job IDs while scrolling.
        # LinkedIn virtualizes the list: jumping to the bottom unloads earlier cards,
        # so a single end-of-list count stays ~7–11. Harvest every step instead.
        accumulated_jobs = {}  # job_id -> title_hint
        try:
            scroll_meta = driver.execute_script(_FIND_PANE_JS + """
                var pane = findPane();
                if (pane) pane.scrollTop = 0;
                return {
                    found: !!pane,
                    scrollHeight: pane ? pane.scrollHeight : 0,
                    clientHeight: pane ? pane.clientHeight : 0,
                    scrollable: pane ? (pane.scrollHeight - pane.clientHeight) : 0,
                    tag: pane ? ((pane.className || '') + '' || pane.tagName) : null
                };
            """)
            logger.info(f"  Scroll pane: {scroll_meta}")
            if not scroll_meta or not scroll_meta.get("found") or (scroll_meta.get("scrollable") or 0) < 40:
                logger.warning("  Scroll pane looks non-scrollable; will also scrollIntoView on last job cards.")

            last_total = 0
            stable_rounds = 0
            for attempt in range(40):
                # Harvest currently mounted cards BEFORE scrolling further
                batch = driver.execute_script(_HARVEST_JOBS_JS + "return phHarvestJobs();") or []
                for item in batch:
                    jid = str(item.get("id") or "")
                    if not jid or len(jid) < 8:
                        continue
                    title = (item.get("title") or "").strip()
                    if jid not in accumulated_jobs or (title and not accumulated_jobs[jid]):
                        accumulated_jobs[jid] = title

                info = driver.execute_script(_FIND_PANE_JS + """
                    var pane = findPane();
                    var atBottom = false;
                    if (pane && (pane.scrollHeight - pane.clientHeight) > 40) {
                        atBottom = (pane.scrollTop + pane.clientHeight) >= (pane.scrollHeight - 30);
                    }
                    var pager = document.querySelector(
                        'ul.artdeco-pagination__pages, div.artdeco-pagination, nav.artdeco-pagination'
                    );
                    return {
                        atBottom: atBottom,
                        pagerPresent: !!pager,
                        scrollTop: pane ? pane.scrollTop : 0,
                        scrollHeight: pane ? pane.scrollHeight : 0,
                        clientHeight: pane ? pane.clientHeight : 0,
                        scrollable: pane ? (pane.scrollHeight - pane.clientHeight) : 0
                    };
                """)
                total = len(accumulated_jobs)
                at_bottom = bool((info or {}).get("atBottom"))
                pager_ok = bool((info or {}).get("pagerPresent"))
                logger.info(
                    f"  Scroll attempt {attempt+1}: accumulated={total} "
                    f"(batch={len(batch)}) atBottom={at_bottom} pager={pager_ok} "
                    f"scrollTop={(info or {}).get('scrollTop')}/{(info or {}).get('scrollHeight')}"
                )

                if total >= 25 and (at_bottom or pager_ok):
                    logger.info(f"  Scroll complete: accumulated {total} unique jobs.")
                    break
                if (at_bottom or pager_ok) and total == last_total and total > 0:
                    stable_rounds += 1
                    if stable_rounds >= 3:
                        logger.info(f"  Scroll hit bottom; accumulated {total} unique jobs.")
                        break
                elif total == last_total and total > 0 and at_bottom:
                    stable_rounds += 1
                else:
                    stable_rounds = 0
                last_total = total

                # Small step so middle cards enter the DOM (virtualized list)
                driver.execute_script(_FIND_PANE_JS + """
                    var pane = findPane();
                    if (pane && (pane.scrollHeight - pane.clientHeight) > 40) {
                        var step = Math.max(350, Math.floor((pane.clientHeight || 600) * 0.7));
                        pane.scrollTop = Math.min(pane.scrollTop + step, pane.scrollHeight);
                    } else {
                        var seed = document.querySelectorAll(
                          '[data-occludable-job-id], [data-job-id], a[href*="/jobs/view/"]'
                        );
                        if (seed.length > 0) {
                            seed[seed.length - 1].scrollIntoView({behavior: 'instant', block: 'end'});
                        }
                    }
                """)
                human_delay(0.9, 1.4)

            # Final harvest at bottom
            batch = driver.execute_script(_HARVEST_JOBS_JS + "return phHarvestJobs();") or []
            for item in batch:
                jid = str(item.get("id") or "")
                if jid and len(jid) >= 8 and jid not in accumulated_jobs:
                    accumulated_jobs[jid] = (item.get("title") or "").strip()

            # Pagination number from the bottom UI (after scrolling down)
            pagination_page_ui = get_page_from_indicator(driver)
            logger.info(
                f"  Pagination UI page after scroll: {pagination_page_ui} "
                f"(DB target={target_page}, URL page={url_page}) "
                f"accumulated_jobs={len(accumulated_jobs)}"
            )

            # Screenshot at bottom so you can verify pager (card count is from accumulation)
            ss_dir = JOBS_PAGE_SCREENSHOT_DIR
            os.makedirs(ss_dir, exist_ok=True)
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            page_label = pagination_page_ui if pagination_page_ui is not None else target_page
            screenshot_path = os.path.join(ss_dir, f"jobs_page_{page_label}_{ts}_bottom.png")
            try:
                driver.save_screenshot(screenshot_path)
                logger.info(f"  Screenshot saved: {screenshot_path}")
            except Exception as ss_err:
                logger.warning(f"  Screenshot failed: {ss_err}")
                screenshot_path = None
        except Exception as e:
            logger.warning(f"  Scroll loop exception: {e}")
        human_delay(1, 2)

        # Prefer IDs harvested during scroll (survives LinkedIn virtualization).
        # Still scan the DOM once as a supplement.
        job_cards = driver.find_elements(By.XPATH, "//*[contains(@class, 'jobs-search-results-list') or contains(@class, 'scaffold-layout__list')]//a[contains(@href, '/jobs/view/')]/ancestor::li[1]")
        if not job_cards:
            job_cards = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]/ancestor::li[1]")
        if not job_cards:
            job_cards = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]/ancestor::div[contains(@class, '')][1]")

        logger.info(f"DEBUG: Found {len(job_cards)} DOM elements at collection time; accumulated={len(accumulated_jobs)}.")

        for card in job_cards:
            try:
                anchor = card.find_element(By.XPATH, ".//a[contains(@href, '/jobs/view/')]")
                url = anchor.get_attribute("href")
                title_hint = (anchor.text or "").strip()
                job_id_match = re.search(r'/jobs/view/(?:[^/?#]*-)?(\d{8,})(?:[/?#]|$)', url or "")
                if job_id_match:
                    jid = job_id_match.group(1)
                    if jid not in accumulated_jobs or (title_hint and not accumulated_jobs[jid]):
                        accumulated_jobs[jid] = title_hint
            except Exception:
                pass

        def _job_id_from_url(url: str) -> str:
            m = re.search(
                r"(?:/jobs/view/(?:[^/?#]*-)?|currentJobId=|jobId=)(\d{8,})",
                url or "",
            )
            return m.group(1) if m else ""

        def _job_id_from_page(drv) -> str:
            """Resolve selected job id from URL or right-hand detail pane."""
            jid = _job_id_from_url(getattr(drv, "current_url", "") or "")
            if jid:
                return jid
            try:
                return (
                    drv.execute_script(
                        """
                        const hrefs = [];
                        const sel = [
                          '.scaffold-layout__detail a[href*="/jobs/view/"]',
                          '.jobs-search__job-details a[href*="/jobs/view/"]',
                          'a[href*="/jobs/view/"]',
                          'a[href*="currentJobId="]'
                        ].join(',');
                        for (const a of document.querySelectorAll(sel)) {
                          hrefs.push(a.href || a.getAttribute('href') || '');
                        }
                        hrefs.push(location.href || '');
                        for (const h of hrefs) {
                          let m = h.match(/currentJobId=(\\d{8,})/)
                            || h.match(/jobId=(\\d{8,})/)
                            || h.match(/\\/jobs\\/view\\/(?:[^/?#]*-)?(\\d{8,})(?:[/?#]|$)/);
                          if (m) return m[1];
                        }
                        return '';
                        """
                    )
                    or ""
                )
            except Exception:
                return ""

        def _clean_card_title(raw: str) -> str:
            lines = [ln.strip() for ln in re.split(r"[\n•|]", raw or "") if ln.strip()]
            for ln in lines:
                if not _is_garbage_job_title(ln) and len(ln) > 3:
                    return ln[:120]
            return ""

        # Fallback: new LinkedIn left rail often has no /jobs/view/ or data-job-id on
        # unselected cards. Click each list item and read the id from URL / detail pane.
        used_click_walk_harvest = False
        if len(accumulated_jobs) < 5:
            logger.warning(
                "  Attribute harvest thin (%s ids) — click-walking left-rail cards.",
                len(accumulated_jobs),
            )
            used_click_walk_harvest = True
            try:
                driver.execute_script(
                    _FIND_PANE_JS + "var p=findPane(); if (p) p.scrollTop = 0;"
                )
                human_delay(0.6, 1.0)
                stable_empty = 0
                clicks = 0
                scrolls = 0
                for _walk in range(50):
                    step = driver.execute_script(
                        _FIND_PANE_JS
                        + r"""
                        var pane = findPane();
                        var scope = document.querySelector('.jobs-search-results-list')
                          || document.querySelector('.scaffold-layout__list')
                          || document.querySelector('.scaffold-layout__list-container')
                          || document.querySelector('div.scaffold-layout__list')
                          || pane
                          || document.querySelector('main');
                        if (!scope) return {done: true, reason: 'no-scope'};
                        // Build card candidates: classic li/listitem PLUS large children of the
                        // scroll pane (new LinkedIn often drops li wrappers).
                        var raw = Array.from(scope.querySelectorAll(
                          'li, div[role="listitem"], article, div[data-job-id], div[data-occludable-job-id]'
                        ));
                        if (pane) {
                          Array.from(pane.querySelectorAll(':scope > * , :scope > * > *')).forEach(function(n) {
                            raw.push(n);
                          });
                        }
                        var items = [];
                        var seenNode = new Set();
                        for (var i = 0; i < raw.length; i++) {
                          var n = raw[i];
                          if (!n || seenNode.has(n)) continue;
                          seenNode.add(n);
                          var r = n.getBoundingClientRect();
                          // Job rows are tallish cards in the left/results column.
                          if (r.height < 56 || r.height > 420) continue;
                          if (r.width < 160) continue;
                          // Skip right-hand detail pane (roughly right half on desktop).
                          if (r.left > (window.innerWidth * 0.62)) continue;
                          if (n.getAttribute('data-ph-walked') === '1') continue;
                          if (n.closest && n.closest('[data-ph-walked="1"]')) continue;
                          var t = (n.innerText || '').replace(/\s+/g, ' ').trim();
                          if (t.length < 10) continue;
                          var tl = t.toLowerCase();
                          if (tl.indexOf('are you finding') >= 0) continue;
                          if (tl.indexOf('get job alerts') >= 0) continue;
                          if (tl.indexOf('show match details') >= 0) continue;
                          if (/^(previous|next|\d+)$/i.test(t)) continue;
                          items.push(n);
                        }
                        var next = items.length ? items[0] : null;
                        if (!next) {
                          if (pane && (pane.scrollHeight - pane.clientHeight) > 40) {
                            var before = pane.scrollTop;
                            var stepY = Math.max(220, Math.floor((pane.clientHeight || 600) * 0.55));
                            pane.scrollTop = Math.min(pane.scrollTop + stepY, pane.scrollHeight);
                            return {
                              done: false,
                              scrolled: pane.scrollTop !== before,
                              atBottom: (pane.scrollTop + pane.clientHeight) >= (pane.scrollHeight - 30),
                              visible: items.length,
                              raw: raw.length
                            };
                          }
                          return {done: true, reason: 'no-more', visible: items.length, raw: raw.length};
                        }
                        next.setAttribute('data-ph-walked', '1');
                        try { next.scrollIntoView({behavior:'instant', block:'center'}); } catch (e) {}
                        var clickEl = next.querySelector(
                          'a[href*="jobs"], a[href*="currentJobId"], a, button, [role="link"], [role="button"]'
                        ) || next;
                        try { clickEl.click(); } catch (e) {
                          try { next.click(); } catch (e2) {
                            try { next.dispatchEvent(new MouseEvent('click', {bubbles:true,cancelable:true,view:window})); } catch (e3) {}
                          }
                        }
                        return {
                          done: false,
                          clicked: true,
                          title: (next.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 160),
                          visible: items.length,
                          raw: raw.length
                        };
                        """
                    ) or {}
                    if step.get("done"):
                        logger.info(
                            "  Click-walk stop reason=%s visible=%s clicks=%s scrolls=%s",
                            step.get("reason"),
                            step.get("visible"),
                            clicks,
                            scrolls,
                        )
                        break
                    if step.get("clicked"):
                        clicks += 1
                        human_delay(0.9, 1.5)
                        jid = _job_id_from_page(driver)
                        title = _clean_card_title(step.get("title") or "")
                        if jid:
                            if jid not in accumulated_jobs or (title and not accumulated_jobs[jid]):
                                accumulated_jobs[jid] = title or accumulated_jobs.get(jid, "")
                            stable_empty = 0
                        else:
                            stable_empty += 1
                        if len(accumulated_jobs) >= 20:
                            break
                        if stable_empty >= 8:
                            break
                    elif step.get("scrolled"):
                        scrolls += 1
                        human_delay(0.45, 0.8)
                        stable_empty = 0
                    elif step.get("atBottom"):
                        break
                    else:
                        stable_empty += 1
                        if stable_empty >= 4:
                            break
                logger.info(
                    "  Click-walk harvest complete: accumulated=%s ids (clicks=%s scrolls=%s)",
                    len(accumulated_jobs),
                    clicks,
                    scrolls,
                )
            except Exception as walk_err:
                logger.warning("  Click-walk harvest failed: %s", walk_err)

        unique_job_ids = list(accumulated_jobs.items())
        logger.info(f"DEBUG: Total unique jobs for this page after merge: {len(unique_job_ids)}")

        # Back to top before evaluating cards top-down
        try:
            driver.execute_script(_FIND_PANE_JS + """
                var pane = findPane();
                if (pane) pane.scrollTop = 0;
                var first = document.querySelector('a[href*="/jobs/view/"]');
                if (first) first.scrollIntoView({behavior: 'instant', block: 'start'});
                window.scrollTo(0, 0);
            """)
            human_delay(1.5, 2.5)
        except Exception:
            pass

        # Re-bind live elements from top of the list using collected job ids
        unique_cards = []
        for jid, title_hint in unique_job_ids:
            if not jid or len(str(jid)) < 8:
                continue
            try:
                el = driver.find_element(
                    By.XPATH,
                    f"//*[@data-occludable-job-id='{jid}' or @data-job-id='{jid}'] | "
                    f"//a[contains(@href, '/jobs/view/{jid}') or contains(@href, '-{jid}?') "
                    f"or contains(@href, '-{jid}/') or contains(@href, 'currentJobId={jid}') "
                    f"or contains(@href, 'jobId={jid}')]",
                )
                card = el
                try:
                    card = el.find_element(By.XPATH, "./ancestor::li[1]")
                except Exception:
                    pass
                unique_cards.append((card, jid, title_hint))
            except Exception:
                # Card not in DOM at top yet — keep a placeholder; click path will re-find by id
                unique_cards.append((None, jid, title_hint))

        jobs_on_page = len(unique_cards)
        logger.info(f"DEBUG: Processing {jobs_on_page} unique job cards.")

        def _locate_job_card(job_id):
            """Find a job card by id, scrolling the left pane if LinkedIn unloaded it."""
            # Prefer data-job-id / data-occludable-job-id (new UI), then classic /jobs/view/ hrefs.
            xpaths = [
                f"//*[@data-occludable-job-id='{job_id}' or @data-job-id='{job_id}']",
                (
                    f"//a[contains(@href, '/jobs/view/') and ("
                    f"contains(@href, '/jobs/view/{job_id}') or "
                    f"contains(@href, '-{job_id}?') or contains(@href, '-{job_id}/')"
                    f")]"
                ),
                (
                    f"//a[contains(@href, 'currentJobId={job_id}') or "
                    f"contains(@href, 'jobId={job_id}')]"
                ),
            ]

            def _from_xpath(xp):
                el = driver.find_element(By.XPATH, xp)
                driver.execute_script(
                    "arguments[0].scrollIntoView({behavior:'instant',block:'center'});", el
                )
                try:
                    return el.find_element(By.XPATH, "./ancestor::li[1]")
                except Exception:
                    return el

            for xp in xpaths:
                try:
                    return _from_xpath(xp)
                except Exception:
                    pass
            # Card not mounted — walk the list until it appears
            try:
                driver.execute_script(_FIND_PANE_JS + "var p=findPane(); if(p) p.scrollTop=0;")
            except Exception:
                pass
            for _ in range(30):
                found = None
                for xp in xpaths:
                    try:
                        found = _from_xpath(xp)
                        break
                    except Exception:
                        continue
                if found is not None:
                    human_delay(0.3, 0.6)
                    return found
                driver.execute_script(_FIND_PANE_JS + """
                    var pane = findPane();
                    if (pane && (pane.scrollHeight - pane.clientHeight) > 40) {
                        var step = Math.max(300, Math.floor((pane.clientHeight || 600) * 0.65));
                        pane.scrollTop = Math.min(pane.scrollTop + step, pane.scrollHeight);
                    }
                """)
                human_delay(0.35, 0.55)
            return None

        def _short_title(text, max_len=36):
            t = " ".join((text or "").split())
            if not t:
                return "?"
            return t[:max_len].rstrip() + ("…" if len(t) > max_len else "")

        # Every unique card on the page must land in exactly one bucket (report must sum to jobs_on_page).

        def _decide(serial, title, decision, bucket):
            disp[bucket] += 1
            job_decisions.append((serial, _short_title(title), decision))
    
        for i, (card_link, job_id, title_hint) in enumerate(unique_cards):
            if category_jobs_applied.get(current_keyword, 0) >= matched_limit:
                logger.info(f"Limit of {matched_limit} reached for '{current_keyword}' during page processing. Breaking loop.")
                break
                
            serial = serial_base + i + 1
            try:
                cards_scanned += 1
                total_cards = len(unique_cards)
                print(f"\n[Page {cycle_index+1}/{total_pages} - {((cycle_index+1)/max(total_pages, 1))*100:.1f}%] Processing job card #{serial} | ID: {job_id} | Title hint: {title_hint or '?'}")
                if not job_id:
                    logger.warning("Could not extract job ID. Skipping card.")
                    _decide(serial, "?", "Other", "other")
                    continue
                
                # --- TITLE SUITABILITY CHECK (Card Level) ---
                card_title_text = (title_hint or "").strip()
                if card_link is not None:
                    try:
                        extracted_title = driver.execute_script("""
                            var el = arguments[0];
                            if (!el) return '';
                            var tEl = el.querySelector('.job-card-list__title, .artdeco-entity-lockup__title, strong, a[href*="/jobs/view/"]');
                            if (tEl && tEl.innerText && tEl.innerText.trim()) return tEl.innerText.trim();
                            return (el.innerText || el.textContent || '').trim();
                        """, card_link)
                        if extracted_title:
                            first_line = [l.strip() for l in extracted_title.split('\n') if l.strip()]
                            if first_line:
                                card_title_text = first_line[0]
                    except Exception:
                        pass

                # Promo / UI chrome titles (e.g. "How promoted jobs are ranked") are not
                # real role names — clear them so fitment does not run on chrome text; the
                # dedicated /jobs/view page will supply the real pane title.
                if _is_garbage_job_title(card_title_text):
                    logger.info(
                        f"Ignoring garbage card title for job {job_id}: '{card_title_text}'"
                    )
                    card_title_text = ""

                # First FORCE_APPLY_TARGET submits this cycle: skip ALL fitment/relevancy checks.
                if card_title_text and card_title_text.lower() not in ["unknown", "unknown title", ""]:
                    if force_apply_remaining > 0:
                        logger.info(
                            f"Force-apply ({force_apply_done + 1}/{FORCE_APPLY_TARGET}): "
                            f"skipping card fitment check for '{card_title_text}'"
                        )
                    else:
                        suitable, reason = is_job_suitable(card_title_text, cv_text)
                        if not suitable:
                            logger.info(f"Skipping job {job_id} on card: {reason} ('{card_title_text}')")
                            print(f"  ❌ EXCLUDED  [Page {cycle_index+1}/{total_pages} - {((cycle_index+1)/max(total_pages, 1))*100:.1f}%]: {card_title_text} — {reason}\n")
                            play_audio(f"Excluded: {card_title_text}")
                            record_job_application(conn, job_id, f"https://www.linkedin.com/jobs/view/{job_id}/", card_title_text, "", "skipped-excluded-card")
                            _decide(serial, card_title_text, f"Unsuitable: {reason}", "excluded")
                            continue
                
                if already_applied(conn, job_id):
                    prior_status = ""
                    try:
                        row = conn.execute(
                            "SELECT status FROM job_applications WHERE job_id=?", (job_id,)
                        ).fetchone()
                        prior_status = (row[0] if row else "") or ""
                    except Exception:
                        prior_status = ""
                    # Force-apply slots: prior skip/exclude rows must not block a real apply.
                    # Only treat as done if we already submitted (applied-*).
                    if force_apply_remaining > 0 and not prior_status.startswith("applied"):
                        logger.info(
                            f"Force-apply: re-opening job {job_id} previously marked "
                            f"'{prior_status or 'processed'}' (not a successful apply)"
                        )
                    else:
                        logger.info(f"Job {job_id} already processed in our local database. Skipping.")
                        print(f"  ⏭  ALREADY DONE [Page {cycle_index+1}/{total_pages} - {((cycle_index+1)/max(total_pages, 1))*100:.1f}%]: {card_title_text or job_id}")
                        _decide(serial, card_title_text, "Already in DB", "already_in_db")
                        continue

                # Need a live card for promote/apply checks (list is virtualized).
                # New LinkedIn left rail often has NO data-job-id /jobs/view hrefs on
                # unselected cards — click-walk harvest got the id from URL after click,
                # but _locate_job_card cannot find those attrs. Fall back to dedicated
                # /jobs/view/{id}/ (same path used after a successful card click).
                # After click-walk, skip the ~30s scroll-locate — attrs are never there.
                opened_via_direct_view = False
                if card_link is None and used_click_walk_harvest:
                    pass  # go straight to dedicated /jobs/view below
                elif card_link is None:
                    card_link = _locate_job_card(job_id)
                else:
                    try:
                        _ = card_link.is_displayed()
                    except Exception:
                        card_link = (
                            None if used_click_walk_harvest else _locate_job_card(job_id)
                        )

                # --- PRE-CLICK CARD CHECK: Detect 'in Apply' / 'Easy Apply' cards vs external link cards ---
                card_container = None
                if card_link is not None:
                    try:
                        card_container = card_link.find_element(By.XPATH, "./ancestor::li[1]")
                    except Exception:
                        try:
                            card_container = card_link.find_element(By.XPATH, "./ancestor::div[contains(@class, 'job-card') or contains(@class, 'jobs-search-results')][1]")
                        except Exception:
                            card_container = card_link if getattr(card_link, "tag_name", "") == "li" else None
                if card_container is None and card_link is None and not used_click_walk_harvest:
                    card_link = _locate_job_card(job_id)
                    if card_link is not None:
                        try:
                            card_container = card_link.find_element(By.XPATH, "./ancestor::li[1]")
                        except Exception:
                            card_container = card_link
                if card_link is None:
                    view_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
                    logger.warning(
                        f"Could not locate job {job_id} in the virtualized list — "
                        f"opening dedicated job page: {view_url}"
                    )
                    try:
                        driver.get(view_url)
                        human_delay(3, 5)
                        opened_via_direct_view = True
                    except Exception as direct_err:
                        logger.warning(
                            f"Direct open failed for job {job_id}: {direct_err}. Skipping card."
                        )
                        _decide(serial, card_title_text, "Click failed", "click_failed")
                        continue

                if not opened_via_direct_view and card_container:
                    card_html = card_container.get_attribute("outerHTML").lower()
                    card_text = card_container.text.lower()
                
                    # If the badge says "Applied", skip it immediately
                    if "\napplied\n" in f"\n{card_text}\n" or "\napplied" in card_text or "applied\n" in card_text:
                        logger.info(f"Skipping job card {job_id} on left pane (Already Applied badge found on screen).")
                        record_job_application(conn, job_id, driver.current_url, "Unknown Title", "Unknown Company", "skipped-already-applied")
                        jobs_processed += 1
                        _decide(serial, card_title_text, "Applied badge", "already_applied_badge")
                        continue
                    
                    # Promoted jobs are allowed — low-match filter is applied on the right pane later.

                    # Check for external popout link icon on card
                    is_external_icon = ("external-link" in card_html) or ("company website" in card_html)
                
                    # Check for in Apply / Easy Apply indicators (text, SVG logo, or apply-method badge)
                    # Since the search is typically filtered for Easy Apply, we relax this check
                    # to only skip if we explicitly detect an external redirect icon.
                    has_in_apply = not is_external_icon
                else:
                    has_in_apply = True

                if not has_in_apply:
                    logger.info(f"Skipping job card {job_id} on left pane (External apply card - no 'in Apply' badge).")
                    record_job_application(conn, job_id, driver.current_url, "Unknown Title", "Unknown Company", "skipped-not-in-apply")
                    jobs_processed += 1
                    _decide(serial, card_title_text, "External card", "external_card")
                    continue

                if not opened_via_direct_view:
                    logger.info(f"Clicking on job {job_id}")
                    try:
                        # Find the actual anchor tag inside the card to click
                        if card_link is None:
                            raise Exception("no card element")
                        try:
                            job_anchor = card_link.find_element(By.XPATH, ".//a[contains(@href, '/jobs/view/')]")
                        except Exception:
                            job_anchor = card_link  # may already be the anchor
                        driver.execute_script("arguments[0].scrollIntoView({behavior: 'instant', block: 'center'});", job_anchor)
                        human_delay(0.5, 1)
                    
                        # Try standard selenium click first, fallback to JS click
                        try:
                            job_anchor.click()
                        except:
                            driver.execute_script("arguments[0].click();", job_anchor)
                        
                    except Exception as click_err:
                        try:
                            fresh_link = driver.find_element(By.XPATH, f"//a[contains(@href, '{job_id}')]")
                            driver.execute_script("arguments[0].scrollIntoView({behavior: 'instant', block: 'center'});", fresh_link)
                            human_delay(0.5, 1)
                            try:
                                fresh_link.click()
                            except:
                                driver.execute_script("arguments[0].click();", fresh_link)
                        except Exception as e2:
                            # Last resort: dedicated job page (new UI has no id on card hrefs)
                            view_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
                            logger.warning(
                                f"Could not click job link {job_id}: {e2}. "
                                f"Opening dedicated job page: {view_url}"
                            )
                            try:
                                driver.get(view_url)
                                human_delay(3, 5)
                                opened_via_direct_view = True
                            except Exception as direct_err:
                                logger.warning(
                                    f"Direct open also failed for {job_id}: {direct_err}. Skipping."
                                )
                                _decide(serial, card_title_text, "Click failed", "click_failed")
                                continue
                    
                    if not opened_via_direct_view:
                        human_delay(JOB_OPEN_COOLDOWN_MIN, JOB_OPEN_COOLDOWN_MAX)  # Wait for right pane to load
            
                # --- EXTRACT JOB DETAILS FROM RIGHT PANE (Title, Company, Description) ---
                job_info = driver.execute_script("""
                    var res = {title: '', company: '', desc: ''};
                    // 1. Title
                    var t = document.querySelector(
                        '.job-details-jobs-unified-top-card__job-title, ' +
                        '.jobs-unified-top-card__job-title, ' +
                        '.job-details-jobs-unified-top-card h1, ' +
                        '.job-details-jobs-unified-top-card h2, ' +
                        '.jobs-unified-top-card h1, ' +
                        '.jobs-unified-top-card h2, ' +
                        '.jobs-details__main-content h1, ' +
                        '.jobs-details__main-content h2, ' +
                        'h1.t-24, h2.t-24'
                    );
                    if (t && t.innerText && t.innerText.trim()) {
                        res.title = t.innerText.trim().split('\\n')[0].trim();
                    }
                    if (!res.title) {
                        var headings = document.querySelectorAll('div.jobs-search__job-details h1, div.jobs-search__job-details h2, main h1, main h2');
                        for (var i = 0; i < headings.length; i++) {
                            var ht = (headings[i].innerText || '').trim();
                            if (ht && ht.length > 3 && !ht.toLowerCase().includes('search') && !ht.toLowerCase().includes('filter')) {
                                res.title = ht.split('\\n')[0].trim();
                                break;
                            }
                        }
                    }
                    // Fallback to URL slug
                    if (!res.title) {
                        var url = window.location.href;
                        var sm = url.match(/\\/jobs\\/view\\/([a-zA-Z0-9\\-]+)-(\\d+)/);
                        if (sm && sm[1]) {
                            res.title = sm[1].replace(/-/g, ' ').replace(/\\bat\\b.*$/i, '').trim();
                        }
                    }
                    // 2. Company
                    var c = document.querySelector(
                        '.job-details-jobs-unified-top-card__company-name, ' +
                        '.jobs-unified-top-card__company-name, ' +
                        'a[href*="/company/"]'
                    );
                    if (c && c.innerText) {
                        res.company = c.innerText.trim();
                    }
                    // 3. Description
                    var d = document.querySelector(
                        '#job-details, ' +
                        '.jobs-description-content__text, ' +
                        '.jobs-description__content, ' +
                        '.jobs-box__html-content, ' +
                        'article.jobs-description__container'
                    );
                    if (d && d.innerText) {
                        res.desc = d.innerText.trim();
                    }
                    return res;
                """) or {}

                pane_title = (job_info.get("title") or "").strip()
                # Pane sometimes returns sidebar headings ("People you can reach out to").
                if _is_garbage_job_title(pane_title) and (card_title_text or "").strip():
                    job_title = card_title_text.strip()
                    logger.info(
                        f"Pane title looked like UI chrome ('{pane_title}'); using card title '{job_title}'"
                    )
                else:
                    job_title = (pane_title or card_title_text or "Unknown Title").strip()
                company_name = (job_info.get("company") or "Unknown Company").strip()
                job_desc = (job_info.get("desc") or "").strip()

                # --- SUITABILITY GATEKEEPER (Our Own AI + Exclusion/Inclusion) ---
                # First FORCE_APPLY_TARGET submits: skip ALL fitment checks.
                is_force_first = force_apply_remaining > 0
                if is_force_first:
                    logger.info(
                        f"Force-apply ({force_apply_done + 1}/{FORCE_APPLY_TARGET}): "
                        f"skipping pane fitment for '{job_title}' @ '{company_name}'"
                    )
                else:
                    suitable, reason = is_job_suitable(
                        job_title, cv_text, job_description=job_desc, company_name=company_name
                    )
                    if not suitable:
                        logger.info(f"Skipping job {job_id} on details pane: {reason} ('{job_title}' at '{company_name}')")
                        play_audio(f"Unsuitable role. Skipped: {job_title}")
                        record_job_application(conn, job_id, driver.current_url, job_title, company_name, "skipped-unsuitable")
                        jobs_processed += 1
                        _decide(serial, job_title, f"Unsuitable: {reason}", "excluded")
                        continue

                play_audio(f"Opened Job: {job_title}")

                # Chrome split-view often shows Easy Apply but the click opens nothing
                # (Post-Easy-Apply DOM dialogs: []). Dedicated /jobs/view/ page matches
                # the primary Firefox path more closely.
                if not opened_via_direct_view:
                    try:
                        cur_u = driver.current_url or ""
                        if f"/jobs/view/{job_id}" not in cur_u:
                            view_url = f"https://www.linkedin.com/jobs/view/{job_id}/"
                            logger.info(f"Opening dedicated job page for Easy Apply: {view_url}")
                            driver.get(view_url)
                            human_delay(3, 5)
                    except Exception as view_err:
                        logger.warning(f"Could not open dedicated job page: {view_err}")

                # LinkedIn fit / gate screens often show a plain Continue before Easy Apply.
                _click_continue_applying_fit_warning(driver)

                apply_btn = _wait_for_easy_apply_button(driver, timeout_s=12.0)
                if apply_btn is None:
                    dump = _dump_apply_controls(driver)
                    logger.info(
                        f"No Easy Apply button found for '{job_title}' at '{company_name}'. "
                        f"Apply-like controls: {dump}"
                    )
                    play_audio(f"No Apply Button. Skipped: {job_title}")
                    # Do NOT consume force_first — keep looking for a real Easy Apply job.
                    if not is_force_first:
                        record_job_application(conn, job_id, driver.current_url, job_title, company_name, "skipped-no-button")
                    jobs_processed += 1
                    _decide(serial, job_title, "No Apply button", "no_button")
                    continue

                if is_force_first:
                    logger.info(
                        f"Force-apply ({force_apply_done + 1}/{FORCE_APPLY_TARGET}): "
                        f"applying to '{job_title}' @ '{company_name}' with NO fitment check"
                    )
                    play_audio(f"Force apply {force_apply_done + 1} of {FORCE_APPLY_TARGET}")

                # Click Easy Apply (job top-card only — never the search filter chip)
                btn_info = _describe_apply_button(driver, apply_btn)
                logger.info(
                    f"Clicking Easy Apply for '{job_title}' at '{company_name}' | target={btn_info}"
                )
                play_audio(f"Clicking Apply for: {job_title}")
                handles_before = list(driver.window_handles)

                # Try several click methods until the Easy Apply form appears.
                # Stop as soon as Contact info / phone form is visible — extra clicks
                # (especially OS click) steal focus, close the form, and trigger Save/Discard.
                # Save does not help; we must keep focus and continue Next/Submit.
                if not _easy_apply_modal_visible(driver):
                    _dismiss_save_discard_prompt(driver)

                def _try_open_easy_apply(btn, method_name):
                    try:
                        if method_name == "native":
                            btn.click()
                            ok = True
                        else:
                            # JS click only — ActionChains/OS click steal focus and trigger Save/Discard.
                            driver.execute_script("arguments[0].click();", btn)
                            ok = True
                    except Exception as e:
                        logger.info(f"Easy Apply {method_name} click error: {e}")
                        return False
                    if ok:
                        logger.info(f"Easy Apply: {method_name} click issued.")
                    human_delay(1.8, 2.6)
                    if _save_discard_prompt_visible(driver):
                        logger.warning(
                            "Save/Discard after %s click — restoring Easy Apply focus (not Discard).",
                            method_name,
                        )
                        _restore_easy_apply_after_focus_loss(driver)
                    _click_continue_applying_fit_warning(driver)
                    # Give the contact form a moment to paint before declaring failure.
                    for _ in range(6):
                        if _easy_apply_modal_visible(driver):
                            _focus_easy_apply_form(driver)
                            return True
                        if _save_discard_prompt_visible(driver):
                            _restore_easy_apply_after_focus_loss(driver)
                        human_delay(0.4, 0.7)
                    return _easy_apply_modal_visible(driver)

                modal_ready = _easy_apply_modal_visible(driver)
                # Stay inside the browser. Extra OS/ActionChains clicks move focus away and
                # LinkedIn shows Save/Discard over the still-open Easy Apply form.
                for method in ("native", "js"):
                    if modal_ready:
                        break
                    fresh = _find_easy_apply_button(driver) or apply_btn
                    if _try_open_easy_apply(fresh, method):
                        modal_ready = True
                        logger.info(f"Easy Apply form detected after {method} click — stopping further click methods.")
                        break
                    if _save_discard_prompt_visible(driver):
                        logger.warning(
                            "Save/Discard appeared after Easy Apply click — focus was lost. "
                            "Closing alert with X to keep the form."
                        )
                        _restore_easy_apply_after_focus_loss(driver)
                        if _easy_apply_modal_visible(driver):
                            modal_ready = True
                            logger.info("Easy Apply form recovered after focus restore.")
                            break
                    logger.info(f"Easy Apply {method} click did not open modal; trying next method.")

                # Short extra wait if a method reported success but form paints slowly.
                deadline = time.time() + (10 if modal_ready else 6)
                diag_logged = False
                while time.time() < deadline:
                    if _save_discard_prompt_visible(driver):
                        # Keep the draft — X returns to Easy Apply. Never Discard here.
                        _restore_easy_apply_after_focus_loss(driver)
                    if _easy_apply_modal_visible(driver):
                        modal_ready = True
                        _focus_easy_apply_form(driver)
                        break
                    _click_continue_applying_fit_warning(driver)
                    if _easy_apply_modal_visible(driver):
                        modal_ready = True
                        _focus_easy_apply_form(driver)
                        break
                    if not diag_logged:
                        try:
                            snap = driver.execute_script(
                                """
                                const out = [];
                                for (const el of document.querySelectorAll('[role="dialog"], .artdeco-modal, .jobs-easy-apply-modal, form, [class*="easy-apply"], [class*="jobs-easy-apply"]')) {
                                  const vis = !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
                                  if (!vis) continue;
                                  out.push({
                                    tag: el.tagName,
                                    cls: (el.className||'').toString().slice(0,80),
                                    text: (el.innerText||'').slice(0,120).replace(/\\s+/g,' ')
                                  });
                                  if (out.length >= 5) break;
                                }
                                const body = (document.body.innerText||'').toLowerCase();
                                out.push({
                                  signal: true,
                                  contact: body.includes('contact info') || body.includes('first name'),
                                  phone: body.includes('mobile phone') || body.includes('phone country'),
                                  saveDiscard: body.includes('save this application'),
                                  pages: /\\d+\\s*\\/\\s*\\d+\\s*pages?/.test(body)
                                });
                                return JSON.stringify(out);
                                """
                            )
                            logger.info(f"Post-Easy-Apply DOM dialogs: {snap}")
                        except Exception:
                            pass
                        diag_logged = True
                    if len(driver.window_handles) > len(handles_before):
                        break
                    human_delay(0.6, 1.0)

                # Re-validate with strict root detection before filling.
                if modal_ready and not _easy_apply_modal_visible(driver):
                    if _save_discard_prompt_visible(driver):
                        _restore_easy_apply_after_focus_loss(driver)
                    if not _easy_apply_modal_visible(driver):
                        logger.warning(
                            "Easy Apply click reported success but no form root is present — "
                            "not entering form fill."
                        )
                        _dump_easy_apply_state(driver, "false_positive_modal_ready")
                        modal_ready = False

                if modal_ready:
                    _focus_easy_apply_form(driver)
                    logger.info(f"Easy Apply modal launched successfully for '{job_title}'! Processing form questions...")
                    play_audio("Answering application questions")
                    success = process_easy_apply_modal(
                        driver, cv_text, continue_despite_fit_warning=True if is_force_first else False
                    )
                    if success == "manual":
                        status = "manual_intervention"
                        try:
                            c = conn.cursor()
                            c.execute('''CREATE TABLE IF NOT EXISTS manual_intervention_jobs 
                                         (job_id TEXT PRIMARY KEY, url TEXT, title TEXT, company TEXT, date_added TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
                            c.execute('INSERT OR IGNORE INTO manual_intervention_jobs (job_id, url, title, company) VALUES (?, ?, ?, ?)', 
                                      (job_id, driver.current_url, job_title, company_name))
                            conn.commit()
                            logger.warning(f"Saved job '{job_title}' to manual_intervention_jobs table.")
                        except Exception as e:
                            logger.error(f"Error saving to manual_intervention_jobs: {e}")
                    elif success == "skip_dropdown":
                        # Treat as applied so this posting is never picked again.
                        status = "applied-skipped-dropdown"
                        logger.warning(
                            "Marked '%s' as %s (unrecoverable dropdowns).",
                            job_title, status,
                        )
                        play_audio(f"Skipped dropdown job: {job_title}")
                    else:
                        status = "applied-easy" if success else "failed-easy"
                    record_job_application(conn, job_id, driver.current_url, job_title, company_name, status)
                else:
                    new_handles = [h for h in driver.window_handles if h not in handles_before]
                    if new_handles:
                        logger.warning(f"Clicking Apply opened external tab for '{job_title}'. Skipping external site.")
                        play_audio(f"External Apply. Skipped: {job_title}")
                        try:
                            driver.switch_to.window(new_handles[-1])
                            driver.close()
                            driver.switch_to.window(handles_before[0])
                        except Exception:
                            pass
                        status = "skipped-external"
                    elif _easy_apply_daily_limit_visible(driver):
                        LAST_CYCLE_EASY_APPLY_LIMIT = True
                        logger.error(
                            "LinkedIn daily Easy Apply limit reached — stopping this cycle "
                            f"(force {force_apply_done}/{FORCE_APPLY_TARGET}, submitted={submitted_count})."
                        )
                        play_audio("LinkedIn Easy Apply daily limit reached. Stopping.")
                        _dump_easy_apply_state(driver, "easy_apply_daily_limit")
                        _dismiss_easy_apply_daily_limit(driver)
                        status = "skipped-daily-limit"
                        capped = True
                    else:
                        logger.warning(
                            f"Easy Apply click did not open a modal for '{job_title}' "
                            f"(no new tab either). Leaving force-first pending."
                        )
                        _dump_easy_apply_state(driver, "modal_never_opened")
                        play_audio(f"Apply modal missing. Skipped: {job_title}")
                        status = "skipped-external"
                    # Do not consume a force-apply slot for external / missing modal / daily limit.
                    # Daily-limit jobs are left unmarked so they can be retried tomorrow.
                    if status != "skipped-daily-limit":
                        if not is_force_first:
                            record_job_application(
                                conn, job_id, driver.current_url, job_title, company_name, status
                            )
                        else:
                            logger.info(
                                "Force-apply still pending — external/missing modal did not count "
                                f"({force_apply_done}/{FORCE_APPLY_TARGET} done)."
                            )
            
                jobs_processed += 1
                if status in ['applied-easy', 'applied-external']:
                    submitted_count += 1
                    # Publish live so a mid-wave hard-stop still sees real applies
                    # (otherwise LAST_CYCLE stays 0 until run_task finishes cleanly).
                    LAST_CYCLE_APPLIED_COUNT = submitted_count
                    if is_force_first and force_apply_remaining > 0:
                        force_apply_remaining -= 1
                        force_apply_done += 1
                        logger.info(
                            f"Force-apply progress: {force_apply_done}/{FORCE_APPLY_TARGET} "
                            f"({force_apply_remaining} remaining this cycle)."
                        )
                        if force_apply_remaining <= 0:
                            logger.info(
                                "Force-apply quota met — further jobs use suitability/match checks."
                            )
                    category_jobs_applied[current_keyword] = category_jobs_applied.get(current_keyword, 0) + 1
                    record_job_application(conn, job_id, driver.current_url, job_title, company_name, "applied-easy")
                    _decide(serial, job_title, "Applied", "applied")
                    force_tag = (
                        f" [force {force_apply_done}/{FORCE_APPLY_TARGET}]"
                        if is_force_first else ""
                    )
                    print(f"  ✅ APPLIED     [Page {cycle_index+1}/{total_pages} - {((cycle_index+1)/max(total_pages, 1))*100:.1f}%]: {job_title} @ {company_name} (#{submitted_count} this run){force_tag}")
                    logger.info(f"Successfully submitted application #{submitted_count} in this run!")
                    play_audio(f"Completed job application {submitted_count} of {MAX_JOBS_PER_CYCLE}. {job_title}")
                    logger.info("")
                    if POST_APPLY_COOLDOWN_MAX > 0:
                        logger.info(
                            f"Cooling off {POST_APPLY_COOLDOWN_MIN:.0f}-{POST_APPLY_COOLDOWN_MAX:.0f}s "
                            f"before the next application."
                        )
                        human_delay(POST_APPLY_COOLDOWN_MIN, POST_APPLY_COOLDOWN_MAX)
                    if submitted_count >= MAX_JOBS_PER_CYCLE:
                        logger.info(f"Reached target of {MAX_JOBS_PER_CYCLE} successful job applications submitted! Stopping run.")
                        break
                elif status == "failed-easy":
                    # Failed form does not consume force-apply quota — try another Easy Apply.
                    _decide(serial, job_title, "Form failed", "failed")
                    print(f"  ⚠️  FAILED      [Page {cycle_index+1}/{total_pages} - {((cycle_index+1)/max(total_pages, 1))*100:.1f}%]: {job_title} @ {company_name}")
                    play_audio(f"Application failed: {job_title}")
                elif status == "applied-skipped-dropdown":
                    # Too many dropdowns: marked applied so we won't retry, but do NOT
                    # consume a force-apply proof slot (keep looking for simpler EA jobs).
                    _decide(serial, job_title, "Skipped dropdowns", "skipped_dropdown")
                    print(f"  ⏭  DROPDOWN   [Page {cycle_index+1}/{total_pages} - {((cycle_index+1)/max(total_pages, 1))*100:.1f}%]: {job_title} @ {company_name} (marked applied, won't retry; force slot kept)")
                    if is_force_first:
                        logger.info(
                            "Force-apply slot not consumed by dropdown-skip "
                            f"({force_apply_done}/{FORCE_APPLY_TARGET} done)."
                        )
                elif status == "skipped-external":
                    _decide(serial, job_title, "External button", "external_button")
                    print(f"  🔗 EXTERNAL    [Page {cycle_index+1}/{total_pages} - {((cycle_index+1)/max(total_pages, 1))*100:.1f}%]: {job_title} @ {company_name}")
                elif status == "skipped-daily-limit":
                    _decide(serial, job_title, "Daily Easy Apply limit", "other")
                    print(
                        f"  🛑 DAILY LIMIT [Page {cycle_index+1}/{total_pages} - "
                        f"{((cycle_index+1)/max(total_pages, 1))*100:.1f}%]: "
                        f"{job_title} @ {company_name}"
                    )
                else:
                    _decide(serial, job_title, "Other", "other")
                    print(f"  ❓ OTHER       [Page {cycle_index+1}/{total_pages} - {((cycle_index+1)/max(total_pages, 1))*100:.1f}%]: {job_title} @ {company_name}")

                if LAST_CYCLE_EASY_APPLY_LIMIT:
                    logger.info("Stopping card loop — LinkedIn daily Easy Apply limit.")
                    break
                if jobs_processed >= MAX_CARDS_PER_CYCLE:
                    logger.info(
                        f"Reached max card evaluation limit ({MAX_CARDS_PER_CYCLE} cards). Stopping run."
                    )
                    break
                
            except Exception as e:
                logger.error(f"Error processing job card {i}: {e}")
                _decide(serial, locals().get("card_title_text") or "?", "Other", "other")
                continue

        # Cards never reached (early stop) still count toward jobs-on-page.
        decided_serials = {s for s, _, _ in job_decisions}
        for i, (card_link, job_id, title_hint) in enumerate(unique_cards):
            serial = serial_base + i + 1
            if serial in decided_serials:
                continue
            _decide(serial, title_hint or "?", "Not evaluated", "not_evaluated")


        # --- END OF PAGE LOOP ITERATION ---
        serial_base += len(unique_cards)
        pages_visited.append(target_page)
        logger.info(f"Finished processing page {target_page}. Advancing unique page slot + resume cursor.")

        if LAST_CYCLE_EASY_APPLY_LIMIT:
            capped = True
            logger.info("LinkedIn daily Easy Apply limit — breaking out of page loop.")
        elif submitted_count >= MAX_JOBS_PER_CYCLE:
            capped = True
            logger.info("Reached max jobs per cycle. Breaking out of page loop.")
        elif jobs_processed >= MAX_CARDS_PER_CYCLE:
            capped = True
            logger.info(
                f"Reached card limit ({MAX_CARDS_PER_CYCLE}). Breaking out of page loop."
            )
        last_finished_keyword = current_keyword
        # Always consume this page slot (never let the next keyword reuse Target page).
        # On cap: stay on this page/keyword so the next wave continues here.
        _consume_this_page_slot(stay_on_page=capped)
        if capped:
            break
            
        current_percent = int(((cycle_index + 1) / total_pages) * 100)
        # Check if we crossed a new 10% threshold
        if current_percent >= last_announced_percent + 10:
            last_announced_percent = (current_percent // 10) * 10
            logger.info(f"\033[94mProgress Update: Automation is {last_announced_percent}% complete.\033[0m")
            play_audio(f"Automation is {last_announced_percent} percent complete")

    # Final cursor write — per-page checkpoints already moved resume_page forward
    # (or left it on the capped page). Persist once more for safety.
    save_page, save_keyword = resume_page, resume_keyword
    save_easy_apply_resume(conn, save_page, save_keyword, jobs_account)
    logger.info(
        f"Easy Apply cycle cursor final: page {save_page}, "
        f"keyword {save_keyword or 'first keyword in the cycle'}, "
        f"max_search_page={max_page}, capped={capped}"
    )

    # --- DETAILED END-OF-SESSION REPORT GENERATION ---
    try:
        cur = conn.cursor()
        cur.execute("SELECT job_id, title, company, status, applied_at FROM job_applications WHERE applied_at >= ? ORDER BY applied_at DESC", (session_start_time_utc,))
        recent_rows = cur.fetchall()
        
        applied_list = [r for r in recent_rows if r[3] in ['applied-easy', 'applied-external']]
        skipped_list = [r for r in recent_rows if r[3].startswith('skipped')]
        failed_list = [r for r in recent_rows if r[3].startswith('failed')]
        
        # Keep track in the db
        local_time_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        cur.execute("INSERT INTO cycle_results (local_time, jobs_processed, applied, skipped, failed) VALUES (?, ?, ?, ?, ?)",
                   (local_time_str, jobs_processed, len(applied_list), len(skipped_list), len(failed_list)))
        conn.commit()
        # Progress is ntfy-only (run_easy_apply / suite notify_*). Do not email.

        disp_total = sum(disp.values())
        page_shown = pagination_page_ui if pagination_page_ui is not None else (target_page or start_page)
        report_msg = "\n" + "=" * 65 + "\n"
        report_msg += "          DETAILED LINKEDIN JOBS APPLICATION REPORT          \n"
        report_msg += "=" * 65 + "\n"
        
        report_msg += f"  • DB Target Pages Processed: {', '.join(map(str, pages_visited))}\n"
        
        report_msg += f"  • Total Cards Evaluated in Run: {cards_scanned}\n"
        if screenshot_path:
            report_msg += f"  • Page Screenshot: {screenshot_path}\n"
        report_msg += f"  • Successfully Submitted Applications: {disp['applied']}\n"
        report_msg += f"  • Skipped Jobs ('just Apply' / External / Duplicates): {len(skipped_list)}\n"
        report_msg += f"  • Failed Applications (Modal Stuck / Validation Error): {disp['failed']}\n"
        report_msg += "-" * 65 + "\n"
        report_msg += "  Detailed Session Disposition:\n"
        report_msg += f"    [✓] Successfully Applied       : {disp['applied']}\n"
        report_msg += f"    [⏭] Skipped (Already in DB)    : {disp['already_in_db']}\n"
        report_msg += f"    [⏭] Skipped (Duplicate Title)  : {disp['duplicate_title']}\n"
        report_msg += f"    [⏭] Skipped (Excluded Keyword): {disp['excluded']}\n"
        report_msg += f"    [⏭] Skipped (Promoted)        : {disp['promoted']}\n"
        report_msg += f"    [⏭] Skipped (Applied Badge)   : {disp['already_applied_badge']}\n"
        report_msg += f"    [⏭] Skipped (External Card)    : {disp['external_card']}\n"
        report_msg += f"    [⏭] Skipped (External Button)  : {disp['external_button']}\n"
        report_msg += f"    [⏭] Skipped (No Apply Button)  : {disp['no_button']}\n"
        report_msg += f"    [⏭] Skipped (Low Match)       : {disp['low_match']}\n"
        report_msg += f"    [⏭] Skipped (Click Failed)    : {disp['click_failed']}\n"
        report_msg += f"    [⚠️] Failed (Form Error/Stuck) : {disp['failed']}\n"
        report_msg += f"    [•] Not Evaluated (Stopped)   : {disp['not_evaluated']}\n"
        report_msg += f"    [•] Other                     : {disp['other']}\n"
        report_msg += f"    [=] Disposition Total         : {disp_total} (must equal Jobs Found on This Page)\n"
        report_msg += "-" * 65 + "\n"
        report_msg += f"  Per-Job Decisions (LinkedIn page {page_shown}):\n"
        for serial, title, decision in sorted(job_decisions, key=lambda x: x[0]):
            line = f"  #{serial:02d}  {title:<36}  →  {decision}"
            report_msg += line + "\n"
            logger.info(f"JOB_DECISION: #{serial}|{title}|{decision}")
        report_msg += "-" * 65 + "\n"
        # Machine-readable line for suite diagnostics (must sum to jobs_on_page).
        logger.info(
            "DISPOSITION_COUNTS: "
            f"jobs_on_page={jobs_on_page} pagination_page={page_shown} db_target_page={target_page} "
            f"applied={disp['applied']} already_in_db={disp['already_in_db']} "
            f"duplicate_title={disp['duplicate_title']} excluded={disp['excluded']} "
            f"promoted={disp['promoted']} already_applied_badge={disp['already_applied_badge']} "
            f"external_card={disp['external_card']} external_button={disp['external_button']} "
            f"no_button={disp['no_button']} low_match={disp['low_match']} "
            f"failed={disp['failed']} click_failed={disp['click_failed']} "
            f"not_evaluated={disp['not_evaluated']} other={disp['other']} "
            f"total={disp_total}"
        )
        if screenshot_path:
            logger.info(f"PAGE_SCREENSHOT: {screenshot_path}")
        
        if applied_list:
            report_msg += "✅ SUCCESSFULLY SUBMITTED APPLICATIONS:\n"
            for idx, r in enumerate(applied_list, 1):
                report_msg += f"  {idx}. [{r[1]}] at [{r[2]}] (Job ID: {r[0]}) - {r[4]}\n"
        else:
            report_msg += "⚠️ NO APPLICATIONS WERE CONFIRMED SUBMITTED IN THIS RUN.\n"
            
        if failed_list:
            report_msg += "\n❌ FAILED APPLICATION ATTEMPTS:\n"
            for idx, r in enumerate(failed_list, 1):
                report_msg += f"  {idx}. [{r[1]}] at [{r[2]}] (Job ID: {r[0]}) - Status: {r[3]}\n"

        if skipped_list:
            report_msg += "\n⏭️ SKIPPED JOBS SUMMARY:\n"
            counts = {}
            for r in skipped_list:
                counts[r[3]] = counts.get(r[3], 0) + 1
            for k, v in counts.items():
                report_msg += f"  • {k}: {v} jobs\n"
                
        report_msg += "=" * 65 + "\n"
        logger.info(report_msg)
        print(report_msg)
        LAST_CYCLE_APPLIED_COUNT = disp["applied"]
    except Exception as rep_err:
        logger.error(f"Error generating session report: {rep_err}")
        LAST_CYCLE_APPLIED_COUNT = submitted_count

    play_audio(f"Execution cycle completed. {_jobs_applied_phrase(LAST_CYCLE_APPLIED_COUNT)}")

    # Advance when every job found on this page got a decision (apply/skip/fail).
    # Do not block on currentJobId — LinkedIn often re-adds it even on the correct page.
    try:
        page_fully_processed = (
            jobs_on_page > 0
            and disp.get("not_evaluated", 0) == 0
            and sum(disp.values()) == jobs_on_page
        )
        if page_fully_processed:
            advance_page(conn)
            logger.info(
                f"  📄 Page {target_page} fully processed ({jobs_on_page} jobs) — "
                f"next cycle will use the next page."
            )
        elif navigation_confirmed:
            advance_page(conn)
        else:
            logger.warning(
                "  📄 Page counter NOT advanced — page was not fully processed "
                f"(jobs_on_page={jobs_on_page}, not_evaluated={disp.get('not_evaluated', '?')})."
            )
        print(f"The number of applications made in the cycle is {disp.get('applied', 0)}.")
    except Exception as adv_err:
        logger.warning("End-of-cycle page advance/report footer failed: %s", adv_err)
        print(f"The number of applications made in the cycle is {submitted_count}.")
    conn.close()
    return True



def get_label_for(driver, el):
    """Walk up to find the nearest label or legend."""
    try:
        inp_id = el.get_attribute("id")
        if inp_id:
            lbl = driver.find_elements(By.XPATH, f"//label[@for='{inp_id}']")
            if lbl:
                return lbl[0].text.strip()
        parent = el
        for _ in range(5):
            parent = driver.execute_script("return arguments[0].parentElement;", parent)
            if not parent:
                break
            lbl_els = parent.find_elements(By.TAG_NAME, "label") if hasattr(parent, "find_elements") else []
            if not lbl_els:
                try:
                    lbl_els = driver.execute_script(
                        "return arguments[0].querySelectorAll('label, legend');", parent)
                except Exception:
                    lbl_els = []
            for l in lbl_els:
                t = l.text.strip() if hasattr(l, "text") else ""
                if t:
                    return t
    except Exception:
        pass
    return ""

def _fix_form_errors(driver, cv_text, source="linkedin"):
    """Scan the entire visible modal for validation errors, re-answer each bad field.
    Works after any Next/Review click, not just Submit.
    Returns the number of fields corrected."""
    import re as _re

    corrected = 0
    try:
        # Global scan — LinkedIn puts errors in artdeco-inline-feedback--error
        # anywhere in the modal, not necessarily inside a grouping.
        err_els = driver.find_elements(
            By.XPATH,
            "//*[contains(@class,'artdeco-inline-feedback') and contains(@class,'error')]"
            " | //*[@role='alert' and string-length(normalize-space(text())) > 0]"
        )
        err_els = [e for e in err_els if e.is_displayed() and e.text.strip()]

        # Also collect inputs marked aria-invalid="true" even without a visible message
        invalid_inputs = driver.find_elements(By.XPATH, "//input[@aria-invalid='true'] | //textarea[@aria-invalid='true']")
        invalid_inputs = [i for i in invalid_inputs if i.is_displayed()]

        if not err_els and not invalid_inputs:
            return 0

        # Build a map: input element → (error_text, label)
        to_fix = {}   # {input_el: (err_text, label)}

        # For each error element, find the nearest associated input or custom dropdown button
        for err_el in err_els:
            err_text = err_el.text.strip()
            try:
                # Look inside the error's parent container for inputs, selects, or artdeco triggers
                container = driver.execute_script(
                    "var p=arguments[0]; for(var i=0;i<6;i++){p=p.parentElement; if(!p)break; "
                    "var ins=p.querySelectorAll('input,textarea,select,button[role=\"combobox\"],button.artdeco-dropdown__trigger'); "
                    "if(ins.length)return p;} return null;",
                    err_el
                )
                if container:
                    # 1. Custom artdeco dropdown trigger buttons
                    triggers = container.find_elements(By.XPATH, ".//button[contains(@class,'artdeco-dropdown__trigger') or @role='combobox' or contains(@class,'select-input') or contains(@id,'select')]")
                    triggers = [t for t in triggers if t.is_displayed()]
                    for trg in triggers:
                        to_fix[trg] = (err_text, get_label_for(driver, trg), "custom_dropdown")

                    # 2. Native select elements
                    sels = container.find_elements(By.XPATH, ".//select")
                    sels = [s for s in sels if s.is_displayed()]
                    for s in sels:
                        if s not in to_fix:
                            to_fix[s] = (err_text, get_label_for(driver, s), "select")

                    # 3. Inputs & textareas
                    inps = container.find_elements(By.XPATH, ".//input | .//textarea")
                    inps = [i for i in inps if i.is_displayed() and (i.get_attribute("type") or "").lower() not in ["hidden", "checkbox", "radio", "file", "submit", "button"]]
                    for inp in inps:
                        if inp not in to_fix:
                            to_fix[inp] = (err_text, get_label_for(driver, inp), "input")
            except Exception:
                pass

        # Also include aria-invalid inputs with a generic message if not already mapped
        for inp in invalid_inputs:
            if inp not in to_fix:
                to_fix[inp] = ("This field has an invalid value. Enter a correct format.", get_label_for(driver, inp), "input")

        # Re-answer each bad field
        for el, (err_text, label, el_kind) in to_fix.items():
            try:
                if el_kind in ("custom_dropdown", "select"):
                    logger.info(
                        "  Fixing %s error for '%s': error='%s'",
                        el_kind, label, err_text,
                    )
                    if _select_native_or_custom_dropdown(
                        driver, el, label or "", cv_text, error_text=err_text or ""
                    ):
                        corrected += 1
                    continue

                elif el_kind == "input":
                    bad_val = el.get_attribute("value") or ""
                    if _is_typeahead_input(el, label):
                        if fill_typeahead_select(driver, el, bad_val or "Pune", label=label or "location"):
                            corrected += 1
                            human_delay(0.3, 0.7)
                        continue
                    
                    is_numeric = (
                        (el.get_attribute("type") or "").lower() == "number"
                        or any(k in (el.get_attribute("inputmode") or "").lower() for k in ["numeric", "decimal"])
                        or any(k in label.lower() for k in ["salary","ctc","compensation","income","how many","years","number"])
                        or any(k in err_text.lower() for k in ["decimal","numeric","number"])
                    )
                    q_type = "number" if is_numeric else "text"
                    new_ans = get_ai_answer(label or "field", cv_text, q_type,
                                            error_context=err_text, previous_answer=bad_val,
                                            source=source)
                    if new_ans:
                        try:
                            el.clear()
                        except Exception:
                            driver.execute_script("arguments[0].value = '';", el)
                        el.send_keys(str(new_ans))
                        driver.execute_script("arguments[0].dispatchEvent(new Event('input', { bubbles: true })); arguments[0].dispatchEvent(new Event('change', { bubbles: true }));", el)
                        logger.info(f"  Error-corrected '{label[:50]}': '{bad_val}' -> '{new_ans}' (err: {err_text[:60]})")
                        corrected += 1
                        human_delay(0.3, 0.7)
            except Exception as fe:
                logger.warning(f"  _fix_form_errors field error: {fe}")

    except Exception as e:
        logger.warning(f"  _fix_form_errors outer error: {e}")

    return corrected

def apply_to_job_url(driver, jobs_url: str, dry_run: bool = False) -> dict:
    """
    Navigate directly to a LinkedIn job URL (e.g. linkedin.com/jobs/view/1234567890/),
    check suitability, and attempt Easy Apply if the job is eligible.

    This is the reusable entry point for the Inbox Hiring Emailer — it lets it attempt
    Easy Apply on a jobs link shared via Gmail, reusing the full existing suitability
    gatekeeper and form-filling logic without reinventing the wheel.

    Returns a dict: {status, reason, job_id, job_title, company, job_url}
    status values: 'applied-easy', 'failed-easy', 'skipped-unsuitable',
                   'skipped-external', 'skipped-no-button', 'already-applied',
                   'manual_intervention', 'error', 'dry_run'
    """
    result = {
        "status": "error", "reason": "", "job_id": "",
        "job_title": "", "company": "", "job_url": jobs_url,
    }
    try:
        import re as _re
        # Extract numeric job ID from URL
        id_match = _re.search(r'/jobs/view/(?:[^/]+-)?(\d{8,})', jobs_url)
        if not id_match:
            result["reason"] = f"Could not extract job ID from URL: {jobs_url}"
            logger.warning(f"  apply_to_job_url: {result['reason']}")
            return result
        job_id = id_match.group(1)
        result["job_id"] = job_id

        conn = init_jobs_db()
        try:
            if already_applied(conn, job_id):
                result.update(status="already-applied", reason=f"Job {job_id} already in jobs DB")
                logger.info(f"  apply_to_job_url: {result['reason']}")
                return result

            cv_text = extract_cv_text()
            if not cv_text:
                result["reason"] = "CV text not available"
                logger.error(f"  apply_to_job_url: {result['reason']}")
                return result

            logger.info(f"  🔗 Navigating to job URL: {jobs_url}")
            driver.get(jobs_url)
            from Zlinkedin_utils import human_delay as _hd
            _hd(4, 6)

            # Extract title, company, description from the right pane
            job_info = driver.execute_script("""
                var res = {title: '', company: '', desc: ''};
                var t = document.querySelector(
                    '.job-details-jobs-unified-top-card__job-title, '
                    + '.jobs-unified-top-card__job-title, '
                    + '.job-details-jobs-unified-top-card h1, '
                    + '.jobs-unified-top-card h1, h1.t-24'
                );
                if (t && t.innerText) res.title = t.innerText.trim().split('\\n')[0].trim();
                if (!res.title) {
                    var m = window.location.href.match(/\\/jobs\\/view\\/([a-zA-Z0-9\\-]+)-(\\d+)/);
                    if (m && m[1]) res.title = m[1].replace(/-/g, ' ').trim();
                }
                var c = document.querySelector(
                    '.job-details-jobs-unified-top-card__company-name, '
                    + '.jobs-unified-top-card__company-name, a[href*="/company/"]'
                );
                if (c && c.innerText) res.company = c.innerText.trim();
                var d = document.querySelector(
                    '#job-details, .jobs-description-content__text, '
                    + '.jobs-description__content, .jobs-box__html-content'
                );
                if (d && d.innerText) res.desc = d.innerText.trim();
                return res;
            """) or {}

            job_title   = (job_info.get("title")   or "Unknown Title").strip()
            company_name = (job_info.get("company") or "Unknown Company").strip()
            job_desc    = (job_info.get("desc")    or "").strip()
            result["job_title"] = job_title
            result["company"]   = company_name
            logger.info(f"  Job: '{job_title}' @ '{company_name}'")

            # Suitability check
            suitable, reason = is_job_suitable(job_title, cv_text, job_description=job_desc,
                                               company_name=company_name)
            if not suitable:
                result.update(status="skipped-unsuitable", reason=reason)
                logger.info(f"  apply_to_job_url: skipped — {reason}")
                record_job_application(conn, job_id, jobs_url, job_title, company_name, "skipped-unsuitable")
                return result

            if dry_run:
                result.update(status="dry_run", reason=f"suitable — dry run, not applying ({reason})")
                logger.info(f"  apply_to_job_url: dry run — would apply to '{job_title}'")
                return result

            # Find Easy Apply button
            try:
                apply_btns = driver.find_elements(By.XPATH,
                    "//button[contains(@class,'jobs-apply-button')] | "
                    "//button[.//span[contains(text(),'Easy Apply') or contains(text(),'in Apply')]] | "
                    "//button[contains(@aria-label,'Apply to')]"
                )
                apply_btns = [b for b in apply_btns if b.is_displayed()]
            except Exception:
                apply_btns = []

            if not apply_btns:
                result.update(status="skipped-no-button", reason="No Apply button found on the page")
                logger.warning(f"  apply_to_job_url: {result['reason']} for '{job_title}'")
                record_job_application(conn, job_id, jobs_url, job_title, company_name, "skipped-no-button")
                return result

            btn_text = apply_btns[0].text.lower()
            btn_html = apply_btns[0].get_attribute("outerHTML").lower()
            if "easy" not in btn_text and "in apply" not in btn_text and "linkedin-bug" not in btn_html:
                result.update(status="skipped-external", reason=f"Apply button is external (not Easy Apply): '{btn_text}'")
                logger.info(f"  apply_to_job_url: {result['reason']}")
                record_job_application(conn, job_id, jobs_url, job_title, company_name, "skipped-external")
                return result

            logger.info(f"  ✅ Easy Apply found for '{job_title}' — clicking...")
            try:
                apply_btns[0].click()
            except Exception:
                driver.execute_script("arguments[0].click();", apply_btns[0])
            _hd(2, 4)

            # Confirm modal opened
            modal_elems = driver.find_elements(By.XPATH,
                "//div[contains(@class,'jobs-easy-apply-modal') or contains(@class,'artdeco-modal') "
                "or contains(@class,'jobs-easy-apply-content')]"
            )
            if not modal_elems:
                # Modal may have opened external tab
                if len(driver.window_handles) > 1:
                    driver.switch_to.window(driver.window_handles[-1])
                    driver.close()
                    driver.switch_to.window(driver.window_handles[0])
                result.update(status="skipped-external", reason="Clicking Apply opened external tab")
                logger.warning(f"  apply_to_job_url: {result['reason']}")
                record_job_application(conn, job_id, jobs_url, job_title, company_name, "skipped-external")
                return result

            logger.info(f"  📋 Easy Apply modal open — filling form for '{job_title}'...")
            success = process_easy_apply_modal(driver, cv_text)

            if success == "manual":
                status = "manual_intervention"
                try:
                    conn.execute(
                        "CREATE TABLE IF NOT EXISTS manual_intervention_jobs "
                        "(job_id TEXT PRIMARY KEY, url TEXT, title TEXT, company TEXT, "
                        "date_added TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
                    )
                    conn.execute(
                        "INSERT OR IGNORE INTO manual_intervention_jobs (job_id, url, title, company) "
                        "VALUES (?, ?, ?, ?)", (job_id, jobs_url, job_title, company_name)
                    )
                    conn.commit()
                except Exception as db_err:
                    logger.warning(f"  Could not save to manual_intervention_jobs: {db_err}")
            else:
                status = "applied-easy" if success else "failed-easy"

            record_job_application(conn, job_id, jobs_url, job_title, company_name, status)
            result.update(status=status, reason=f"Easy Apply {'succeeded' if success == True else ('needs manual intervention' if success == 'manual' else 'failed')}")
            logger.info(f"  apply_to_job_url: {status} — '{job_title}' @ '{company_name}'")
            return result

        finally:
            conn.close()

    except Exception as e:
        result.update(status="error", reason=str(e))
        logger.error(f"  apply_to_job_url error: {e}")
        return result


def _is_garbage_job_title(title: str) -> bool:
    t = (title or "").strip().lower()
    if not t:
        return True
    garbage = (
        "about the job",
        "people you can reach out to",
        "meet the hiring team",
        "similar jobs",
        "job search",
        "unknown title",
        "unknown",
        "more",
        "show more",
        "see more",
        "show less",
        "applied",
        "viewed",
        "promoted",
        "how promoted jobs are ranked",
        "use ai to assess how you fit",
    )
    return (
        t in garbage
        or t.startswith("people you can")
        or "promoted jobs are ranked" in t
        or "use ai to assess" in t
    )


def _dump_apply_controls(driver) -> str:
    """Short debug dump of Apply-like controls currently on screen."""
    try:
        return driver.execute_script(
            """
            const out = [];
            const nodes = document.querySelectorAll('button, a, div[role="button"]');
            for (const n of nodes) {
              const label = ((n.innerText || '') + ' ' + (n.getAttribute('aria-label') || ''))
                .toLowerCase().replace(/\\s+/g,' ').trim();
              if (!label.includes('apply')) continue;
              const visible = !!(n.offsetWidth || n.offsetHeight || n.getClientRects().length);
              out.push({
                tag: n.tagName,
                cls: (n.className || '').toString().slice(0,80),
                label: label.slice(0,120),
                visible
              });
              if (out.length >= 8) break;
            }
            return JSON.stringify(out);
            """
        ) or "[]"
    except Exception as e:
        return f"dump-failed:{e}"


def _describe_apply_button(driver, btn) -> str:
    try:
        return driver.execute_script(
            """
            const n = arguments[0];
            if (!n) return 'null';
            const label = ((n.innerText || '') + ' | ' + (n.getAttribute('aria-label') || '')).replace(/\\s+/g,' ').trim();
            const cls = (n.className || '').toString().slice(0,100);
            const rect = n.getBoundingClientRect();
            return JSON.stringify({tag:n.tagName, cls, label: label.slice(0,140), x:Math.round(rect.x), y:Math.round(rect.y)});
            """,
            btn,
        )
    except Exception as e:
        return f"describe-failed:{e}"


def _find_easy_apply_button(driver):
    """Locate the job's Easy Apply / Apply control in the details top-card.

    Must NOT match the search-bar 'Easy Apply' filter chip — that was being
    clicked instead of the real apply button, so no modal opened.

    New LinkedIn UI often renders Easy Apply as a plain <a> with obfuscated
    classes (no jobs-apply-button / role=button). Those must still match.
    """
    try:
        btn = driver.execute_script(
            """
            const isFilterControl = (n, label, cls, html) => {
              if (label.includes('filter') || label.includes('show only') || label.includes('easy apply jobs')) return true;
              if (cls.includes('search-reusables') || cls.includes('filter') || cls.includes('artdeco-pill')) return true;
              if (html.includes('search-reusables__filter') || html.includes('reusable-search-filters')) return true;
              if (n.closest('.search-reusables__filter-binary-toggle, .search-reusables__filter-pill-button, .jobs-search-box, .search-filters-bar, header, .global-nav')) return true;
              return false;
            };
            const isLeftRailJobCard = (n, label) => {
              // Job-card rows often append "· easy apply" to a long title; skip those.
              if (n.closest('.jobs-search-results-list, .scaffold-layout__list, li.jobs-search-results__list-item, .job-card-container')) return true;
              if (label.length > 90) return true;
              return false;
            };
            const scopes = [
              document.querySelector('.job-details-jobs-unified-top-card'),
              document.querySelector('.jobs-unified-top-card'),
              document.querySelector('.jobs-details-top-card'),
              document.querySelector('.jobs-s-apply'),
              document.querySelector('.jobs-apply-button--top-card') && document.querySelector('.jobs-apply-button--top-card').closest('div'),
              document.querySelector('.scaffold-layout__detail'),
              document.querySelector('.jobs-search__job-details'),
              document.querySelector('.jobs-details'),
              document.querySelector('.job-view-layout'),
              document.querySelector('main')
            ].filter(Boolean);
            // Prefer the dedicated LinkedIn apply button class first.
            for (const scope of scopes) {
              const dedicated = scope.querySelectorAll('button.jobs-apply-button, a.jobs-apply-button, button.jobs-apply-button--top-card');
              for (const n of dedicated) {
                const label = ((n.innerText || '') + ' ' + (n.getAttribute('aria-label') || '')).toLowerCase().replace(/\\s+/g,' ').trim();
                const cls = (n.className || '').toString().toLowerCase();
                const html = (n.outerHTML || '').toLowerCase();
                const visible = !!(n.offsetWidth || n.offsetHeight || n.getClientRects().length);
                if (!visible || isFilterControl(n, label, cls, html)) continue;
                if (html.includes('external-link') || label.includes('company website')) continue;
                return n;
              }
            }
            const seen = new Set();
            const rank = (label, cls, html, tag) => {
              if (label.includes('easy apply to this job') || label.includes('easy apply to ')) return 4;
              // New UI: "easy apply easy apply to this job" on a plain <a>
              if (label.includes('easy apply') && label.includes('to this job')) return 4;
              if (label === 'easy apply' || label.startsWith('easy apply easy apply')) return 4;
              if (label.includes('easy apply') || label.includes('in apply')) return 3;
              if (cls.includes('jobs-apply-button') || html.includes('linkedin-bug')) return 2;
              if (label.startsWith('apply') || label.includes(' apply to ')) return 1;
              return 0;
            };
            let best = null, bestScore = 0;
            const scan = (root) => {
              // Include plain <a> — LinkedIn now uses obfuscated anchor CTAs without role=button.
              const nodes = root.querySelectorAll('button, div[role="button"], a[role="button"], a.jobs-apply-button, a');
              for (const n of nodes) {
                if (seen.has(n)) continue;
                seen.add(n);
                const label = ((n.innerText || '') + ' ' + (n.getAttribute('aria-label') || '')).toLowerCase().replace(/\\s+/g, ' ').trim();
                const cls = (n.className || '').toString().toLowerCase();
                const html = (n.outerHTML || '').toLowerCase();
                const visible = !!(n.offsetWidth || n.offsetHeight || n.getClientRects().length);
                if (!visible) continue;
                if (isFilterControl(n, label, cls, html)) continue;
                if (label.includes('unlock') || label.includes('premium') || label.includes('save')) continue;
                if (label.includes('why apply') || label.includes('jobgether.com')) continue;
                if (!label.includes('apply') && !cls.includes('jobs-apply-button')) continue;
                if (html.includes('external-link') || label.includes('company website')) continue;
                // Plain anchors: only clear Easy Apply CTAs (not left-rail job cards).
                if (n.tagName === 'A' && !n.getAttribute('role') && !cls.includes('jobs-apply-button')) {
                  const isEasyCta = (
                    label.includes('easy apply to this job')
                    || label.includes('easy apply to ')
                    || label === 'easy apply'
                    || label.startsWith('easy apply easy apply')
                  );
                  if (!isEasyCta || isLeftRailJobCard(n, label)) continue;
                }
                let score = rank(label, cls, html, n.tagName);
                if (label.includes('easy apply') && n.tagName === 'BUTTON') score = Math.max(score, 3);
                if (score > bestScore) { best = n; bestScore = score; }
              }
            };
            for (const scope of scopes) {
              scan(scope);
              if (bestScore >= 3) break;
            }
            // Fallback: full document — new LinkedIn layout often drops old top-card class names.
            if (bestScore < 3) scan(document);
            return best;
            """
        )
        if btn is not None:
            return btn
    except Exception:
        pass
    try:
        candidates = driver.find_elements(
            By.XPATH,
            "//div[contains(@class,'job-details') or contains(@class,'jobs-unified-top-card') or contains(@class,'scaffold-layout__detail') or contains(@class,'job-view-layout') or self::main]"
            "//button[contains(@class,'jobs-apply-button')] | "
            "//div[contains(@class,'job-details') or contains(@class,'jobs-unified-top-card') or contains(@class,'scaffold-layout__detail')]"
            "//a[contains(@class,'jobs-apply-button')] | "
            "//div[contains(@class,'job-details') or contains(@class,'jobs-unified-top-card') or contains(@class,'scaffold-layout__detail') or contains(@class,'job-view-layout')]"
            "//button[contains(translate(@aria-label,'EASYAPPLY','easyapply'),'easy apply') and not(contains(translate(@aria-label,'FILTER','filter'),'filter'))] | "
            # New obfuscated UI: plain <a> Easy Apply CTA
            "//a[contains(translate(@aria-label,'EASYAPPLY','easyapply'),'easy apply') and "
            "(contains(translate(@aria-label,'THISJOB','thisjob'),'this job') or contains(translate(normalize-space(.),'EASYAPPLY','easyapply'),'easy apply')) "
            "and not(contains(@href,'/jobs/view/')) and not(ancestor::*[contains(@class,'jobs-search-results') or contains(@class,'scaffold-layout__list')])] | "
            "//a[contains(translate(normalize-space(.),'EASYAPPLY','easyapply'),'easy apply') and "
            "string-length(normalize-space(.)) < 80 and "
            "not(contains(@href,'/jobs/view/')) and "
            "not(ancestor::*[contains(@class,'jobs-search-results') or contains(@class,'scaffold-layout__list') or contains(@class,'job-card')])]",
        )
        for b in candidates:
            try:
                if not b.is_displayed():
                    continue
                label = ((b.text or "") + " " + (b.get_attribute("aria-label") or "")).lower()
                html = (b.get_attribute("outerHTML") or "").lower()
                cls = (b.get_attribute("class") or "").lower()
                if "filter" in label or "search-reusables" in html or "artdeco-pill" in cls:
                    continue
                if "company website" in label or "external-link" in html:
                    continue
                if (
                    "easy" in label
                    or "in apply" in label
                    or "jobs-apply-button" in cls
                    or "linkedin-bug" in html
                    or label.strip().startswith("apply")
                ):
                    return b
            except Exception:
                continue
    except Exception:
        pass
    return None


def _wait_for_easy_apply_button(driver, timeout_s: float = 12.0):
    """Poll until Easy Apply/Apply control appears after the right pane loads."""
    deadline = time.time() + timeout_s
    last = None
    while time.time() < deadline:
        last = _find_easy_apply_button(driver)
        if last is not None:
            return last
        human_delay(0.6, 1.0)
    return last


def _save_discard_prompt_visible(driver) -> bool:
    try:
        return bool(
            driver.execute_script(
                """
                const body = (document.body && document.body.innerText || '').toLowerCase();
                if (body.includes('save this application') || body.includes('save the application')) return true;
                for (const n of document.querySelectorAll('[role="alertdialog"], [role="dialog"]')) {
                  const t = (n.innerText || '').toLowerCase();
                  if (t.includes('save this application') || (t.includes('discard') && t.includes('save'))) return true;
                }
                return false;
                """
            )
        )
    except Exception:
        return False


def _restore_easy_apply_after_focus_loss(driver) -> bool:
    """Save/Discard appears when focus leaves Easy Apply. Click X/Dismiss to return to the form.

    Never click Discard here — that abandons the in-progress application.
    """
    if not _save_discard_prompt_visible(driver):
        return False
    try:
        clicked = driver.execute_script(
            """
            const alerts = Array.from(document.querySelectorAll('[role="alertdialog"], [role="dialog"]'));
            let alert = null;
            for (const n of alerts) {
              const t = (n.innerText || '').toLowerCase();
              if (t.includes('save this application') || t.includes('save the application')
                  || (t.includes('discard') && t.includes('save') && t.includes('application'))) {
                alert = n; break;
              }
            }
            if (!alert) return 'none';
            // Prefer the X / Dismiss / Close on the alert — returns to Easy Apply form.
            const closers = Array.from(alert.querySelectorAll('button, [role="button"]'));
            for (const b of closers) {
              const label = ((b.getAttribute('aria-label') || '') + ' ' + (b.innerText || ''))
                .toLowerCase().replace(/\\s+/g, ' ').trim();
              const visible = !!(b.offsetWidth || b.offsetHeight || b.getClientRects().length);
              if (!visible) continue;
              if (label.includes('dismiss') || label.includes('close') || label === 'x'
                  || (b.getAttribute('aria-label') || '').toLowerCase() === 'dismiss') {
                try { b.click(); return 'dismiss'; } catch (e) {
                  try {
                    b.dispatchEvent(new MouseEvent('click', {bubbles:true,cancelable:true,view:window}));
                    return 'dismiss';
                  } catch (e2) {}
                }
              }
            }
            // Fallback: Escape often closes the alert without discarding.
            return 'need_escape';
            """
        )
    except Exception as e:
        logger.warning("Restore from Save/Discard failed: %s", e)
        clicked = None

    if clicked == "dismiss":
        logger.info("Closed Save/Discard with Dismiss/X — returning focus to Easy Apply form.")
        human_delay(0.8, 1.3)
        _focus_easy_apply_form(driver)
        return True
    if clicked == "need_escape":
        try:
            from selenium.webdriver.common.keys import Keys
            driver.switch_to.active_element.send_keys(Keys.ESCAPE)
            logger.info("Sent Escape to close Save/Discard without discarding.")
            human_delay(0.8, 1.3)
            _focus_easy_apply_form(driver)
            return True
        except Exception:
            pass
    return False


def _abandon_easy_apply_draft(driver) -> bool:
    """Intentionally discard a draft (only when abandoning the application)."""
    if not _save_discard_prompt_visible(driver):
        return False
    try:
        clicked = driver.execute_script(
            """
            const nodes = Array.from(document.querySelectorAll('button, [role="button"]'));
            for (const n of nodes) {
              const label = ((n.innerText || '') + ' ' + (n.getAttribute('aria-label') || ''))
                .toLowerCase().replace(/\\s+/g,' ').trim();
              const visible = !!(n.offsetWidth || n.offsetHeight || n.getClientRects().length);
              if (!visible) continue;
              if (label === 'discard' || label.startsWith('discard ')) {
                try { n.click(); return true; } catch (e) {
                  try {
                    n.dispatchEvent(new MouseEvent('click', {bubbles:true,cancelable:true,view:window}));
                    return true;
                  } catch (e2) { return false; }
                }
              }
            }
            return false;
            """
        )
        if clicked:
            logger.info("Abandoned Easy Apply draft with Discard.")
            human_delay(1.0, 1.5)
            return True
    except Exception as e:
        logger.warning("Abandon draft failed: %s", e)
    return False


def _dismiss_save_discard_prompt(driver) -> bool:
    """Compatibility wrapper: restore form focus; do not Discard while applying."""
    return _restore_easy_apply_after_focus_loss(driver)


def _focus_easy_apply_form(driver) -> bool:
    """Keep keyboard/OS focus on the Easy Apply popup so LinkedIn does not show Save/Discard."""
    try:
        return bool(
            driver.execute_script(
                _JS_RESOLVE_EASY_APPLY_ROOT
                + """
                const root = phResolveEasyApplyRoot();
                if (!root) return false;
                try { window.focus(); } catch (e) {}
                try { root.focus && root.focus(); } catch (e) {}
                const inp = root.querySelector(
                  'input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"]), textarea'
                );
                if (inp) {
                  try { inp.scrollIntoView({block:'center'}); } catch (e) {}
                  try { inp.focus(); } catch (e) {}
                  try { inp.click(); } catch (e) {}
                }
                return true;
                """
            )
        )
    except Exception:
        return False


# Shared JS: find a real Easy Apply form root (not the jobs search page).
# Marks the root with data-ph-easy-apply-root for later footer/button scans.
_JS_RESOLVE_EASY_APPLY_ROOT = r"""
function phVisible(el) {
  return !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
}
function phSaveDiscardOnly(t) {
  const s = (t || '').toLowerCase();
  return (s.includes('save this application') || s.includes('save the application'))
    && s.includes('discard')
    && !s.includes('contact info')
    && !s.includes('mobile phone');
}
function phLabelOf(btn) {
  const aria = (btn.getAttribute('aria-label') || '').trim();
  const txt = (btn.innerText || btn.textContent || '').replace(/\s+/g, ' ').trim();
  return (aria + ' | ' + txt).toLowerCase();
}
function phIsNavLabel(t) {
  return /submit application|\bsubmit\b|review your application|\breview\b|continue to next|\bnext\b|continue applying|keep applying/.test(t || '');
}
function phIsApplyFormRoot(el) {
  if (!phVisible(el)) return false;
  if (el === document.body || el === document.documentElement) return false;
  const r = el.getBoundingClientRect();
  // Typical Easy Apply pop-up; reject tiny chips and full-page chrome.
  if (r.width < 220 || r.height < 140) return false;
  if (r.width > Math.min(window.innerWidth - 8, 980) && r.height > window.innerHeight - 8) return false;
  const t = (el.innerText || '').toLowerCase();
  if (phSaveDiscardOnly(t)) return false;
  // Reject jump menus / global chrome mistaken for dialogs.
  if (t.includes('skip to search') && t.includes('skip to main content') && !t.includes('contact info')) {
    return false;
  }
  const strongCopy =
    t.includes('contact info')
    || t.includes('mobile phone')
    || t.includes('phone country')
    || t.includes('mobile phone number')
    || t.includes('first name')
    || t.includes('submit application')
    || t.includes('review your application')
    || t.includes('continue to next')
    || /\b\d+\s*\/\s*\d+\s*pages?\b/.test(t);
  const weakCopy =
    t.includes('apply to ')
    || (t.includes('resume') && (t.includes('next') || t.includes('contact') || t.includes('review')));
  if (!strongCopy && !weakCopy) return false;
  const hasFields = !!el.querySelector(
    'input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"]), textarea, select'
  );
  const hasNav = Array.from(el.querySelectorAll('button, [role="button"]')).some((b) => {
    if (!phVisible(b)) return false;
    return phIsNavLabel(phLabelOf(b));
  });
  // Strong contact/submit copy + fields/nav, or weak "Apply to" only when both fields and footer exist.
  if (strongCopy) return hasFields || hasNav;
  return hasFields && hasNav;
}
function phPushAncestors(candidates, seed, depth) {
  let p = seed;
  for (let i = 0; i < depth && p; i++) {
    candidates.push(p);
    p = p.parentElement;
  }
}
function phResolveEasyApplyRoot() {
  document.querySelectorAll('[data-ph-easy-apply-root]').forEach((el) => {
    el.removeAttribute('data-ph-easy-apply-root');
  });
  const candidates = [
    ...document.querySelectorAll('.jobs-easy-apply-modal, .jobs-easy-apply-content, div.artdeco-modal, div[role="dialog"]'),
    ...document.querySelectorAll('[class*="jobs-easy-apply"], [class*="easy-apply-modal"], [class*="easy-apply"]'),
    ...document.querySelectorAll('form'),
  ];
  // Walk up from phone / footer controls — LinkedIn often uses obfuscated class names only.
  // Avoid CSS "i" flag (can throw in some Gecko builds and abort the whole resolver).
  const seedNodes = [];
  for (const inp of document.querySelectorAll('input, textarea')) {
    if (!phVisible(inp)) continue;
    const typ = (inp.getAttribute('type') || '').toLowerCase();
    const blob = (
      (inp.getAttribute('id') || '') + ' ' +
      (inp.getAttribute('name') || '') + ' ' +
      (inp.getAttribute('aria-label') || '') + ' ' +
      (inp.getAttribute('placeholder') || '')
    ).toLowerCase();
    if (typ === 'tel' || /phone|mobile|tel|cell/.test(blob)) seedNodes.push(inp);
  }
  for (const btn of document.querySelectorAll('button, [role="button"]')) {
    if (!phVisible(btn)) continue;
    if (phIsNavLabel(phLabelOf(btn))) seedNodes.push(btn);
  }
  // Text seeds: "Apply to …" / "Contact info" headings inside the pop-up.
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT);
  let node = walker.currentNode;
  let scanned = 0;
  while (node && scanned < 2500) {
    scanned += 1;
    node = walker.nextNode();
    if (!node || !phVisible(node)) continue;
    const tag = (node.tagName || '').toLowerCase();
    if (!/^(h[1-6]|div|span|section|header|p|legend)$/.test(tag)) continue;
    const tx = (node.innerText || '').replace(/\s+/g, ' ').trim().toLowerCase();
    if (!tx || tx.length > 120) continue;
    if (tx.startsWith('apply to ') || tx === 'contact info' || tx.startsWith('contact info')
        || tx === 'resume' || tx === 'review your application') {
      seedNodes.push(node);
    }
  }
  for (const seed of seedNodes) {
    phPushAncestors(candidates, seed, 14);
  }
  // Prefer a compact dialog-sized root with nav (not the largest page chunk).
  let best = null;
  let bestScore = -1e18;
  for (const el of candidates) {
    if (!phIsApplyFormRoot(el)) continue;
    const r = el.getBoundingClientRect();
    const area = r.width * r.height;
    const t = (el.innerText || '').toLowerCase();
    const hasNav = Array.from(el.querySelectorAll('button, [role="button"]')).some((b) => {
      return phVisible(b) && phIsNavLabel(phLabelOf(b));
    });
    let score = 0;
    if (hasNav) score += 500000;
    if (t.includes('contact info') || t.includes('submit application') || t.includes('apply to ')) score += 200000;
    // Prefer modal-ish sizes over near-fullscreen wrappers.
    if (r.width >= 280 && r.width <= 760 && r.height >= 200 && r.height <= 900) score += 100000;
    score -= area * 0.001; // among equals, smaller wins
    if (score > bestScore) {
      best = el;
      bestScore = score;
    }
  }
  if (!best) return null;
  best.setAttribute('data-ph-easy-apply-root', '1');
  return best;
}
"""


_LAST_EASY_APPLY_ROOT_LOG = ""


def _resolve_easy_apply_root(driver):
    """Mark and return True when a real Easy Apply form root is on screen."""
    global _LAST_EASY_APPLY_ROOT_LOG
    try:
        snap = driver.execute_script(
            _JS_RESOLVE_EASY_APPLY_ROOT
            + """
            const root = phResolveEasyApplyRoot();
            if (!root) return null;
            const r = root.getBoundingClientRect();
            return {
              w: Math.round(r.width),
              h: Math.round(r.height),
              text: (root.innerText || '').slice(0, 180).replace(/\\s+/g, ' ')
            };
            """
        )
        if not snap:
            return False
        key = f"{snap.get('w')}x{snap.get('h')}|{(snap.get('text') or '')[:80]}"
        if key != _LAST_EASY_APPLY_ROOT_LOG:
            _LAST_EASY_APPLY_ROOT_LOG = key
            logger.info(
                "Easy Apply root resolved: %sx%s | %r",
                snap.get("w"),
                snap.get("h"),
                (snap.get("text") or "")[:120],
            )
        return True
    except Exception:
        return False


def _dump_easy_apply_state(driver, tag="easy_apply_state"):
    """One-shot DOM/screenshot dump for modal-open failures."""
    try:
        snap = driver.execute_script(
            _JS_RESOLVE_EASY_APPLY_ROOT
            + """
            const root = phResolveEasyApplyRoot();
            const dialogs = [];
            for (const el of document.querySelectorAll('[role="dialog"], .artdeco-modal, [class*="easy-apply"], form')) {
              if (!phVisible(el)) continue;
              const r = el.getBoundingClientRect();
              if (r.width < 40 || r.height < 40) continue;
              dialogs.push({
                tag: el.tagName,
                cls: (el.className || '').toString().slice(0, 100),
                w: Math.round(r.width),
                h: Math.round(r.height),
                text: (el.innerText || '').slice(0, 160).replace(/\\s+/g, ' '),
                isRoot: el === root,
              });
              if (dialogs.length >= 8) break;
            }
            return {
              url: location.href,
              hasRoot: !!root,
              rootText: root ? (root.innerText || '').slice(0, 240).replace(/\\s+/g, ' ') : '',
              dialogs,
            };
            """
        )
        logger.warning("Easy Apply state dump [%s]: %s", tag, snap)
    except Exception as e:
        logger.warning("Easy Apply state dump [%s] failed: %s", tag, e)
    try:
        import datetime
        ts = datetime.datetime.now().strftime("%H%M%S")
        ss_path = os.path.join(SCRIPT_DIR, "logs_and_reports", f"{tag}_{ts}.png")
        os.makedirs(os.path.dirname(ss_path), exist_ok=True)
        driver.save_screenshot(ss_path)
        logger.info("Saved Easy Apply debug screenshot: %s", ss_path)
    except Exception:
        pass


def _easy_apply_modal_visible(driver) -> bool:
    """True only when a real Easy Apply form root is visible.

    Does NOT use whole-page body text like 'apply to …' — that false-positives on
    the jobs search / job-detail pane and then Next/Submit search hits page chrome.
    """
    return _resolve_easy_apply_root(driver)


def _easy_apply_daily_limit_visible(driver) -> bool:
    """True when LinkedIn blocks further Easy Apply for the day."""
    try:
        return bool(
            driver.execute_script(
                """
                const t = (document.body && document.body.innerText || '').toLowerCase();
                if (!t) return false;
                if (t.includes("you reached today's easy apply limit")) return true;
                if (t.includes('reached todays easy apply limit')) return true;
                if (t.includes('easy apply limit') && t.includes('continue applying tomorrow')) return true;
                if (t.includes('limit easy apply submissions')) return true;
                return false;
                """
            )
        )
    except Exception:
        return False


def _dismiss_easy_apply_daily_limit(driver) -> bool:
    """Click Got it / close on the daily Easy Apply limit dialog if present."""
    try:
        clicked = driver.execute_script(
            """
            const nodes = Array.from(document.querySelectorAll('button, [role="button"]'));
            for (const n of nodes) {
              const vis = !!(n.offsetWidth || n.offsetHeight || n.getClientRects().length);
              if (!vis) continue;
              const label = ((n.innerText || '') + ' ' + (n.getAttribute('aria-label') || ''))
                .toLowerCase().replace(/\\s+/g, ' ').trim();
              if (label === 'got it' || label.startsWith('got it') || label.includes('dismiss')) {
                try { n.click(); return true; } catch (e) {}
              }
            }
            return false;
            """
        )
        return bool(clicked)
    except Exception:
        return False


def _click_continue_applying_fit_warning(driver) -> bool:
    """Click 'Continue applying' only inside an open Easy Apply form with a fit warning.

    Never click generic page-level Continue controls (filters, premiums, etc.).
    """
    try:
        clicked = driver.execute_script(
            _JS_RESOLVE_EASY_APPLY_ROOT
            + """
            const root = phResolveEasyApplyRoot();
            if (!root) return false;
            const text = (root.innerText || '').toLowerCase();
            const hasFit = /may not be the best fit|may not be a good fit|not the best fit|not a good fit|job may not be/.test(text);
            if (!hasFit) return false;
            const nodes = Array.from(root.querySelectorAll('button, [role="button"], a'));
            let best = null;
            for (const n of nodes) {
              if (!phVisible(n)) continue;
              const label = ((n.innerText || '') + ' ' + (n.getAttribute('aria-label') || ''))
                .toLowerCase().replace(/\\s+/g, ' ').trim();
              if (label.includes('filter') || label.includes('cancel') || label.includes('discard')
                  || label.includes('save') || label.includes('dismiss') || label.includes('close')) continue;
              if (label.includes('continue applying') || label.includes('keep applying')) {
                best = n;
                break;
              }
            }
            if (!best) return false;
            try { best.click(); return true; } catch (e) {}
            try {
              best.dispatchEvent(new MouseEvent('click', {bubbles:true, cancelable:true, view:window}));
              return true;
            } catch (e) { return false; }
            """
        )
        if clicked:
            logger.info("Clicked 'Continue applying' inside Easy Apply fit warning.")
            human_delay(1.5, 2.5)
            return True
    except Exception:
        pass

    fit_markers = (
        "may not be the best fit",
        "may not be a good fit",
        "not the best fit",
        "not a good fit",
        "job may not be",
    )
    if not _resolve_easy_apply_root(driver):
        return False
    try:
        root = driver.find_element(By.CSS_SELECTOR, "[data-ph-easy-apply-root='1']")
        root_text = (root.text or "").lower()
    except Exception:
        return False
    if not any(m in root_text for m in fit_markers):
        return False

    xpaths = [
        ".//button[contains(translate(@aria-label, "
        "'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'continue applying')]",
        ".//button[contains(., 'Continue applying')]",
        ".//button[contains(., 'Keep applying')]",
    ]
    for xp in xpaths:
        try:
            buttons = [b for b in root.find_elements(By.XPATH, xp) if b.is_displayed()]
        except Exception:
            buttons = []
        for btn in buttons:
            label = ((btn.text or "") + " " + (btn.get_attribute("aria-label") or "")).strip().lower()
            if "continue applying" in label or "keep applying" in label:
                try:
                    driver.execute_script("arguments[0].click();", btn)
                except Exception:
                    try:
                        btn.click()
                    except Exception:
                        continue
                logger.info(f"Clicked Continue applying inside Easy Apply ('{label.strip()[:60]}').")
                human_delay(1.5, 2.5)
                return True
    logger.warning("Fit warning seen in Easy Apply form, but Continue applying was not clickable.")
    return False


def process_easy_apply_modal(driver, cv_text, continue_despite_fit_warning: bool = False):
    """Navigates through the Easy Apply modal, using AI to answer questions.

    continue_despite_fit_warning: when True (first Easy Apply of the cycle), click
    LinkedIn's 'Continue applying' if it says the job may not be the best fit.
    """
    try:
        if not _easy_apply_modal_visible(driver):
            logger.error(
                "Easy Apply form root not present at process start — "
                "refusing to fill/click Next on the jobs page."
            )
            _dump_easy_apply_state(driver, "no_modal_at_process_start")
            return False

        max_pages = 15
        last_modal_text = ""
        
        stuck_count = 0  # track how many times same page repeats
        for page in range(max_pages):
            human_delay(2, 4)

            # Focus left the Easy Apply popup → LinkedIn shows Save/Discard. Restore, don't Discard.
            if _save_discard_prompt_visible(driver):
                logger.warning(
                    "Save/Discard on Easy Apply page %s — restoring popup focus.",
                    page + 1,
                )
                _restore_easy_apply_after_focus_loss(driver)

            if not _easy_apply_modal_visible(driver):
                if _save_discard_prompt_visible(driver):
                    _restore_easy_apply_after_focus_loss(driver)
                if not _easy_apply_modal_visible(driver):
                    logger.error(
                        "Easy Apply form root disappeared on page %s — aborting modal loop.",
                        page + 1,
                    )
                    _dump_easy_apply_state(driver, f"modal_lost_page_{page+1}")
                    return False

            _focus_easy_apply_form(driver)

            # Only inside a confirmed apply form (fit-warning scoped).
            _click_continue_applying_fit_warning(driver)
            if continue_despite_fit_warning:
                _click_continue_applying_fit_warning(driver)
            
            # Get current modal/form text to verify if we are advancing
            current_modal_text = ""
            try:
                root = driver.find_element(By.CSS_SELECTOR, "[data-ph-easy-apply-root='1']")
                current_modal_text = root.text or ""
            except Exception:
                try:
                    modal_elem = driver.find_element(
                        By.XPATH,
                        "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal') "
                        "or contains(@class, 'jobs-easy-apply-content') or @role='dialog']",
                    )
                    current_modal_text = modal_elem.text
                except Exception:
                    current_modal_text = ""
                
            if current_modal_text and current_modal_text == last_modal_text:
                stuck_count += 1
                logger.warning(f"Page {page+1}: Modal stuck (attempt {stuck_count}/3). Force-filling all empty fields...")
                # Force-fill ANY empty visible input with a default value
                try:
                    # Force fill all empty text inputs
                    for inp in driver.find_elements(By.XPATH, "//input[@type='text' or @type='number' or @type='tel' or @type='email']"):
                        try:
                            if inp.is_displayed():
                                cur_val = inp.get_attribute("value")
                                nm = (inp.get_attribute("name") or "").lower()
                                iid = (inp.get_attribute("id") or "").lower()
                                aria = (inp.get_attribute("aria-label") or "").lower()
                                itype = (inp.get_attribute("type") or "").lower()
                                is_phone_field = (itype == "tel") or any(k in nm or k in iid or k in aria for k in ["phone", "mobile", "contact", "cell", "tel"])
                                is_email_field = _is_email_field(aria or nm or iid, itype, nm, iid, aria)
                                app_email = _application_email()
                                
                                if is_phone_field:
                                    if cur_val != "9860090620":
                                        inp.clear()
                                        inp.send_keys("9860090620")
                                elif is_email_field and app_email:
                                    if (cur_val or "").strip().lower() != app_email.lower():
                                        set_input_value(driver, inp, app_email)
                                        logger.info(f"Force-filled application email '{app_email}'")
                                elif _is_typeahead_input(inp, aria or nm or iid) or any(
                                    k in (aria or nm or iid) for k in ("location", "city")
                                ) or _looks_like_email_value(cur_val):
                                    # Clear email-in-city mistakes; always seed a real place.
                                    seed = cur_val or "Pune"
                                    if _looks_like_email_value(seed) or not seed.strip():
                                        seed = "Pune"
                                    if (
                                        (not _typeahead_already_selected(inp))
                                        or inp.get_attribute("aria-invalid") == "true"
                                        or _looks_like_email_value(cur_val)
                                    ):
                                        fill_typeahead_select(
                                            driver, inp, seed, label=aria or nm or "location"
                                        )
                                elif not cur_val:
                                    # Empty field — try AI answer based on CV, or smart fallback (0 for numbers/experience)
                                    lbl_els = driver.find_elements(By.XPATH, f"//label[@for='{inp.get_attribute('id')}']") if inp.get_attribute("id") else []
                                    lbl_txt = lbl_els[0].text.strip() if lbl_els else (aria or nm or "")
                                    inp_type2 = (inp.get_attribute("type") or "").lower()
                                    is_num_f = (inp_type2 == "number") or any(k in lbl_txt.lower() for k in ["how many", "years", "number", "ctc", "salary"])
                                    ans = ""
                                    if lbl_txt:
                                        ans = get_ai_answer(lbl_txt, cv_text, "number" if is_num_f else "text", source="linkedin")
                                    if not ans and is_num_f:
                                        ans = "0"
                                    inp.clear()
                                    inp.send_keys(str(ans if ans else ("0" if is_num_f else "")))
                                elif inp.get_attribute("aria-invalid") == "true":
                                    # Non-empty but invalid — force AI correction
                                    lbl_els = driver.find_elements(By.XPATH, f"//label[@for='{inp.get_attribute('id')}']") if inp.get_attribute("id") else []
                                    lbl_txt = lbl_els[0].text.strip() if lbl_els else ""
                                    if _is_typeahead_input(inp, lbl_txt):
                                        fill_typeahead_select(driver, inp, cur_val or "Pune", label=lbl_txt or "location")
                                    else:
                                        bad = cur_val
                                        is_num2 = itype == "number"
                                        fixed_ans = get_ai_answer(lbl_txt or "field", cv_text, "number" if is_num2 else "text",
                                                                  error_context="Field is invalid. Enter a correct numeric or text value.",
                                                                  previous_answer=bad)
                                        if fixed_ans:
                                            inp.clear()
                                            inp.send_keys(str(fixed_ans))
                                            logger.info(f"  Stuck-fix corrected invalid field '{lbl_txt[:40]}': '{bad}' -> '{fixed_ans}'")
                        except: pass
                    # Force select first valid option in all unselected native dropdowns
                    for sel_el in driver.find_elements(By.TAG_NAME, "select"):
                        try:
                            from selenium.webdriver.support.ui import Select as SeleniumSelect
                            s = SeleniumSelect(sel_el)
                            cur_val = (s.first_selected_option.text.strip() or s.first_selected_option.get_attribute("value") or "").lower()
                            if not cur_val or cur_val in ["select an option", "please select"]:
                                valid_opts = [o for o in s.options if o.text.strip() and o.text.strip().lower() not in ["select an option", "please select"]]
                                if valid_opts:
                                    yes_opts = [o for o in valid_opts if o.text.strip().lower() in ["yes", "y"]]
                                    pick = yes_opts[0] if yes_opts else valid_opts[0]
                                    s.select_by_visible_text(pick.text.strip())
                                    driver.execute_script("arguments[0].dispatchEvent(new Event('input', { bubbles: true })); arguments[0].dispatchEvent(new Event('change', { bubbles: true }));", sel_el)
                        except: pass
                    # Force select valid option in unselected custom artdeco dropdown buttons
                    for btn in driver.find_elements(By.XPATH, "//button[contains(@class,'artdeco-dropdown__trigger') or @role='combobox' or contains(@id,'select')]"):
                        try:
                            btxt = btn.text.strip().lower()
                            if btxt in ["select an option", "please select", ""]:
                                driver.execute_script("arguments[0].click();", btn)
                                human_delay(0.5, 0.8)
                                opts = driver.find_elements(By.XPATH, "//div[contains(@class,'artdeco-dropdown__content')]//li | //ul[@role='listbox']//li | //div[@role='option'] | //div[contains(@class,'fb-dropdown__select-dropdown')]//li")
                                real_opts = [o for o in opts if o.text.strip() and o.text.strip().lower() not in ["select an option", "please select", "choose an option"]]
                                yes_opts = [o for o in real_opts if o.text.strip().lower() in ["yes", "y"]]
                                pick = yes_opts[0] if yes_opts else (real_opts[0] if real_opts else None)
                                if pick:
                                    driver.execute_script("arguments[0].click();", pick)
                                    logger.info(f"Stuck-fix selected custom dropdown option: '{pick.text.strip()}'")
                                    human_delay(0.5, 0.8)
                        except: pass
                    # Force click first unselected radio in each group
                    seen_names = set()
                    for r in driver.find_elements(By.XPATH, "//input[@type='radio']"):
                        try:
                            nm = r.get_attribute("name")
                            if nm in seen_names: continue
                            seen_names.add(nm)
                            grp = driver.find_elements(By.XPATH, f"//input[@type='radio'][@name='{nm}']")
                            if not any(x.is_selected() for x in grp):
                                driver.execute_script("arguments[0].click();", grp[0])
                        except: pass
                    human_delay(1, 2)
                except: pass
                
                if stuck_count >= 3:
                    logger.warning(f"EASY APPLY FAILED: Stuck on page {page+1} after 3 force-fill attempts. Skipping this job.")
                    try:
                        import datetime
                        ts = datetime.datetime.now().strftime("%H%M%S")
                        ss_path = os.path.join(SCRIPT_DIR, "logs_and_reports", f"stuck_failed_page_{page+1}_{ts}.png")
                        driver.save_screenshot(ss_path)
                        logger.info(f"Saved debug screenshot for stuck failure to {ss_path}")
                    except: pass
                    # Instead of discarding, close the popup and ask user to fix
                    close_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]")
                    if close_btn:
                        try: close_btn[0].click()
                        except: driver.execute_script("arguments[0].click();", close_btn[0])
                        human_delay(1, 2)
                        # Click the cross on the discard popup to go back to the form
                        discard_close = driver.find_elements(By.XPATH, "//div[@role='alertdialog']//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]")
                        if discard_close:
                            try: discard_close[0].click()
                            except: driver.execute_script("arguments[0].click();", discard_close[0])
                            
                    print("\n⚠️ [MANUAL INTERVENTION REQUIRED]")
                    print("The script is stuck on the application form. Saving to manual jobs table and moving on.")
                    return "manual"
            else:
                stuck_count = 0  # reset if page changed
                
            last_modal_text = current_modal_text
            
            # Answer visible questions first
            answer_visible_questions(driver, cv_text)
            human_delay(1, 2)

            # Keep focus on the pop-up after fill (focus loss closes it / shows Save-Discard).
            if _save_discard_prompt_visible(driver):
                _restore_easy_apply_after_focus_loss(driver)
            _focus_easy_apply_form(driver)

            # Safety check: Verify no required inputs inside modal are left blank before advancing
            try:
                root_box = driver.find_element(By.CSS_SELECTOR, "[data-ph-easy-apply-root='1']")
            except Exception:
                root_box = None
            if root_box is None:
                modal_box = driver.find_elements(
                    By.XPATH,
                    "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal') or @role='dialog']",
                )
                root_box = modal_box[0] if modal_box else driver
            unfilled_required = []
            for inp in root_box.find_elements(By.XPATH, ".//input | .//textarea"):
                if not inp.is_displayed(): continue
                itype = (inp.get_attribute("type") or "").lower()
                if itype in ["hidden", "submit", "button", "checkbox", "radio"]: continue
                val = (inp.get_attribute("value") or "").strip()
                is_req = (inp.get_attribute("required") == "true" or
                          inp.get_attribute("aria-required") == "true" or
                          inp.get_attribute("aria-invalid") == "true" or
                          "*" in (get_label_for(driver, inp) or ""))
                if not val and is_req:
                    unfilled_required.append(inp)
            
            if unfilled_required:
                logger.warning(f"Found {len(unfilled_required)} unfilled required input(s). Filling them before advancing...")
                for req_inp in unfilled_required:
                    lbl = get_label_for(driver, req_inp) or "Required field"
                    ans = get_ai_answer(lbl, cv_text, "text", source="linkedin")
                    if ans:
                        set_input_value(driver, req_inp, ans)
                        logger.info(f"Filled unfilled required field '{lbl}': '{ans}'")
                        human_delay(0.5, 1)

            # Fill any remaining Month/Year / Yes-No dropdowns before advancing.
            n_dd, n_left = _fill_easy_apply_dropdowns(driver, cv_text)
            if n_dd:
                logger.info("Filled %s Easy Apply dropdown(s) before footer click.", n_dd)
            if n_left:
                logger.warning(
                    "%s Easy Apply dropdown(s) still empty after fill attempt.", n_left
                )
                # One more pass, then abandon this job if required dropdowns remain.
                n_dd2, n_left2 = _fill_easy_apply_dropdowns(driver, cv_text)
                if n_dd2:
                    logger.info("Second dropdown pass filled %s control(s).", n_dd2)
                if n_left2 and _unfilled_required_dropdowns_visible(driver):
                    logger.warning(
                        "Unrecoverable Easy Apply dropdowns — skipping job "
                        "(will mark applied so it is not retried)."
                    )
                    _dump_easy_apply_state(driver, "skip_dropdown_unfilled")
                    _dismiss_easy_apply_modal(driver)
                    return "skip_dropdown"

            # After fill: scroll the pop-up to its footer, then click bottom-right CTA.
            # Do NOT refocus a top input here — that scrolls the footer back out of view.
            logger.info("Scrolling Easy Apply pop-up to footer (bottom-right Submit/Next)...")
            _scroll_easy_apply_modal_to_footer(driver)
            human_delay(0.35, 0.6)

            # Find Next / Review / Submit (LinkedIn DOM changes often)
            submit_btn, review_btn, next_btn = _find_easy_apply_step_buttons(driver)

            if submit_btn:
                logger.info("Reached Submit page. Auto-submitting Easy Apply...")
                _click_easy_apply_nav_button(driver, submit_btn[0], label="Submit")
                human_delay(3, 5)
                
                error_elems = driver.find_elements(By.XPATH, "//*[contains(@class, 'artdeco-inline-feedback--error')]")
                error_msgs = [e for e in error_elems if e.is_displayed()]
                
                submit_elems = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Submit application')] | //button[.//span[text()='Submit application']]")
                still_has_submit = [b for b in submit_elems if b.is_displayed()]
                
                if error_msgs or still_has_submit:
                    logger.warning(f"Submission had {len(error_msgs)} validation error(s). Attempting auto-correction...")
                    try:
                        import datetime
                        ts = datetime.datetime.now().strftime("%H%M%S")
                        ss_path = os.path.join(SCRIPT_DIR, "logs_and_reports", f"easyapply_error_{ts}.png")
                        driver.save_screenshot(ss_path)
                        logger.info(f"Saved Easy Apply error screenshot to {ss_path}")
                    except: pass

                    # ── Auto-correct each field that has a visible error ─────
                    try:
                        groupings = driver.find_elements(By.XPATH, "//div[contains(@class, 'jobs-easy-apply-form-section__grouping')]")
                        corrected = 0
                        for group in groupings:
                            try:
                                # Find error message inside this grouping
                                err_els = group.find_elements(By.XPATH,
                                    ".//*[contains(@class,'artdeco-inline-feedback') and contains(@class,'error')] | "
                                    ".//*[@role='alert']")
                                if not err_els:
                                    # Also check aria-invalid on inputs
                                    inv = [i for i in group.find_elements(By.TAG_NAME, "input")
                                           if i.get_attribute("aria-invalid") == "true"]
                                    if not inv:
                                        continue
                                    err_text = "Invalid value — field requires a valid format."
                                else:
                                    err_text = " ".join(e.text for e in err_els if e.is_displayed()).strip()
                                    if not err_text:
                                        err_text = "Validation error — please correct this field."

                                # Get the label for this grouping
                                label_el = group.find_elements(By.TAG_NAME, "label") or group.find_elements(By.TAG_NAME, "legend")
                                label = label_el[0].text.strip() if label_el else ""
                                if not label:
                                    continue

                                logger.warning(f"  Error in '{label}': {err_text}")

                                # Re-answer text/number inputs
                                for inp in group.find_elements(By.TAG_NAME, "input"):
                                    inp_type = (inp.get_attribute("type") or "").lower()
                                    if inp_type not in ["text", "number", "email", "tel", "search", ""]:
                                        continue
                                    bad_val = inp.get_attribute("value") or ""
                                    if _is_typeahead_input(inp, label):
                                        if fill_typeahead_select(driver, inp, bad_val or "Pune", label=label):
                                            corrected += 1
                                            human_delay(0.5, 1)
                                        continue
                                    is_numeric = inp_type == "number" or any(k in label.lower() for k in ["salary","ctc","compensation","income","how many","years","number"])
                                    q_type = "number" if is_numeric else "text"
                                    new_ans = get_ai_answer(label, cv_text, q_type, error_context=err_text, previous_answer=bad_val)
                                    if new_ans and new_ans != bad_val:
                                        inp.clear()
                                        inp.send_keys(str(new_ans))
                                        logger.info(f"  Corrected '{label}': '{bad_val}' -> '{new_ans}'")
                                        corrected += 1
                                        human_delay(0.5, 1)

                                # Re-answer textareas
                                for ta in group.find_elements(By.TAG_NAME, "textarea"):
                                    bad_val = ta.get_attribute("value") or ""
                                    new_ans = get_ai_answer(label, cv_text, "text", error_context=err_text, previous_answer=bad_val)
                                    if new_ans and new_ans != bad_val:
                                        ta.clear()
                                        ta.send_keys(str(new_ans))
                                        logger.info(f"  Corrected textarea '{label}': corrected")
                                        corrected += 1
                                        human_delay(0.5, 1)
                            except Exception as ge:
                                logger.warning(f"  Error during auto-correction of group: {ge}")

                        logger.info(f"  Auto-corrected {corrected} field(s). Retrying Submit...")
                        human_delay(1, 2)

                        # Retry Submit once
                        submit_btn2 = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Submit application')] | //button[.//span[text()='Submit application']] | //button[.//span[text()='Submit']]")
                        submit_btn2 = [b for b in submit_btn2 if b.is_displayed()]
                        if submit_btn2:
                            _click_easy_apply_nav_button(driver, submit_btn2[0], label="Submit")
                            human_delay(3, 5)

                            # Check again for errors after retry
                            err2 = [e for e in driver.find_elements(By.XPATH, "//*[contains(@class, 'artdeco-inline-feedback--error')]") if e.is_displayed()]
                            still_sub2 = [b for b in driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Submit application')] | //button[.//span[text()='Submit application']]") if b.is_displayed()]
                            if not err2 and not still_sub2:
                                logger.info("  Auto-correction successful — submission passed!")
                                # Fall through to success path below
                            else:
                                raise Exception(f"Still {len(err2)} error(s) after auto-correction retry.")
                        else:
                            # No Submit button visible — may have already passed
                            pass

                    except Exception as retry_err:
                        logger.error(f"Auto-correction retry failed: {retry_err}")
                        # Now ask user to manually fix
                        close_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]")
                        if close_btn:
                            try: driver.execute_script("arguments[0].click();", close_btn[0])
                            except: pass
                            human_delay(1, 2)
                            discard_close = driver.find_elements(By.XPATH, "//div[@role='alertdialog']//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]")
                            if discard_close:
                                try: discard_close[0].click()
                                except: driver.execute_script("arguments[0].click();", discard_close[0])
                        print("\n⚠️ [MANUAL INTERVENTION REQUIRED]")
                        print("Submission failed — auto-correction could not fix all errors. Saving to manual jobs table and moving on.")
                        return "manual"
                    # ─────────────────────────────────────────────────────────


                try:
                    import datetime
                    ts = datetime.datetime.now().strftime("%H%M%S")
                    ss_path = os.path.join(SCRIPT_DIR, "logs_and_reports", f"easyapply_success_{ts}.png")
                    driver.save_screenshot(ss_path)
                    logger.info(f"Saved Easy Apply submission screenshot to {ss_path}")
                except: pass
                
                # Handle post-submit dialog (dismiss / done)
                try:
                    dismiss_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Dismiss')] | //button[.//span[text()='Done']] | //button[.//span[contains(text(), 'Not now')]] | //button[contains(text(), 'Not now')]")
                    if dismiss_btn:
                        driver.execute_script("arguments[0].click();", dismiss_btn[0])
                except: pass
                return True
                
            elif review_btn:
                logger.info("Clicking Review button in Easy Apply modal...")
                _click_easy_apply_nav_button(driver, review_btn[0], label="Review")
                # Wait briefly then check for validation errors — they appear AFTER the click
                human_delay(1.5, 2)
                n_fixed = _fix_form_errors(driver, cv_text)
                if n_fixed > 0:
                    logger.info(f"  Auto-corrected {n_fixed} error(s) after Review click. Re-clicking Review...")
                    human_delay(1, 1.5)
                    review_btn2 = [b for b in driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Review your application')] | //button[.//span[text()='Review']]") if b.is_displayed()]
                    if review_btn2:
                        _click_easy_apply_nav_button(driver, review_btn2[0], label="Review")
            elif next_btn:
                logger.info("Clicking Next button in Easy Apply modal...")
                _click_easy_apply_nav_button(driver, next_btn[0], label="Next")
                # Wait briefly then check for validation errors — they appear AFTER the click
                human_delay(1.5, 2)
                n_fixed = _fix_form_errors(driver, cv_text)
                if n_fixed > 0:
                    logger.info(f"  Auto-corrected {n_fixed} error(s) after Next click. Re-clicking Next...")
                    human_delay(1, 1.5)
                    next_btn2 = [b for b in driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Continue to next step')] | //button[.//span[text()='Next']]") if b.is_displayed()]
                    if next_btn2:
                        _click_easy_apply_nav_button(driver, next_btn2[0], label="Next")
                        human_delay(1.2, 1.8)
                # Dropdowns that still block progress → skip job (do not retry forever).
                if _unfilled_required_dropdowns_visible(driver):
                    _fill_easy_apply_dropdowns(driver, cv_text)
                    human_delay(0.6, 1.0)
                    if _unfilled_required_dropdowns_visible(driver):
                        logger.warning(
                            "Required dropdowns still empty after Next — skipping job "
                            "(mark applied-skipped-dropdown)."
                        )
                        _dump_easy_apply_state(driver, "skip_dropdown_after_next")
                        _dismiss_easy_apply_modal(driver)
                        return "skip_dropdown"
            else:
                logger.warning("Could not find Next, Review, or Submit buttons. Modal might be stuck.")
                _dump_easy_apply_state(driver, "missing_footer_buttons")
                # Close only if a real apply root is still present.
                if _resolve_easy_apply_root(driver):
                    close_btn = driver.find_elements(
                        By.CSS_SELECTOR,
                        "[data-ph-easy-apply-root='1'] button[aria-label*='Dismiss'], "
                        "[data-ph-easy-apply-root='1'] button[aria-label*='Close']",
                    )
                    if not close_btn:
                        close_btn = driver.find_elements(
                            By.XPATH,
                            "//*[@data-ph-easy-apply-root='1']"
                            "//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]",
                        )
                    if close_btn:
                        try:
                            close_btn[0].click()
                        except Exception:
                            driver.execute_script("arguments[0].click();", close_btn[0])
                        human_delay(1, 2)
                        save_btn = driver.find_elements(
                            By.XPATH,
                            "//button[.//span[contains(text(), 'Save') or contains(text(), 'Discard')]] "
                            "| //button[contains(@data-control-name, 'discard')] "
                            "| //button[contains(translate(@aria-label, 'DISCARD', 'discard'), 'discard')]",
                        )
                        if save_btn:
                            try:
                                save_btn[0].click()
                            except Exception:
                                driver.execute_script("arguments[0].click();", save_btn[0])
                return False
                
    except Exception as e:
        logger.error(f"Error in Easy Apply modal: {e}")
        return False
    # Reached max pages limit — too complex, skip this job
    logger.warning(f"Easy Apply form has more than {max_pages} pages. Too complex — skipping this job.")
    try:
        close_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]")
        if close_btn:
            try:
                close_btn[0].click()
            except:
                driver.execute_script("arguments[0].click();", close_btn[0])
            human_delay(1, 2)
            save_btn = driver.find_elements(By.XPATH, "//button[.//span[text()='Save' or text()='Discard']]")
            if save_btn:
                try:
                    save_btn[0].click()
                except:
                    driver.execute_script("arguments[0].click();", save_btn[0])
    except: pass
    return False

def set_input_value(driver, element, value):
    """Reliably clears and sets input values across standard Selenium, React, and Ember components."""
    try:
        element.clear()
        element.send_keys(value)
    except: pass
    try:
        driver.execute_script(r"""
            var inp = arguments[0];
            var val = arguments[1];
            inp.focus();
            inp.value = val;
            inp.dispatchEvent(new Event('input', {bubbles: true}));
            inp.dispatchEvent(new Event('change', {bubbles: true}));
        """, element, value)
    except: pass


def _find_easy_apply_step_buttons(driver):
    """Locate Next / Review / Submit inside the Easy Apply pop-up.

    Scrolls the pop-up to its footer first, then matches labeled nav buttons.
    Falls back to the bottom-right action button when labels are obfuscated.
    Never uses global LinkedIn chrome (Home / Me / skip links).
    """
    scrolled = _scroll_easy_apply_modal_to_footer(driver)
    if not _resolve_easy_apply_root(driver):
        # One more scroll+resolve after a short beat — LinkedIn often paints footer late.
        human_delay(0.4, 0.7)
        _scroll_easy_apply_modal_to_footer(driver)
        if not _resolve_easy_apply_root(driver):
            logger.warning(
                "Easy Apply footer scan: no form root after scroll (scrolled=%s).",
                scrolled,
            )
            return [], [], []

    try:
        found = driver.execute_script(
            _JS_RESOLVE_EASY_APPLY_ROOT
            + """
            const root = document.querySelector('[data-ph-easy-apply-root="1"]') || phResolveEasyApplyRoot();
            if (!root) return {submit: null, review: null, next: null, debug: [], hasRoot: false};
            const isVisible = (el) => {
              if (!el) return false;
              const st = window.getComputedStyle(el);
              if (st.display === 'none' || st.visibility === 'hidden' || st.opacity === '0') return false;
              const r = el.getBoundingClientRect();
              return r.width > 2 && r.height > 2;
            };
            const skipRe = /(discard|cancel|dismiss|close|save for later|save\\b|back|previous|not now|unfollow)/;
            const classify = (t) => {
              if (skipRe.test(t)) return null;
              if (/submit application|\\bsubmit\\b/.test(t)) return 'submit';
              if (/review your application|\\breview\\b/.test(t)) return 'review';
              if (/continue to next|continue applying|\\bnext\\b/.test(t)) return 'next';
              return null;
            };
            const out = {submit: null, review: null, next: null, debug: [], hasRoot: true};
            const buttons = Array.from(root.querySelectorAll('button, [role="button"]'));
            for (const btn of buttons) {
              if (!isVisible(btn)) continue;
              const t = phLabelOf(btn);
              out.debug.push(t.slice(0, 120));
              const kind = classify(t);
              if (kind && !out[kind]) out[kind] = btn;
            }
            if (!out.submit && !out.review && !out.next) {
              // Bottom-right footer action inside the pop-up (LinkedIn primary CTA).
              const footerish = buttons.filter((b) => {
                if (!isVisible(b)) return false;
                const t = phLabelOf(b);
                if (skipRe.test(t)) return false;
                const r = b.getBoundingClientRect();
                const rr = root.getBoundingClientRect();
                // Lower half of the modal, right side.
                return r.top > (rr.top + rr.height * 0.45) && r.left > (rr.left + rr.width * 0.35);
              });
              footerish.sort((a, b) => {
                const ar = a.getBoundingClientRect(), br = b.getBoundingClientRect();
                return (br.bottom + br.right) - (ar.bottom + ar.right);
              });
              for (const btn of footerish) {
                const t = phLabelOf(btn);
                const kind = classify(t);
                if (kind) { out[kind] = btn; break; }
              }
              if (!out.submit && !out.review && !out.next) {
                const primary = footerish.filter(b =>
                  ((b.className || '').toString().includes('artdeco-button--primary') ||
                   b.getAttribute('data-easy-apply-next-button') != null ||
                   b.getAttribute('data-live-test-easy-apply-submit') != null ||
                   (b.getAttribute('type') || '').toLowerCase() === 'submit')
                );
                const pick = primary[0] || footerish[0];
                if (pick) {
                  const t = phLabelOf(pick);
                  if (/submit/.test(t)) out.submit = pick;
                  else if (/review/.test(t)) out.review = pick;
                  else out.next = pick;
                }
              }
            }
            out.debug = out.debug.slice(0, 25);
            return out;
            """
        ) or {}
    except Exception as e:
        logger.warning(f"Easy Apply step-button scan failed: {e}")
        found = {}

    def _as_list(el):
        return [el] if el is not None else []

    submit_btn = _as_list(found.get("submit"))
    review_btn = _as_list(found.get("review"))
    next_btn = _as_list(found.get("next"))

    # Dialog-scoped XPath fallbacks only (confirmed root).
    try:
        root = driver.find_element(By.CSS_SELECTOR, "[data-ph-easy-apply-root='1']")
    except Exception:
        root = None

    if root is not None:
        if not submit_btn:
            submit_btn = [
                b for b in root.find_elements(
                    By.XPATH,
                    ".//button[contains(translate(@aria-label,'SUBMIT','submit'),'submit')]"
                    " | .//button[contains(translate(normalize-space(.),'SUBMIT','submit'),'submit')]",
                )
                if b.is_displayed()
            ]
        if not review_btn:
            review_btn = [
                b for b in root.find_elements(
                    By.XPATH,
                    ".//button[contains(translate(@aria-label,'REVIEW','review'),'review')]"
                    " | .//button[contains(translate(normalize-space(.),'REVIEW','review'),'review')]",
                )
                if b.is_displayed()
            ]
        if not next_btn:
            next_btn = [
                b for b in root.find_elements(
                    By.XPATH,
                    ".//button[contains(translate(@aria-label,'NEXT','next'),'next')]"
                    " | .//button[contains(translate(normalize-space(.),'NEXT','next'),'next')]"
                    " | .//button[contains(translate(@aria-label,'CONTINUE','continue'),'continue to next')]",
                )
                if b.is_displayed()
            ]
            next_btn = [
                b for b in next_btn
                if not re.search(
                    r"discard|cancel|dismiss|close|save|back|previous",
                    ((b.get_attribute("aria-label") or "") + " " + (b.text or "")).lower(),
                )
            ]

    if not (submit_btn or review_btn or next_btn):
        dbg = found.get("debug") or []
        logger.warning(
            "Easy Apply footer buttons not matched inside form root. Controls sample: %s",
            dbg[:12],
        )
    return submit_btn, review_btn, next_btn


def _scroll_easy_apply_modal_to_footer(driver):
    """Scroll the Easy Apply pop-up's own scrollbar so the bottom-right CTA is on screen.

    LinkedIn clips the modal body; Submit/Next often sits below the fold until the
    *modal* content (not the jobs page) is scrolled down.
    """
    try:
        result = driver.execute_script(
            _JS_RESOLVE_EASY_APPLY_ROOT
            + """
            const root = phResolveEasyApplyRoot();
            if (!root) return {ok: false, reason: 'no_root', scrolled: 0};

            const scrollables = [];
            const seen = new Set();
            const consider = (node) => {
              if (!node || seen.has(node)) return;
              seen.add(node);
              try {
                const st = window.getComputedStyle(node);
                const oy = (st.overflowY || st.overflow || '');
                if (node.scrollHeight > node.clientHeight + 12) {
                  scrollables.push(node);
                } else if (/(auto|scroll)/.test(oy) && node.scrollHeight > node.clientHeight + 4) {
                  scrollables.push(node);
                }
              } catch (e) {}
            };
            consider(root);
            for (const el of root.querySelectorAll('div, section, form, main, article')) {
              consider(el);
            }
            // Also walk ancestors a few levels (footer sometimes outside inner pane).
            let anc = root.parentElement;
            for (let i = 0; i < 5 && anc; i++) {
              consider(anc);
              anc = anc.parentElement;
            }

            let scrolled = 0;
            for (const el of scrollables) {
              const before = el.scrollTop;
              el.scrollTop = el.scrollHeight;
              if (el.scrollTop !== before) scrolled += 1;
            }

            // Bring footer CTA into view explicitly (bottom-right of the pop-up).
            const skipRe = /(discard|cancel|dismiss|close|save for later|\\bsave\\b|back|previous|not now)/;
            const btns = Array.from(root.querySelectorAll('button, [role="button"]')).filter((b) => {
              if (!phVisible(b)) return false;
              const t = phLabelOf(b);
              if (skipRe.test(t)) return false;
              return phIsNavLabel(t) || /submit|review|next|continue/.test(t);
            });
            let target = null;
            for (const b of btns) {
              const t = phLabelOf(b);
              if (/submit/.test(t)) { target = b; break; }
            }
            if (!target) {
              for (const b of btns) {
                const t = phLabelOf(b);
                if (/review/.test(t)) { target = b; break; }
              }
            }
            if (!target) {
              for (const b of btns) {
                const t = phLabelOf(b);
                if (/next|continue/.test(t)) { target = b; break; }
              }
            }
            if (!target && btns.length) {
              // Geometric bottom-right among remaining nav-ish buttons.
              btns.sort((a, b) => {
                const ar = a.getBoundingClientRect(), br = b.getBoundingClientRect();
                return (br.bottom + br.right) - (ar.bottom + ar.right);
              });
              target = btns[0];
            }
            if (target) {
              try {
                target.scrollIntoView({behavior: 'instant', block: 'nearest', inline: 'nearest'});
              } catch (e) {
                try { target.scrollIntoView(false); } catch (e2) {}
              }
              let p = target.parentElement;
              for (let i = 0; i < 10 && p; i++) {
                if (p.scrollHeight > p.clientHeight + 10) {
                  const br = target.getBoundingClientRect();
                  const pr = p.getBoundingClientRect();
                  if (br.bottom > pr.bottom - 8) {
                    p.scrollTop += (br.bottom - pr.bottom) + 32;
                    scrolled += 1;
                  }
                }
                p = p.parentElement;
              }
            }
            return {
              ok: true,
              reason: target ? 'scrolled_to_cta' : 'scrolled_panes',
              scrolled,
              cta: target ? phLabelOf(target).slice(0, 80) : '',
              panes: scrollables.length,
            };
            """
        )
        if isinstance(result, dict):
            if result.get("ok"):
                logger.info(
                    "Easy Apply modal scroll: panes=%s moved=%s cta=%r",
                    result.get("panes"),
                    result.get("scrolled"),
                    result.get("cta") or "",
                )
                return True
            logger.warning("Easy Apply modal scroll skipped: %s", result.get("reason"))
            return False
        return bool(result)
    except Exception as e:
        logger.warning(f"Modal footer scroll failed: {e}")
        return False


def _os_click_element(driver, element) -> bool:
    """Real OS mouse click at the element's screen position.

    LinkedIn often ignores Selenium/JS/CDP clicks for Easy Apply
    (Post-Easy-Apply DOM dialogs stay []). A physical cursor click still works.
    """
    try:
        import ctypes
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
        driver.execute_script(
            "arguments[0].scrollIntoView({behavior:'instant', block:'center'});", element
        )
        human_delay(0.2, 0.4)
        # Prefer CDP box model in viewport CSS pixels, then map to screen.
        metrics = driver.execute_script(
            """
            const r = arguments[0].getBoundingClientRect();
            return {
              x: r.left + r.width/2,
              y: r.top + r.height/2,
              screenX: window.screenX,
              screenY: window.screenY,
              outerH: window.outerHeight,
              innerH: window.innerHeight,
              outerW: window.outerWidth,
              innerW: window.innerWidth,
              dpr: window.devicePixelRatio || 1,
              mozInnerScreenX: window.mozInnerScreenX,
              mozInnerScreenY: window.mozInnerScreenY
            };
            """,
            element,
        )
        if not metrics:
            return False
        # Browser chrome (tab bar etc.) sits above the viewport.
        chrome_top = max(0.0, float(metrics["outerH"]) - float(metrics["innerH"]))
        # Firefox exposes mozInnerScreen*; Chromium needs outer-inner chrome estimate.
        if metrics.get("mozInnerScreenX") is not None:
            screen_x = int(float(metrics["mozInnerScreenX"]) + float(metrics["x"]))
            screen_y = int(float(metrics["mozInnerScreenY"]) + float(metrics["y"]))
        else:
            screen_x = int(float(metrics["screenX"]) + float(metrics["x"]))
            screen_y = int(float(metrics["screenY"]) + chrome_top + float(metrics["y"]))
        logger.info(
            f"OS click at screen ({screen_x}, {screen_y}) dpr={metrics.get('dpr')} "
            f"chrome_top={chrome_top:.0f} for Easy Apply control"
        )
        # Bring the browser to the foreground so the OS click hits LinkedIn.
        try:
            driver.switch_to.window(driver.current_window_handle)
            try:
                driver.execute_script("window.focus();")
            except Exception:
                pass
            user32 = ctypes.windll.user32
            title = (driver.title or "").strip()
            hwnd = user32.FindWindowW(None, title) if title else 0
            if not hwnd:
                # Fallback: any visible window whose title contains LinkedIn / Brave / Chrome.
                titles = []
                @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
                def _enum(h, _):
                    if user32.IsWindowVisible(h):
                        n = user32.GetWindowTextLengthW(h)
                        if n:
                            buf = ctypes.create_unicode_buffer(n + 1)
                            user32.GetWindowTextW(h, buf, n + 1)
                            t = buf.value.lower()
                            if "linkedin" in t or "brave" in t:
                                titles.append(h)
                    return True
                user32.EnumWindows(_enum, 0)
                hwnd = titles[0] if titles else 0
            if hwnd:
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        human_delay(0.25, 0.4)
        try:
            import pyautogui
            pyautogui.FAILSAFE = False
            pyautogui.moveTo(screen_x, screen_y, duration=0.12)
            pyautogui.click()
            return True
        except Exception:
            ctypes.windll.user32.SetCursorPos(screen_x, screen_y)
            ctypes.windll.user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
            ctypes.windll.user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
            return True
    except Exception as e:
        logger.warning(f"OS click failed: {e}")
        return False


def _click_easy_apply_nav_button(driver, button, label="Next"):
    """Scroll pop-up to bottom-right CTA, then click Next/Review/Submit."""
    if button is None:
        return False
    if _save_discard_prompt_visible(driver):
        _restore_easy_apply_after_focus_loss(driver)
    # Do not click a top form field here — that scrolls the footer CTA out of view.
    try:
        driver.execute_script("try { window.focus(); } catch (e) {}")
    except Exception:
        pass
    _scroll_easy_apply_modal_to_footer(driver)
    human_delay(0.25, 0.45)
    try:
        driver.execute_script(
            """
            const btn = arguments[0];
            // Scroll button into view inside its scrollable modal ancestor.
            try { btn.scrollIntoView({behavior:'instant', block:'end', inline:'nearest'}); }
            catch (e) { try { btn.scrollIntoView(false); } catch (e2) {} }
            let p = btn.parentElement;
            for (let i = 0; i < 10 && p; i++) {
              if (p.scrollHeight > p.clientHeight + 10) {
                const br = btn.getBoundingClientRect();
                const pr = p.getBoundingClientRect();
                if (br.bottom > pr.bottom - 4) {
                  p.scrollTop += (br.bottom - pr.bottom) + 32;
                }
                if (br.top < pr.top + 4) {
                  p.scrollTop -= (pr.top - br.top) + 24;
                }
              }
              p = p.parentElement;
            }
            try { btn.focus(); } catch (e) {}
            """,
            button,
        )
    except Exception:
        pass
    human_delay(0.2, 0.4)
    if _os_click_element(driver, button):
        logger.info(f"Clicked Easy Apply '{label}' via OS mouse after modal scroll.")
        return True
    # Prefer JS click — works when the control is still partially clipped by the modal chrome.
    try:
        driver.execute_script("arguments[0].click();", button)
        logger.info(f"Clicked Easy Apply '{label}' via JS after modal scroll.")
        return True
    except Exception:
        pass
    try:
        button.click()
        logger.info(f"Clicked Easy Apply '{label}' via Selenium click after modal scroll.")
        return True
    except Exception as e:
        logger.warning(f"Failed to click Easy Apply '{label}' after scroll: {e}")
        return False


def _application_email() -> str:
    """Email to put on Easy Apply contact screens (env override, else empty)."""
    return (os.environ.get("LINKEDIN_APPLICATION_EMAIL") or "").strip()


def _is_email_field(label="", inp_type="", inp_name="", inp_id="", inp_aria="") -> bool:
    blob = " ".join([label or "", inp_type or "", inp_name or "", inp_id or "", inp_aria or ""]).lower()
    # Never treat geo / city typeaheads as email (group-label misfires put app email in Location).
    if any(k in blob for k in (
        "location", "city", "where do you live", "hometown", "postal code", "zip code",
    )):
        return False
    if "email" in blob or inp_type == "email":
        # Avoid matching unrelated "send me email updates" checkboxes handled elsewhere.
        if "phone" in blob and "email" not in (inp_type or ""):
            return False
        return True
    return False


def _looks_like_email_value(val: str) -> bool:
    s = (val or "").strip()
    return bool(s) and ("@" in s) and ("." in s.split("@")[-1])


def _is_junk_form_label(label: str) -> bool:
    """True for page chrome mistaken for a field label (e.g. '3/7 pages')."""
    t = (label or "").strip().lower()
    if not t:
        return True
    if re.match(r"^\d+\s*/\s*\d+\s*pages?\b", t):
        return True
    if t in (
        "no results", "results", "search", "clear", "work experience",
        "edit experience", "add work experience", "delete experience",
        "contact info", "resume", "additional questions", "review your application",
        "save", "cancel", "back", "next",
    ):
        return True
    if t.startswith("apply to "):
        return True
    return False


def _field_label_for(driver, el, group_label=""):
    """Prefer the control's own label/aria over a broad group heading."""
    try:
        aria = (el.get_attribute("aria-label") or "").strip()
        if aria and not _is_junk_form_label(aria):
            return aria
    except Exception:
        pass
    own = get_label_for(driver, el) or ""
    if own and not _is_junk_form_label(own):
        return own.strip()
    if group_label and not _is_junk_form_label(group_label):
        return group_label.strip()
    try:
        ph = (el.get_attribute("placeholder") or "").strip()
        if ph and ph.lower() not in ("month", "year", "select an option", "please select"):
            if not _is_junk_form_label(ph):
                return ph
        # Month/Year placeholders are useful as labels.
        if ph and ph.lower() in ("month", "year"):
            return ph
    except Exception:
        pass
    return (group_label or "").strip()


def _guess_dropdown_choice(label, options, cv_text=""):
    """Heuristic pick for Month/Year/Yes-No before calling AI."""
    opts = [o for o in (options or []) if (o or "").strip()]
    if not opts:
        return None
    lbl = (label or "").lower()
    opt_l = [(o, o.strip().lower()) for o in opts]
    cv = (cv_text or "")

    # Month
    months = [
        "january", "february", "march", "april", "may", "june",
        "july", "august", "september", "october", "november", "december",
    ]
    month_abbr = {m[:3]: m for m in months}
    if "month" in lbl or any(o[1] in months or o[1] in month_abbr for o in opt_l):
        # Current role from CV: April 2023 – Present
        prefer = "april"
        m = re.search(
            r"(january|february|march|april|may|june|july|august|september|october|november|december)"
            r"\s+\d{4}\s*[–\-—]\s*present",
            cv,
            re.I,
        )
        if m:
            prefer = m.group(1).lower()
        for o, ol in opt_l:
            if ol == prefer or ol.startswith(prefer[:3]):
                return o
        for o, ol in opt_l:
            if prefer[:3] == ol[:3]:
                return o

    # Year
    if "year" in lbl or sum(1 for _, ol in opt_l if re.fullmatch(r"19\d{2}|20\d{2}", ol)) >= 3:
        prefer = "2023"
        m = re.search(
            r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
            r"\s+(19\d{2}|20\d{2})\s*[–\-—]\s*present",
            cv,
            re.I,
        )
        if m:
            prefer = m.group(1)
        for o, ol in opt_l:
            if ol == prefer:
                return o
        # Closest year <= prefer
        years = []
        for o, ol in opt_l:
            if re.fullmatch(r"19\d{2}|20\d{2}", ol):
                years.append((o, int(ol)))
        if years:
            years.sort(key=lambda x: abs(x[1] - int(prefer)))
            return years[0][0]

    # Yes/No education / boolean
    if any(ol in ("yes", "y") for _, ol in opt_l) and any(ol in ("no", "n") for _, ol in opt_l):
        if any(k in lbl for k in ("bachelor", "degree", "master", "education", "authorized", "eligible", "sponsor", "relocat", "willing", "comfortable", "remote")):
            # Prefer Yes for education/eligibility style questions
            for o, ol in opt_l:
                if ol in ("yes", "y"):
                    return o
        for o, ol in opt_l:
            if ol in ("yes", "y"):
                return o

    return None


def _click_dropdown_option(driver, option_el):
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'nearest'});", option_el)
    except Exception:
        pass
    try:
        driver.execute_script("arguments[0].click();", option_el)
        return True
    except Exception:
        try:
            option_el.click()
            return True
        except Exception:
            return False


def _open_and_pick_dropdown(driver, trigger, desired_text, label=""):
    """Open a custom combobox/artdeco dropdown and click the matching option."""
    if trigger is None:
        return False
    try:
        cur = (trigger.text or "").strip().lower()
        placeholders = {
            "", "select an option", "please select", "choose an option",
            "month", "year", "select", "select month", "select year",
        }
        if desired_text and cur == desired_text.strip().lower() and cur not in placeholders:
            return True
    except Exception:
        pass

    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", trigger)
    except Exception:
        pass
    try:
        driver.execute_script("arguments[0].click();", trigger)
    except Exception:
        try:
            trigger.click()
        except Exception:
            return False
    human_delay(0.45, 0.8)

    option_xpaths = [
        "//div[contains(@class,'artdeco-dropdown__content') and not(contains(@class,'hidden'))]//li",
        "//div[contains(@class,'artdeco-dropdown__content')]//li",
        "//ul[@role='listbox']//li[@role='option']",
        "//ul[@role='listbox']//li",
        "//div[@role='listbox']//div[@role='option']",
        "//div[@role='option']",
        "//div[contains(@class,'fb-dropdown__select-dropdown')]//li",
        "//div[contains(@class,'search-basic-typeahead')]//div[@role='option']",
    ]
    real_opts = []
    for xp in option_xpaths:
        try:
            found = driver.find_elements(By.XPATH, xp)
            real_opts = [
                o for o in found
                if o.is_displayed() and (o.text or "").strip()
                and (o.text or "").strip().lower() not in (
                    "select an option", "please select", "choose an option"
                )
            ]
            if real_opts:
                break
        except Exception:
            continue

    if not real_opts:
        # Escape to close empty menu
        try:
            from selenium.webdriver.common.keys import Keys
            trigger.send_keys(Keys.ESCAPE)
        except Exception:
            pass
        logger.warning("Dropdown '%s': opened but no options visible.", label or desired_text)
        return False

    opt_texts = [(o.text or "").strip() for o in real_opts]
    want = (desired_text or "").strip()
    target = None
    if want:
        for o, t in zip(real_opts, opt_texts):
            if t.lower() == want.lower():
                target = o
                break
        if target is None:
            for o, t in zip(real_opts, opt_texts):
                if want.lower() in t.lower() or t.lower() in want.lower():
                    target = o
                    break
    if target is None:
        # Caller may pass None desired — pick via heuristics outside
        target = real_opts[0]

    ok = _click_dropdown_option(driver, target)
    if ok:
        logger.info(
            "Dropdown '%s': selected '%s'.",
            label or "field",
            (target.text or "").strip()[:60],
        )
        human_delay(0.35, 0.7)
    return ok


def _select_native_or_custom_dropdown(driver, el, label, cv_text, error_text=""):
    """Fill one native <select> or custom dropdown trigger. Returns True on success."""
    if el is None:
        return False
    tag = (el.tag_name or "").lower()
    field_label = _field_label_for(driver, el, label)

    # Native <select>
    if tag == "select":
        try:
            from selenium.webdriver.support.ui import Select as SeleniumSelect
            sel = SeleniumSelect(el)
            try:
                current_val = (sel.first_selected_option.text or "").strip()
            except Exception:
                current_val = ""
            placeholders = {"", "select an option", "please select", "month", "year", "choose an option"}
            if current_val.lower() not in placeholders and not error_text:
                return True
            options_list = [
                o.text.strip() for o in sel.options
                if o.text.strip() and o.text.strip().lower() not in (
                    "select an option", "please select", "choose an option"
                )
            ]
            if not options_list:
                return False
            ans = _guess_dropdown_choice(field_label, options_list, cv_text)
            if not ans:
                ans = get_ai_answer(
                    field_label or "dropdown", cv_text, "choice",
                    options=options_list, error_context=error_text or "",
                    previous_answer=current_val, source="linkedin",
                )
            if not ans:
                ans = options_list[0]
            selected = None
            try:
                sel.select_by_visible_text(ans)
                selected = ans
            except Exception:
                for opt in options_list:
                    if opt.lower() == str(ans).lower() or str(ans).lower() in opt.lower():
                        try:
                            sel.select_by_visible_text(opt)
                            selected = opt
                            break
                        except Exception:
                            continue
            if not selected:
                # Partial / value match via JS
                try:
                    picked = driver.execute_script(
                        """
                        const sel = arguments[0], want = (arguments[1]||'').toLowerCase();
                        for (const o of sel.options) {
                          const t = (o.text||'').trim();
                          if (!t) continue;
                          const tl = t.toLowerCase();
                          if (tl === want || tl.includes(want) || want.includes(tl)) {
                            sel.value = o.value;
                            sel.dispatchEvent(new Event('input', {bubbles:true}));
                            sel.dispatchEvent(new Event('change', {bubbles:true}));
                            return t;
                          }
                        }
                        return null;
                        """,
                        el,
                        str(ans),
                    )
                    selected = picked
                except Exception:
                    selected = None
            if selected:
                try:
                    driver.execute_script(
                        "arguments[0].dispatchEvent(new Event('input',{bubbles:true}));"
                        "arguments[0].dispatchEvent(new Event('change',{bubbles:true}));",
                        el,
                    )
                except Exception:
                    pass
                logger.info("Native select '%s': chose '%s'.", field_label, selected)
                human_delay(0.35, 0.7)
                return True
        except Exception as e:
            logger.warning("Native select '%s' failed: %s", field_label, e)
            return False
        return False

    # Custom button / combobox
    try:
        current_text = (el.text or "").strip()
    except Exception:
        current_text = ""
    placeholders = {
        "", "select an option", "please select", "choose an option",
        "month", "year", "select", "select month", "select year",
    }
    if current_text.lower() not in placeholders and not error_text:
        return True

    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
    except Exception:
        pass
    try:
        driver.execute_script("arguments[0].click();", el)
    except Exception:
        try:
            el.click()
        except Exception:
            return False
    human_delay(0.45, 0.8)
    opts = []
    for xp in (
        "//div[contains(@class,'artdeco-dropdown__content') and not(contains(@class,'hidden'))]//li",
        "//div[contains(@class,'artdeco-dropdown__content')]//li",
        "//ul[@role='listbox']//li[@role='option']",
        "//ul[@role='listbox']//li",
        "//div[@role='listbox']//*[@role='option']",
        "//div[@role='option']",
        "//div[contains(@class,'fb-dropdown__select-dropdown')]//li",
    ):
        try:
            found = driver.find_elements(By.XPATH, xp)
            opts = [
                o for o in found
                if o.is_displayed() and (o.text or "").strip()
                and (o.text or "").strip().lower() not in (
                    "select an option", "please select", "choose an option"
                )
            ]
            if opts:
                break
        except Exception:
            continue
    if not opts:
        try:
            from selenium.webdriver.common.keys import Keys
            el.send_keys(Keys.ESCAPE)
        except Exception:
            pass
        logger.warning("Custom dropdown '%s': no options after open.", field_label)
        return False
    opt_texts = [(o.text or "").strip() for o in opts]
    ans = _guess_dropdown_choice(field_label, opt_texts, cv_text)
    if not ans:
        ans = get_ai_answer(
            field_label or "dropdown", cv_text, "choice",
            options=opt_texts, error_context=error_text or "",
            previous_answer=current_text, source="linkedin",
        )
    if not ans:
        ans = opt_texts[0]
    target = None
    for o, t in zip(opts, opt_texts):
        if t.lower() == str(ans).lower():
            target = o
            break
    if target is None:
        for o, t in zip(opts, opt_texts):
            if str(ans).lower() in t.lower() or t.lower() in str(ans).lower():
                target = o
                break
    if target is None:
        target = opts[0]
    ok = _click_dropdown_option(driver, target)
    if ok:
        logger.info(
            "Custom dropdown '%s': chose '%s'.",
            field_label,
            (target.text or "").strip()[:60],
        )
        human_delay(0.35, 0.7)
    return ok


def _fill_easy_apply_dropdowns(driver, cv_text, only_required=False):
    """Fill all visible unfilled native/custom dropdowns inside the Easy Apply root.

    Returns (filled_count, remaining_unfilled_count).
    """
    if not _resolve_easy_apply_root(driver):
        return 0, 0
    try:
        root = driver.find_element(By.CSS_SELECTOR, "[data-ph-easy-apply-root='1']")
    except Exception:
        return 0, 0

    filled = 0
    controls = []
    try:
        controls.extend(root.find_elements(By.TAG_NAME, "select"))
    except Exception:
        pass
    try:
        controls.extend(
            root.find_elements(
                By.XPATH,
                ".//button[@role='combobox' or contains(@class,'artdeco-dropdown__trigger') "
                "or contains(@class,'select-input') or contains(@id,'select') "
                "or contains(@aria-label,'Month') or contains(@aria-label,'Year') "
                "or contains(@aria-label,'Select')]",
            )
        )
    except Exception:
        pass

    placeholders = {
        "", "select an option", "please select", "choose an option",
        "month", "year", "select", "select month", "select year",
    }
    unfilled_after = 0
    for el in controls:
        try:
            if not el.is_displayed():
                continue
        except Exception:
            continue
        tag = (el.tag_name or "").lower()
        try:
            if tag == "select":
                from selenium.webdriver.support.ui import Select as SeleniumSelect
                cur = (SeleniumSelect(el).first_selected_option.text or "").strip().lower()
            else:
                cur = (el.text or "").strip().lower()
        except Exception:
            cur = ""
        is_empty = cur in placeholders
        try:
            aria_invalid = (el.get_attribute("aria-invalid") or "").lower() == "true"
        except Exception:
            aria_invalid = False
        # Required marker near control
        is_req = aria_invalid
        if only_required and not is_req and not is_empty:
            continue
        if not is_empty and not aria_invalid:
            continue
        label = _field_label_for(driver, el, "")
        # Skip footer nav mistaken as dropdowns
        if any(k in (label or "").lower() for k in ("next", "review", "submit", "back", "dismiss")):
            continue
        if _select_native_or_custom_dropdown(driver, el, label, cv_text):
            filled += 1
        else:
            unfilled_after += 1
    return filled, unfilled_after


def _unfilled_required_dropdowns_visible(driver) -> bool:
    """True when required Month/Year (or similar) dropdowns still show errors/empty."""
    if not _resolve_easy_apply_root(driver):
        return False
    try:
        root = driver.find_element(By.CSS_SELECTOR, "[data-ph-easy-apply-root='1']")
    except Exception:
        return False
    try:
        err = root.find_elements(
            By.XPATH,
            ".//*[contains(@class,'artdeco-inline-feedback--error') or @role='alert']"
            "[contains(translate(.,'REQUIRED','required'),'required') or contains(.,'This field')]",
        )
        if any(e.is_displayed() for e in err):
            # Confirm a select/combobox is nearby empty
            return True
    except Exception:
        pass
    placeholders = {"", "month", "year", "select an option", "please select", "select"}
    try:
        for el in root.find_elements(By.TAG_NAME, "select"):
            if not el.is_displayed():
                continue
            from selenium.webdriver.support.ui import Select as SeleniumSelect
            cur = (SeleniumSelect(el).first_selected_option.text or "").strip().lower()
            if cur in placeholders and (
                (el.get_attribute("required") == "true")
                or (el.get_attribute("aria-required") == "true")
                or (el.get_attribute("aria-invalid") == "true")
            ):
                return True
        for el in root.find_elements(
            By.XPATH,
            ".//button[@role='combobox' or contains(@class,'artdeco-dropdown__trigger')]",
        ):
            if not el.is_displayed():
                continue
            cur = (el.text or "").strip().lower()
            if cur in placeholders and (el.get_attribute("aria-invalid") == "true" or cur in ("month", "year")):
                # Empty month/year on work-experience is effectively required
                if cur in ("month", "year") or el.get_attribute("aria-invalid") == "true":
                    return True
    except Exception:
        pass
    return False


def _dismiss_easy_apply_modal(driver):
    """Close the Easy Apply pop-up (and Discard draft if prompted)."""
    try:
        if _resolve_easy_apply_root(driver):
            close_btn = driver.find_elements(
                By.CSS_SELECTOR,
                "[data-ph-easy-apply-root='1'] button[aria-label*='Dismiss'], "
                "[data-ph-easy-apply-root='1'] button[aria-label*='Close']",
            )
            if close_btn:
                try:
                    close_btn[0].click()
                except Exception:
                    driver.execute_script("arguments[0].click();", close_btn[0])
                human_delay(0.8, 1.2)
        if _save_discard_prompt_visible(driver):
            _abandon_easy_apply_draft(driver)
    except Exception as e:
        logger.warning("Dismiss Easy Apply modal failed: %s", e)


def _is_typeahead_input(inp, label=""):
    """True for LinkedIn auto-filter fields (must pick a suggestion — e.g. Location city)."""
    try:
        role = (inp.get_attribute("role") or "").lower()
        auto = (inp.get_attribute("aria-autocomplete") or "").lower()
        cls = (inp.get_attribute("class") or "").lower()
        aria = (inp.get_attribute("aria-label") or "").lower()
        name = (inp.get_attribute("name") or "").lower()
        iid = (inp.get_attribute("id") or "").lower()
        lbl = (label or "").lower()
        # Never treat plain name/title/company/phone as typeahead.
        if any(k in lbl or k in aria for k in (
            "first name", "last name", "your title", "job title", "company",
            "description", "phone", "email", "mobile",
        )):
            return False
        blob = " ".join([role, auto, cls, aria, name, iid, lbl])
        if role == "combobox" or auto in ("list", "both"):
            # Combobox used for Month/Year selects is a dropdown, not typeahead text.
            if any(k in lbl or k in aria for k in ("month", "year")):
                return False
            return True
        if "typeahead" in blob or "autocomplete" in blob:
            return True
        if any(k in lbl or k in aria or k in name or k in iid for k in [
            "location", "city", "where do you live", "current city", "hometown"
        ]):
            return True
    except Exception:
        pass
    return False


def _typeahead_already_selected(inp):
    """Heuristic: a chosen LinkedIn place usually looks like 'City, Region, Country'."""
    try:
        val = (inp.get_attribute("value") or "").strip()
        if not val:
            return False
        # Free-typed single word (e.g. "Pune") is NOT accepted until a suggestion is clicked
        if "," in val and len(val) > 5:
            return True
        if inp.get_attribute("aria-invalid") == "true":
            return False
    except Exception:
        pass
    return False


def fill_typeahead_select(driver, element, query, label=""):
    """
    Type into a LinkedIn typeahead and click a filtered suggestion.
    LinkedIn will NOT accept free text alone — a list option must be selected.
    Returns True if a suggestion was clicked.
    """
    from selenium.webdriver.common.keys import Keys

    query = (query or "").strip() or "Pune"
    # Prefer a short search seed for location so the filter list is useful
    seed = query.split(",")[0].strip() or query

    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
    except Exception:
        pass
    try:
        element.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", element)
        except Exception:
            pass
    human_delay(0.3, 0.6)

    # Real keystrokes (JS value= often does not open LinkedIn's filter list)
    try:
        element.send_keys(Keys.CONTROL, "a")
        element.send_keys(Keys.BACKSPACE)
    except Exception:
        try:
            element.clear()
        except Exception:
            pass
    try:
        element.send_keys(seed)
    except Exception:
        set_input_value(driver, element, seed)
    human_delay(1.2, 2.0)

    option_xpaths = [
        "//div[contains(@class,'basic-typeahead')]//div[@role='option']",
        "//div[contains(@class,'basic-typeahead')]//li",
        "//ul[contains(@class,'basic-typeahead')]//li",
        "//div[@role='listbox']//div[@role='option']",
        "//div[@role='listbox']//li[@role='option']",
        "//div[contains(@class,'search-typeahead-v2__hit')]",
        "//div[contains(@class,'basic-typeahead__selectable')]",
        "//em[contains(@class,'typeahead')]|//span[contains(@class,'typeahead')]/ancestor::*[@role='option'][1]",
        "//div[contains(@class,'jobs-easy-apply')]//div[@role='option']",
    ]
    options = []
    for xp in option_xpaths:
        try:
            found = driver.find_elements(By.XPATH, xp)
            options = [o for o in found if o.is_displayed() and (o.text or "").strip()]
            if options:
                break
        except Exception:
            continue

    if not options:
        # One more beat for slow network, then retry once
        human_delay(1.0, 1.5)
        try:
            options = [
                o for o in driver.find_elements(By.XPATH, "//div[@role='option'] | //li[@role='option']")
                if o.is_displayed() and (o.text or "").strip()
            ]
        except Exception:
            options = []

    if not options:
        logger.warning(f"Typeahead '{label or seed}': no suggestions appeared after typing '{seed}'.")
        return False

    seed_l = seed.lower()
    scored = []
    for o in options:
        t = " ".join((o.text or "").split())
        tl = t.lower()
        score = 0
        if tl == seed_l or tl.startswith(seed_l + ","):
            score = 100
        elif seed_l in tl:
            score = 50 + max(0, 30 - len(t))
        if "india" in tl:
            score += 5
        scored.append((score, t, o))
    scored.sort(key=lambda x: (-x[0], len(x[1])))
    target = scored[0][2]
    chosen = scored[0][1]
    try:
        target.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", target)
        except Exception:
            logger.warning(f"Typeahead '{label or seed}': could not click suggestion '{chosen}'.")
            return False
    human_delay(0.6, 1.2)
    logger.info(f"Typeahead '{label or seed}': typed '{seed}', selected '{chosen}'.")
    return True


def _easy_apply_answer_root(driver):
    """Return the Easy Apply pop-up element for filling, or None.

    Never fall back to the whole document while an Easy Apply attempt is active —
    filling jobs-page chrome steals focus and LinkedIn closes the pop-up.
    """
    if not _resolve_easy_apply_root(driver):
        return None
    try:
        return driver.find_element(By.CSS_SELECTOR, "[data-ph-easy-apply-root='1']")
    except Exception:
        return None


def _element_inside(root, el) -> bool:
    """True if el is root or a descendant of root."""
    try:
        if root is None or el is None:
            return False
        if root == el:
            return True
        driver = getattr(root, "_parent", None) or getattr(el, "_parent", None)
        if driver is None:
            return False
        return bool(driver.execute_script("return arguments[0].contains(arguments[1]);", root, el))
    except Exception:
        return False


def answer_visible_questions(driver, cv_text):
    """Fills inputs inside the Easy Apply pop-up (or a generic modal). Uses AI for answers."""
    apply_root = _easy_apply_answer_root(driver)
    if apply_root is None:
        # LinkedIn Easy Apply path: refuse to type into the jobs page.
        on_linkedin = False
        try:
            on_linkedin = "linkedin.com" in ((driver.current_url or "").lower())
        except Exception:
            pass
        if on_linkedin:
            logger.warning(
                "answer_visible_questions: no Easy Apply root — skipping fill "
                "(will not type into the jobs page)."
            )
            return
    search_root = apply_root if apply_root is not None else driver

    # Attempt 1: LinkedIn Easy Apply specific groupings (classic + obfuscated DOM)
    li_groupings = []
    if apply_root is not None:
        try:
            # Prefer tight field wrappers — avoid huge containers that inherit "3/7 pages".
            li_groupings = [
                g for g in apply_root.find_elements(
                    By.XPATH,
                    ".//div[contains(@class, 'jobs-easy-apply-form-section__grouping')]"
                    " | .//div[contains(@class, 'fb-form-element')]"
                    " | .//fieldset"
                    " | .//div[contains(@class,'form-group')]"
                    " | .//div[.//label and (.//input or .//textarea or .//select) "
                    "and not(.//div[.//label and (.//input or .//textarea or .//select)])]",
                )
                if g.is_displayed()
            ]
        except Exception:
            li_groupings = []
    if not li_groupings:
        try:
            li_groupings = driver.find_elements(
                By.XPATH,
                "//div[contains(@class, 'jobs-easy-apply-form-section__grouping')]",
            )
            if apply_root is not None:
                # Keep only groupings that live inside the pop-up.
                li_groupings = [g for g in li_groupings if _element_inside(apply_root, g)]
        except Exception:
            li_groupings = []

    if li_groupings:
        for group in li_groupings:
            try:
                label_elem = group.find_elements(By.TAG_NAME, "label") or group.find_elements(By.TAG_NAME, "legend")
                label = label_elem[0].text.strip() if label_elem and label_elem[0].text.strip() else ""
                
                # If label empty, search for span labels, headings, or aria-labels
                if not label:
                    span_labels = group.find_elements(By.XPATH, ".//*[contains(@class, 'fb-form-element-label') or contains(@class, 't-14') or self::span or self::p]")
                    for sl in span_labels:
                        txt = sl.text.strip()
                        if txt and len(txt) > 3 and not _is_junk_form_label(txt) and not any(ign in txt.lower() for ign in ["required", "optional", "choose one"]):
                            label = txt
                            break

                if not label:
                    for inp in group.find_elements(By.XPATH, ".//input | .//select | .//textarea"):
                        inp_id = inp.get_attribute("id")
                        if inp_id:
                            for_lbls = driver.find_elements(By.XPATH, f"//label[@for='{inp_id}']")
                            if for_lbls and for_lbls[0].text.strip():
                                label = for_lbls[0].text.strip()
                                break
                        label = inp.get_attribute("aria-label") or inp.get_attribute("placeholder") or ""
                        if label: break
                
                if not label:
                    logger.debug("Could not resolve label for grouping. Attempting fallback inputs...")
                    continue
                if _is_junk_form_label(label):
                    continue

                inputs = group.find_elements(By.TAG_NAME, "input")
                textareas = group.find_elements(By.TAG_NAME, "textarea")
                selects = group.find_elements(By.TAG_NAME, "select")
                
                # Checkboxes
                checkboxes = group.find_elements(By.XPATH, ".//input[@type='checkbox']")
                if checkboxes:
                    for cb in checkboxes:
                        if not cb.is_selected():
                            try:
                                cb.click()
                            except:
                                try:
                                    driver.execute_script("arguments[0].click();", cb)
                                except: pass
                            logger.info(f"Auto-selected checkbox for: {label}")
                            human_delay(0.5, 1)

                # Try finding error inside group
                error_elems = group.find_elements(By.XPATH, ".//*[contains(@class, 'artdeco-inline-feedback') and contains(@class, 'error')] | .//*[@role='alert']")
                # If not inside group, it might be a sibling
                if not error_elems:
                    error_elems = group.find_elements(By.XPATH, "following-sibling::*[1][contains(@class, 'artdeco-inline-feedback') and contains(@class, 'error')]")
                # Also try looking for aria-invalid on any inputs inside this group
                has_invalid_input = any(i.get_attribute("aria-invalid") == "true" for i in group.find_elements(By.TAG_NAME, "input") + group.find_elements(By.TAG_NAME, "select") + group.find_elements(By.TAG_NAME, "textarea"))
                
                error_text = error_elems[0].text if error_elems and error_elems[0].is_displayed() else ""
                if not error_text and has_invalid_input:
                    error_text = "Invalid format or missing required field."

                # Text inputs (fill all if multiple exist inside grouping)
                for inp in inputs:
                    if inp.get_attribute("type") in ["text", "number", "email", "tel", None, ""]:
                        # Some typeaheads omit type or use type=text
                        itype_raw = inp.get_attribute("type")
                        if itype_raw and itype_raw.lower() not in ["text", "number", "email", "tel", "search"]:
                            continue
                        val = inp.get_attribute("value")
                        # Per-input label — group heading like "Email address*" must not
                        # classify every sibling (Location/city) as an email field.
                        field_label = _field_label_for(driver, inp, label) or label
                        lbl_lower = field_label.lower()
                        inp_type = (inp.get_attribute("type") or "").lower()
                        inp_name = (inp.get_attribute("name") or "").lower()
                        inp_id = (inp.get_attribute("id") or "").lower()
                        inp_aria = (inp.get_attribute("aria-label") or "").lower()
                        inp_inputmode = (inp.get_attribute("inputmode") or "").lower()
                        inp_pattern = (inp.get_attribute("pattern") or "").lower()
                        
                        is_numeric = (inp_type == "number") or (inp_inputmode in ["numeric", "decimal"]) or ("0-9" in inp_pattern) or ("\\d" in inp_pattern)
                        is_phone = (inp_type == "tel") or any(k in lbl_lower or k in inp_name or k in inp_id or k in inp_aria for k in ["phone", "mobile", "cell", "telephone"])
                        # "contact" alone is too broad (matches Contact info groupings).
                        is_email = _is_email_field(lbl_lower, inp_type, inp_name, inp_id, inp_aria)
                        app_email = _application_email()
                        
                        target_q_type = "number" if is_numeric else "text"

                        if is_phone:
                            if val != "9860090620":
                                set_input_value(driver, inp, "9860090620")
                                logger.info(f"Entered phone number '9860090620' for input in: {field_label}")
                                human_delay(1, 2)
                        elif is_email and app_email:
                            if (val or "").strip().lower() != app_email.lower():
                                set_input_value(driver, inp, app_email)
                                logger.info(f"Entered application email '{app_email}' for input in: {field_label}")
                                human_delay(1, 2)
                        elif _is_typeahead_input(inp, field_label):
                            needs = (
                                (not _typeahead_already_selected(inp))
                                or bool(error_text)
                                or (inp.get_attribute("aria-invalid") == "true")
                                or _looks_like_email_value(val)
                            )
                            if needs:
                                ans = get_ai_answer(
                                    field_label, cv_text, "text",
                                    error_context=error_text or "Pick a city from the suggestion list.",
                                    previous_answer=val if not _looks_like_email_value(val) else "",
                                )
                                query = (ans or "").strip()
                                if not query or _looks_like_email_value(query) or _looks_like_email_value(val):
                                    query = "Pune"
                                if "location" in lbl_lower or "city" in lbl_lower:
                                    # Prefer known home city seed for stable LinkedIn geo picks
                                    if not query or query.lower() in ["pune", "na", "n/a"]:
                                        query = "Pune"
                                    elif "pune" not in query.lower() and len(query) < 3:
                                        query = "Pune"
                                fill_typeahead_select(driver, inp, query, label=field_label)
                        elif not val or error_text:
                            ans = get_ai_answer(label, cv_text, target_q_type, error_context=error_text, previous_answer=val)
                            if ans and (not val or str(ans).lower() != str(val).lower() or error_text):
                                set_input_value(driver, inp, ans)
                                logger.info(f"Entered '{ans}' for input in: {label} (Error Context: {error_text})")
                                human_delay(1, 2)
                
                # CV Upload input
                if inputs and inputs[0].get_attribute("type") == "file":
                    cv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CV", "Profile SandeepJain.pdf")
                    if os.path.exists(cv_path):
                        inputs[0].send_keys(cv_path)
                        logger.info("Uploaded CV.")
                        human_delay(2, 3)
                        
                # Textareas (fill all)
                for ta in textareas:
                    val = ta.get_attribute("value")
                    if not val or error_text:
                        ans = get_ai_answer(label, cv_text, "text", error_context=error_text, previous_answer=val)
                        if ans and (not val or str(ans).lower() != str(val).lower() or error_text):
                            try:
                                ta.clear()
                                ta.send_keys(ans)
                            except:
                                try:
                                    driver.execute_script("arguments[0].value = arguments[1];", ta, ans)
                                except: pass
                            logger.info(f"Entered '{ans}' for textarea in: {label} (Error Context: {error_text})")
                            human_delay(1, 2)
                        
                # Select dropdowns (native <select>)
                for sel_el in selects:
                    try:
                        fl = _field_label_for(driver, sel_el, label)
                        _select_native_or_custom_dropdown(
                            driver, sel_el, fl, cv_text, error_text=error_text or ""
                        )
                    except Exception as e:
                        logger.warning(f"Select dropdown error for '{label}': {e}")

                # Radio buttons
                radios = group.find_elements(By.XPATH, ".//input[@type='radio']")
                if radios:
                    if not any(r.is_selected() for r in radios):
                        # Get all radio labels
                        radio_labels = []
                        for r in radios:
                            rid = r.get_attribute("id")
                            if rid:
                                lbl_els = driver.find_elements(By.XPATH, f"//label[@for='{rid}']")
                                if lbl_els:
                                    radio_labels.append((r, lbl_els[0].text.strip()))
                        if radio_labels:
                            opt_texts = [t for _, t in radio_labels]
                            ans = (
                                _guess_dropdown_choice(label, opt_texts, cv_text)
                                or get_ai_answer(label, cv_text, "choice", options=opt_texts)
                            )
                            for r, t in radio_labels:
                                if t == ans or (ans and t.lower() == str(ans).lower()):
                                    try:
                                        driver.execute_script("arguments[0].click();", r)
                                    except:
                                        try: r.click()
                                        except: pass
                                    logger.info(f"Selected radio '{t}' for: {label}")
                                    break
                            else:
                                # fallback: pick first radio
                                try:
                                    driver.execute_script("arguments[0].click();", radios[0])
                                except:
                                    try: radios[0].click()
                                    except: pass
                        else:
                            # fallback if no labels found: click first radio
                            try:
                                driver.execute_script("arguments[0].click();", radios[0])
                            except:
                                try: radios[0].click()
                                except: pass
                            logger.info(f"Selected fallback first radio for: {label}")
                        human_delay(1, 2)

                # LinkedIn custom artdeco dropdowns & combobox buttons (Month/Year etc.)
                artdeco_triggers = group.find_elements(
                    By.XPATH,
                    ".//button[contains(@class,'artdeco-dropdown__trigger')] "
                    "| .//button[contains(@class,'select-input')] "
                    "| .//button[@role='combobox'] "
                    "| .//button[contains(@id,'select')] "
                    "| .//div[contains(@class,'fb-single-select')]//button "
                    "| .//button[contains(@aria-label,'Select') "
                    "or contains(@aria-label,'Month') or contains(@aria-label,'Year')]",
                )
                for trigger in artdeco_triggers:
                    try:
                        fl = _field_label_for(driver, trigger, label)
                        _select_native_or_custom_dropdown(
                            driver, trigger, fl, cv_text, error_text=error_text or ""
                        )
                    except Exception as e:
                        logger.warning(f"Artdeco dropdown error for '{label}': {e}")

            except Exception as e:
                logger.warning(f"Error answering form grouping '{label}': {e}")
                pass
        
        # Verify if any text/number inputs inside modal are still empty
        root_m = apply_root
        if root_m is None:
            modal = driver.find_elements(
                By.XPATH,
                "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal') or @role='dialog']",
            )
            root_m = modal[0] if modal else None
        if root_m is None:
            return
        remaining_empty = [i for i in root_m.find_elements(By.XPATH, ".//input | .//textarea | .//select") 
                           if i.is_displayed() and (i.get_attribute("type") or "").lower() not in ["hidden", "submit", "button", "checkbox", "radio"]
                           and not (i.get_attribute("value") or "").strip()]
        if not remaining_empty:
            return
        logger.info(f"Groupings pass complete, but {len(remaining_empty)} field(s) remain empty. Running fallback pass...")

    # Attempt 2: Generic form parsing — still constrained to the Easy Apply pop-up when present.
    root = search_root if search_root is not None else apply_root
    if root is None or root is driver:
        modal_container = driver.find_elements(
            By.XPATH,
            "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal') or @role='dialog']",
        )
        if modal_container:
            root = modal_container[0]
        elif apply_root is not None:
            root = apply_root
        else:
            # LinkedIn without a pop-up root: do not fill the jobs page.
            try:
                if "linkedin.com" in ((driver.current_url or "").lower()):
                    logger.warning("Generic fill skipped: Easy Apply pop-up root missing.")
                    return
            except Exception:
                pass
            root = driver

    # Find all inputs, textareas, selects, and contenteditable divs
    elements = root.find_elements(By.XPATH, ".//input[not(ancestor::div[contains(@class, 'global-nav')])] | .//textarea | .//select | .//*[@contenteditable='true']")
    
    for el in elements:
        try:
            tag = el.tag_name
            el_type = el.get_attribute("type")
            
            # Checkboxes/Radios are often visually hidden by CSS (opacity 0 or display none)
            # and replaced by a stylized label. We shouldn't skip them just because they are not displayed.
            is_hidden_checkable = (tag == "input" and el_type in ["checkbox", "radio"])
            if not el.is_displayed() and not is_hidden_checkable:
                continue
                
            # If it's a hidden checkable, verify if its label is visible
            if not el.is_displayed() and is_hidden_checkable:
                # Try to find the associated label
                el_id = el.get_attribute("id")
                if el_id:
                    lbls = driver.find_elements(By.XPATH, f"//label[@for='{el_id}']")
                    if lbls and not lbls[0].is_displayed():
                        continue # Both input and label are hidden
            
            # Skip readonly/disabled
            if el.get_attribute("readonly") or el.get_attribute("disabled"):
                continue

            # Find label by id or aria-label
            label = el.get_attribute("aria-label")
            if not label:
                el_id = el.get_attribute("id")
                if el_id:
                    labels = driver.find_elements(By.XPATH, f"//label[@for='{el_id}']")
                    if labels: label = labels[0].text
            if not label:
                # check parent label
                try:
                    parent = el.find_element(By.XPATH, "./..")
                    if parent.tag_name == "label": label = parent.text
                except: pass
                
            if not label:
                try:
                    # Prefer preceding text inside the same pop-up only
                    prec = el.find_elements(By.XPATH, "./preceding::div[string-length(normalize-space(text())) > 5]")
                    for p in reversed(prec[-12:]):
                        if not p.is_displayed():
                            continue
                        if apply_root is not None and not _element_inside(apply_root, p):
                            continue
                        label = p.text.strip()
                        break
                except: pass
                
            if not label:
                logger.warning(f"Could not find a question label for input type {el_type}. Skipping.")
                continue # can't answer without question context

            # Ignore typeahead empty-state / chrome text mistaken for field labels.
            if (label or "").strip().lower() in ("no results", "results", "search", "clear"):
                continue
            
            # Note: question-specific instructions (salary, experience=0 if not in CV, relocation=Yes)
            # are systematically and cleanly enforced in get_ai_answer without corrupting cv_text.
                
            tag = el.tag_name
            el_type = el.get_attribute("type")
            
            if el_type == "date" or "date" in (el.get_attribute("class") or "").lower():
                logger.warning("Found a complex Date Picker UI. Aborting AI fill for this job.")
                raise ValueError("COMPLEX_UI_DATE_PICKER")
            
            if tag == "input" and el_type in ["text", "email", "number", "tel"]:
                if not el.get_attribute("value"):
                    # Phone fields: use known number; don't wait on AI / wrong labels.
                    blob = (label or "").lower()
                    if el_type == "tel" or any(k in blob for k in ("phone", "mobile", "cell", "tel")):
                        set_input_value(driver, el, "9860090620")
                        logger.info(f"Entered phone number for: {label}")
                    else:
                        ans = get_ai_answer(label, cv_text, "text")
                        el.send_keys(ans)
                        logger.info(f"Entered '{ans}' for: {label}")
                    human_delay(1, 2)
            elif tag == "input" and el_type == "file":
                cv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CV", "Profile SandeepJain.pdf")
                if os.path.exists(cv_path):
                    el.send_keys(cv_path)
                    logger.info("Uploaded CV to third-party form.")
                    human_delay(2, 3)
            elif tag == "textarea":
                if not el.get_attribute("value"):
                    if not label or label.strip() == "":
                        # If label extraction completely failed for a large text box, it's almost certainly a Cover Letter / Summary question.
                        ans = "I am highly motivated to bring my expertise to this role. My proven background and technical skills align perfectly with the core requirements of this position, and I am eager to contribute to the team's continued success."
                    else:
                        ans = get_ai_answer(label, cv_text, "text")
                    el.send_keys(ans)
                    human_delay(1, 2)
            elif el.get_attribute("contenteditable") == "true":
                current_text = driver.execute_script("return arguments[0].textContent;", el)
                if not current_text or not current_text.strip():
                    ans = get_ai_answer(label, cv_text, "text")
                    # Use the proven React-friendly injection from Naukri
                    driver.execute_script(r"""
                        var inp = arguments[0];
                        inp.focus();
                        document.execCommand('selectAll', false, null);
                        document.execCommand('insertText', false, arguments[1]);
                        inp.dispatchEvent(new Event('input', {bubbles: true}));
                        inp.dispatchEvent(new Event('change', {bubbles: true}));
                    """, el, ans)
                    human_delay(1, 2)
            elif tag == "select":
                options = el.find_elements(By.TAG_NAME, "option")
                opt_texts = [o.text for o in options if o.text.strip()]
                if opt_texts:
                    # Explicit rule for dropdowns like country code
                    if "country code" in label.lower() or "mobile code" in label.lower():
                        ans = "India (+91)"
                        for o in options:
                            if "India" in o.text or "+91" in o.text:
                                ans = o.text
                                break
                    elif "email" in label.lower():
                        # Prefer configured application email when present in the dropdown.
                        app_email = _application_email()
                        ans = opt_texts[0]
                        if app_email:
                            for o in opt_texts:
                                if app_email.lower() in o.lower():
                                    ans = o
                                    break
                            else:
                                for o in opt_texts:
                                    if "@" in o:
                                        ans = o
                                        break
                        else:
                            for o in opt_texts:
                                if "@" in o:
                                    ans = o
                                    break
                    else:
                        ans = get_ai_answer(label, cv_text, "choice", options=opt_texts)
                        
                    # Safely select the option
                    try:
                        from selenium.webdriver.support.ui import Select
                        sel = Select(el)
                        sel.select_by_visible_text(ans)
                    except:
                        for o in options:
                            if o.text.strip() == ans.strip():
                                try: o.click()
                                except: driver.execute_script("arguments[0].click();", o)
                                break
                    
                    # Dispatch change event so React picks it up
                    driver.execute_script("arguments[0].dispatchEvent(new Event('change', {bubbles: true}));", el)
                    human_delay(1, 2)
            elif tag == "input" and el_type == "checkbox":
                if not el.is_selected():
                    if "skip" in label.lower():
                        continue
                    # For checkboxes, ask AI for a Yes/No
                    ans = get_ai_answer(label, cv_text, "text")
                    if "yes" in ans.lower() or "true" in ans.lower():
                        try:
                            el.click()
                        except:
                            driver.execute_script("arguments[0].click();", el)
                        logger.info(f"AI checked the box for: {label}")
                        human_delay(1, 2)
            elif tag == "input" and el_type == "radio":
                # Radios are harder on generic sites because multiple radios share the same name.
                # Find all radios with the same name
                name = el.get_attribute("name")
                
                if name:
                    group_radios = driver.find_elements(By.XPATH, f"//input[@name='{name}' and @type='radio']")
                else:
                    # Group by closest parent that contains multiple radios
                    try:
                        parent = el.find_element(By.XPATH, "./ancestor::*[count(.//input[@type='radio']) > 1][1]")
                        group_radios = parent.find_elements(By.XPATH, ".//input[@type='radio']")
                    except:
                        group_radios = [el]
                
                if group_radios and not any(r.is_selected() for r in group_radios):
                    # Attempt to find the overarching question for this radio group
                    question = "Select the best option:"
                    try:
                        # Try to find a fieldset legend or a preceding question div
                        parent_fieldset = group_radios[0].find_element(By.XPATH, "./ancestor::fieldset")
                        leg = parent_fieldset.find_elements(By.TAG_NAME, "legend")
                        if leg: question = leg[0].text
                    except:
                        try:
                            # Naukri bot specific: previous botMsg div
                            bot_msg = group_radios[0].find_element(By.XPATH, "./ancestor::div[contains(@class, 'botMsg')]/preceding-sibling::div[contains(@class, 'botMsg')][1]")
                            if bot_msg: question = bot_msg.text
                        except: pass
                    
                    # Find labels for all radios in group
                    opt_map = {}
                    label_map = {}
                    for r in group_radios:
                        r_id = r.get_attribute("id")
                        r_label = r.get_attribute("aria-label")
                        l_elem = None
                        if not r_label and r_id:
                            l_elems = driver.find_elements(By.XPATH, f"//label[@for='{r_id}']")
                            if l_elems: 
                                r_label = l_elems[0].text
                                l_elem = l_elems[0]
                        if not r_label:
                            # Try to get text of the parent label or adjacent span
                            try:
                                l_elem = r.find_element(By.XPATH, "./ancestor::label | ./following-sibling::span | ./following-sibling::div")
                                r_label = l_elem.text
                            except: pass
                            
                        if r_label:
                            opt_map[r_label] = r
                            if l_elem: label_map[r_label] = l_elem
                    
                    if opt_map:
                        ans = get_ai_answer(question, cv_text, "choice", options=list(opt_map.keys()))
                        if ans in opt_map:
                            element_to_click = label_map.get(ans, opt_map[ans])
                            try:
                                element_to_click.click()
                            except:
                                driver.execute_script("arguments[0].click();", element_to_click)
                            logger.info(f"AI selected radio option: {ans} for question: {question}")
                            human_delay(1, 2)
        except Exception as e:
            pass

def sanitize_ai_answer(ans, question="", q_type="text", options=None, is_num_req=False, is_exp_q=False, is_descriptive=False):
    """
    Bulletproof cleaner for AI responses:
    - Extracts value after 'Answer:' / '**Answer:**' markers
    - Strips all markdown formatting (**, *, __, `, ")
    - Cleans single-line inputs, ratings, and experience numbers (returns bare digits or clean options)
    - Rejects conversational preambles ("Based on the resume...", "his 25+ year background...")
    - Matches choices accurately
    - is_descriptive: free-text question ('describe', 'mention'...) — never reduced to a bare number
    """
    if not ans:
        return "0" if (is_num_req or is_exp_q or q_type == "number") else ""
        
    ans = str(ans).strip()
    q_lower = (question or "").lower()

    # 1. Extract after Answer / Option / Result marker if present anywhere in text
    marker_pattern = r'(?:(?:\*\*|__)?(?:final\s+)?(?:answer|option|result)(?:\*\*|__)?\s*[:\-–—=]\s*|\b(?:the\s+answer\s+is|final\s+answer\s+is)\s*[:\-–—=]?\s*)(.+)'
    matches = re.findall(marker_pattern, ans, re.IGNORECASE | re.DOTALL)
    if matches:
        last_match = matches[-1].strip()
        lines = [l.strip() for l in last_match.splitlines() if l.strip()]
        if lines:
            ans = lines[0]

    # 2. Strip markdown bolding, italics, backticks, quotes
    ans = re.sub(r'[*_`"]+', '', ans).strip()
    ans = ans.strip(" :–—-'\"")

    # 3. Match against options if provided
    if options:
        valid_opts = [o.strip() for o in options if o.strip().lower() not in ["select an option", "please select", "choose an option", "select"]]
        # Exact match
        for opt in valid_opts:
            if ans.lower() == opt.lower():
                return opt
        # Word boundary match
        for opt in valid_opts:
            if re.search(r'\b' + re.escape(opt) + r'\b', ans, re.IGNORECASE):
                return opt
        # Substring match
        for opt in valid_opts:
            if opt.lower() in ans.lower() or ans.lower() in opt.lower():
                return opt

    # 4. Competency / Screening / Numeric / Experience handling
    is_competency = any(k in q_lower for k in [
        "l1", "l2", "l3", "ideal candidate", "rating", "score", "scale",
        "proficien", "level", "tenure", "duration", "transformation",
        "strategy", "architecture", "governance", "compliance", "deal shaping",
        "ecosystem", "operating model", "roadmap", "advisory", "competenc"
    ])

    if not is_descriptive and (is_num_req or is_exp_q or is_competency or q_type == "number"):
        if ans.isdigit():
            return ans
        if re.search(r'\b(?:0\s*years?|zero|none|not\s+found|no\s+(?:\w+\s+)?experience|absent|not\s+mentioned|n/a|no\b)', ans, re.IGNORECASE):
            return "0"
        m_yr = re.search(r'(\d+)\s*years?', ans, re.IGNORECASE)
        if m_yr:
            return m_yr.group(1)
        m_ans = re.search(r'(?:answer|total|has)[\s:]*(\d+)', ans, re.IGNORECASE)
        if m_ans:
            return m_ans.group(1)
        digits = re.findall(r'\b\d+\b', ans)
        if digits:
            non_cal = [d for d in digits if not (len(d) == 4 and d.startswith(('19', '20')))]
            return non_cal[-1] if non_cal else digits[-1]
        return "0" if (is_exp_q or is_competency) else "1"

    # 5. Open-ended text field sanitization
    chatter_prefixes = [
        r'^based\s+on\s+(?:the\s+)?(?:candidate\'?s?\s+)?(?:resume|cv|profile)[^,\.:;]*[,\.:;]\s*',
        r'^according\s+to\s+(?:the\s+)?(?:candidate\'?s?\s+)?(?:resume|cv|profile)[^,\.:;]*[,\.:;]\s*',
        r'^as\s+per\s+(?:the\s+)?(?:candidate\'?s?\s+)?(?:resume|cv|profile)[^,\.:;]*[,\.:;]\s*',
        r'^the\s+candidate\s+(?:has|does\s+not\s+have|is)[^,\.:;]*[,\.:;]\s*'
    ]
    for cp in chatter_prefixes:
        ans = re.sub(cp, '', ans, flags=re.IGNORECASE).strip()

    # If long prose was returned for a short question:
    if not is_descriptive and len(ans) > 60 and not any(k in q_lower for k in ["summary", "cover letter", "message", "profile", "why should"]):
        if re.search(r'\b(?:no\s+explicit\s+experience|no\s+experience|not\s+found|absent)\b', ans, re.IGNORECASE):
            return "0"
        digits = re.findall(r'\b\d+\b', ans)
        if digits:
            non_cal = [d for d in digits if not (len(d) == 4 and d.startswith(('19', '20')))]
            return non_cal[-1] if non_cal else digits[-1]

    # Line breaks become spaces: some text boxes (e.g. Indeed's) drop them and glue the words together
    return " ".join(ans.split())

def get_ai_answer(question, cv_text, q_type, options=None, error_context="", previous_answer="", source="linkedin"):
    """
    1. Exact Match FAQ
    2. Semantic Match FAQ via AI
    3. AI Generation via CV
    """
    import json
    import os
    import re
    
    try:
        import sys
        parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        if parent_dir not in sys.path:
            sys.path.append(parent_dir)
        from Zlinkedin_prompts import suite_nvidia_chat
    except ImportError as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Could not import suite_nvidia_chat: {e}")
        suite_nvidia_chat = None

    # If question contains newlines (like a chatbot list), parse it
    if question and '\n' in question:
        lines = [line.strip() for line in question.split('\n') if line.strip()]
        if len(lines) > 1 and not options:
            question = lines[0]
            options = lines[1:]    

    # Choices written into a free-text question, e.g. "Rate your MS Excel skills. (Basic / Intermediate / Advanced)"
    inline_choice = False
    if question and not options and q_type == "text":
        inline = re.search(r'\(([^()]*/[^()]*)\)', question)
        if inline:
            parts = [p.strip() for p in inline.group(1).split("/") if p.strip()]
            unit_words = ["lakh", "lpa", "year", "month", "day", "inr", "usd", "rs", "ctc", "salary", "annum"]
            if 2 <= len(parts) <= 6 and all(re.fullmatch(r"[A-Za-z][A-Za-z '\-]{0,24}", p) for p in parts) \
                    and not any(u in p.lower() for p in parts for u in unit_words):
                options = parts
                inline_choice = True
    is_choice = (q_type in ["choice", "radio/checkbox"]) or bool(options)

    q_lower = question.lower() if question else ""

    # Load all FAQ entries from DB (shared across all platforms)
    valid_faqs = get_all_faq_questions()
    
    # Salary / CTC detection
    salary_q = any(k in q_lower for k in ["salary", "ctc", "compensation", "income", "annual", "package", "lakh", "lpa"])

    is_competency = any(k in q_lower for k in [
        "l1", "l2", "l3", "ideal candidate", "rating", "score", "scale",
        "proficien", "level", "tenure", "duration", "transformation",
        "strategy", "architecture", "governance", "compliance", "deal shaping",
        "ecosystem", "operating model", "roadmap", "advisory", "competenc"
    ])

    if is_choice:
        is_num_req = False
    else:
        is_num_req = (
            q_type == "number"
            or salary_q
            or is_competency
            or any(k in q_lower for k in ["how many", "years", "days", "months", "number", "ctc", "salary", "compensation", "notice period", "lakh", "lpa"])
            or bool(error_context and any(k in error_context.lower() for k in ["numeric", "decimal", "number"]))
        )

    is_exp_q = is_competency or any(k in q_lower for k in [
        "experience", "how many years", "years of", "work experience",
        "certification", "certified", "have you worked", "have you led",
        "have you managed", "have you designed", "have you implemented",
        "do you have at least", "do you have experience", "skill", "technolog"
    ])

    # Free-text questions that ask for words, not a number ("describe...", "please mention which role(s)...")
    numeric_error = bool(error_context and any(k in error_context.lower() for k in ["numeric", "decimal", "number"]))
    is_descriptive = (not is_choice and q_type != "number" and not numeric_error and bool(re.search(
        r"\b(?:describe|explain|elaborate|mention|tell us|briefly|in a few|in \d+\s*(?:[-–]\s*\d+\s*)?(?:lines|sentences|words)"
        r"|please share|please specify|how do you|how would you|why do you|why are you)\b", q_lower)))
    if is_descriptive:
        is_num_req = False

    # Direct salary resolution for text/numeric fields (100% deterministic, correct units)
    if salary_q and not is_choice:
        is_expected = "expected" in q_lower or "expectation" in q_lower
        is_monthly = any(k in q_lower for k in ["monthly", "per month", "/month", "a month"])
        if is_monthly:
            amount = "625000" if is_expected else "333333"
        else:
            amount = "7500000" if is_expected else "4000000"
        asks_joining = q_type != "number" and not error_context and any(k in q_lower for k in ["how soon", "join", "start date"])
        return f"{amount}; I can join within 30 days" if asks_joining else amount

    # Direct profile resolution for standard fields (100% deterministic)
    if any(k in q_lower for k in ["notice period", "official notice", "lwd", "serving notice"]):
        if not is_choice:
            return "30" if "day" in q_lower else "1"
    if any(k in q_lower for k in ["current designation", "current role", "current title", "job title"]) and not any(k in q_lower for k in ["experience", "years", "how long", "how many"]):
        if not is_choice:
            return "Operations Manager"
    if any(k in q_lower for k in ["current company", "current employer", "current organization", "company name"]) and not any(k in q_lower for k in ["experience", "years", "how long", "how many"]):
        if not is_choice:
            return "Unique Schools App India LLP"
    if any(k in q_lower for k in ["current city", "current location", "residing city", "residing in"]) and not any(k in q_lower for k in ["experience", "years", "relocate"]):
        if not is_choice:
            return "Bengaluru"
            
    # 1. Exact Match (Skip for error context OR experience/skill questions so NVIDIA always evaluates resume)
    clean_q = re.sub(r'[\*\s]+$', '', question).strip() if question else ""
    matched_faq_q = question if question in valid_faqs else (clean_q if clean_q in valid_faqs else None)
    if not error_context and not is_exp_q and matched_faq_q:
        ans = valid_faqs[matched_faq_q]
        if is_choice:
            # ONLY use FAQ answer if it is actually one of the valid options!
            if options and not any(ans.strip().lower() == opt.strip().lower() for opt in options if opt.strip().lower() not in ["select an option", "please select", "choose an option"]):
                ans = None
        if ans:
            if is_num_req:
                digits = re.findall(r'\d+\.?\d*', ans)
                if digits:
                    return digits[0]
            else:
                return ans
        
    # 2. Semantic Match using AI (Skip for error context OR experience/skill questions so NVIDIA always evaluates resume)
    if not error_context and not is_exp_q and valid_faqs and question and suite_nvidia_chat:
        valid_keys = list(valid_faqs.keys())
        keys_str = "\n".join([f"- {k}" for k in valid_keys])
        match_prompt = (
            f"You are a semantic matching assistant. Compare the new question below against the list of known questions.\n"
            f"New Question: {question}\n\n"
            f"Known Questions:\n{keys_str}\n\n"
            f"CRITICAL RULES:\n"
            f"1. If the New Question asks about experience, skills, knowledge, or familiarity with a SPECIFIC skill, technology, tool, domain, or subject, "
            f"it CANNOT match a Known Question that asks about a DIFFERENT skill, technology, tool, domain, or subject. If the subject or skill differs, you MUST reply strictly with 'NO_MATCH'.\n"
            f"2. Only match if the questions ask about the EXACT same subject or concept.\n"
            f"3. Reply strictly with the exact text of that Known Question from the list, or strictly 'NO_MATCH'."
        )
        
        try:
            match_res_tuple = suite_nvidia_chat(match_prompt, system_prompt="You are a strict data matcher. Do not converse. Only output the matching string or NO_MATCH.")
            match_res = match_res_tuple[0] if isinstance(match_res_tuple, tuple) else match_res_tuple
            if match_res and match_res.strip() != "NO_MATCH":
                matched_key = match_res.strip()
                if matched_key.startswith("- "): matched_key = matched_key[2:]
                
                if matched_key in valid_faqs:
                    cached_ans = valid_faqs[matched_key]
                    if is_choice:
                        if options and not any(cached_ans.strip().lower() == opt.strip().lower() for opt in options if opt.strip().lower() not in ["select an option", "please select", "choose an option"]):
                            cached_ans = None
                    if cached_ans:
                        if is_num_req:
                            digits = re.findall(r'\d+\.?\d*', cached_ans)
                            if digits:
                                if question != matched_key:
                                    save_faq_answer(question, digits[0], q_type, options, source=source)
                                return digits[0]
                        else:
                            if question != matched_key:
                                save_faq_answer(question, cached_ans, q_type, options, source=source)
                            return cached_ans
        except Exception as e:
            pass

    # 3. AI Generation using CV
    if not suite_nvidia_chat:
        if q_type in ["choice", "radio/checkbox"] and options:
            real_opts = [o for o in options if o.strip().lower() not in ["select an option", "please select", "choose an option"]]
            return real_opts[0] if real_opts else options[0]
        return ""

    if error_context:
        error_str = f"\n\nIMPORTANT VALIDATION ERROR: '{error_context}'.\nYour PREVIOUS answer was: '{previous_answer}'.\nThat answer was REJECTED. You MUST output a COMPLETELY DIFFERENT answer that satisfies the error rule."
    else:
        error_str = ""

    if q_type == "number" or is_num_req:
        if salary_q:
            is_expected = "expected" in q_lower or "expectation" in q_lower
            target_salary = "7500000" if is_expected else "4000000"
            prompt = f"Answer this job application question with a NUMBER ONLY. Always answer {target_salary} (no text, no units, just digits). Question: {question}{error_str}"
        elif is_exp_q or is_competency:
            prompt = (
                f"Answer this job application question with a NUMBER ONLY based on your resume.\n"
                f"Question: {question}\n\n"
                f"CRITICAL CALIBRATION RULES:\n"
                f"- For operations leadership, program management, or delivery management roles: 15 to 20 years.\n"
                f"- For AI-native product development and LLM integration: 2 years (from 2023 at Unique Schools App).\n"
                f"- For Enterprise AI Strategy, Enterprise Data Strategy, AI Roadmaps, AI Governance, AI Risk, or specialized data platforms (Snowflake, Databricks, SAP, VLSI, GCP data platforms): Sandeep is NOT an enterprise data architect or AI governance officer. Output 2 if general AI product, or 0 if absent/infrastructure-specific.\n"
                f"- NEVER invent, assume, or default to 10 or 25 for AI strategy or platforms. If absent, the answer MUST BE 0.\n"
                f"- Output ONLY bare integer digits (e.g. 0, 2, 15, 20). No words, no units.{error_str}"
            )
        else:
            prompt = f"Answer this job application question with a NUMBER ONLY. No text, no units, no words — just bare digits. Question: {question}{error_str}"
    elif q_type == "text" and is_descriptive:
        prompt = (
            f"Answer this job application question based on your resume, in first person, "
            f"in 1 to 3 short sentences of plain text (no lists, no line breaks). "
            f"Question: {question}{error_str}"
        )
    elif q_type == "text" and not inline_choice:
        prompt = (
            f"Answer this job application question based on your resume. "
            f"Provide ONLY the direct, concise answer value in first person. Do NOT explain or write conversational sentences. "
            f"Question: {question}{error_str}"
        )
    else:
        skip_options = [o for o in options if "skip" in o.lower()] if options else []
        if skip_options:
            return skip_options[0]
        real_options = [o for o in options if o.strip() and o.strip().lower() not in ["select an option", "please select", "choose an option", "select"]]
        opts_str = ", ".join(real_options if real_options else options)
        prompt = (
            f"Answer this job application question based STRICTLY on your resume.\n"
            f"Question: {question}\nOptions: {opts_str}\n"
            f"RULES FOR CHOICES / YES-NO QUESTIONS:\n"
            f"- For executive accountability, stakeholder governance, operational excellence, building metrics/reports: choose 'Yes'.\n"
            f"- For general skills aligned with IT delivery management, telecom OSS/BSS, cloud, program management, GCC operations: choose 'Yes'.\n"
            f"- For niche technical skills absent from resume (e.g. Snowflake/Databricks data engineering, VLSI, SAP S/4HANA implementation, medical doctor): choose 'No'.\n"
            f"- For onsite/relocation/commute questions: ALWAYS choose 'Yes'.\n"
            f"- Respond with EXACTLY one of the provided options from the list above.{error_str}"
        )

    system_prompt = (
        f"You are Sandeep Jain filling out your own job application. You must answer questions honestly, accurately, and strictly based on your resume below.\n\n"
        f"Resume:\n{cv_text}\n\n"
        f"CRITICAL RULES ON VOICE, FORMAT, AND CALIBRATION:\n"
        f"1. OUTPUT FORMAT: Return ONLY the raw final value. NEVER output reasoning, explanations, preambles, or markdown bolding (NEVER use **).\n"
        f"   - For numeric fields: return ONLY bare integer digits (e.g., 0, 2, 15, 20).\n"
        f"   - For multiple choice / Yes-No: return ONLY the chosen option text (e.g., 'Yes', 'No').\n"
        f"   - For text fields: return ONLY the concise answer (e.g., 'Operations Manager', '1').\n"
        f"   - NEVER write 'Based on the resume...', 'The candidate has...', 'Answer: ...', or '**10**'. Output strictly the clean value.\n"
        f"2. HONEST CALIBRATION OF SKILLS AND DOMAINS:\n"
        f"   - Core career (25+ years): Global IT Delivery Management, Program Management, Telecom OSS/BSS, Operations Leadership, GCC Operations, P&L, Stakeholder Governance.\n"
        f"   - AI/LLM experience: ~2 years of hands-on AI-native product development and LLM integration at Unique Schools App India LLP (2023–present).\n"
        f"   - NOT an Enterprise AI Strategist, NOT a Data Engineer, NOT a Big Data / Databricks / Snowflake architect, and NO explicit experience in AI Governance, AI Risk & Compliance, or Large Deal Shaping.\n"
        f"   - For Enterprise AI Strategy, AI Platforms, AI Roadmaps, AI Governance, AI Risk, or Data Strategy: answer 2 (or 0 if platform/infrastructure specific). NEVER claim 10, 15, or 25 for AI/GenAI!\n"
        f"   - If a domain or tool is absent from the resume (e.g. Snowflake, Databricks, VLSI, SAP, Salesforce), the answer MUST BE 0 or 'No'.\n"
        f"3. BEHAVIORAL & LEADERSHIP: For executive accountability, stakeholder management, operational leadership, choose 'Yes'.\n"
        f"4. SALARY / CTC: Current: 40 or 4000000. Expected: 75 or 7500000.\n"
        f"5. RELOCATION / ONSITE: Always choose 'Yes'.\n"
        f"6. MISSING DETAILS: If the resume does not state what is asked (e.g. which area of a city you live in), answer briefly from what the resume does say (your current city, open to relocate). NEVER reply 'I don't have this information' or similar.\n"
        f"Keep all answers strictly concise."
    )
    
    try:
        ans_tuple = suite_nvidia_chat(prompt, system_prompt=system_prompt)
        raw_ans = ans_tuple[0] if isinstance(ans_tuple, tuple) else ans_tuple
        if raw_ans:
            ans = sanitize_ai_answer(
                raw_ans, 
                question=question, 
                q_type=q_type, 
                options=options, 
                is_num_req=is_num_req, 
                is_exp_q=is_exp_q,
                is_descriptive=is_descriptive
            )
            
            # Save clean answer to FAQ DB (shared across all platforms; source is audit-only)
            if is_choice and options:
                valid_opts_lower = [o.strip().lower() for o in options if o.strip().lower() not in ["select an option", "please select", "choose an option"]]
                if ans.strip().lower() in valid_opts_lower:
                    save_faq_answer(question, ans, q_type, options, source=source)
            elif is_num_req or is_exp_q:
                if re.match(r"^\d+\.?\d*$", ans.strip()):
                    save_faq_answer(question, ans, q_type, options, source=source)
            elif ans:
                save_faq_answer(question, ans, q_type, options, source=source)
            return ans
    except Exception as e:
        pass
    
    # Absolute Fallback if everything fails
    if (q_type in ["choice", "radio/checkbox"] or inline_choice) and options:
        for opt in options:
            if opt.lower().strip() in ["yes", "y"]: return opt
        return options[0]
    return "0" if ((is_num_req or is_exp_q) and not is_descriptive) else ""

























def send_report_email(platform, jobs_processed, applied_count):
    # Kept as a no-op: Easy Apply progress goes to ntfy only (no Gmail/Brevo report).
    return
