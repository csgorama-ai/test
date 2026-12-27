# Zlinkedin_config.py
import os
import re
import sys
import time
import random
import logging
import builtins
from datetime import datetime
from pathlib import Path
from typing import Optional
import urllib.parse

try:
    import pygetwindow as gw
    PYGETWINDOW_AVAILABLE = True
except ImportError:
    PYGETWINDOW_AVAILABLE = False

try:
    import cv2
    import numpy as np
    from PIL import ImageGrab
    import pyautogui
    import pyperclip
    VISUAL_POST_AVAILABLE = True
except ImportError:
    VISUAL_POST_AVAILABLE = False

try:
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

# Path to LLM keys / ntfy: prefer vendored shared/, then Claudes root.
_shared = Path(__file__).resolve().parents[3]  # .../shared
_claudes = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _claudes is None:
    _claudes = Path("E:/Claudes")
if _shared.is_dir():
    sys.path.insert(0, str(_shared))
sys.path.insert(0, str(_claudes))

from nvidia_llm import (
    NVIDIA_KEYS_DIR,
    NVIDIA_MODEL,
    discover_nvidia_key_files,
    nvidia_chat,
)

_ai_keys_used = set()
_ai_key_stats = {}   # key_id -> {'success': int, 'fail': int}
_USED_KEYWORDS = set()

SCRIPT_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR      = os.path.join(SCRIPT_DIR, "..", "logs")
os.makedirs(LOG_DIR, exist_ok=True)
SUITE_LOG    = os.path.join(LOG_DIR, f"linkedin_suite_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

_TOTAL_TASKS_TO_RUN = 0
_COMPLETED_TASKS = 0

def log_current_progress(label=""):
    global _COMPLETED_TASKS, _TOTAL_TASKS_TO_RUN
    if _TOTAL_TASKS_TO_RUN > 0:
        percentage = min(100, int((_COMPLETED_TASKS / _TOTAL_TASKS_TO_RUN) * 100))
        label_part = f" [{label}]" if label else ""
        msg = f" 📊  PROGRESS{label_part}: {_COMPLETED_TASKS}/{_TOTAL_TASKS_TO_RUN} subtasks/comments completed ({percentage}% complete) "
        banner = "." * 70
        logger.info("")
        logger.info(banner)
        logger.info(msg.center(70, "─"))
        logger.info(banner)
        logger.info("")

def increment_progress(amount=1):
    global _COMPLETED_TASKS, _TOTAL_TASKS_TO_RUN
    _COMPLETED_TASKS += amount
    log_current_progress()

# Port Firefox must be listening on for Marionette (default 2828)
MARIONETTE_PORT = 2828

DATA_DIR = os.path.join(SCRIPT_DIR, "..", "data")
os.makedirs(DATA_DIR, exist_ok=True)

COMMENTS_DB  = os.path.join(DATA_DIR, "linkedin_ai_comments.db")
CONGRATS_DB  = os.path.join(DATA_DIR, "congratulations.db")
LIKES_DB     = os.path.join(DATA_DIR, "linkedin_likes.db")
POSTS_DB     = os.path.join(DATA_DIR, "linkedin_posts.db")
CONNECTIONS_DB = os.path.join(DATA_DIR, "linkedin_connections.db")
COLLEGES_DB = os.path.join(DATA_DIR, "linkedin_colleges.db")
JOBS_DB = os.path.join(DATA_DIR, "linkedin_jobs.db")
FAQ_DB  = os.path.join(DATA_DIR, "job_faq.db")


# For Instagram/other configs
SMALL_NOT_FREQUENT = os.path.join(SCRIPT_DIR, "..", "data")

# ==================== INSTAGRAM CONFIG ====================
IG_SCRIPT_DIR        = os.path.join(SMALL_NOT_FREQUENT, "Instagram", "Working")
IG_HEART_EMPTY_PNG   = os.path.join(IG_SCRIPT_DIR, "heart_empty.png")
IG_HEART_FILLED_PNG  = os.path.join(IG_SCRIPT_DIR, "heart_filled.png")
IG_MY_USERNAME       = "jain35"
IG_COMMENT_TEXT      = "✨"
IG_PROFILES_PER_RUN  = 10   # max profiles to process per run

IG_TARGET_PROFILES = [
    "https://www.instagram.com/sandhya_moses_/",
    "https://www.instagram.com/drsonalitholia/",
    "https://www.instagram.com/ajaysenjain8/",
    "https://www.instagram.com/serena.moses6/",
    "https://www.instagram.com/charu.bansal311/",
    "https://www.instagram.com/fabricjourneywithakshaytholia/",
    "https://www.instagram.com/saanyajain/",
    "https://www.instagram.com/ysimages_by_yuvraj/",
    "https://www.instagram.com/akshay.tholia/",
    "https://www.instagram.com/sparklebysalika/",
    "https://www.instagram.com/stories/coolarchiek/",
    "https://www.instagram.com/bakingbros.co/",
    "https://www.instagram.com/zedekventures/",
]


PROFILE_NAME = "DvUA0K9i.Profile 2"   # Used only as a DB key label

# -- Shared runtime failure log ------------------------------------------------
# Tasks append dicts here when a search/criteria fails; suite reads it to send
# a failure-detail email after every run.
# Each entry: {'task': str, 'url': str, 'reason': str, 'time': str}
SEARCH_FAILURE_LOG: list = []

# -- Task 1: Comment ----------------------------------------------------------
# Task 1 keyword pools — 30 keywords cycling by day-of-month
_COMMENT_KEYWORDS_GRP1 = [
    "advocate criminal mumbai",
    "advocate family delhi",
    "lawyer corporate bangalore",
    "legal professional compliance hyderabad",
    "corporate lawyer mumbai india",
    "advocate criminal mumbai",
    "advocate civil delhi",
    "litigation lawyer civil chennai",
    "legal updates corporate pune india",
    "advocate practice general kolkata",
    "indian lawyer tax gurgaon india",
    "advocate property ahmedabad",
]
_COMMENT_KEYWORDS_GRP2 = [
    "advocate criminal delhi",
    "lawyer startup bangalore india",
    "corporate lawyer compliance pune",
    "advocate family mumbai",
    "lawyer intellectual property chennai",
    "advocate arbitration delhi india",
    "legal professional contracts hyderabad",
    "lawyer tax mumbai india",
    "advocate real estate bangalore",
    "litigation lawyer commercial delhi",
    "lawyer employment pune",
    "advocate civil ahmedabad",
    "lawyer mergers acquisitions mumbai",
    "advocate criminal kolkata",
    "lawyer banking finance delhi",
    "advocate consumer court chennai",
    "lawyer data privacy bangalore india",
    "advocate environmental law hyderabad",
]
_ALL_COMMENT_KEYWORDS = _COMMENT_KEYWORDS_GRP1 + _COMMENT_KEYWORDS_GRP2  # 30 total
_COMMENT_DATE_FILTERS = ["past-24h", "past-week", "past-month"]


def get_comment_search_url():
    """Build a dynamic LinkedIn content-search URL for Task 1.
    Keyword is chosen randomly each call so different posts appear every run."""
    from Zlinkedin_prompts import _ai_augment_keyword
    kw = random.choice(_ALL_COMMENT_KEYWORDS)
    kw = _ai_augment_keyword(kw, "legal professionals, advocates, law firms, court cases")
    logger.info(f"  🔑 Keyword: {kw}")
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
        "datePosted": '"past-week"',
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"
# -- Task 6: TPO Comment -----------------------------------------------------
# 30 TPO-specific keywords, same day-of-month cycling as Task 1
_TPO_KEYWORDS = [
    "training & placement office tpo university",
    "training & placement office tpo college",
    "training & placement office tpo engineering college",
    "training & placement office tpo campus recruitment",
    "training & placement office tpo placement cell",
    "training & placement office tpo higher education",
    "training & placement office tpo institute of technology",
    "training & placement office tpo career services",
    "training & placement office tpo student placement",
    "training & placement office tpo internship cell",
    "training & placement office tpo campus hiring",
    "training & placement office tpo recruitment cell",
    "training & placement office tpo alumni relations",
    "training & placement office tpo corporate relations",
    "training & placement office tpo employability",
    "training & placement office tpo skill development",
    "training & placement office tpo placement coordinator",
    "training & placement office tpo campus placements india",
    "training & placement office tpo university placements",
    "training & placement office tpo college placements india",
    "training & placement office tpo career guidance",
    "training & placement office tpo job placement cell",
    "training & placement office tpo internship opportunities",
    "training & placement office tpo placement officer",
    "training & placement office tpo dean placements",
    "training & placement office tpo industry interface",
    "training & placement office tpo campus recruitment drive",
    "training & placement office tpo placement statistics",
    "training & placement office tpo student training programs",
    "training & placement office tpo corporate tie ups",
]

_TPO_DATE_FILTERS = ["past-week", "past-month"]   # TPO posts are sparse — skip past-24h

_TPO_PRIORITY_INSTITUTES = [
    "IIT", "IIM", "ISB", "IIIT", "NIT", "AIIMS", "NID", "IISER", "NISER", "NIPER", "SPA"
]

_TPO_CALL_COUNT = 0

def get_tpo_search_url():
    """Build a dynamic LinkedIn content-search URL for Task 6 (TPO keywords).
    First attempt in a task loop tries a premier institute. 
    Retries fall back to general TPO keywords (applicable to any college)."""
    global _TPO_CALL_COUNT
    from Zlinkedin_prompts import _ai_augment_keyword
    
    # First attempt (mod 3 == 0) prioritizes IIT/IIM/etc.
    if _TPO_CALL_COUNT % 3 == 0:
        kw = random.choice(_TPO_PRIORITY_INSTITUTES)
        logger.info(f"  🔑 TPO Priority Institute Keyword: {kw}")
    else:
        kw = random.choice(_TPO_KEYWORDS)
        kw = _ai_augment_keyword(kw, "university placements, campus recruitment, student placements")
        logger.info(f"  🔑 TPO General Keyword: {kw}")
        
    _TPO_CALL_COUNT += 1
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
        "datePosted": '"past-month"',
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"


def get_hni_angel_comment_search_url():
    """Build a dynamic LinkedIn content-search URL for HNI / Angel Investors (Task 38)."""
    keywords = [
        "Angel Investor"
    ]
    kw = random.choice(keywords)
    logger.info(f"  🔑 HNI/Angel Investor Keyword: {kw}")
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
        "datePosted": '"past-week"',
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"


def _get_acronym_from_url(url: str) -> Optional[str]:
    if not url:
        return None
    try:
        import urllib.parse
        parsed = urllib.parse.urlparse(url)
        query_params = urllib.parse.parse_qs(parsed.query)
        kw_list = query_params.get("keywords", [])
        active_kw = kw_list[0] if kw_list else ""
        for ac in _TPO_PRIORITY_INSTITUTES:
            if ac.lower() == active_kw.lower():
                return ac
    except Exception:
        pass
    return None


def validate_post_institute(post_text: str, author: str, acronym: str) -> bool:
    """Ensure the post is genuinely from/related to the academic institute and not a false positive."""
    import re
    
    # Map common acronyms to full names
    full_names = {
        "IIT": "Indian Institute of Technology",
        "IIM": "Indian Institute of Management",
        "NIT": "National Institute of Technology",
        "IIIT": "Indian Institute of Information Technology",
        "AIIMS": "All India Institute of Medical Sciences",
        "ISB": "Indian School of Business",
        "BITS": "Birla Institute of Technology and Science"
    }
    full_name = full_names.get(acronym.upper(), "")
    
    # Local check: acronym/full name must be in author name OR in post text
    author_has_acronym = bool(re.search(rf"\b{acronym}\b", author, re.IGNORECASE)) or (full_name and full_name.lower() in author.lower())
    post_has_acronym = bool(re.search(rf"\b{acronym}\b", post_text, re.IGNORECASE)) or (full_name and full_name.lower() in post_text.lower())
    
    if not (author_has_acronym or post_has_acronym):
        logger.info(f"  🧪 Institute Validation ({acronym}): FAIL — Acronym '{acronym}' not found in author name ('{author}') or post text")
        return False

    # Check placement keywords fallback if author doesn't match acronym
    if not author_has_acronym:
        fallback_keywords = [
            "placement drive", "campus placement", "campus recruitment", "campus hiring",
            "recruitment drive", "hiring drive", "job drive", "placement opportunity",
            "campus opportunity", "graduate hiring", "graduate recruitment", "fresher hiring",
            "fresher recruitment", "internship hiring", "internship drive", "job opening",
            "career opportunity", "campus interview", "on-campus recruitment", "off-campus recruitment",
            "placement season", "recruitment event", "hiring event", "career fair",
            "job fair", "talent acquisition", "mass hiring", "bulk hiring", "walk-in drive",
            "placement cell", "tpo", "placement officer", "placement department", "placement coordinator"
        ]
        post_text_lower = post_text.lower()
        matched_kw = next((kw for kw in fallback_keywords if kw in post_text_lower), None)
        if not matched_kw:
            logger.info(f"  🧪 Institute Validation ({acronym}): FAIL — Post text has acronym but lacks placement keywords")
            return False
        else:
            logger.info(f"  🧪 Institute Validation ({acronym}): Author name doesn't have acronym, but post text has acronym & placement keyword '{matched_kw}' -> Proceeding to AI check")
        
    # AI check via NVIDIA NIM
    prompt = f"""You are a strict validation checker for LinkedIn posts.
We want to verify if the following LinkedIn post is indeed an official, student, faculty, or alumni post from/related to the academic institute '{acronym}' (e.g., Indian Institute of Technology, Indian Institute of Management, Indian School of Business, etc.).

Author: {author}
Post Content:
{post_text[:1500]}

Is this post genuinely from or related to the academic institution '{acronym}'?
(Note: Be careful of false positives where '{acronym}' stands for something else, e.g., 'SPA' meaning Single Page Application, 'NIT' being a person's name or acronym for something else, etc. The post content must have academic, educational, campus, student, research, placement, or institutional context related to '{acronym}').

Reply with exactly one word:
PASS
or
FAIL"""
    try:
        verdict, key_id = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=10, temperature=0.1)
        verdict_clean = verdict.strip().upper()
        if "PASS" in verdict_clean:
            logger.info(f"  🧪 Institute Validation ({acronym}) via AI: PASS")
            return True
        else:
            logger.info(f"  🧪 Institute Validation ({acronym}) via AI: FAIL")
            return False
    except Exception as e:
        logger.warning(f"  ⚠️ Institute AI validation error: {e} — falling back to local heuristic")
        academic_keywords = [
            "campus", "student", "faculty", "placement", "alumni", "research", 
            "institute", "university", "admission", "graduation", "class", 
            "academic", "education", "professor", "director", "dean", "course"
        ]
        post_lower = post_text.lower()
        has_academic = any(kw in post_lower for kw in academic_keywords)
        if has_academic:
            logger.info(f"  🧪 Institute Validation ({acronym}) via heuristic: PASS")
            return True
        else:
            logger.info(f"  🧪 Institute Validation ({acronym}) via heuristic: FAIL")
            return False

# -- Task 8: Fundraising Comment (funding required; SaaS optional) ------------
FUNDRAISING_SEARCH_URL = (
    "https://www.linkedin.com/search/results/content/"
    "?keywords=startup%20funding&origin=SWITCH_SEARCH_VERTICAL"
)
_FUNDRAISING_KEYWORDS = [
    "startup funding",
    "startup fundraising",
    "seed round funding",
    "pre-seed funding",
    "Series A funding",
    "Series B funding",
    "venture capital funding",
    "investment round startup",
    "raised funding startup",
    "angel funding startup",
    "fundraising founder journey",
    "closed funding round",
    "growth capital startup",
    "equity fundraising startup",
    "SaaS fundraising",   # optional niche — still valid when funding is present
]
FUNDING_POST_KEYWORDS = [
    "funding", "fundraise", "fund raise", "fundraising",
    "seed round", "pre-seed", "pre seed", "series a", "series b", "series c",
    "venture capital", "vc funding", "vc round", "vc-backed", "vc backed",
    "investment round", "raised funding", "raised $", "raised usd", "raised €",
    "raised inr", "raised ₹", "capital raise", "closed round", "funding round",
    "angel round", "angel funding", "angel investor", "growth round",
    "secured funding", "announced funding", "raised capital", "term sheet",
    "demo day", "pitch competition",
]
FUNDRAISING_SCROLL_MIN = 2
FUNDRAISING_SCROLL_MAX = 5   # bounded random scroll — never infinite


def is_funding_related_post(post_text: str, author: str = "") -> bool:
    """True if post text or author line mentions funding / fundraising (any startup sector)."""
    combined = f"{post_text} {author}".lower()
    return any(kw in combined for kw in FUNDING_POST_KEYWORDS)


def get_fundraising_search_url():
    """LinkedIn content search for startup funding posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about startup funding rounds, venture capital raises, angel investments, or pitch decks across any sector.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated fundraising keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(_FUNDRAISING_KEYWORDS)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(_FUNDRAISING_KEYWORDS)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"

# -- Task 11: Seed Funding Comment ---------------------------------------------
SEED_FUNDING_SEARCH_URL = (
    "https://www.linkedin.com/search/results/content/"
    "?keywords=seed%20funding&origin=SWITCH_SEARCH_VERTICAL"
)
_SEED_FUNDING_KEYWORDS = [
    "seed funding",
    "seed round",
    "pre-seed round",
    "raised seed capital",
    "seed stage startup",
    "seed investors",
    "closing our seed round",
    "seed investment",
]

def get_seed_funding_search_url():
    """LinkedIn content search for seed funding posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about startup seed funding rounds, pre-seed investments, or early stage capital raises.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated seed funding keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(_SEED_FUNDING_KEYWORDS)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(_SEED_FUNDING_KEYWORDS)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"

# -- Task 14: EdTech Comment ---------------------------------------------------
_EDTECH_COMMENT_KEYWORDS = [
    "EdTech startup",
    "education technology",
    "online learning platform",
    "digital education",
    "elearning startup",
    "personalized learning AI",
    "future of learning",
    "higher education tech",
]
EDTECH_POST_KEYWORDS = [
    "edtech", "education technology", "elearning", "online learning", "digital learning",
    "personalized learning", "learning management system", "lms", "classroom tech",
    "educational tool", "online tutoring", "distance learning", "educational platform",
    "study app", "learning app", "upskilling platform", "student engagement tech",
]

def is_edtech_related_post(post_text: str, author: str = "") -> bool:
    """True if post text or author line mentions EdTech / educational technology."""
    combined = f"{post_text} {author}".lower()
    return any(kw in combined for kw in EDTECH_POST_KEYWORDS)

def get_edtech_comment_search_url():
    """LinkedIn content search for EdTech posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about EdTech startups, online learning, educational technology, or elearning innovations.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated EdTech comment keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(_EDTECH_COMMENT_KEYWORDS)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(_EDTECH_COMMENT_KEYWORDS)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"


# -- Task 15: HR/Recruiting Comment --------------------------------------------
_HR_COMMENT_KEYWORDS = [
    "talent acquisition strategy",
    "candidate experience hiring",
    "workplace culture retention",
    "remote work trends",
    "HR leadership",
    "employee engagement",
    "diversity and inclusion",
    "future of work recruiting",
]
HR_POST_KEYWORDS = [
    "human resources", "talent acquisition", "recruiting", "recruitment", "candidate experience",
    "workplace culture", "remote work", "employee retention", "people ops", "hiring strategy",
    "burnout", "dei", "diversity & inclusion", "employee engagement"
]

def is_hr_related_post(post_text: str, author: str = "") -> bool:
    """True if post text or author line mentions HR, recruiting, or workplace culture."""
    combined = f"{post_text} {author}".lower()
    return any(kw in combined for kw in HR_POST_KEYWORDS)

def get_hr_comment_search_url():
    """LinkedIn content search for HR/Recruiting posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about HR, recruiting, talent acquisition, remote work, or employee retention.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated HR keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(_HR_COMMENT_KEYWORDS)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(_HR_COMMENT_KEYWORDS)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"


# -- Task 16: Product/SaaS Comment ---------------------------------------------
_PRODUCT_COMMENT_KEYWORDS = [
    "product led growth PLG",
    "SaaS growth metrics",
    "product prioritization",
    "user onboarding UX",
    "product roadmap",
    "customer acquisition cost CAC",
    "customer retention rate",
    "product management tips",
]
PRODUCT_POST_KEYWORDS = [
    "product management", "product manager", "product managers", "saas", "b2b saas", "saas growth", "product-led", "product-led growth", "plg", "churn", "churn rate",
    "user onboarding", "onboarding", "product strategy", "customer retention", "saas metrics", "cac", "ltv", "nrr", "mrr", "arr", "subscription",
    "product prioritization", "user experience", "ux design", "product roadmap", "product launch", "product design",
    "product", "b2b", "software", "startup", "retention", "acquisition", "ux", "ui", "experience", "launch", "prioritization", "metrics", "pricing", "revenue", "features", "customer", "user", "growth", "design", "strategy", "manager", "management"
]

def is_product_related_post(post_text: str, author: str = "") -> bool:
    """True if post text or author line mentions SaaS or Product Management."""
    combined = f"{post_text} {author}".lower()
    return any(kw in combined for kw in PRODUCT_POST_KEYWORDS)

def get_product_comment_search_url():
    """LinkedIn content search for SaaS/Product posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about product management, SaaS growth, product-led growth (PLG), or onboarding UX.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated Product keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(_PRODUCT_COMMENT_KEYWORDS)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(_PRODUCT_COMMENT_KEYWORDS)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"


# -- Task 17: AI/Tech Comment --------------------------------------------------
_TECH_AI_COMMENT_KEYWORDS = [
    "LLM production RAG",
    "software engineering architecture",
    "system design scalability",
    "developer productivity CI/CD",
    "generative AI integration",
    "machine learning pipelines",
    "cloud microservices",
    "agentic AI coding",
]
TECH_AI_POST_KEYWORDS = [
    "generative ai", "llm", "rag", "system design", "software architecture", "developer productivity",
    "microservices", "machine learning", "cloud computing", "devops", "agentic ai", "prompt engineering",
    "software engineering", "coding assistant", "tech lead"
]

def is_tech_ai_related_post(post_text: str, author: str = "") -> bool:
    """True if post text or author line mentions AI or Software Engineering."""
    combined = f"{post_text} {author}".lower()
    return any(kw in combined for kw in TECH_AI_POST_KEYWORDS)

def get_tech_ai_comment_search_url():
    """LinkedIn content search for AI/Tech posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about software engineering, system design, generative AI integration, or developer productivity.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated Tech/AI keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(_TECH_AI_COMMENT_KEYWORDS)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(_TECH_AI_COMMENT_KEYWORDS)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"


# -- Task 18: Marketing/Branding Comment ---------------------------------------
_MARKETING_COMMENT_KEYWORDS = [
    "B2B growth marketing",
    "organic content strategy",
    "SEO optimization tips",
    "landing page conversion CRO",
    "brand positioning startup",
    "demand generation marketing",
    "marketing campaign case study",
    "copywriting tips B2B",
]
MARKETING_POST_KEYWORDS = [
    "growth marketing", "b2b marketing", "content strategy", "brand positioning", "conversion rate",
    "cro", "seo strategy", "copywriting", "demand generation", "marketing campaign", "lead gen",
    "marketing strategy", "brand strategy"
]

def is_marketing_related_post(post_text: str, author: str = "") -> bool:
    """True if post text or author line mentions marketing or brand growth."""
    combined = f"{post_text} {author}".lower()
    return any(kw in combined for kw in MARKETING_POST_KEYWORDS)

def get_marketing_comment_search_url():
    """LinkedIn content search for Marketing posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about B2B growth marketing, organic content strategy, conversion optimization, or brand positioning.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated Marketing keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(_MARKETING_COMMENT_KEYWORDS)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(_MARKETING_COMMENT_KEYWORDS)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"


# -- Task 19: Indian Startup Comment -------------------------------------------
_STARTUP_INDIA_COMMENT_KEYWORDS = [
    "Indian startups funding",
    "DPIIT startup India",
    "Bengaluru tech ecosystem",
    "UPI fintech India",
    "D2C brands India growth",
    "venture capital India startups",
    "early stage startup India",
]
STARTUP_INDIA_KEYWORDS = [
    "indian startup", "indian startups", "bengaluru tech", "dpiit", "startup india",
    "fintech india", "make in india", "indian founders", "startup ecosystem in india",
    "mumbai startup", "gurgaon startup", "delhi startup", "funding winter india"
]

def is_startup_india_related_post(post_text: str, author: str = "") -> bool:
    """True if post text or author line mentions Indian startup ecosystem."""
    combined = f"{post_text} {author}".lower()
    return any(kw in combined for kw in STARTUP_INDIA_KEYWORDS)

def get_startup_india_comment_search_url():
    """LinkedIn content search for Indian startup posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about Indian startups, funding ecosystem in India, or Bengaluru tech ecosystem.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated Indian Startup keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(_STARTUP_INDIA_COMMENT_KEYWORDS)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(_STARTUP_INDIA_COMMENT_KEYWORDS)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"


# -- Task 20: Venture Debt Comment ---------------------------------------------
_VENTURE_DEBT_COMMENT_KEYWORDS = [
    "venture debt startup",
    "non dilutive funding capital",
    "startup runway extension",
    "revenue based financing SaaS",
    "capital efficiency startup funding",
    "startup cash flow management",
]
VENTURE_DEBT_KEYWORDS = [
    "venture debt", "non-dilutive", "non dilutive", "revenue-based financing", "revenue based financing",
    "runway extension", "capital efficiency", "startup cfo", "cash flow management", "venture debt fund",
    "startup credit", "startup finance", "working capital financing"
]

def is_venture_debt_related_post(post_text: str, author: str = "") -> bool:
    """True if post text or author line mentions venture debt or startup financial management."""
    combined = f"{post_text} {author}".lower()
    return any(kw in combined for kw in VENTURE_DEBT_KEYWORDS)

def get_venture_debt_comment_search_url():
    """LinkedIn content search for Venture Debt posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about venture debt, non-dilutive startup funding, or revenue-based financing.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated Venture Debt keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(_VENTURE_DEBT_COMMENT_KEYWORDS)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(_VENTURE_DEBT_COMMENT_KEYWORDS)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"


# -- Task 21: Remote Job / Staffing / Outsourcing / PM Comment ------------------
_STAFFING_COMPANIES = [
    "Randstad USA", "TEKsystems", "Insight Global", "Apex Systems", "Robert Half",
    "Kforce", "ManpowerGroup", "Allegis Group", "Aerotek", "Actalent", "Kelly",
    "Motion Recruitment", "CyberCoders", "Volt", "Lucas Group", "Beacon Hill",
    "The Judge Group", "Eliassen Group", "Mondo", "Experis", "ASGN",
    "Signature Consultants", "Vaco", "Collabera", "Compunnel", "Artech",
    "SPECTRAFORCE", "eTeam", "Net2Source", "Intelliswift", "Pyramid Consulting",
    "IDC Technologies", "Cynet Systems", "Mindlance", "Aditi Consulting",
    "US Tech Solutions", "Softworld", "Mitchell Martin", "Swoon", "Brooksource",
    "Dexian", "Insight Enterprises Talent Solutions", "Staffing Solutions Organization",
    "Roth Staffing", "Advantage Technical", "Aquent", "Creative Circle",
    "24 Seven Talent", "Onward Search", "Korn Ferry",
    "Spencer Stuart", "Heidrick & Struggles", "Russell Reynolds Associates",
    "True Search", "BGSF", "HireTalent", "ICONMA", "Rose International",
    "Crossfire Consulting", "Genesis10", "Nesco Resource", "System One",
    "Planet Technology", "PTR Global", "ICON Consultants", "Aston Carter",
    "LRS Consulting Services", "Soliant", "Aya Healthcare", "AMN Healthcare",
    "Cross Country Healthcare", "Jackson Healthcare", "Medical Solutions",
    "Trustaff", "Barton Associates", "Maxim Healthcare", "Advantis Global",
    "Red Oak Technologies", "TalentBurst", "Lancesoft", "Zolon Tech",
    "Apidel Technologies", "Indotronix", "Pinnacle Group", "Horizontal Talent",
    "Akraya", "Mastech Digital", "Judge Healthcare", "PEAK Technical Staffing",
    "NTT DATA Talent", "Entegee", "Genuent", "Oxford Global Resources",
    "Yoh", "Staffmark", "EmployBridge", "Express Employment Professionals",
    "PeopleReady", "CornerStone Staffing", "AppleOne Employment Services"
]
REMOTE_STAFFING_KEYWORDS = [
    "remote job", "outsourcing", "staffing", "project manager", "project management",
    "offshore PM", "nearshore PM", "staff augmentation", "contract hiring", "remote PM",
    "recruiter", "recruitment", "hiring", "talent acquisition", "job opportunity", "career"
]

def is_remote_staffing_related_post(post_text: str, author: str = "", current_url: str = "") -> bool:
    """True if post text or author line mentions remote job, outsourcing, staffing, project manager, any staffing company, or if we are on a company page."""
    if current_url and "/company/" in current_url.lower():
        return True
    combined = f"{post_text} {author}".lower()
    # Check standard keywords
    if any(kw in combined for kw in REMOTE_STAFFING_KEYWORDS):
        return True
    # Check if it mentions any of our staffing companies
    for company in _STAFFING_COMPANIES:
        if company.lower() in combined:
            return True
    return False

_COMPANY_HANDLE_OVERRIDES = {
    "Randstad USA": "randstadusa",
    "Kelly": "kellyservices",
    "Beacon Hill": "beacon-hill-staffing-group",
    "ASGN": "asgn-incorporated",
    "Compunnel": "compunnel-software-group-inc",
    "Artech": "artech-information-systems",
    "SPECTRAFORCE": "spectraforce-technologies",
    "Intelliswift": "intelliswift-software",
    "Pyramid Consulting": "pyramid-consulting-inc",
    "IDC Technologies": "idc-technologies-inc",
    "Cynet Systems": "cynet-systems-inc",
    "Mitchell Martin": "mitchell-martin-inc.",
    "Dexian": "dexian-us",
    "Korn Ferry": "kornferry",
    "Lancesoft": "lancesoft-inc",
    "Zolon Tech": "zolon-tech-inc",
    "Pinnacle Group": "pinnacle-group-inc",
    "AppleOne Employment Services": "appleone",
    "Roth Staffing": "roth-staffing-companies-l-p-",
    "Staffing Solutions Organization": "staffing-solutions-organization-sso-",
    "24 Seven Talent": "24-seven",
    "Yoh": "yoh-a-day-&-zimmermann-company"
}

def get_company_handle(company: str) -> str:
    if company in _COMPANY_HANDLE_OVERRIDES:
        return _COMPANY_HANDLE_OVERRIDES[company]
    # Default slugify
    slug = company.lower().strip()
    slug = slug.replace("&", "and")
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"[^\w\-]", "", slug)
    return slug.strip("-")


# -- Task 22: India Startup Ecosystem -----------------------------------------
_INDIA_STARTUP_ECOSYSTEM_URLS = [
    "https://www.linkedin.com/company/startupro-in/",
    "https://www.linkedin.com/company/trak-in/",
    "https://www.linkedin.com/company/vccircle/",
    "https://www.linkedin.com/company/tech-in-asia/",
    "https://www.linkedin.com/company/inc42-media/",
    "https://www.linkedin.com/company/yourstory-media/",
    "https://www.linkedin.com/company/entrackr/",
    "https://www.linkedin.com/company/startuptalky/",
    "https://www.linkedin.com/company/nasscom-startups/",
    "https://www.linkedin.com/company/startup-india/"
]

def get_india_startup_ecosystem_url():
    """Pick a random India Startup Ecosystem company URL and append /posts/"""
    base = random.choice(_INDIA_STARTUP_ECOSYSTEM_URLS)
    return base.rstrip("/") + "/posts/"


# -- Task 23: Angel Investor & Founder Networks -------------------------------
_ANGEL_FOUNDER_NETWORKS_URLS = [
    "https://www.linkedin.com/company/indian-angel-network/",
    "https://www.linkedin.com/company/letsventure/",
    "https://www.linkedin.com/company/venture-catalysts/",
    "https://www.linkedin.com/company/inflection-point-ventures/",
    "https://www.linkedin.com/company/tie-global/",
    "https://www.linkedin.com/company/headstart-network-foundation/"
]

def get_angel_founder_networks_url():
    """Pick a random Angel Investor / Founder Network URL and append /posts/"""
    base = random.choice(_ANGEL_FOUNDER_NETWORKS_URLS)
    return base.rstrip("/") + "/posts/"


# -- Task 24: UAE / Gulf Startup Ecosystem ------------------------------------
_UAE_GULF_STARTUP_URLS = [
    "https://www.linkedin.com/company/magnitt/",
    "https://www.linkedin.com/company/hub71/",
    "https://www.linkedin.com/company/in5/",
    "https://www.linkedin.com/company/difc/",
    "https://www.linkedin.com/company/startad/",
    "https://www.linkedin.com/company/flat6labs/",
    "https://www.linkedin.com/company/astrolabs/",
    "https://www.linkedin.com/company/plug-and-play-tech-center/",
    "https://www.linkedin.com/company/investqatar/",
    "https://www.linkedin.com/company/bahrain-fintech-bay/"
]

def get_uae_gulf_startup_url():
    """Pick a random UAE / Gulf Startup Ecosystem URL and append /posts/"""
    base = random.choice(_UAE_GULF_STARTUP_URLS)
    return base.rstrip("/") + "/posts/"


# -- Task 25: Finding Exit Founders -------------------------------------------
_EXIT_FOUNDERS_URLS = [
    "https://www.linkedin.com/showcase/the-barbershop-with-shantanu/",
    "https://www.linkedin.com/company/backstagewithmillionaires/",
    "https://www.linkedin.com/company/figuring-out-with-raj-shamani/",
    "https://www.linkedin.com/company/the-ranveer-show/",
    "https://www.linkedin.com/company/the-neon-show/",
    "https://www.linkedin.com/company/100x-entrepreneur/",
    "https://www.linkedin.com/company/founder-thesis/",
    "https://www.linkedin.com/company/indiansiliconvalley/",
    "https://www.linkedin.com/company/startup-operator/",
    "https://www.linkedin.com/company/prime-vp/",
    "https://www.linkedin.com/company/theindiandream/"
]

def get_exit_founders_url():
    """Pick a random Exit Founders podcast/network URL and append /posts/"""
    base = random.choice(_EXIT_FOUNDERS_URLS)
    return base.rstrip("/") + "/posts/"


# -- Task 27: USA Startup Media -----------------------------------------------
_USA_STARTUP_MEDIA_URLS = [
    "https://www.linkedin.com/company/techcrunch/",
    "https://www.linkedin.com/company/crunchbase/",
    "https://www.linkedin.com/company/startup-grind/",
    "https://www.linkedin.com/company/allraise/",
    "https://www.linkedin.com/company/venturebeat/"
]

def get_usa_startup_media_url():
    """Pick a random USA Startup Media URL and append /posts/"""
    base = random.choice(_USA_STARTUP_MEDIA_URLS)
    return base.rstrip("/") + "/posts/"


# -- Task 28: USA Accelerators ------------------------------------------------
_USA_ACCELERATORS_URLS = [
    "https://www.linkedin.com/company/y-combinator/",
    "https://www.linkedin.com/company/techstars/",
    "https://www.linkedin.com/company/500-global/",
    "https://www.linkedin.com/company/alchemist-accelerator/",
    "https://www.linkedin.com/company/startx/"
]

def get_usa_accelerators_url():
    """Pick a random USA Accelerator URL and append /posts/"""
    base = random.choice(_USA_ACCELERATORS_URLS)
    return base.rstrip("/") + "/posts/"


# -- Task 29: Top VC Firms ----------------------------------------------------
_TOP_VC_FIRMS_URLS = [
    "https://www.linkedin.com/company/sequoia-capital/",
    "https://www.linkedin.com/company/andreessen-horowitz/",
    "https://www.linkedin.com/company/accel/",
    "https://www.linkedin.com/company/lightspeed-venture-partners/",
    "https://www.linkedin.com/company/bessemer-venture-partners/",
    "https://www.linkedin.com/company/general-catalyst/",
    "https://www.linkedin.com/company/first-round-capital/",
    "https://www.linkedin.com/company/founders-fund/"
]

def get_top_vc_firms_url():
    """Pick a random Top VC Firm URL and append /posts/"""
    base = random.choice(_TOP_VC_FIRMS_URLS)
    return base.rstrip("/") + "/posts/"


# -- Task 30: Founder Communities ---------------------------------------------
_FOUNDER_COMMUNITIES_URLS = [
    "https://www.linkedin.com/company/beondeck/",
    "https://www.linkedin.com/company/producthunt/",
    "https://www.linkedin.com/company/hustlefund/",
    "https://www.linkedin.com/company/founder-institute/"
]

def get_founder_communities_url():
    """Pick a random Founder Community URL and append /posts/"""
    base = random.choice(_FOUNDER_COMMUNITIES_URLS)
    return base.rstrip("/") + "/posts/"


# -- Task 31: Indian Founders in the US ---------------------------------------
_INDIAN_FOUNDERS_US_URLS = [
    "https://www.linkedin.com/company/tie-global/",
    "https://www.linkedin.com/company/saastr/",
    "https://www.linkedin.com/company/y-combinator/",
    "https://www.linkedin.com/company/producthunt/",
    "https://www.linkedin.com/company/techcrunch/"
]

def get_indian_founders_us_url():
    """Pick a random Indian Founders in the US URL and append /posts/"""
    base = random.choice(_INDIAN_FOUNDERS_US_URLS)
    return base.rstrip("/") + "/posts/"


# -- Task 33: Legal Posts -----------------------------------------------------
_LEGAL_COMMENT_KEYWORDS = [
    '"legal update" AND India',
    '"court ruling" AND compliance',
    '"judgment analysis" AND law',
    '"Supreme Court" AND legal insights',
    '"Delhi High Court" AND discussion',
    '"data privacy" AND legal',
    '"contract law" AND business',
    '"corporate governance" AND compliance',
    '"employment law" AND HR',
    '"IT Act" AND regulation'
]

LEGAL_POST_KEYWORDS = [
    "legal update", "court ruling", "judgment analysis", "supreme court", "high court",
    "delhi high court", "data privacy", "contract law", "corporate governance",
    "employment law", "it act", "compliance", "regulation", "law news", "judgment",
    "legaltech", "judgements", "judgments", "#legalupdate", "#law", "#legaltech", 
    "#compliance", "#corporatelaw", "#dataprivacy", "#cyberlaw", "#employmentlaw", 
    "#intellectualproperty", "#litigation"
]

def is_legal_related_post(post_text: str, author: str = "") -> bool:
    """True if post text or author line mentions legal, judgments, law news, or compliance."""
    combined = f"{post_text} {author}".lower()
    return any(kw in combined for kw in LEGAL_POST_KEYWORDS)

def get_legal_comment_search_url():
    """LinkedIn content search for Legal/Compliance/Judgment posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about legal updates, court rulings, compliance issues, corporate governance, data privacy, or contract law.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated Legal keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(_LEGAL_COMMENT_KEYWORDS)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(_LEGAL_COMMENT_KEYWORDS)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"


# -- Task 34: Placement Coordinator Comment ------------------------------------
PLACEMENT_PROFILE_KEYWORDS = [
    "Placement Coordinator",
    "Training & Placement Coordinator",
    "Training and Placement Coordinator",
    "Placement Committee Member",
    "Placement Committee",
    "Placement Head",
    "Placement Secretary",
    "Placement Cell Coordinator",
    "Placement Cell Member",
    "Placement Cell",
    "Corporate Relations Coordinator",
    "Corporate Relations",
    "Industry Relations Coordinator",
    "Industry Relations",
    "Campus Recruitment Coordinator",
    "Campus Recruitment",
    "Career Development Coordinator",
    "Career Development",
    "Placement Officer",
    "Training & Placement Officer",
    "Training and Placement Officer",
    "TPO",
    "Placement Representative",
    "Placement Executive",
    "Placement Lead",
    "Placement Manager",
    "Career Services",
    "Placement Director",
    "Dean Placements",
    "Head of Placements"
]

PLACEMENT_KEYWORDS_SEARCH = [
    "Placement Coordinator",
    "Placement Committee",
    "Placement Head",
    "Placement Secretary",
    "Placement Cell",
    "Corporate Relations",
    "Industry Relations",
    "Campus Recruitment",
    "Career Development"
]

def find_matching_placement_word(headline: str) -> Optional[str]:
    if not headline:
        return None
    headline_lower = headline.lower()
    
    # Exclude job seekers
    seeker_keywords = ["seeking", "looking for", "looking to", "open to", "aspiring", "student looking", "searching for", "looking transition"]
    if any(sk in headline_lower for sk in seeker_keywords):
        return None
        
    # Match longest phrase first to be precise
    sorted_keywords = sorted(PLACEMENT_PROFILE_KEYWORDS, key=len, reverse=True)
    for kw in sorted_keywords:
        if kw.lower() in headline_lower:
            return kw
    return None

def get_placement_coordinator_search_url():
    """LinkedIn content search for Placement Coordinator related posts using NVIDIA AI to generate a unique query."""
    prompt = """You are an expert at LinkedIn search operators.
Generate ONE unique, creative 3-5 word search phrase to find recent LinkedIn posts about college placements, campus hiring, student recruitment drives, or corporate relations.
Vary your wording so we don't get the same results twice.
Output ONLY the raw search string. No quotes, no explanations, no preamble."""
    try:
        new_kw, _ = __import__("Zlinkedin_prompts").suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI generated Placement keyword: '{new_kw}'")
            kw = new_kw
        else:
            kw = random.choice(PLACEMENT_KEYWORDS_SEARCH)
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword generation failed: {e}")
        kw = random.choice(PLACEMENT_KEYWORDS_SEARCH)
        
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
        "datePosted": '"past-week"',
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"



def run_remote_staffing_loop_wrapper(driver, conn, label_prefix, mode):
    successful_company = 0
    successful_employee = 0
    max_attempts = 10
    
    logger.info("=== Phase 1: Commenting on Direct Company Page Posts ===")
    for i in range(max_attempts):
        if successful_company >= 3:
            break
        try:
            company = random.choice(_STAFFING_COMPANIES)
            handle = get_company_handle(company)
            url = f"https://www.linkedin.com/company/{handle}/posts/"
            
            res = run_task1_comment(
                driver, conn,
                search_url_override=url,
                task_label=f"{label_prefix} - Company Page: {company} (Attempt {i+1}/{max_attempts})",
                comment_mode=mode,
                random_post_pick=True,
                scroll_min=FUNDRAISING_SCROLL_MIN,
                scroll_max=FUNDRAISING_SCROLL_MAX,
                max_comments=1
            )
            if res:
                successful_company += 1
        except Exception as e:
            logger.error(f"❌ Error on Company Page search {i+1}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        human_delay(3.0, 6.0)
        
    logger.info("=== Phase 2: Commenting on Company Employee/Recruiter Posts ===")
    for i in range(max_attempts):
        if successful_employee >= 3:
            break
        try:
            company = random.choice(_STAFFING_COMPANIES)
            kw = f'"{company}" (recruiter OR "talent acquisition" OR hiring) USA'
            params = urllib.parse.urlencode({
                "keywords":   kw,
                "origin":     "SWITCH_SEARCH_VERTICAL",
            }, quote_via=urllib.parse.quote)
            url = f"https://www.linkedin.com/search/results/content/?{params}"
            
            res = run_task1_comment(
                driver, conn,
                search_url_override=url,
                task_label=f"{label_prefix} - Employee Post: {company} (Attempt {i+1}/{max_attempts})",
                comment_mode=mode,
                random_post_pick=True,
                scroll_min=FUNDRAISING_SCROLL_MIN,
                scroll_max=FUNDRAISING_SCROLL_MAX,
                max_comments=1
            )
            if res:
                successful_employee += 1
        except Exception as e:
            logger.error(f"❌ Error on Employee search {i+1}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        human_delay(3.0, 6.0)
        
    logger.info(f"=== Staffing Task Complete: Company Comments = {successful_company}/3, Employee Comments = {successful_employee}/3 ===")
    return (successful_company > 0 or successful_employee > 0)


MAX_COMMENTS_PER_RUN   = 8
BETWEEN_COMMENTS_MIN   = 8.0
BETWEEN_COMMENTS_MAX   = 16.0
FALLBACK_COMMENTS = [
    "Insightful post, thanks for sharing!",
    "Great perspective on this topic.",
    "Very interesting read, appreciate you sharing this.",
    "Thanks for the detailed insights here."
]
# AI comments use NVIDIA NIM (local nvidia_keys/, random key per call)
MAX_COMMENT_GENERATION_ATTEMPTS = 2

# First-person career/network phrases that usually misfire on unrelated posts
_SELF_PROMO_COMMENT_PHRASES = (
    "expanding my network",
    "new chapter in my career",
    "embarking on this new chapter",
    "looking forward to collaborating with the right individuals",
    "meaningful partnerships that can help drive growth",
    "as i embark on",
    "open to work",
    "excited to announce my",
    "starting a new role",
    "joining as",
)

# -- Task 2: Congratulate -----------------------------------------------------
# Task 2 keyword pools — one keyword picked by day-of-month, date filter picked randomly
_CONGRATS_KEYWORDS_ANNOUNCE = [
    "excited to share", "delighted to announce", "pleased to share",
    "grateful to announce", "honored to share", "proud to announce",
    "super excited to share", "humbled to share", "happy to announce", "glad to share",
]
_CONGRATS_KEYWORDS_ROLE = [
    "starting a new role", "joining as", "joined as", "stepping into a new role",
    "beginning my journey as", "taking on a new position", "new opportunity",
    "career update", "role transition", "next chapter",
]
_CONGRATS_KEYWORDS_PROMO = [
    "got promoted", "promotion announcement", "stepped into a leadership role",
    "moving into a new position internally", "elevated to", "career milestone",
]
_CONGRATS_KEYWORDS_OFFER = [
    "accepted an offer", "excited for this new journey",
    "looking forward to this new role", "officially starting as",
]
_ALL_CONGRATS_KEYWORDS = (
    _CONGRATS_KEYWORDS_ANNOUNCE +
    _CONGRATS_KEYWORDS_ROLE +
    _CONGRATS_KEYWORDS_PROMO +
    _CONGRATS_KEYWORDS_OFFER
)
_CONGRATS_DATE_FILTERS = ["past-24h", "past-week", "past-month"]


def get_congrats_search_url():
    """Build a randomised LinkedIn search URL for Task 2.
    Keyword is chosen by day-of-month (deterministic per day, cycles through all 34).
    Date filter is chosen randomly each run.
    """
    import urllib.parse
    day   = datetime.now().day                          # 1-31
    kw    = _ALL_CONGRATS_KEYWORDS[(day - 1) % len(_ALL_CONGRATS_KEYWORDS)]
    params = urllib.parse.urlencode({
        "keywords": kw,
        "datePosted": '"past-week"',
        "origin": "GLOBAL_SEARCH_HEADER",
    })
    url = f"https://www.linkedin.com/search/results/content/?{params}"
    logger.info(f"  🔍 Congrats search: keyword='{kw}'")
    return url
COMMENT_TEMPLATES = [
    "Congratulations on this achievement! \U0001f389 Well deserved!",
    "Amazing accomplishment! Great job! \U0001f44f",
    "So well deserved! Congratulations! \U0001f680",
    "Congratulations! Wishing you continued success! \U0001f3af",
    "What a great achievement! Congrats! \U0001f31f",
    "So happy for you! Congratulations! \U0001f38a",
    "Outstanding work! Congratulations! \U0001f4aa",
    "This is fantastic news! Congratulations! \U0001f389"
]
ACHIEVEMENT_KEYWORDS = [
    "achieved", "accomplished", "graduated", "promoted",
    "new role", "joined", "started", "celebrate", "milestone",
    "excited to announce", "thrilled to share", "honored to",
    "certification", "award", "recognized"
]

# -- Task 3: Like -------------------------------------------------------------
def get_like_search_url():
    """Build a dynamic LinkedIn content-search URL for Task 3.
    Keyword is chosen randomly each call."""
    kw = random.choice(_ALL_COMMENT_KEYWORDS)
    logger.info(f"  🔑 Keyword: {kw}")
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
        "datePosted": '"past-week"',
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"
MAX_LIKES_PER_RUN    = 2
MAX_SCROLL_ROUNDS    = 40
BETWEEN_LIKES_MIN    = 6.0
BETWEEN_LIKES_MAX    = 14.0

# Start time for relative tracking
_SUITE_START_TIME = time.time()

class RelativeTimeFormatter(logging.Formatter):
    def format(self, record):
        elapsed = time.time() - _SUITE_START_TIME
        hours, rem = divmod(elapsed, 3600)
        minutes, seconds = divmod(rem, 60)
        record.rel_time = f"+{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}"
        return super().format(record)

_original_print = builtins.print
def _timed_print(*args, **kwargs):
    elapsed = time.time() - _SUITE_START_TIME
    hours, rem = divmod(elapsed, 3600)
    minutes, seconds = divmod(rem, 60)
    rel_time = f"+{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}"
    
    if args and isinstance(args[0], str) and args[0].startswith("\n"):
        new_arg0 = f"\n[{rel_time}] " + args[0][1:]
        _original_print(new_arg0, *args[1:], **kwargs)
    elif args:
        _original_print(f"[{rel_time}]", *args, **kwargs)
    else:
        _original_print(f"[{rel_time}]", **kwargs)

builtins.print = _timed_print

# -- Shared timing ------------------------------------------------------------
MAX_POSTS_TO_SCAN       = 50
WAIT_FOR_POSTS_SECONDS  = 15
SCROLL_PX               = 1200
HUMAN_DELAY_MIN         = 0.5
HUMAN_DELAY_MAX         = 2.0


def setup_logging():
    fmt = RelativeTimeFormatter('%(asctime)s [%(rel_time)s] - %(levelname)s - %(message)s\n', datefmt='%Y-%m-%d %H:%M:%S')
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)
    fh = logging.FileHandler(SUITE_LOG, encoding='utf-8')
    fh.setFormatter(fmt)
    root.addHandler(fh)
    return logging.getLogger(__name__)

logger = setup_logging()


def get_task_subtask_limit(task_name):
    # Mapping task labels to their respective subtask limits/targets
    fallback_limits = {
        "Task 1: AI Comment (Advocate)": 8,
        "Task 6: AI Comment (TPO)": 8,
        "Task 8: AI Comment (Fundraise)": 8,
        "Task 11: AI Comment (Seed)": 4,
        "Task 2: Congratulate": 2,
        "Task 3: Likes": 2,
        "Task 4: Post (db)": 1,
        "Task 12: Post (India Startups)": 1,
        "Task 13: Post (EdTech Startups)": 1,
        "Task 14: AI Comment (EdTech)": 1,
        "Task 15: AI Comment (HR)": 1,
        "Task 16: AI Comment (Product/SaaS)": 1,
        "Task 17: AI Comment (AI/Tech)": 1,
        "Task 18: AI Comment (Marketing)": 1,
        "Task 19: AI Comment (Indian Startup)": 1,
        "Task 20: AI Comment (Venture Debt)": 1,
        "Task 21: AI Comment (Remote/Staffing/PM)": 6,
        "Task 22: AI Comment (India Startup Ecosystem)": 2,
        "Task 23: AI Comment (Angel/Founder Networks)": 2,
        "Task 24: AI Comment (UAE/Gulf Startup)": 2,
        "Task 25: AI Comment (Exit Founders)": 2,
        "Task 27: AI Comment (USA Startup Media)": 2,
        "Task 28: AI Comment (USA Accelerators)": 2,
        "Task 29: AI Comment (Top VC Firms)": 2,
        "Task 30: AI Comment (Founder Communities)": 2,
        "Task 31: AI Comment (Indian Founders in US)": 2,
        "Task 32: Propose Connection (Placement Coordinator)": 8,
        "Task 33: AI Comment (Legal)": 2,
        "Task 34: AI Comment (Placement Coordinators)": 2,
        "Task 35: AI Comment (Suneel Agarwal Profile)": 1,
        "Task 36: Send Daily Legal Post Email": 1,
        "Task 37: AI Comment (JK Business School)": 1,
        "Task 38: AI Comment (HNI - Angel Investors)": 2,
        "Task 39: AI Comment (Aled Davies Profile)": 1,
        "Task 40: AI Comment (Colleges List)": 2,
        "Task 42: Sent Invite Followup Comments": 2,
        "Task 7: Instagram Like & Comment": 10
    }
    
    try:
        import json
        json_path = os.path.join(SCRIPT_DIR, "config", "comments_limits.json")
        if os.path.exists(json_path):
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # Extract ID from "Task X:" or "TASK X:"
            m = re.match(r"(?:Task|TASK)\s+(\d+)", task_name)
            if m:
                task_id = m.group(1)
                if task_id in data:
                    val = data[task_id].get("max_comments_per_execution")
                    if val is not None:
                        return int(val)
    except Exception as e:
        logger.warning(f"⚠️ Error loading comments_limits.json: {e}")
        
    return fallback_limits.get(task_name, 1)


LEGAL_TOPICS = [
    {"topic": "Common Legal Mistakes Startups Make in Their First Year", "tags": "#StartupLaw #BusinessLaw #Entrepreneurship #Founders #LegalTips #Startups #CorporateLaw #RiskManagement"},
    {"topic": "Founder Agreements: Why Friends Should Sign Contracts", "tags": "#FounderAgreements #StartupLaw #CorporateLaw #Entrepreneurship #LegalAwareness #BusinessGrowth #Governance #Founders"},
    {"topic": "Shareholder Disputes and How They Can Be Prevented", "tags": "#Shareholders #CorporateLaw #BusinessDisputes #Governance #Investors #CompanyLaw #RiskManagement #LegalInsights"},
    {"topic": "Due Diligence Lessons from Failed Acquisitions", "tags": "#DueDiligence #MergersAndAcquisitions #CorporateLaw #Investors #BusinessStrategy #LegalRisk #Governance #Compliance"},
    {"topic": "Director Liabilities Under the Companies Act", "tags": "#CorporateGovernance #CompanyLaw #BoardOfDirectors #Compliance #CorporateLaw #Leadership #LegalUpdate #RiskManagement"},
    {"topic": "ESOPs: Legal Considerations for Startups and Employees", "tags": "#ESOP #StartupEcosystem #EmploymentLaw #CorporateLaw #Founders #HR #BusinessGrowth #LegalInsights"},
    {"topic": "Importance of Maintaining Statutory Registers", "tags": "#CompanyLaw #CorporateCompliance #Governance #LegalCompliance #CorporateLaw #BusinessOperations #RiskManagement #CSProfessionals"},
    {"topic": "Related Party Transactions and Compliance Risks", "tags": "#CorporateGovernance #Compliance #CompanyLaw #CorporateLaw #RiskManagement #BusinessEthics #BoardGovernance #LegalInsights"},
    {"topic": "Independent Directors: Rights and Responsibilities", "tags": "#IndependentDirectors #CorporateGovernance #BoardOfDirectors #Compliance #Leadership #CorporateLaw #RiskManagement #Governance"},
    {"topic": "Corporate Governance Failures and Lessons Learned", "tags": "#CorporateGovernance #Leadership #BusinessEthics #Compliance #RiskManagement #CorporateLaw #Governance #BusinessStrategy"},
    {"topic": "Legality of Moonlighting in India", "tags": "#EmploymentLaw #Moonlighting #HRCompliance #FutureOfWork #WorkplaceLaw #LegalUpdate #EmploymentRights #BusinessLaw"},
    {"topic": "Non-Compete Clauses: Enforceable or Not?", "tags": "#EmploymentLaw #Contracts #HRCompliance #WorkplaceLaw #LegalAwareness #BusinessLaw #LegalInsights #Compliance"},
    {"topic": "Employment Bonds and Recovery of Training Costs", "tags": "#EmploymentLaw #HRCompliance #WorkplacePolicies #LegalUpdate #EmployeeRights #BusinessLaw #LabourLaw #Contracts"},
    {"topic": "Workplace Investigations: Legal Best Practices", "tags": "#WorkplaceLaw #HRCompliance #CorporateGovernance #EmploymentLaw #Leadership #RiskManagement #Compliance #LegalInsights"},
    {"topic": "POSH Compliance Mistakes Organizations Make", "tags": "#POSH #WorkplaceSafety #EmploymentLaw #HRCompliance #CorporateCulture #Compliance #Leadership #LegalAwareness"},
    {"topic": "Employee Monitoring and Privacy Concerns", "tags": "#EmployeePrivacy #DataPrivacy #EmploymentLaw #WorkplaceLaw #Compliance #CyberLaw #HRCompliance #LegalTech"},
    {"topic": "Gig Workers vs Employees: Legal Distinction", "tags": "#GigEconomy #EmploymentLaw #LabourLaw #FutureOfWork #HR #WorkplaceLaw #LegalUpdate #Business"},
    {"topic": "Legal Implications of Remote Work Policies", "tags": "#RemoteWork #EmploymentLaw #FutureOfWork #HRCompliance #WorkplaceLaw #LegalInsights #BusinessOperations #Compliance"},
    {"topic": "Termination Without Notice: When Is It Valid?", "tags": "#EmploymentLaw #HRCompliance #WorkplaceLaw #EmployeeRights #LegalUpdate #BusinessLaw #LabourLaw #LegalAwareness"},
    {"topic": "Handling Employee Misconduct Legally", "tags": "#EmploymentLaw #HRCompliance #CorporateGovernance #WorkplaceLaw #Leadership #RiskManagement #Compliance #LegalInsights"},
    {"topic": "Who Owns AI-Generated Content?", "tags": "#ArtificialIntelligence #AILaw #IntellectualProperty #LegalTech #Innovation #CopyrightLaw #TechnologyLaw #FutureOfLaw"},
    {"topic": "Legal Risks of Using ChatGPT in Business", "tags": "#ChatGPT #ArtificialIntelligence #LegalTech #Compliance #DataPrivacy #TechnologyLaw #RiskManagement #BusinessInnovation"},
    {"topic": "Impact of India's DPDP Act", "tags": "#DPDPAct #DataProtection #PrivacyLaw #Compliance #CyberLaw #RiskManagement #LegalCompliance #IndiaLaw"},
    {"topic": "Data Breaches: Reporting Obligations for Companies", "tags": "#DataBreach #CyberSecurity #PrivacyLaw #Compliance #CyberLaw #RiskManagement #LegalUpdate #BusinessContinuity"},
    {"topic": "Deepfakes and Emerging Legal Challenges", "tags": "#Deepfake #ArtificialIntelligence #AILaw #CyberLaw #LegalTech #PrivacyLaw #TechnologyLaw #Innovation"},
    {"topic": "AI Bias and Liability Issues", "tags": "#ArtificialIntelligence #AILaw #EthicalAI #LegalTech #TechnologyLaw #Compliance #Innovation #RiskManagement"},
    {"topic": "Copyright Disputes Involving AI Tools", "tags": "#CopyrightLaw #ArtificialIntelligence #IntellectualProperty #LegalTech #Innovation #TechnologyLaw #FutureOfLaw #Compliance"},
    {"topic": "Employee Use of AI and Confidential Information", "tags": "#ArtificialIntelligence #DataPrivacy #EmploymentLaw #LegalTech #Compliance #CyberSecurity #RiskManagement #Innovation"},
    {"topic": "Cybersecurity Obligations for SMEs", "tags": "#CyberSecurity #Compliance #DataProtection #RiskManagement #BusinessLaw #CyberLaw #SME #LegalInsights"},
    {"topic": "Privacy vs Innovation: Where Should the Line Be Drawn?", "tags": "#PrivacyLaw #Innovation #ArtificialIntelligence #TechnologyLaw #DataProtection #Compliance #LegalTech #FutureOfLaw"},
    {"topic": "Clauses Every Service Agreement Should Contain", "tags": "#ContractLaw #CommercialContracts #BusinessLaw #LegalDrafting #RiskManagement #CorporateLaw #Compliance #LegalTips"},
    {"topic": "Force Majeure After COVID: What's Changed?", "tags": "#ContractLaw #ForceMajeure #CommercialLaw #BusinessLaw #LegalUpdate #RiskManagement #CorporateLaw #Contracts"},
    {"topic": "Indemnity vs Limitation of Liability", "tags": "#ContractLaw #CommercialContracts #RiskManagement #BusinessLaw #LegalDrafting #CorporateLaw #LegalInsights #Compliance"},
    {"topic": "Contract Drafting Mistakes That Lead to Litigation", "tags": "#ContractLaw #LegalDrafting #Litigation #BusinessLaw #CommercialContracts #RiskManagement #CorporateLaw #LegalTips"},
    {"topic": "Verbal Agreements: Are They Enforceable?", "tags": "#ContractLaw #BusinessLaw #CommercialLaw #LegalAwareness #LegalInsights #Entrepreneurship #CorporateLaw #Contracts"},
    {"topic": "Payment Disputes and Legal Remedies", "tags": "#CommercialLaw #BusinessDisputes #ContractLaw #LegalRemedies #CorporateLaw #Entrepreneurship #RiskManagement #Compliance"},
    {"topic": "Understanding Arbitration Clauses", "tags": "#Arbitration #ContractLaw #DisputeResolution #CommercialLaw #CorporateLaw #LegalDrafting #BusinessLaw #LegalInsights"},
    {"topic": "Service Level Agreements (SLAs): Legal Importance", "tags": "#SLA #ContractLaw #BusinessOperations #CommercialContracts #LegalCompliance #CorporateLaw #RiskManagement #LegalTips"},
    {"topic": "Contract Renewal Traps", "tags": "#ContractManagement #CommercialContracts #BusinessLaw #RiskManagement #CorporateLaw #Compliance #LegalInsights #LegalDrafting"},
    {"topic": "Negotiation Lessons from Major Commercial Disputes", "tags": "#Negotiation #CommercialLaw #BusinessStrategy #ContractLaw #CorporateLaw #DisputeResolution #Leadership #LegalInsights"}
]


EMPLOYER_HIRING_KEYWORDS = [
    # Explicit hiring statements
    "we are hiring", "we're hiring", "now hiring", "currently hiring",
    "we are seeking", "we're seeking", "seeking a", "seeking an",
    "we are looking for", "we're looking for", "looking for a", "looking for an",
    "looking to hire", "looking for candidates", "looking for professionals",
    # Job/role availability
    "job opening", "open position", "open role", "positions open",
    "vacancy", "vacancies", "we have openings", "immediate opening",
    "role available", "position available", "opportunity available",
    # Application prompts
    "apply now", "apply at", "send your cv", "send your resume", "send your profile",
    "share your cv", "share your resume", "share your profile", "share their profile",
    "share their profiles", "interested candidates", "eligible candidates",
    "drop your cv", "drop your resume", "dm your cv", "email your cv",
    "reach out at", "reach out to", "contact us at", "write to us at",
    # Team/role descriptions
    "join our team", "join us", "be part of our team",
    "career opportunity", "job opportunity", "exciting opportunity",
    "internship opportunity", "intern hiring", "hiring interns",
    # Urgency / specifics
    "immediate joiners", "urgent hiring", "urgent requirement",
    "required experience", "experience required", "years of experience",
    "hiring for", "recruiting", "walk-in", "walk in interview",
    "practice area", "practice areas",
]
COLLEGE_HIRING_KEYWORDS = [
    "tpo", "placement coordinator", "placement cell", "campus recruitment",
    "campus hiring", "corporate tie-up", "corporate tie up", "campus tie-up",
    "placement drive", "on-campus", "on campus", "off-campus", "off campus",
    "hiring from campus", "college hiring", "university hiring", "campus placements",
    "reach out for campus", "campus tie ups", "placement officer",
]


# ==================== JAVASCRIPT STRINGS ====================
JS_FIND_TEXT = """
    const element = arguments[0];
    const textSelectors = [
        'span[dir="ltr"]', '.break-words', '.feed-shared-text__text-view',
        '[class*="commentary"]', '[class*="update-components-text"]',
        '[class*="search-result__snippet"]', '[class*="entity-result__snippet"]',
        '[class*="occludable-update"]', '.search-result__text',
        '[class*="entity-result__content"]', '[class*="attributed-text-segment-list"]',
        '.update-components-text', 'p'
    ];
    for (const sel of textSelectors) {
        const found = element.querySelectorAll(sel);
        if (found.length > 0) {
            const text = Array.from(found).map(el => el.innerText || el.textContent).join(' ').trim();
            if (text.length > 10) return text;
        }
    }
    return (element.innerText || element.textContent || '').trim().slice(0, 800);
"""

JS_FIND_PERMALINK = """
    const element = arguments[0];
    const allLinks = element.querySelectorAll('a');
    for (const link of allLinks) {
        const h = link.getAttribute('href') || '';
        if (h.includes('-activity-') && (h.startsWith('/posts/') || h.match(/linkedin\\.com\\/posts\\//))) {
            let cleanUrl = h.startsWith('http') ? h : 'https://www.linkedin.com' + h;
            return cleanUrl.split('?')[0];
        }
    }
    for (const link of allLinks) {
        const h = link.getAttribute('href') || '';
        if (h.includes('/feed/update/') || h.includes('/activity/')) {
            let cleanUrl = h.startsWith('http') ? h : 'https://www.linkedin.com' + h;
            return cleanUrl.split('?')[0];
        }
    }
    let el = element;
    for (let i = 0; i < 8; i++) {
        const urn = el.getAttribute && (
            el.getAttribute('data-urn') ||
            el.getAttribute('data-chameleon-result-urn') ||
            el.getAttribute('data-search-result-urn')
        );
        if (urn && (urn.includes('activity') || urn.includes('ugcPost'))) {
            return 'https://www.linkedin.com/feed/update/' + urn;
        }
        el = el.parentElement;
        if (!el) break;
    }
    const embeds = element.querySelectorAll('[data-urn],[data-chameleon-result-urn],[data-search-result-urn]');
    for (const em of embeds) {
        const urn = em.getAttribute('data-urn') || em.getAttribute('data-chameleon-result-urn') || em.getAttribute('data-search-result-urn');
        if (urn && (urn.includes('activity') || urn.includes('ugcPost'))) {
            return 'https://www.linkedin.com/feed/update/' + urn;
        }
    }
    return '';
"""

JS_FIND_AUTHOR = """
    const element = arguments[0];
    const selectors = [
        '.entity-result__title-text',
        'span.feed-shared-actor__name', 'span[data-test-id="actor-name"]',
        'a[data-test-id="actor-name"]', '.feed-shared-actor__name',
        '[class*="actor-name"]', '[class*="update-components-actor__name"]',
        'span[aria-hidden="true"]'
    ];
    for (const selector of selectors) {
        const author = element.querySelector(selector);
        if (author) { const name = author.innerText.trim(); if (name.length > 1) return name; }
    }
    return '';
"""

JS_FIND_AUTHOR_HEADLINE = """
    const element = arguments[0];
    const selectors = [
        '.entity-result__primary-subtitle',
        '.entity-result__secondary-subtitle',
        'span.feed-shared-actor__description',
        '.update-components-actor__description',
        '[class*="actor__description"]',
        '[class*="actor-description"]',
        '.update-components-actor__supplementary-title',
        'span.feed-shared-actor__sub-title',
        '[class*="actor__title"]',
        '.update-components-actor__description-title'
    ];
    for (const selector of selectors) {
        const desc = element.querySelector(selector);
        if (desc) { 
            const text = desc.innerText.trim(); 
            if (text.length > 1) return text; 
        }
    }
    return '';
"""


JS_FIND_POSTS = """
    const namedSelectors = [
        'li.reusable-search__result-container', '[data-chameleon-result-urn]',
        '[data-urn*="activity"]', '[data-urn*="ugcPost"]', '[data-urn*="reshare"]',
        'div.feed-shared-update-v2', 'article', 'div[role="article"]', 'div[role="listitem"]',
        'section'
    ];
    const hits = [];
    for (const sel of namedSelectors) {
        const els = document.querySelectorAll(sel);
        for (let i = 0; i < els.length; i++) {
            if (hits.indexOf(els[i]) === -1) {
                hits.push(els[i]);
            }
        }
    }
    if (hits.length > 2) return hits;
    const mainLi = Array.from(document.querySelectorAll('main li'));
    const bigLi = mainLi.filter(el => el.innerText && el.innerText.trim().length > 80 && el.offsetHeight > 50);
    if (bigLi.length > 0) return bigLi;
    const fallback = Array.from(document.querySelectorAll('ul > li, main > div > div'));
    return fallback.filter(el => el.innerText && el.innerText.trim().length > 100 && el.offsetHeight > 80);
"""

JS_DIAGNOSTIC = """
    const selectors = [
        '[data-urn*="activity"]','[data-urn*="ugcPost"]','[data-chameleon-result-urn]',
        'li.reusable-search__result-container','article','div[role="article"]',
        '[class*="entity-result"]','[class*="occludable-update"]','[class*="feed-shared-update-v2"]',
        'ul > li','main li'
    ];
    const result = {};
    for (const sel of selectors) { result[sel] = document.querySelectorAll(sel).length; }
    result['total_li'] = document.querySelectorAll('li').length;
    result['data_urn_count'] = document.querySelectorAll('[data-urn]').length;
    return JSON.stringify(result);
"""


# --- Dynamic Search URL Tracking ---
TASK_SEARCH_URLS = {}
CURRENT_RUNNING_TASK_LABEL = None

