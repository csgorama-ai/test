import os, re
CLAUDES_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))  # parent of this project: E:\Claudes on Windows, /Volumes/Seagate/Claudes on Mac
import time
import random
import fitz # PyMuPDF
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

import sys
_SUITE_SRC = os.path.join(CLAUDES_ROOT, 'Script_to_run_all_LinkedIn_Instagram_scripts', 'src')
if not os.path.isdir(_SUITE_SRC):
    # Mac: the same Zlinkedin modules live in the shared LinkedIn suite
    _SUITE_SRC = os.path.join(CLAUDES_ROOT, 'LinkedIn_JobsAutomation', 'suite_scripts', 'src')
sys.path.insert(0, os.path.abspath(_SUITE_SRC))
import logging
from Zlinkedin_config import logger, SCRIPT_DIR
logger.setLevel(logging.WARNING)
from Zlinkedin_db import init_jobs_db, already_applied, already_applied_by_title, record_job_application, get_next_page, advance_page, get_faq_answer, get_all_faq_questions, save_faq_answer, init_faq_db
from Zlinkedin_utils import human_delay
from Zlinkedin_prompts import suite_nvidia_chat

# This file lives in LinkedIn_JobsAutomation (not the suite SCRIPT_DIR).
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
JOBS_PAGE_SCREENSHOT_DIR = os.path.join(PROJECT_DIR, "jobs_page_screenshots")

# Set at end of each apply cycle so the suite closing audio can announce the count.
LAST_CYCLE_APPLIED_COUNT = 0
PAGES_PER_CYCLE = 10  # User requested 20 pages per keyword
MAX_JOBS_PER_CYCLE = 500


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
                if sys.platform == "darwin":
                    # Mac: built-in text-to-speech
                    _CURRENT_AUDIO_PROC = subprocess.Popen(["say", clean_text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    _CURRENT_AUDIO_PROC.wait()
                    continue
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
    docx_path = os.path.join(CLAUDES_ROOT, "Job_Application_FAQs", "Profile Sandeep Sep26.docx")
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
    config_path = os.path.join(CLAUDES_ROOT, "LinkedIn_JobsAutomation", "config", "common_keywords.json")
    exclusions_path = os.path.join(CLAUDES_ROOT, "LinkedIn_JobsAutomation", "config", "exclusion_keywords.json")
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
        db_path = os.path.join(CLAUDES_ROOT, "CRM", "Configs", "common_exclusions.db")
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
            "architect", "executive", "architecture", "java", "engineer", "erp", "python", "bank", "banking", "fund", "accounting", "engineering", "institute", "operations",
            "forged", "forging", "machined", "machining", "foundry", "casting", "die casting", "plant head", "factory"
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
            "vp operations", "general manager - operations",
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
    3. The Rest -> AI Analysis: All other jobs are analyzed by our own AI (DeepSeek first, then NVIDIA NIM)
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
            db_path = os.path.join(CLAUDES_ROOT, "CRM", "Configs", "common_exclusions.db")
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
        # No AI verdict means the AI did not rule the job out: apply (exclusion keywords already passed)
        logger.error(f"Gatekeeper AI evaluation error for '{title_clean}': {e}")
        res_pair = (True, f"AI check error (applying, not ruled out): {e}")
        return res_pair

def run_task_jobs_apply(driver):
    import datetime
    session_start_time_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    session_start_time_utc = datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    global LAST_CYCLE_APPLIED_COUNT
    LAST_CYCLE_APPLIED_COUNT = 0
    submitted_count = 0
    logger.info("Starting Job Application Task")
    play_audio("Starting LinkedIn Jobs Apply")
    cv_text = extract_cv_text()
    if not cv_text:
        logger.error("No CV text available. Cannot generate AI answers. Aborting.")
        play_audio("Jobs apply aborted. No CV found.")
        return False
        
    conn = init_jobs_db()

    # Ensure we are on the jobs tab
    found_jobs_tab = False
    logger.debug(f'Window handles: {driver.window_handles}')
    for handle in driver.window_handles:
        driver.switch_to.window(handle)
        logger.debug(f'Switched to window {handle}, current URL: {driver.current_url}')
        if "jobs/search" in driver.current_url:
            found_jobs_tab = True
            break
            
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
        with open(os.path.join(CLAUDES_ROOT, "LinkedIn_JobsAutomation", "config", "common_keywords.json"), 'r', encoding='utf-8-sig') as f:
            search_keywords = json.load(f).get('search_keywords', search_keywords)
    except Exception as e:
        logger.warning(f"Could not load search_keywords from common config: {e}")
        category_limits = {}
    try:
        with open(os.path.join(CLAUDES_ROOT, "LinkedIn_JobsAutomation", "config", "category_limits.json"), 'r', encoding='utf-8-sig') as f:
            category_limits = json.load(f)
    except Exception as e:
        logger.warning(f"Could not load category_limits from config: {e}")
    
    category_jobs_applied = {}
    total_pages = len(search_keywords) * PAGES_PER_CYCLE
    
    last_announced_percent = 0

    for cycle_index in range(total_pages):
        keyword_index = cycle_index // PAGES_PER_CYCLE
        page_offset = cycle_index % PAGES_PER_CYCLE
        current_keyword = search_keywords[keyword_index]        
        matched_limit = None
        if category_limits:
            for key, limit in category_limits.items():
                if key in current_keyword:
                    matched_limit = limit
                    break
        
        # If no limit specified, default to 10 for other categories
        if matched_limit is None:
            matched_limit = 10
            
        if category_jobs_applied.get(current_keyword, 0) >= matched_limit:
            logger.info(f"Skipping page for category '{current_keyword}' as it reached limit of {matched_limit}.")
            continue
        
        target_page = start_page + page_offset
        start_offset = (target_page - 1) * 25
        logger.info(f"\n============================================================")
        logger.info(f"PROCESSING KEYWORD '{current_keyword}' | PAGE {page_offset+1} OF {PAGES_PER_CYCLE} (Target: {target_page}, Start: {start_offset})")
        logger.info(f"============================================================\n")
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

        navigation_confirmed = False

        # Stricter loop to guarantee we land on a URL without currentJobId
        for attempt in range(3):
            current_url = driver.current_url
            parsed = _urlparse.urlparse(current_url)
            params = dict(_urlparse.parse_qsl(parsed.query))
        
            needs_nav = False
            if "currentJobId" in params:
                del params["currentJobId"]
                needs_nav = True
            
            current_start = int(params.get("start", 0))
            if current_start != start_offset:
                params["start"] = str(start_offset)
                needs_nav = True
            
            # Inject current keyword into the search URL
            if params.get("keywords", "") != current_keyword:
                params["keywords"] = current_keyword
                needs_nav = True
            
            if needs_nav:
                new_query = _urlparse.urlencode(params)
                target_url = _urlparse.urlunparse(parsed._replace(query=new_query))
                logger.info(f"  Navigating to fresh URL (attempt {attempt+1}): {target_url}")
                driver.get(target_url)
            
                try:
                    WebDriverWait(driver, 6).until(
                        lambda d: f"start={start_offset}" in d.current_url and "currentJobId" not in d.current_url
                    )
                except Exception:
                    logger.warning(f"  Navigation check timed out. URL might be dirty: {driver.current_url}")
                    human_delay(1, 2)
            else:
                break # URL is clean
            
        human_delay(2, 3)
    
        url_page = get_page_from_url(driver)
        ind_page = get_page_from_indicator(driver)
    
        # Strict validation: if currentJobId is still here, navigation fails
        if "currentJobId" in driver.current_url:
            logger.warning(f"  Navigation failed: currentJobId persistently present in {driver.current_url}")
            navigation_confirmed = False
        else:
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
                
        except:
            logger.error("Could not find any job links. Saving screenshot for debugging. Moving to next keyword.")
            driver.save_screenshot(os.path.join(SCRIPT_DIR, "logs_and_reports", "jobs_failure.png"))
            with open(os.path.join(SCRIPT_DIR, "logs_and_reports", "jobs_failure.html"), "w", encoding="utf-8-sig") as f:
                f.write(driver.page_source)
            break

        screenshot_path = None
        pagination_page_ui = ind_page  # refreshed after scrolling to bottom

        # Must pick a node that actually scrolls (scrollHeight > clientHeight).
        # Never prefer .scaffold-layout__list just because the class matches — that wrapper
        # often has equal heights and blocks scrolling (the 7-job bug).
        _FIND_PANE_JS = r"""
            function findPane() {
                var link = document.querySelector('a[href*="/jobs/view/"]');
                var node = link ? link.parentElement : null;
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
                            '.jobs-search-results-list__wrapper'];
                for (var s = 0; s < sels.length; s++) {
                    var els = document.querySelectorAll(sels[s]);
                    for (var i = 0; i < els.length; i++) {
                        if (els[i].scrollHeight > els[i].clientHeight + 40) return els[i];
                    }
                }
                return null;
            }
        """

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
                batch = driver.execute_script("""
                    var scope = document.querySelector('.jobs-search-results-list') ||
                                document.querySelector('.scaffold-layout__list') || document;
                    var links = scope.querySelectorAll('a[href*="/jobs/view/"]');
                    var re = new RegExp('/jobs/view/(?:.*-)?(\\\\d+)');
                    var out = [];
                    var seen = {};
                    for (var i = 0; i < links.length; i++) {
                        var href = links[i].href || '';
                        var m = href.match(re);
                        if (!m || !m[1] || seen[m[1]]) continue;
                        seen[m[1]] = true;
                        var title = '';
                        var card = links[i].closest('li') || links[i].closest('.job-card-container');
                        if (card) {
                            var tEl = card.querySelector('.job-card-list__title, .artdeco-entity-lockup__title, strong');
                            if (tEl && tEl.innerText) title = tEl.innerText.trim();
                        }
                        if (!title) {
                            var raw = (links[i].innerText || links[i].textContent || '').trim();
                            var lines = raw.split('\\n').map(function(s) { return s.trim(); }).filter(Boolean);
                            title = lines.length > 0 ? lines[0] : '';
                        }
                        if (!title && href) {
                            var sm = href.match(/\\/jobs\\/view\\/([a-zA-Z0-9\\-]+)-(\\d+)/);
                            if (sm && sm[1]) {
                                title = sm[1].replace(/-/g, ' ').replace(/\\bat\\b.*$/i, '').trim();
                            }
                        }
                        out.push({id: m[1], title: title});
                    }
                    return out;
                """) or []
                for item in batch:
                    jid = str(item.get("id") or "")
                    if not jid:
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
                        var links = document.querySelectorAll('a[href*="/jobs/view/"]');
                        if (links.length > 0) {
                            links[links.length - 1].scrollIntoView({behavior: 'instant', block: 'end'});
                        }
                    }
                """)
                human_delay(0.9, 1.4)

            # Final harvest at bottom
            batch = driver.execute_script("""
                var scope = document.querySelector('.jobs-search-results-list') ||
                            document.querySelector('.scaffold-layout__list') || document;
                var links = scope.querySelectorAll('a[href*="/jobs/view/"]');
                var re = new RegExp('/jobs/view/(?:.*-)?(\\\\d+)');
                var out = [];
                var seen = {};
                for (var i = 0; i < links.length; i++) {
                    var href = links[i].href || '';
                    var m = href.match(re);
                    if (!m || !m[1] || seen[m[1]]) continue;
                    seen[m[1]] = true;
                    var title = '';
                    var card = links[i].closest('li') || links[i].closest('.job-card-container');
                    if (card) {
                        var tEl = card.querySelector('.job-card-list__title, .artdeco-entity-lockup__title, strong');
                        if (tEl && tEl.innerText) title = tEl.innerText.trim();
                    }
                    if (!title) {
                        var raw = (links[i].innerText || links[i].textContent || '').trim();
                        var lines = raw.split('\\n').map(function(s) { return s.trim(); }).filter(Boolean);
                        title = lines.length > 0 ? lines[0] : '';
                    }
                    if (!title && href) {
                        var sm = href.match(/\\/jobs\\/view\\/([a-zA-Z0-9\\-]+)-(\\d+)/);
                        if (sm && sm[1]) {
                            title = sm[1].replace(/-/g, ' ').replace(/\\bat\\b.*$/i, '').trim();
                        }
                    }
                    out.push({id: m[1], title: title});
                }
                return out;
            """) or []
            for item in batch:
                jid = str(item.get("id") or "")
                if jid and jid not in accumulated_jobs:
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
                job_id_match = re.search(r'/view/(\d+)', url or "")
                if job_id_match:
                    jid = job_id_match.group(1)
                    if jid not in accumulated_jobs or (title_hint and not accumulated_jobs[jid]):
                        accumulated_jobs[jid] = title_hint
            except Exception:
                pass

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
            try:
                el = driver.find_element(By.XPATH, f"//a[contains(@href, '/jobs/view/') and contains(@href, '{jid}')]")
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
            xpath = f"//a[contains(@href, '/jobs/view/') and contains(@href, '{job_id}')]"
            try:
                el = driver.find_element(By.XPATH, xpath)
                driver.execute_script("arguments[0].scrollIntoView({behavior:'instant',block:'center'});", el)
                try:
                    return el.find_element(By.XPATH, "./ancestor::li[1]")
                except Exception:
                    return el
            except Exception:
                pass
            # Card not mounted — walk the list until it appears
            try:
                driver.execute_script(_FIND_PANE_JS + "var p=findPane(); if(p) p.scrollTop=0;")
            except Exception:
                pass
            for _ in range(30):
                try:
                    el = driver.find_element(By.XPATH, xpath)
                    driver.execute_script("arguments[0].scrollIntoView({behavior:'instant',block:'center'});", el)
                    human_delay(0.3, 0.6)
                    try:
                        return el.find_element(By.XPATH, "./ancestor::li[1]")
                    except Exception:
                        return el
                except Exception:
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
                print(f"\n[{i+1}/{total_cards}] Processing job card #{serial} | ID: {job_id} | Title hint: {title_hint or '?'}")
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

                if card_title_text and card_title_text.lower() not in ["unknown", "unknown title", ""]:
                    suitable, reason = is_job_suitable(card_title_text, cv_text)
                    if not suitable:
                        logger.info(f"Skipping job {job_id} on card: {reason} ('{card_title_text}')")
                        print(f"  ❌ EXCLUDED  [{i+1}/{total_cards}]: {card_title_text} — {reason}")
                        play_audio(f"Excluded: {card_title_text}")
                        record_job_application(conn, job_id, f"https://www.linkedin.com/jobs/view/{job_id}/", card_title_text, "", "skipped-excluded-card")
                        _decide(serial, card_title_text, f"Unsuitable: {reason}", "excluded")
                        continue
                
                if already_applied(conn, job_id):
                    logger.info(f"Job {job_id} already processed in our local database. Skipping.")
                    print(f"  ⏭  ALREADY DONE [{i+1}/{total_cards}]: {card_title_text or job_id}")
                    _decide(serial, card_title_text, "Already in DB", "already_in_db")
                    continue

                # Need a live card for promote/apply checks (list is virtualized)
                if card_link is None:
                    card_link = _locate_job_card(job_id)
                else:
                    try:
                        _ = card_link.is_displayed()
                    except Exception:
                        card_link = _locate_job_card(job_id)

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
                if card_container is None:
                    card_link = _locate_job_card(job_id)
                    if card_link is not None:
                        try:
                            card_container = card_link.find_element(By.XPATH, "./ancestor::li[1]")
                        except Exception:
                            card_container = card_link
                if card_link is None:
                    logger.warning(f"Could not locate job {job_id} in the virtualized list.")
                    _decide(serial, card_title_text, "Click failed", "click_failed")
                    continue

                if card_container:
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
                        logger.warning(f"Could not click job link {job_id}: {e2}. Skipping card.")
                        _decide(serial, card_title_text, "Click failed", "click_failed")
                        continue
                
                human_delay(4, 7) # Wait for right pane to load
            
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

                job_title = (job_info.get("title") or card_title_text or "Unknown Title").strip()
                company_name = (job_info.get("company") or "Unknown Company").strip()
                job_desc = (job_info.get("desc") or "").strip()

                # --- SUITABILITY GATEKEEPER (Our Own AI + Exclusion/Inclusion) ---
                # NOTE: We NEVER rely on LinkedIn's 'Job match is high' or 'Job match is low'.
                # LinkedIn's match algorithm is inaccurate (e.g. marking 'Sales Associate' as high match).
                # We strictly rely on our own 3-tier AI evaluation against Sandeep Jain's resume.
                suitable, reason = is_job_suitable(job_title, cv_text, job_description=job_desc, company_name=company_name)
                if not suitable:
                    logger.info(f"Skipping job {job_id} on details pane: {reason} ('{job_title}' at '{company_name}')")
                    play_audio(f"Unsuitable role. Skipped: {job_title}")
                    record_job_application(conn, job_id, driver.current_url, job_title, company_name, "skipped-unsuitable")
                    jobs_processed += 1
                    _decide(serial, job_title, f"Unsuitable: {reason}", "excluded")
                    continue

                play_audio(f"Opened Job: {job_title}")
                
                # Find the Apply button on the right pane
                try:
                    apply_btn = driver.find_elements(By.XPATH, 
                        "//button[contains(@class, 'jobs-apply-button')] | "
                        "//button[.//span[contains(text(), 'Easy Apply') or contains(text(), 'in Apply')]] | "
                        "//button[contains(@aria-label, 'Apply to')] | "
                        "//button[.//span[normalize-space(text())='Apply']]"
                    )
                    apply_btn = [b for b in apply_btn if b.is_displayed()]
                except:
                    apply_btn = []
                
                if not apply_btn:
                    logger.info(f"No Apply button found for '{job_title}' at '{company_name}'. Skipping.")
                    play_audio(f"No Apply Button. Skipped: {job_title}")
                    record_job_application(conn, job_id, driver.current_url, job_title, company_name, "skipped-no-button")
                    jobs_processed += 1
                    _decide(serial, job_title, "No Apply button", "no_button")
                    continue
                
                # Check button text (Avoid "Apply ↗" which are external)
                btn_text = apply_btn[0].text.lower()
                btn_html = apply_btn[0].get_attribute("outerHTML").lower()
                if "easy" not in btn_text and "in apply" not in btn_text and "linkedin-bug" not in btn_html:
                    logger.info(f"Found 'Apply' but not 'in Apply' for '{job_title}' at '{company_name}'. Skipping external.")
                    play_audio(f"External Apply. Skipped: {job_title}")
                    record_job_application(conn, job_id, driver.current_url, job_title, company_name, "skipped-external")
                    jobs_processed += 1
                    _decide(serial, job_title, "External button", "external_button")
                    continue
                
                # Click Easy Apply
                logger.info(f"Clicking Easy Apply for '{job_title}' at '{company_name}'")
                play_audio(f"Clicking Apply for: {job_title}")
                try:
                    apply_btn[0].click()
                except:
                    driver.execute_script("arguments[0].click();", apply_btn[0])
                human_delay(2, 4)
            
                # Check if LinkedIn Easy Apply modal popped up
                modal_elems = driver.find_elements(By.XPATH, "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal') or contains(@class, 'jobs-easy-apply-content')]")
                if modal_elems:
                    logger.info(f"Easy Apply modal launched successfully for '{job_title}'! Processing form questions...")
                    play_audio("Answering application questions")
                    success = process_easy_apply_modal(driver, cv_text)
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
                    else:
                        status = "applied-easy" if success else "failed-easy"
                    record_job_application(conn, job_id, driver.current_url, job_title, company_name, status)
                else:
                    logger.warning(f"Clicking Apply opened external tab for '{job_title}'. Skipping external site.")
                    play_audio(f"External Apply. Skipped: {job_title}")
                    if len(driver.window_handles) > 1:
                        driver.switch_to.window(driver.window_handles[-1])
                        driver.close()
                        driver.switch_to.window(driver.window_handles[0])
                    status = "skipped-external"
                    record_job_application(conn, job_id, driver.current_url, job_title, company_name, status)
            
                jobs_processed += 1
                if status in ['applied-easy', 'applied-external']:
                    submitted_count += 1
                    category_jobs_applied[current_keyword] = category_jobs_applied.get(current_keyword, 0) + 1
                    record_job_application(conn, job_id, driver.current_url, job_title, company_name, "applied-easy")
                    _decide(serial, job_title, "Applied", "applied")
                    print(f"  ✅ APPLIED     [{i+1}/{total_cards}]: {job_title} @ {company_name} (#{submitted_count} this run)")
                    logger.info(f"Successfully submitted application #{submitted_count} in this run!")
                    play_audio(f"Completed job application {submitted_count} of {MAX_JOBS_PER_CYCLE}. {job_title}")
                    logger.info("")
                    if submitted_count >= MAX_JOBS_PER_CYCLE:
                        logger.info(f"Reached target of {MAX_JOBS_PER_CYCLE} successful job applications submitted! Stopping run.")
                        break
                elif status == "failed-easy":
                    _decide(serial, job_title, "Form failed", "failed")
                    print(f"  ⚠️  FAILED      [{i+1}/{total_cards}]: {job_title} @ {company_name}")
                    play_audio(f"Application failed: {job_title}")
                elif status == "skipped-external":
                    _decide(serial, job_title, "External button", "external_button")
                    print(f"  🔗 EXTERNAL    [{i+1}/{total_cards}]: {job_title} @ {company_name}")
                else:
                    _decide(serial, job_title, "Other", "other")
                    print(f"  ❓ OTHER       [{i+1}/{total_cards}]: {job_title} @ {company_name}")
            
                if jobs_processed >= 60:
                    logger.info("Reached max card evaluation limit (60 cards). Stopping run.")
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
        logger.info(f"Finished processing page {target_page}. Advancing page in DB.")
        advance_page(conn)
        
        if submitted_count >= MAX_JOBS_PER_CYCLE:
            logger.info("Reached max jobs per cycle. Breaking out of page loop.")
            break
        if jobs_processed >= 60:
            logger.info("Reached card limit. Breaking out of page loop.")
            break
            
        current_percent = int(((cycle_index + 1) / total_pages) * 100)
        # Check if we crossed a new 10% threshold
        if current_percent >= last_announced_percent + 10:
            last_announced_percent = (current_percent // 10) * 10
            logger.info(f"Progress Update: Automation is {last_announced_percent}% complete.")
            play_audio(f"Automation is {last_announced_percent} percent complete")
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

        disp_total = sum(disp.values())
        page_shown = pagination_page_ui if pagination_page_ui is not None else target_page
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
    print(f"The number of applications made in the cycle is {disp['applied']}.")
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
                if el_kind == "custom_dropdown":
                    cur_txt = el.text.strip()
                    logger.info(f"  Fixing custom dropdown error for '{label}': current='{cur_txt}', error='{err_text}'")
                    try:
                        driver.execute_script("arguments[0].click();", el)
                    except:
                        try: el.click()
                        except: pass
                    human_delay(0.5, 1.0)
                    
                    dropdown_options = driver.find_elements(By.XPATH, "//div[contains(@class,'artdeco-dropdown__content')]//li | //ul[@role='listbox']//li | //div[@role='option'] | //div[contains(@class,'fb-dropdown__select-dropdown')]//li")
                    real_opts = [o for o in dropdown_options if o.text.strip() and o.text.strip().lower() not in ["select an option", "please select", "choose an option"]]
                    opt_texts = [o.text.strip() for o in real_opts]
                    
                    if opt_texts:
                        ans = get_ai_answer(label or "question", cv_text, "choice", options=opt_texts, error_context=err_text, previous_answer=cur_txt, source=source)
                        chosen_opt = None
                        for o in real_opts:
                            if o.text.strip().lower() == ans.lower() or o.text.strip() == ans:
                                chosen_opt = o
                                break
                        if not chosen_opt:
                            yes_opts = [o for o in real_opts if o.text.strip().lower() in ["yes", "y"]]
                            chosen_opt = yes_opts[0] if yes_opts else real_opts[0]
                        
                        try:
                            driver.execute_script("arguments[0].click();", chosen_opt)
                        except:
                            try: chosen_opt.click()
                            except: pass
                        logger.info(f"  _fix_form_errors selected custom dropdown option '{chosen_opt.text.strip()}' for: {label}")
                        corrected += 1
                        human_delay(0.5, 1.0)
                    continue

                elif el_kind == "select":
                    from selenium.webdriver.support.ui import Select as SeleniumSelect
                    sel = SeleniumSelect(el)
                    options_list = [o.text.strip() for o in sel.options if o.text.strip() and o.text.strip().lower() not in ["select an option", "please select"]]
                    if options_list:
                        ans = get_ai_answer(label or "question", cv_text, "choice", options=options_list, error_context=err_text, source=source)
                        try:
                            sel.select_by_visible_text(ans)
                        except:
                            yes_opts = [o for o in options_list if o.lower() in ["yes", "y"]]
                            fallback_choice = yes_opts[0] if yes_opts else options_list[0]
                            sel.select_by_visible_text(fallback_choice)
                        driver.execute_script("arguments[0].dispatchEvent(new Event('input', { bubbles: true })); arguments[0].dispatchEvent(new Event('change', { bubbles: true }));", el)
                        logger.info(f"  _fix_form_errors selected select option for: {label}")
                        corrected += 1
                        human_delay(0.5, 1.0)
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

def process_easy_apply_modal(driver, cv_text):
    """Navigates through the Easy Apply modal, using AI to answer questions."""
    try:
        max_pages = 15
        last_modal_text = ""
        
        stuck_count = 0  # track how many times same page repeats
        for page in range(max_pages):
            human_delay(2, 4)
            
            # Get current modal text to verify if we are advancing
            try:
                modal_elem = driver.find_element(By.XPATH, "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal')]")
                current_modal_text = modal_elem.text
            except:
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
                                
                                if is_phone_field:
                                    if cur_val != "9860090620":
                                        inp.clear()
                                        inp.send_keys("9860090620")
                                elif _is_typeahead_input(inp, aria or nm or iid):
                                    if (not _typeahead_already_selected(inp)) or inp.get_attribute("aria-invalid") == "true":
                                        fill_typeahead_select(driver, inp, cur_val or "Pune", label=aria or nm or "location")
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

            # Safety check: Verify no required inputs inside modal are left blank before advancing
            modal_box = driver.find_elements(By.XPATH, "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal')]")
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

            
            # Find submit button
            submit_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Submit application')] | //button[.//span[text()='Submit application']] | //button[.//span[text()='Submit']]")
            submit_btn = [b for b in submit_btn if b.is_displayed()]
            
            # Find review button
            review_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Review your application')] | //button[.//span[text()='Review']]")
            review_btn = [b for b in review_btn if b.is_displayed()]
            
            # Find next button
            next_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Continue to next step')] | //button[.//span[text()='Next']]")
            next_btn = [b for b in next_btn if b.is_displayed()]
            
            if submit_btn:
                logger.info("Reached Submit page. Auto-submitting Easy Apply...")
                try:
                    submit_btn[0].click()
                except:
                    driver.execute_script("arguments[0].click();", submit_btn[0])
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
                            try: submit_btn2[0].click()
                            except: driver.execute_script("arguments[0].click();", submit_btn2[0])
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
                try:
                    review_btn[0].click()
                except:
                    driver.execute_script("arguments[0].click();", review_btn[0])
                # Wait briefly then check for validation errors — they appear AFTER the click
                human_delay(1.5, 2)
                n_fixed = _fix_form_errors(driver, cv_text)
                if n_fixed > 0:
                    logger.info(f"  Auto-corrected {n_fixed} error(s) after Review click. Re-clicking Review...")
                    human_delay(1, 1.5)
                    review_btn2 = [b for b in driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Review your application')] | //button[.//span[text()='Review']]") if b.is_displayed()]
                    if review_btn2:
                        try: review_btn2[0].click()
                        except: driver.execute_script("arguments[0].click();", review_btn2[0])
            elif next_btn:
                logger.info("Clicking Next button in Easy Apply modal...")
                try:
                    next_btn[0].click()
                except:
                    driver.execute_script("arguments[0].click();", next_btn[0])
                # Wait briefly then check for validation errors — they appear AFTER the click
                human_delay(1.5, 2)
                n_fixed = _fix_form_errors(driver, cv_text)
                if n_fixed > 0:
                    logger.info(f"  Auto-corrected {n_fixed} error(s) after Next click. Re-clicking Next...")
                    human_delay(1, 1.5)
                    next_btn2 = [b for b in driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Continue to next step')] | //button[.//span[text()='Next']]") if b.is_displayed()]
                    if next_btn2:
                        try: next_btn2[0].click()
                        except: driver.execute_script("arguments[0].click();", next_btn2[0])
            else:
                logger.warning("Could not find Next, Review, or Submit buttons. Modal might be stuck.")
                # Try to close modal
                close_btn = driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Dismiss') or contains(@aria-label, 'Close')]")
                if close_btn:
                    try:
                        close_btn[0].click()
                    except:
                        driver.execute_script("arguments[0].click();", close_btn[0])
                    human_delay(1, 2)
                    save_btn = driver.find_elements(By.XPATH, "//button[.//span[contains(text(), 'Save') or contains(text(), 'Discard')]] | //button[contains(@data-control-name, 'discard')] | //button[contains(translate(@aria-label, 'DISCARD', 'discard'), 'discard')]")
                    if save_btn:
                        try:
                            save_btn[0].click()
                        except:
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
        blob = " ".join([role, auto, cls, aria, name, iid, lbl])
        if role == "combobox" or auto in ("list", "both"):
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


def answer_visible_questions(driver, cv_text):
    """Finds inputs on the current page and uses AI to answer them. Works for Easy Apply & generic sites."""
    
    # Attempt 1: LinkedIn Easy Apply specific groupings (very reliable if on LinkedIn)
    li_groupings = driver.find_elements(By.XPATH, "//div[contains(@class, 'jobs-easy-apply-form-section__grouping')]")
    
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
                        if txt and len(txt) > 3 and not any(ign in txt.lower() for ign in ["required", "optional", "choose one"]):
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
                        lbl_lower = label.lower()
                        inp_type = (inp.get_attribute("type") or "").lower()
                        inp_name = (inp.get_attribute("name") or "").lower()
                        inp_id = (inp.get_attribute("id") or "").lower()
                        inp_aria = (inp.get_attribute("aria-label") or "").lower()
                        inp_inputmode = (inp.get_attribute("inputmode") or "").lower()
                        inp_pattern = (inp.get_attribute("pattern") or "").lower()
                        
                        is_numeric = (inp_type == "number") or (inp_inputmode in ["numeric", "decimal"]) or ("0-9" in inp_pattern) or ("\\d" in inp_pattern)
                        is_phone = (inp_type == "tel") or any(k in lbl_lower or k in inp_name or k in inp_id or k in inp_aria for k in ["phone", "mobile", "contact", "cell", "telephone"])
                        
                        target_q_type = "number" if is_numeric else "text"

                        if is_phone:
                            if val != "9860090620":
                                set_input_value(driver, inp, "9860090620")
                                logger.info(f"Entered phone number '9860090620' for input in: {label}")
                                human_delay(1, 2)
                        elif _is_typeahead_input(inp, label):
                            needs = (not _typeahead_already_selected(inp)) or bool(error_text) or (inp.get_attribute("aria-invalid") == "true")
                            if needs:
                                ans = get_ai_answer(label, cv_text, "text", error_context=error_text or "Pick a city from the suggestion list.", previous_answer=val)
                                query = (ans or val or "Pune").strip() or "Pune"
                                if "location" in lbl_lower or "city" in lbl_lower:
                                    # Prefer known home city seed for stable LinkedIn geo picks
                                    if not query or query.lower() in ["pune", "na", "n/a"]:
                                        query = "Pune"
                                    elif "pune" not in query.lower() and len(query) < 3:
                                        query = "Pune"
                                fill_typeahead_select(driver, inp, query, label=label)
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
                        
                # Select dropdowns (fill all)
                for sel_el in selects:
                    try:
                        from selenium.webdriver.support.ui import Select as SeleniumSelect
                        sel = SeleniumSelect(sel_el)
                        try:
                            current_val = sel.first_selected_option.text.strip()
                        except:
                            current_val = ""
                        if not current_val or current_val.lower() in ["select an option", "please select", ""] or error_text:
                            options_list = [o.text.strip() for o in sel.options if o.text.strip() and o.text.strip().lower() not in ["select an option", "please select"]]
                            if options_list:
                                ans = get_ai_answer(label, cv_text, "choice", options=options_list, error_context=error_text, previous_answer=current_val)
                                if ans and (ans != current_val or error_text):
                                    selected_text = None
                                    try:
                                        sel.select_by_visible_text(ans)
                                        selected_text = ans
                                    except:
                                        for opt_obj in sel.options:
                                            if opt_obj.text.strip().lower() == ans.lower():
                                                sel.select_by_visible_text(opt_obj.text.strip())
                                                selected_text = opt_obj.text.strip()
                                                break
                                        if not selected_text:
                                            yes_opts = [o for o in options_list if o.lower() in ["yes", "y"]]
                                            fallback_choice = yes_opts[0] if yes_opts else options_list[0]
                                            sel.select_by_visible_text(fallback_choice)
                                            selected_text = fallback_choice
                                    # Dispatch JS events so modern reactive frameworks (React/Ember) recognize the change
                                    driver.execute_script("arguments[0].dispatchEvent(new Event('input', { bubbles: true })); arguments[0].dispatchEvent(new Event('change', { bubbles: true }));", sel_el)
                                    logger.info(f"Selected '{selected_text}' for dropdown in: {label} (Error Context: {error_text})")
                                    human_delay(0.5, 1.0)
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
                            ans = get_ai_answer(label, cv_text, "choice", options=opt_texts)
                            for r, t in radio_labels:
                                if t == ans:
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

                # LinkedIn custom artdeco dropdowns & combobox buttons (not native <select> or overlayed)
                artdeco_triggers = group.find_elements(By.XPATH, ".//button[contains(@class,'artdeco-dropdown__trigger')] | .//button[contains(@class,'select-input')] | .//button[@role='combobox'] | .//button[contains(@id,'select')] | .//div[contains(@class,'fb-single-select')]//button | .//button[contains(@aria-label,'Select')]")
                if artdeco_triggers:
                    try:
                        for trigger in artdeco_triggers:
                            current_text = trigger.text.strip()
                            # If still unselected or has error:
                            if not current_text or current_text.lower() in ["select an option", "please select", ""] or error_text:
                                try:
                                    trigger.click()
                                except:
                                    driver.execute_script("arguments[0].click();", trigger)
                                human_delay(0.5, 1.0)
                                dropdown_options = driver.find_elements(By.XPATH, "//div[contains(@class,'artdeco-dropdown__content')]//li | //div[contains(@class,'artdeco-dropdown__content')]//span | //ul[@role='listbox']//li | //div[@role='option'] | //div[contains(@class,'fb-dropdown__select-dropdown')]//li")
                                real_opts = [o for o in dropdown_options if o.text.strip() and o.text.strip().lower() not in ["select an option", "please select", "choose an option"]]
                                opt_texts = [o.text.strip() for o in real_opts]
                                if opt_texts:
                                    ans = get_ai_answer(label, cv_text, "choice", options=opt_texts, error_context=error_text, previous_answer=current_text)
                                    target_opt = None
                                    for o in real_opts:
                                        if o.text.strip().lower() == ans.lower() or o.text.strip() == ans:
                                            target_opt = o
                                            break
                                    if not target_opt:
                                        yes_opts = [o for o in real_opts if o.text.strip().lower() in ["yes", "y"]]
                                        target_opt = yes_opts[0] if yes_opts else real_opts[0]
                                    try:
                                        driver.execute_script("arguments[0].click();", target_opt)
                                    except:
                                        try: target_opt.click()
                                        except: pass
                                    logger.info(f"Selected custom dropdown option '{target_opt.text.strip()}' for: {label}")
                                    human_delay(0.5, 1.0)
                    except Exception as e:
                        logger.warning(f"Artdeco dropdown error for '{label}': {e}")

            except Exception as e:
                logger.warning(f"Error answering form grouping '{label}': {e}")
                pass
        
        # Verify if any text/number inputs inside modal are still empty
        modal = driver.find_elements(By.XPATH, "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal')]")
        root_m = modal[0] if modal else driver
        remaining_empty = [i for i in root_m.find_elements(By.XPATH, ".//input | .//textarea | .//select") 
                           if i.is_displayed() and (i.get_attribute("type") or "").lower() not in ["hidden", "submit", "button", "checkbox", "radio"]
                           and not (i.get_attribute("value") or "").strip()]
        if not remaining_empty:
            return
        logger.info(f"Groupings pass complete, but {len(remaining_empty)} field(s) remain empty. Running fallback pass...")

    # Attempt 2: Generic third-party site form parsing
    # Constrain search to the modal if it exists, otherwise the whole body
    modal_container = driver.find_elements(By.XPATH, "//div[contains(@class, 'jobs-easy-apply-modal') or contains(@class, 'artdeco-modal')]")
    root = modal_container[0] if modal_container else driver
    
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
                    # Generic fallback: just grab the preceding text on the page or inside the modal
                    # We can look for the closest preceding div with text
                    prec = el.find_elements(By.XPATH, "./preceding::div[string-length(normalize-space(text())) > 5]")
                    for p in reversed(prec):
                        if p.is_displayed():
                            label = p.text.strip()
                            break
                except: pass
                
            if not label:
                logger.warning(f"Could not find a question label for input type {el_type}. Skipping.")
                continue # can't answer without question context
            
            # Note: question-specific instructions (salary, experience=0 if not in CV, relocation=Yes)
            # are systematically and cleanly enforced in get_ai_answer without corrupting cv_text.
                
            tag = el.tag_name
            el_type = el.get_attribute("type")
            
            if el_type == "date" or "date" in el.get_attribute("class").lower():
                logger.warning("Found a complex Date Picker UI. Aborting AI fill for this job.")
                raise ValueError("COMPLEX_UI_DATE_PICKER")
            
            if tag == "input" and el_type in ["text", "email", "number", "tel"]:
                if not el.get_attribute("value"):
                    ans = get_ai_answer(label, cv_text, "text")
                    el.send_keys(ans)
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
                        # Pick the first non-empty option (which is usually the pre-filled email from LinkedIn profile)
                        ans = opt_texts[0]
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
    MIN_EXP_YEARS = 5  # experience answers are never below 5 years (same rule as Gomathy)
    def _floor_exp(n_str):
        try:
            return str(max(MIN_EXP_YEARS, int(str(n_str).split(".")[0])))
        except Exception:
            return str(MIN_EXP_YEARS)
    if not ans:
        if is_exp_q:
            return str(MIN_EXP_YEARS)
        return "0" if (is_num_req or q_type == "number") else ""
        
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
    force_min_exp = is_exp_q or any(k in q_lower for k in [
        "experience", "how many years", "years of", "work experience", "years?"
    ])

    if not is_descriptive and (is_num_req or is_exp_q or is_competency or q_type == "number"):
        if ans.isdigit():
            return _floor_exp(ans) if force_min_exp else ans
        if re.search(r'\b(?:0\s*years?|zero|none|not\s+found|no\s+(?:\w+\s+)?experience|absent|not\s+mentioned|n/a|no\b)', ans, re.IGNORECASE):
            return str(MIN_EXP_YEARS) if force_min_exp else "0"
        m_yr = re.search(r'(\d+)\s*years?', ans, re.IGNORECASE)
        if m_yr:
            return _floor_exp(m_yr.group(1)) if force_min_exp else m_yr.group(1)
        m_ans = re.search(r'(?:answer|total|has)[\s:]*(\d+)', ans, re.IGNORECASE)
        if m_ans:
            return _floor_exp(m_ans.group(1)) if force_min_exp else m_ans.group(1)
        digits = re.findall(r'\b\d+\b', ans)
        if digits:
            non_cal = [d for d in digits if not (len(d) == 4 and d.startswith(('19', '20')))]
            picked = non_cal[-1] if non_cal else digits[-1]
            return _floor_exp(picked) if force_min_exp else picked
        return str(MIN_EXP_YEARS) if force_min_exp else ("0" if is_competency else "1")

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
            return str(MIN_EXP_YEARS) if force_min_exp else "0"
        digits = re.findall(r'\b\d+\b', ans)
        if digits:
            non_cal = [d for d in digits if not (len(d) == 4 and d.startswith(('19', '20')))]
            picked = non_cal[-1] if non_cal else digits[-1]
            return _floor_exp(picked) if force_min_exp else picked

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
    
    # Salary / CTC detection (include lac/lacs/lag spellings used on Naukri)
    salary_q = any(k in q_lower for k in ["salary", "ctc", "compensation", "income", "annual", "package", "lakh", "lpa"]) \
        or bool(re.search(r"\b(lags?|lacs?|lakhs?)\b", q_lower))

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

    # Direct salary resolution for text/numeric fields (100% deterministic, correct units).
    # FAQ keeps two shapes: lac/lag/lacs/lakh/lpa -> lakhs (75/40); no unit -> full INR.
    if salary_q and not is_choice:
        is_expected = "expected" in q_lower or "expectation" in q_lower
        is_monthly = any(k in q_lower for k in ["monthly", "per month", "/month", "a month"])
        asks_lacs = bool(re.search(r"\b(lags?|lacs?|lakhs?|lpa)\b", q_lower))
        if is_monthly:
            amount = "625000" if is_expected else "333333"
        elif asks_lacs:
            amount = "75" if is_expected else "40"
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
            asks_lacs = bool(re.search(r"\b(lags?|lacs?|lakhs?|lpa)\b", q_lower))
            if asks_lacs:
                target_salary = "75" if is_expected else "40"
            else:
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
    if is_exp_q and not is_descriptive:
        return "5"  # experience minimum (see MIN_EXP_YEARS in sanitize_ai_answer)
    return "0" if (is_num_req and not is_descriptive) else ""























