#!/usr/bin/env python3
"""
LinkedIn Suite — Combined Bot  (Z-edition)
Runs all LinkedIn tasks in one browser window, each in its own tab:
  Task 1:  AI Comment on advocate posts
  Task 2:  Congratulate achievement posts
  Task 3:  Like advocate posts
  Task 4:  Post today's content from SQLite (Selenium version)
  Task 6:  AI Comment on TPO posts
  Task 7:  Instagram Like & Comment
  Task 8:  AI Comment on startup fundraising (any sector)
  Task 11: AI Comment on seed funding discussions
  Task 12: Post about Startups in India (AI generated)
  Task 13: Post about EdTech Startups (AI generated)
  Task 14: AI Comment on EdTech posts

Startup:
  1. Scan open Firefox windows for one whose title contains "LinkedIn".
     If none found, use a Firefox window whose title contains "Instagram".
     If neither found -> quit with instructions.
  2. Bring that window to front (ctypes ALT trick, same as Z.py).
  3. Attach Selenium to the EXISTING Firefox via --connect-existing.
     Firefox must have been launched with --marionette  (or
     about:config -> marionette.enabled = true).
     If attach fails -> quit with setup instructions.
  4. Verify the session is logged in, then run all tasks in new tabs.
  5. At the end, close Firefox (Selenium quit + OS window close; connect-existing
     alone does not shut down the browser).
"""

import os
import re
import sys
import time
import random
import logging
import sqlite3
import hashlib
import subprocess
import ctypes
import winsound
import urllib.parse
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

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

_claudes = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _claudes is None:
    raise ImportError("Claudes root not found (expected ...\\Claudes\\nvidia_keys)")
sys.path.insert(0, str(_claudes))
from nvidia_llm import (
    NVIDIA_KEYS_DIR,
    NVIDIA_MODEL,
    discover_nvidia_key_files,
    nvidia_chat,
)

_ai_keys_used: set[str] = set()
_USED_KEYWORDS: set[str] = set()

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from webdriver_manager.firefox import GeckoDriverManager
from selenium.webdriver.firefox.service import Service

# Clear terminal at startup
os.system("cls" if os.name == "nt" else "clear")

# ==================== PATHS & CONFIG ====================
SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
LOG_DIR      = os.path.join(SCRIPT_DIR, "logs_and_reports")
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
        banner = "✨" * 35
        logger.info("\n" + banner)
        logger.info(msg.center(70, "─"))
        logger.info(banner + "\n")

def increment_progress(amount=1):
    global _COMPLETED_TASKS, _TOTAL_TASKS_TO_RUN
    _COMPLETED_TASKS += amount
    log_current_progress()

# Port Firefox must be listening on for Marionette (default 2828)
MARIONETTE_PORT = 2828

# Child scripts and data live under SmallNotFrequent (moved from Claudes root)
SMALL_NOT_FREQUENT   = os.path.join(str(_claudes), "SmallNotFrequent")

# Absolute paths to the existing SQLite databases (unchanged from originals)
COMMENTS_DB  = os.path.join(SMALL_NOT_FREQUENT, "LinkedIn_Like", "Working", "linkedin_ai_comments.db")
CONGRATS_DB  = os.path.join(SMALL_NOT_FREQUENT, "LinkedIn_Like", "working", "congratulations.db")
LIKES_DB     = os.path.join(SMALL_NOT_FREQUENT, "LinkedIn_Like", "working", "linkedin_likes.db")
POSTS_DB     = os.path.join(SMALL_NOT_FREQUENT, "LinkedIn_post", "Working", "linkedin_posts.db")
CONNECTIONS_DB = os.path.join(SMALL_NOT_FREQUENT, "LinkedIn_Like", "Working", "linkedin_connections.db")
COLLEGES_DB = os.path.join(SMALL_NOT_FREQUENT, "LinkedIn_Like", "Working", "linkedin_colleges.db")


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
    kw = random.choice(_ALL_COMMENT_KEYWORDS)
    kw = _ai_augment_keyword(kw, "legal professionals, advocates, law firms, court cases")
    logger.info(f"  🔑 Keyword: {kw}")
    params = urllib.parse.urlencode({
        "keywords":   kw,
        "origin":     "SWITCH_SEARCH_VERTICAL",
        "sortBy":     "date_posted",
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
        "sortBy":     "date_posted",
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
        "sortBy":     "date_posted",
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
        verdict, key_id = suite_nvidia_chat(prompt, max_tokens=10, temperature=0.1)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.9)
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
        "sortBy":     "date_posted",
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
        "sortBy": "date_posted",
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
        "sortBy":     "date_posted",
    }, quote_via=urllib.parse.quote)
    return f"https://www.linkedin.com/search/results/content/?{params}"
MAX_LIKES_PER_RUN    = 2
MAX_SCROLL_ROUNDS    = 40
BETWEEN_LIKES_MIN    = 6.0
BETWEEN_LIKES_MAX    = 14.0

# -- Shared timing ------------------------------------------------------------
MAX_POSTS_TO_SCAN       = 50
WAIT_FOR_POSTS_SECONDS  = 45
SCROLL_PX               = 1200
HUMAN_DELAY_MIN         = 0.5
HUMAN_DELAY_MAX         = 2.0

def speak_text(text: str) -> None:
    """Uses Windows built-in SpeechSynthesizer via PowerShell to speak text asynchronously in background."""
    import subprocess
    safe_text = text.replace("'", "''")
    ps_cmd = (
        f"Add-Type -AssemblyName System.Speech; "
        f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Speak('{safe_text}')"
    )
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-Command", ps_cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass

# ==================== LOGGING ====================
def setup_logging():
    fmt  = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)
    fh = logging.FileHandler(SUITE_LOG, encoding='utf-8')
    fh.setFormatter(fmt)
    root.addHandler(fh)
    return logging.getLogger(__name__)

logger = setup_logging()


def log_ai_provider_config():
    """Log shared NVIDIA key pool at startup (filename only, never the secret)."""
    try:
        key_files = discover_nvidia_key_files()
        names = [p.name for p in key_files]
        logger.info(f"  AI provider : NVIDIA NIM ({NVIDIA_MODEL})")
        logger.info(f"  Keys folder : {NVIDIA_KEYS_DIR}")
        logger.info(f"  Keys pool   : {len(names)} file(s) — {', '.join(names)}")
    except Exception as e:
        logger.error(f"  AI keys unavailable: {e}")


def suite_nvidia_chat(user_prompt: str, system_prompt: str | None = None, **kwargs):
    """Call NVIDIA NIM, log key to suite log, and track keys used this run."""
    global _USED_KEYWORDS
    modified_prompt = user_prompt
    is_keyword_generation = "search operators" in user_prompt.lower() or "search phrase" in user_prompt.lower()
    
    if is_keyword_generation and _USED_KEYWORDS:
        avoid_str = ", ".join(f'"{k}"' for k in sorted(_USED_KEYWORDS))
        modified_prompt = user_prompt + f"\n\nCRITICAL: Do NOT generate or use any of the following search terms under any circumstances: {avoid_str}."

    comment, key_id = nvidia_chat(
        modified_prompt,
        system_prompt,
        log_fn=logger.info,
        **kwargs,
    )
    _ai_keys_used.add(key_id)

    if is_keyword_generation and comment:
        clean_kw = comment.strip('"\'. \n\r').lower()
        if clean_kw:
            _USED_KEYWORDS.add(clean_kw)

    return comment, key_id


def _ai_augment_keyword(base_keyword: str, context: str) -> str:
    """Use AI to slightly modify or generate a synonymous search keyword to diversify the feed."""
    prompt = f"""You are an expert at LinkedIn search operators. 
I have a base keyword/phrase I use to find posts about: {context}.
The base keyword is: "{base_keyword}"

Generate ONE slightly modified, alternative, or synonymous search phrase that will find similar but distinct posts.
For example, if the base is "hiring lawyers", you might suggest "looking for legal counsel" or "joining our law firm".
Output ONLY the raw search string. No quotes, no explanations, no preamble. Keep it under 5 words."""
    try:
        new_kw, _ = suite_nvidia_chat(prompt, max_tokens=20, temperature=0.8)
        new_kw = new_kw.strip('"\'. \n\r')
        if new_kw and len(new_kw) > 3:
            logger.info(f"  🧠 AI augmented keyword: '{base_keyword}' -> '{new_kw}'")
            return new_kw
    except Exception as e:
        logger.warning(f"  ⚠️ AI keyword augmentation failed: {e}")
    return base_keyword


def _parse_validation_verdict(raw: str) -> tuple[bool, str]:
    text = (raw or "").strip()
    upper = text.upper()
    if "VERDICT: PASS" in upper or upper.startswith("PASS"):
        return True, "ok"
    if "VERDICT: FAIL" in upper:
        reason = text.split("—", 1)[-1].split("-", 1)[-1].strip() if "—" in text or "FAIL" in upper else text
        return False, reason or "failed validation"
    if "FAIL" in upper:
        return False, text[:200]
    return False, f"unclear validator response: {text[:120]}"


def _rule_based_comment_check(comment: str, post_text: str) -> tuple[bool, str]:
    """Fast local checks for common bad AI comments (no API call)."""
    c = (comment or "").strip().lower()
    p = (post_text or "").strip().lower()
    if len(c) < 12:
        return False, "comment too short"
    if len(c) > 800:
        return False, "comment too long"
    if p and len(p) > 40 and c == p[: len(c)]:
        return False, "comment duplicates the post"

    post_about_self_career = any(
        kw in p for kw in (
            "starting a new role", "joined as", "new role", "excited to share that i",
            "open to work", "career update", "promotion", "new chapter",
        )
    )
    if not post_about_self_career:
        hits = [phrase for phrase in _SELF_PROMO_COMMENT_PHRASES if phrase in c]
        if hits:
            return False, f"reads like commenter's own career update, not a reply ({hits[0]})"
    return True, "ok"


def validate_linkedin_comment(comment: str, post_text: str, mode: str = "tpo", matched_acronym: str = None) -> tuple[bool, str]:
    """Check that an AI comment fits the post before posting."""
    ok, reason = _rule_based_comment_check(comment, post_text)
    if not ok:
        logger.info(f"  🧪 Comment validation (rules): FAIL — {reason}")
        return False, reason

    if matched_acronym:
        persona = f"professional peer, alumnus, researcher, or industry partner engaging with {matched_acronym}"
    else:
        persona = {
            "tpo": "TPO / placement officer",
            "advocate": "legal professional / advocate",
            "fundraising": "startup founder / operator / investor engaging on funding and fundraising",
            "edtech": "EdTech founder / educator / learning designer active on educational tech",
            "hr": "HR Leader / recruiter / people ops specialist active on human resources",
            "product": "SaaS founder / product manager / growth operator active on SaaS and product management",
            "tech_ai": "Tech Lead / software architect / AI engineer active on software system design and GenAI",
            "marketing": "Growth marketer / brand strategist / B2B marketing leader active on brand positioning and growth funnels",
            "startup_india": "Indian startup founder / angel investor / tech scout active on the Indian startup ecosystem",
            "venture_debt": "Venture debt investor / startup CFO / financial advisor active on startup finance and capital efficiency",
            "remote_staffing": "remote work advocate / recruitment consultant / outsourcing strategist active on remote staffing and project management",
            "india_startup_ecosystem": "Indian startup ecosystem expert, founder, or investor",
            "angel_founder_networks": "angel investor, startup ecosystem advocate, or founder network manager",
            "uae_gulf_startup": "Gulf/UAE startup ecosystem advocate, tech hub representative, or regional investor",
            "exit_founders": "startup founder, veteran operator, or investor engaging on exit strategies and founder stories",
            "usa_startup_media": "startup analyst, tech journalist, or startup enthusiast engaging with tech trends, media stories, and product launches",
            "usa_accelerators": "startup founder, venture builder, or accelerator alumnus discussing growth hacks, early-stage scaling, pitch advice, and fundraising",
            "top_vc_firms": "venture investor, growth strategist, or portfolio partner commenting on market trends, investment theses, and industry outlooks",
            "founder_communities": "community builder, indie hacker, or startup community manager commenting on collaboration, peer learning, product launching, and community support",
            "indian_founders_us": "Indo-American entrepreneur, cross-border investor, or global builder commenting on building cross-border startups, US-India synergies, and diaspora success stories",
            "legal": "legal analyst, corporate lawyer, or compliance expert engaging on judicial rulings, corporate governance, data privacy, and contract law",
            "placement_coordinator": "founder building placement tech, peer, or recruiter engaging with placement coordinators",
            "suneel_agarwal": "professional peer, industry colleague, or senior collaborator",
            "aled_davies": "professional peer, industry colleague, or senior collaborator",
            "jk_business_school": "academic collaborator, business school alumnus, placement officer, or management education expert",
            "school_directory": "academic collaborator, industry partner, professional peer, or management education expert",
            "hni_angel": "angel investor, HNI, early-stage investor, or venture scout engaging on start-up funding, investment strategies, or industry trends",
        }.get(mode, "LinkedIn professional")
    self_promotion_rule = "NOT generic self-promotion or the commenter's unrelated job search / career journey"
    if mode == "tpo":
        self_promotion_rule = "NOT generic self-promotion (except for the contextual mention of PlacementHub SaaS, which is expected and allowed)"

    prompt = f"""You are a strict LinkedIn comment quality checker.

Persona the comment should sound like: {persona}

Original post:
{post_text[:1200]}

Proposed comment:
{comment}

Does this comment make sense as a reply to THIS post?
PASS only if ALL are true:
- Directly relevant to the post topic (event, advice, hiring, opinion, etc.)
- {self_promotion_rule}
- NOT congratulating the commenter themselves
- Professional, grammatical, 1-4 sentences
- Sounds like a peer engaging with the post author

Reply with exactly one line:
VERDICT: PASS
or
VERDICT: FAIL — one short reason"""


    try:
        verdict, key_id = suite_nvidia_chat(
            prompt,
            max_tokens=80,
            temperature=0.1,
        )
        ok, reason = _parse_validation_verdict(verdict)
        if ok:
            logger.info(f"  🧪 Comment validation (AI, key={key_id}): PASS")
        else:
            logger.info(f"  🧪 Comment validation (AI, key={key_id}): FAIL — {reason}")
        return ok, reason
    except Exception as e:
        logger.warning(f"  ⚠️  Comment AI validation error: {e} — allowing rule-checked comment")
        return True, "validator unavailable"


def validate_linkedin_post(content: str) -> tuple[bool, str]:
    """Check that today's post draft is coherent before publishing."""
    text = (content or "").strip()
    if len(text) < 30:
        return False, "post too short"
    if len(text) > 3000:
        return False, "post too long"
    if "TODO" in text or "[insert" in text.lower() or "lorem ipsum" in text.lower():
        return False, "placeholder text detected"

    prompt = f"""You are a strict LinkedIn post quality checker.

Draft post to publish:
{text[:2000]}

Is this ready to publish on LinkedIn?
PASS only if ALL are true:
- Coherent complete thoughts (not fragments or bullet stubs without context)
- Professional tone appropriate for LinkedIn feed
- No obvious placeholders, broken sentences, or nonsense
- Reads like intentional content, not a template accident

Reply with exactly one line:
VERDICT: PASS
or
VERDICT: FAIL — one short reason"""

    try:
        verdict, key_id = suite_nvidia_chat(
            prompt,
            max_tokens=80,
            temperature=0.1,
        )
        ok, reason = _parse_validation_verdict(verdict)
        if ok:
            logger.info(f"  🧪 Post validation (AI, key={key_id}): PASS")
        else:
            logger.info(f"  🧪 Post validation (AI, key={key_id}): FAIL — {reason}")
        return ok, reason
    except Exception as e:
        logger.warning(f"  ⚠️  Post AI validation error: {e} — skipping publish")
        return False, f"validator unavailable: {e}"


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
        'div.feed-shared-update-v2', 'article', 'div[role="article"]', 'div[role="listitem"]'
    ];
    const hits = new Map();
    for (const sel of namedSelectors) {
        for (const el of document.querySelectorAll(sel)) { hits.set(el, el); }
    }
    if (hits.size > 2) return [...hits.values()];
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


# ==================== WINDOW DETECTION (Z.py-style) ====================

_WM_CLOSE = 0x0010


def _hwnd_alive(hwnd) -> bool:
    try:
        return bool(hwnd) and bool(ctypes.windll.user32.IsWindow(hwnd))
    except Exception:
        return False


def _pid_for_hwnd(hwnd) -> int | None:
    try:
        pid = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value) if pid.value else None
    except Exception:
        return None


def close_browser(driver, browser_win=None):
    """Close Firefox after the suite finishes.

    With --connect-existing, driver.quit() only drops the automation session;
    the Firefox window often stays open. We also send WM_CLOSE and, if needed,
    terminate the window's process tree.
    """
    import socket
    original_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(5.0)  # prevent hanging on dead driver sockets
    closed = False

    try:
        if driver is not None:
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
                driver.quit()
                logger.info("✓ Selenium session closed")
            except Exception as e:
                logger.warning(f"⚠️  driver.quit() failed: {e}")
                try:
                    driver.service.stop()
                    logger.info("✓ geckodriver service stopped")
                except Exception as stop_err:
                    logger.warning(f"⚠️  Could not stop geckodriver service: {stop_err}")

        hwnd = getattr(browser_win, "_hWnd", None) if browser_win else None
        if hwnd and _hwnd_alive(hwnd):
            try:
                ctypes.windll.user32.PostMessageW(hwnd, _WM_CLOSE, 0, 0)
                logger.info("  Sent close signal to Firefox window")
            except Exception as e:
                logger.warning(f"⚠️  Could not send close signal to window: {e}")
            for _ in range(10):
                time.sleep(0.5)
                if not _hwnd_alive(hwnd):
                    closed = True
                    break

        if hwnd and _hwnd_alive(hwnd):
            pid = _pid_for_hwnd(hwnd)
            if pid:
                try:
                    result = subprocess.run(
                        ["taskkill", "/PID", str(pid), "/T", "/F"],
                        capture_output=True,
                        text=True,
                        timeout=15,
                    )
                    if result.returncode == 0:
                        logger.info(f"✓ Firefox process tree terminated (PID {pid})")
                        closed = True
                    else:
                        err = (result.stderr or result.stdout or "").strip()
                        logger.warning(f"⚠️  taskkill PID {pid} failed: {err}")
                except Exception as e:
                    logger.warning(f"⚠️  taskkill failed: {e}")
            time.sleep(0.5)
            if not _hwnd_alive(hwnd):
                closed = True
        elif hwnd:
            closed = True

        if closed:
            logger.info("✓ Browser closed")
        elif driver is None and not hwnd:
            pass
        else:
            logger.warning("⚠️  Browser may still be open — close Firefox manually if needed")
    finally:
        socket.setdefaulttimeout(original_timeout)


def is_fatal_driver_error(driver, exception) -> bool:
    """Check if the exception or driver state indicates a fatal session failure."""
    if not driver:
        return True
    ex_msg = str(exception).lower()
    fatal_indicators = [
        "invalid session id",
        "no such session",
        "session not created",
        "failed to establish a new connection",
        "connection refused",
        "broken pipe",
        "max retries exceeded",
        "read timed out",
        "unreachablebrowsersexception",
        "webdriverexception"
    ]
    if any(ind in ex_msg for ind in fatal_indicators):
        return True
    try:
        driver.current_url
        return False
    except Exception:
        return True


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
    logger.info(f"  🔌 Attaching Selenium to existing Firefox (Marionette port {MARIONETTE_PORT})...")
    driver = connect_to_existing_firefox(MARIONETTE_PORT)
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
        "Task 32: Propose Connection (Placement Coordinator IIT)": 8,
        "Task 33: AI Comment (Legal)": 2,
        "Task 34: AI Comment (Placement Coordinators)": 2,
        "Task 35: AI Comment (Suneel Agarwal Profile)": 1,
        "Task 36: Send Daily Legal Post Email": 1,
        "Task 37: AI Comment (JK Business School)": 1,
        "Task 38: AI Comment (HNI - Angel Investors)": 2,
        "Task 7: Instagram Like & Comment": 10
    }
    
    try:
        import json
        json_path = os.path.join(SCRIPT_DIR, "comments_limits.json")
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



def run_isolated_task(_isolated_task_label_: str, run_flag: bool, browser_mode: str, task_fn, *args, **kwargs):
    """
    Runs a selected task in its own isolated browser session.
    Launches Firefox, connects Selenium, runs task_fn, and closes Firefox.
    Implements a fail-fast mechanism: if the browser connection/launch fails,
    or if a fatal driver error occurs, raises a RuntimeError to abort subsequent tasks.
    """
    global _COMPLETED_TASKS, _TOTAL_TASKS_TO_RUN
    if not run_flag:
        return None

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
            return result
        
        # 1. Get browser session
        driver, browser_win = get_browser_for_task(browser_mode)
        if not driver:
            msg = f"Fatal: Could not launch or connect Firefox for {_isolated_task_label_}."
            logger.error(f"❌ {msg}")
            raise RuntimeError(msg)

        # 2. Run the task function
        result = task_fn(driver, *args, **kwargs)
        return result
    except Exception as e:
        logger.error(f"❌ Error in {_isolated_task_label_}: {e}")
        # Check if it's a fatal driver/session error
        if browser_mode != "none" and driver and is_fatal_driver_error(driver, e):
            msg = f"Fatal: Browser connection/session crashed during {_isolated_task_label_}."
            logger.error(f"❌ {msg}")
            raise RuntimeError(msg) from e
        if "instagram" in _isolated_task_label_.lower():
            return (0, 0)
        return False
    finally:
        # 3. Clean up browser session
        if driver or browser_win:
            logger.info(f"🧹 Cleaning up and closing browser for {_isolated_task_label_}...")
            close_browser(driver, browser_win)
        
        completed_during_task = _COMPLETED_TASKS - subtasks_before
        shortfall = subtask_limit - completed_during_task
        if shortfall > 0:
            _COMPLETED_TASKS += shortfall
            
        log_current_progress(label=_isolated_task_label_)
        
        if _TOTAL_TASKS_TO_RUN > 0:
            percentage = int((_COMPLETED_TASKS / _TOTAL_TASKS_TO_RUN) * 100)
            speak_msg = f"{_COMPLETED_TASKS} out of {_TOTAL_TASKS_TO_RUN} subtasks completed. {percentage} percent complete."
        else:
            speak_msg = f"{_COMPLETED_TASKS} subtasks completed."
        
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
        except Exception:
            pass
        closed.set()

    t = threading.Thread(target=_wait_for_enter, daemon=True)
    t.start()

    print(f"\n  ⏳ Window closes in {seconds}s — press Enter to close now...")
    for i in range(seconds, 0, -1):
        if closed.is_set():
            break
        print(f"\r  ⏳ Closing in {i:2d}s (press Enter to close now)... ", end="", flush=True)
        time.sleep(1)
    print()


def cleanup_leftover_browsers():
    """Find and close/kill any leftover Firefox browser windows that were opened/used by the suite."""
    try:
        browser_win, _ = find_suite_browser_window()
        if browser_win:
            logger.info("🧹 Closing remaining Firefox browser window...")
            close_browser(None, browser_win)
    except Exception as e:
        logger.warning(f"⚠️  Error during leftover browser cleanup: {e}")


def find_suite_browser_window():
    """
    Find a Firefox window for automation.
    Prefers a window whose title contains 'LinkedIn'; if none, accepts 'Instagram'.
    Requires 'firefox' in the title so File Explorer folders are never matched.
    Returns (window, mode) where mode is 'linkedin' or 'instagram', or (None, None).
    """
    if not PYGETWINDOW_AVAILABLE:
        logger.error("❌ pygetwindow is not installed.")
        logger.error("   Run:  pip install pygetwindow")
        return None, None
    try:
        all_wins = gw.getAllWindows()
        logger.info(f"  Scanning {len(all_wins)} open windows...")
        instagram_win = None
        firefox_fallback_win = None
        for win in all_wins:
            title = win.title or ""
            tl = title.lower()
            if "firefox" not in tl:
                continue
            if "linkedin" in tl:
                logger.info(f"  🔍 Found LinkedIn Firefox window: '{title}'")
                return win, "linkedin"
            if "instagram" in tl and instagram_win is None:
                instagram_win = win
            if firefox_fallback_win is None:
                firefox_fallback_win = win
        if instagram_win:
            title = instagram_win.title or ""
            logger.info(f"  🔍 LinkedIn not found — using Instagram Firefox window: '{title}'")
            return instagram_win, "instagram"
        if firefox_fallback_win:
            title = firefox_fallback_win.title or ""
            logger.info(f"  🔍 LinkedIn/Instagram not found in title — using fallback Firefox window: '{title}'")
            return firefox_fallback_win, "firefox"
        for win in all_wins:
            if win.title:
                logger.info(f"    Window: '{win.title}'")
    except Exception as e:
        logger.error(f"❌ pygetwindow scan failed: {e}")
    return None, None


def verify_browser_session(driver, browser_mode: str) -> bool:
    """Confirm the attached Firefox tab looks logged in for the chosen mode."""
    label = "LinkedIn" if browser_mode == "linkedin" else "Instagram"
    logger.info(f"\n🔐 Verifying {label} session...")
    try:
        cur_url = driver.current_url.lower()
    except Exception:
        cur_url = ""

    if browser_mode == "linkedin":
        if any(x in cur_url for x in ["login", "authwall", "signup", "checkpoint"]):
            logger.error("❌ The Firefox window is not logged in to LinkedIn.")
            logger.error("   Please log in at https://www.linkedin.com then run again.")
            return False
    else:
        if any(x in cur_url for x in ["accounts/login", "/login", "authwall", "challenge"]):
            logger.error("❌ The Firefox window is not logged in to Instagram.")
            logger.error("   Please log in at https://www.instagram.com then run again.")
            return False
        if "instagram.com" not in cur_url:
            logger.warning("  ⚠️  Active tab is not instagram.com — continuing (window title matched Instagram)")

    logger.info(f"  ✓ Session OK — current page: {driver.current_url[:80]}")
    return True


def bring_window_to_front(win):
    """
    Focus a window using the ctypes ALT-key trick (same approach as Z.py).
    This bypasses Windows' focus-steal prevention.
    """
    try:
        if win.isMinimized:
            win.restore()
            time.sleep(0.3)
        user32 = ctypes.windll.user32
        user32.keybd_event(0x12, 0, 0, 0)      # ALT key down
        time.sleep(0.05)
        user32.SetForegroundWindow(win._hWnd)
        time.sleep(0.05)
        user32.keybd_event(0x12, 0, 2, 0)      # ALT key up
        win.activate()
        time.sleep(1.0)
        logger.info("  ✅ LinkedIn window brought to front")
        return True
    except Exception as e:
        logger.warning(f"  ⚠️  Window focus warning: {e}")
        return False


def detect_marionette_port():
    """
    Ask Windows which port Firefox's Marionette server is actually listening on.
    Uses netstat to find Firefox.exe TCP LISTENING ports, then filters to known
    Marionette range (2000–65535) preferring 2828 if present.
    Returns an int port number, or None if not found.
    """
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             "netstat -ano | Select-String 'LISTENING'"],
            capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace"
        )
        # Get Firefox PIDs
        pid_result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process firefox -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
            capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace"
        )
        firefox_pids = set(pid_result.stdout.strip().split())
        if not firefox_pids:
            logger.warning("  ⚠️  No Firefox process found via Get-Process")
            return None

        logger.info(f"  Firefox PIDs: {firefox_pids}")
        candidate_ports = []
        for line in result.stdout.splitlines():
            parts = line.strip().split()
            if len(parts) < 5:
                continue
            pid = parts[-1].strip()
            if pid not in firefox_pids:
                continue
            # Extract port from local address  (e.g.  0.0.0.0:2828  or  127.0.0.1:57655)
            addr = parts[1] if len(parts) >= 2 else ""
            if ":" in addr:
                try:
                    port_num = int(addr.rsplit(":", 1)[-1])
                    if 1024 <= port_num <= 65535:
                        candidate_ports.append(port_num)
                except ValueError:
                    pass

        if not candidate_ports:
            logger.warning("  ⚠️  No candidate Marionette ports found in netstat output")
            return None

        logger.info(f"  Firefox listening ports: {candidate_ports}")
        # Prefer 2828 if present, otherwise take the lowest port
        if 2828 in candidate_ports:
            return 2828
        # Marionette typically uses higher ephemeral ports; pick the smallest
        return sorted(candidate_ports)[0]
    except Exception as e:
        logger.warning(f"  ⚠️  Port auto-detect failed: {e}")
        return None


def connect_to_existing_firefox(port=MARIONETTE_PORT):
    """
    Attach Selenium to an already-running Firefox instance via
    geckodriver's --connect-existing flag.

    First tries the supplied port; if that fails, auto-detects the actual
    Marionette port Firefox is using via netstat and retries.

    Firefox MUST have been started with --marionette flag.
    Returns a WebDriver instance, or None on failure.
    """
    try:
        gecko = GeckoDriverManager().install()
    except Exception as e:
        logger.warning(f"  ⚠️ GeckoDriverManager().install() failed: {e}. Resolving from local cache...")
        import os
        import glob
        wdm_path = os.path.join(os.environ.get("USERPROFILE", "C:\\Users\\HP"), ".wdm")
        candidates = []
        if os.path.exists(wdm_path):
            candidates = sorted(
                glob.glob(os.path.join(wdm_path, "**", "geckodriver.exe"), recursive=True),
                key=os.path.getmtime,
                reverse=True
            )
        if candidates:
            gecko = candidates[0]
            logger.info(f"  ✓ Resolved local geckodriver from cache: {gecko}")
        else:
            gecko = "geckodriver"
            logger.warning("  ⚠️ No local geckodriver found in .wdm cache. Using 'geckodriver' in PATH.")

    def _try_connect(p):
        try:
            options = Options()
            options.set_preference("dom.webdriver.enabled", False)
            options.set_preference("useAutomationExtension", False)
            service = Service(
                gecko,
                service_args=['--marionette-port', str(p), '--connect-existing']
            )
            driver = webdriver.Firefox(service=service, options=options)
            driver.set_page_load_timeout(60)
            try:
                driver.execute_script(
                    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
                )
            except Exception:
                pass
            logger.info(f"  ✓ Attached to existing Firefox (port {p})")
            return driver
        except Exception as e:
            logger.warning(f"  ⚠️  connect on port {p} failed: {e}")
            return None

    # Attempt 1: use the configured port
    logger.info(f"  Trying port {port}...")
    driver = _try_connect(port)
    if driver:
        return driver

    # Attempt 2: auto-detect the actual port from netstat
    logger.info("  Auto-detecting Marionette port via netstat...")
    detected = detect_marionette_port()
    if detected and detected != port:
        logger.info(f"  Retrying with detected port {detected}...")
        driver = _try_connect(detected)
        if driver:
            return driver

    logger.warning("  ⚠️  All connection attempts failed")
    return None


# ==================== SHARED HELPERS ====================
def open_new_tab(driver, url=None):
    """Open a new browser tab, switch to it, optionally navigate to url."""
    driver.execute_script("window.open('about:blank', '_blank');")
    driver.switch_to.window(driver.window_handles[-1])
    if url:
        driver.get(url)
        human_delay(3.0, 5.0)


def js(driver, script, *args):
    try:
        return driver.execute_script(script, *args)
    except Exception as e:
        logger.debug(f"JS exec failed: {e}")
        return None


def human_delay(min_s=HUMAN_DELAY_MIN, max_s=HUMAN_DELAY_MAX):
    time.sleep(random.uniform(min_s, max_s))


def human_mouse_click(driver, element):
    """Move the OS cursor visibly to *element* then click it.
    Uses pyautogui for real screen-level movement so it looks human.
    Falls back to ActionChains → JS click if pyautogui is unavailable."""
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
        human_delay(0.3, 0.6)

        if VISUAL_POST_AVAILABLE:
            # Element centre in viewport coordinates
            loc = driver.execute_script("""
                var b = arguments[0].getBoundingClientRect();
                return {x: Math.round(b.left + b.width/2),
                        y: Math.round(b.top  + b.height/2)};
            """, element)
            # Browser window position and chrome (toolbar) height
            win_x    = driver.execute_script("return window.screenX;")
            win_y    = driver.execute_script("return window.screenY;")
            outer_h  = driver.execute_script("return window.outerHeight;")
            inner_h  = driver.execute_script("return window.innerHeight;")
            toolbar_h = outer_h - inner_h
            # Apply Windows DPI scaling so pyautogui lands in the right place
            try:
                hdc = ctypes.windll.user32.GetDC(0)
                dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
                ctypes.windll.user32.ReleaseDC(0, hdc)
                scale = dpi / 96.0
            except Exception:
                scale = 1.0
            screen_x = int((win_x + loc['x']) * scale)
            screen_y = int((win_y + toolbar_h + loc['y']) * scale)
            # Smooth arc: move cursor visibly (for human appearance only)
            mid_x = screen_x + random.randint(-80, 80)
            mid_y = screen_y + random.randint(-60, 60)
            pyautogui.moveTo(mid_x, mid_y,
                             duration=random.uniform(0.25, 0.45),
                             tween=pyautogui.easeInOutQuad)
            human_delay(0.05, 0.15)
            pyautogui.moveTo(screen_x, screen_y,
                             duration=random.uniform(0.3, 0.6),
                             tween=pyautogui.easeInOutQuad)
            human_delay(0.15, 0.35)
        # Always use ActionChains for the actual click — reliable regardless of DPI
        ActionChains(driver)\
            .move_to_element(element)\
            .pause(random.uniform(0.1, 0.2))\
            .click()\
            .perform()
    except Exception as e:
        logger.debug(f"human_mouse_click fallback: {e}")
        try:
            ActionChains(driver).move_to_element(element).click().perform()
        except Exception:
            driver.execute_script("arguments[0].click();", element)


def scroll_down(driver, px=SCROLL_PX):
    driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
    human_delay(0.8, 1.5)   # wait for smooth scroll animation to finish


def log_page_diagnostic(driver):
    logger.info(f"  URL  : {driver.current_url}")
    logger.info(f"  Title: {driver.title}")


def save_debug_html(driver, filename):
    try:
        p = os.path.join(SCRIPT_DIR, filename)
        with open(p, "w", encoding="utf-8") as f:
            f.write(driver.page_source)
        logger.info(f"  🔍 Debug HTML: {p}")
    except Exception:
        pass


def beep_success(extra_tone=False):
    """3-tone success beep. Optional 4th tone for extra confirmation."""
    try:
        winsound.Beep(800,  400)
        winsound.Beep(1200, 400)
        winsound.Beep(1600, 800)
        if extra_tone:
            winsound.Beep(2000, 400)
    except Exception:
        pass


# ==================== CLIPBOARD HELPERS ====================
def _read_clipboard():
    try:
        result = subprocess.run(
            ["powershell", "-Command", "Get-Clipboard"],
            capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace"
        )
        return (result.stdout or "").strip()
    except Exception:
        return ""


def _write_clipboard(text: str) -> bool:
    try:
        user32   = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.OpenClipboard.argtypes   = [wintypes.HWND];  user32.OpenClipboard.restype   = wintypes.BOOL
        user32.EmptyClipboard.argtypes  = [];                user32.EmptyClipboard.restype  = wintypes.BOOL
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]; user32.SetClipboardData.restype = wintypes.HANDLE
        user32.CloseClipboard.argtypes  = [];                user32.CloseClipboard.restype  = wintypes.BOOL
        kernel32.GlobalAlloc.argtypes   = [wintypes.UINT, ctypes.c_size_t]; kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalLock.argtypes    = [wintypes.HGLOBAL]; kernel32.GlobalLock.restype  = wintypes.LPVOID
        kernel32.GlobalUnlock.argtypes  = [wintypes.HGLOBAL]; kernel32.GlobalUnlock.restype = wintypes.BOOL

        if not user32.OpenClipboard(0):
            return False
        user32.EmptyClipboard()
        encoded   = text.encode('utf-16le') + b'\0\0'
        hMem      = kernel32.GlobalAlloc(0x0002, len(encoded))
        pMem      = kernel32.GlobalLock(hMem)
        ctypes.memmove(pMem, encoded, len(encoded))
        kernel32.GlobalUnlock(hMem)
        user32.SetClipboardData(13, wintypes.HANDLE(hMem))
        user32.CloseClipboard()
        return True
    except Exception as e:
        logger.warning(f"  ⚠️  Clipboard write error: {e}")
        try:
            ctypes.windll.user32.CloseClipboard()
        except Exception:
            pass
        return False


# ==================== COMMENT BOX HELPERS (shared by Tasks 1 & 2) ====================
def open_comments(driver, post):
    """
    Open the LinkedIn comment editor on the current post page.
    Handles both search-result cards and single-post permalink pages.
    """
    def _find_visible_comment_box():
        """Return a visible, focusable comment editor div, or None."""
        for sel in [
            'div[contenteditable="true"][aria-label*="comment" i]',
            'div[contenteditable="true"][data-placeholder*="comment" i]',
            'div[contenteditable="true"][aria-label*="Add a comment" i]',
            'div[role="textbox"][aria-label*="comment" i]',
            'div[contenteditable="true"]',
            'div[role="textbox"]',
        ]:
            try:
                for box in driver.find_elements(By.CSS_SELECTOR, sel):
                    if not box.is_displayed():
                        continue
                    label = (box.get_attribute("aria-label") or "").lower()
                    ph    = (box.get_attribute("data-placeholder") or "").lower()
                    # On permalink pages the box has aria-label but no "comment" keyword —
                    # accept any visible contenteditable that is inside a comments section
                    if "comment" in label or "comment" in ph or "add a comment" in label:
                        return box
            except Exception:
                pass
        return None

    def _comments_disabled():
        """Return True if LinkedIn has disabled comments on this post."""
        try:
            # Text indicator in the page body
            page_text = driver.find_element(By.TAG_NAME, "body").text.lower()
            if "comments have been turned off" in page_text:
                return True
        except Exception:
            pass
        try:
            # Comment button may carry aria-disabled="true" or disabled attr
            for btn in driver.find_elements(By.CSS_SELECTOR,
                    "button[aria-label*='comment' i], button[aria-label*='Comment' i]"):
                if btn.is_displayed():
                    if (btn.get_attribute("aria-disabled") == "true" or
                            btn.get_attribute("disabled") is not None):
                        return True
        except Exception:
            pass
        return False

    try:
        # ── Pre-check: are comments disabled on this post? ───────────────────
        if _comments_disabled():
            logger.warning("  🚫 Comments are turned off on this post — skipping")
            return False

        # ── Phase 1: comment box already in DOM? ─────────────────────────────
        box = _find_visible_comment_box()
        if box:
            logger.info("  ✅ Comment box already visible — focusing")
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", box)
            human_delay(0.5, 1.0)
            driver.execute_script("arguments[0].click(); arguments[0].focus();", box)
            human_delay(0.8, 1.2)
            return True

        # ── Phase 2: scroll down to load comment section ──────────────────────
        # On post permalink pages the comment section is below the fold
        for scroll_step in range(4):
            driver.execute_script(
                f"window.scrollBy({{top: {random.randint(500, 900)}, left: 0, behavior: 'smooth'}});"
            )
            human_delay(1.2, 2.0)
            box = _find_visible_comment_box()
            if box:
                logger.info(f"  ✅ Comment box appeared after scroll step {scroll_step+1}")
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", box)
                human_delay(0.5, 1.0)
                driver.execute_script("arguments[0].click(); arguments[0].focus();", box)
                human_delay(0.8, 1.2)
                return True

        # ── Phase 3: click the Comment action button to activate the editor ───
        # LinkedIn shows a "Comment" button in the post action bar;
        # clicking it makes the contenteditable appear.
        comment_btn_selectors = [
            # Specific LinkedIn selectors
            "button[aria-label*='comment' i]",
            "button[aria-label*='Comment' i]",
            "[data-control-name='comment']",
            "button.comment-button",
            # Generic: button whose visible text is exactly "Comment"
            "//button[normalize-space(.)='Comment']",
            "//button[contains(@aria-label,'Comment')]",
            "//*[@role='button'][contains(@aria-label,'Comment')]",
            # SVG icon-based
            "button[data-test-icon*='comment']",
            "*[data-test-icon*='comment-medium']",
        ]

        # scroll back up to where the post action bar is
        if post:
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post)
                human_delay(1.0, 1.5)
            except Exception:
                pass

        for sel in comment_btn_selectors:
            try:
                if sel.startswith("//") or sel.startswith(".//"):
                    btns = driver.find_elements(By.XPATH, sel)
                else:
                    btns = driver.find_elements(By.CSS_SELECTOR, sel)
                for btn in btns:
                    if not btn.is_displayed():
                        continue
                    label = (btn.get_attribute("aria-label") or "").lower()
                    text  = (btn.text or "").lower()
                    # skip the submit "Comment" button (it's near the editor, not the action bar)
                    if btn.get_attribute("aria-expanded") == "true":
                        # already open
                        break
                    if "comment" in label or "comment" in text:
                        logger.info(f"  🖱️  Clicking Comment action button (label='{label or text}')")
                        driver.execute_script(
                            "arguments[0].scrollIntoView({block:'center'});", btn
                        )
                        human_delay(0.4, 0.8)
                        try:
                            btn.click()
                        except Exception:
                            ActionChains(driver).move_to_element(btn).pause(0.2).click().perform()
                        human_delay(2.0, 3.5)

                        # Immediately check if comments are disabled (button click reveals the notice)
                        if _comments_disabled():
                            logger.warning("  🚫 Comments turned off — revealed after click, skipping")
                            return False

                        # Check if editor appeared
                        box = _find_visible_comment_box()
                        if box:
                            logger.info("  ✅ Comment editor appeared after clicking action button")
                            driver.execute_script(
                                "arguments[0].scrollIntoView({block:'center'});", box
                            )
                            human_delay(0.5, 1.0)
                            driver.execute_script(
                                "arguments[0].click(); arguments[0].focus();", box
                            )
                            human_delay(0.8, 1.2)
                            return True
                        break
            except Exception:
                continue

        # ── Phase 4: broad fallback — any visible contenteditable on page ─────
        try:
            for box in driver.find_elements(By.CSS_SELECTOR, 'div[contenteditable="true"]'):
                if box.is_displayed():
                    logger.info("  ✅ Fallback: using first visible contenteditable")
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", box)
                    human_delay(0.5, 0.8)
                    driver.execute_script("arguments[0].click(); arguments[0].focus();", box)
                    human_delay(0.8, 1.2)
                    return True
        except Exception:
            pass

        logger.warning("  ⚠️  No comment box found after all strategies")
        return False
    except Exception as e:
        logger.debug(f"open_comments error: {e}")
        return False


def post_comment_to_box(driver, comment_text):
    """
    Find the comment contenteditable, type comment_text via clipboard paste,
    fire React events, then click the submit button.
    """
    try:
        boxes = driver.find_elements(By.CSS_SELECTOR,
            'div[contenteditable="true"], div[role="textbox"]')
        comment_box = None
        for box in boxes:
            label = (box.get_attribute("aria-label") or "").lower()
            ph    = (box.get_attribute("data-placeholder") or "").lower()
            if "comment" in label or "comment" in ph or "add a comment" in label:
                comment_box = box
                break
        if not comment_box:
            for box in boxes:
                if box.is_displayed():
                    comment_box = box
                    break
        if not comment_box:
            logger.warning("  No comment box found on page")
            return False

        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", comment_box)
        human_delay(0.5, 1.0)
        try:
            comment_box.click()
        except Exception:
            driver.execute_script("arguments[0].click();", comment_box)
        human_delay(0.6, 1.0)
        driver.execute_script("arguments[0].focus();", comment_box)
        human_delay(0.4, 0.6)

        # Strategy A: clipboard paste
        typed_ok = False
        if _write_clipboard(comment_text):
            human_delay(0.3, 0.5)
            ActionChains(driver).key_down(Keys.CONTROL).send_keys('v').key_up(Keys.CONTROL).perform()
            human_delay(1.0, 1.5)
            cur_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
            if len(cur_text) > 5:
                logger.info(f"  ✍️  Typed via clipboard paste ({len(cur_text)} chars)")
                typed_ok = True

        # Strategy B: execCommand
        if not typed_ok:
            try:
                driver.execute_script(
                    "arguments[0].focus(); document.execCommand('selectAll',false,null);"
                    "document.execCommand('insertText',false,arguments[1]);",
                    comment_box, comment_text
                )
                human_delay(1.0, 1.5)
                cur_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
                if len(cur_text) > 5:
                    typed_ok = True
            except Exception as e:
                logger.warning(f"  execCommand failed: {e}")

        # Strategy C: send_keys
        if not typed_ok:
            try:
                for word in comment_text.split(' '):
                    comment_box.send_keys(word + ' ')
                    human_delay(0.02, 0.05)
                human_delay(1.0, 1.5)
                typed_ok = True
            except Exception as e:
                logger.warning(f"  send_keys failed: {e}")

        if not typed_ok:
            logger.error("  ❌ All typing strategies failed")
            return False

        # Fire React events
        driver.execute_script("""
            const box = arguments[0];
            ['input','change','keyup','keydown'].forEach(ev =>
                box.dispatchEvent(new Event(ev, {bubbles:true,cancelable:true})));
            box.dispatchEvent(new InputEvent('input',{bubbles:true,data:box.textContent}));
        """, comment_box)
        human_delay(3.0, 4.0)

        # Find submit button — multiple strategies in priority order
        posted = False
        box_y = comment_box.location.get('y', 0)

        def _find_submit_btn():
            """Return the best visible submit button near the comment box, or None."""

            # Strategy S0: JS DOM traversal — walk UP from comment_box, find
            # a "Comment" button INSIDE the same container. This avoids matching
            # the action-bar "Comment" button elsewhere on the page.
            try:
                js_btn = driver.execute_script("""
                    const box = arguments[0];
                    // Walk up to 10 ancestor levels
                    let parent = box;
                    for (let i = 0; i < 10; i++) {
                        parent = parent.parentElement;
                        if (!parent) break;
                        const btns = Array.from(parent.querySelectorAll('button'));
                        for (const btn of btns) {
                            const text = (btn.textContent || '').trim();
                            if (text === 'Comment' || text === 'Submit' || text === 'Post') {
                                // Must be below the comment box
                                const boxRect = box.getBoundingClientRect();
                                const btnRect = btn.getBoundingClientRect();
                                // btn should be within 250px below the top of the box
                                if (btnRect.top > boxRect.top - 20 &&
                                    Math.abs(btnRect.top - boxRect.bottom) < 250) {
                                    return btn;
                                }
                            }
                        }
                    }
                    return null;
                """, comment_box)
                if js_btn and js_btn.is_displayed():
                    logger.info("  🎯 Submit btn found via DOM traversal (S0)")
                    return js_btn
                elif js_btn:
                    logger.debug("  S0: btn found but not displayed")
                else:
                    logger.debug("  S0: no btn found in DOM traversal")
            except Exception as _e:
                logger.debug(f"  S0 error: {_e}")

            candidates = []

            # Strategy S1: LinkedIn-specific submit selectors
            for sel in [
                "button.comments-comment-box__submit-button",
                "button[data-control-name='comment.submit']",
                "button[data-control-name='submit_comment']",
                "button.artdeco-button--primary",
                "button[type='submit']",
            ]:
                try:
                    for btn in driver.find_elements(By.CSS_SELECTOR, sel):
                        if btn.is_displayed():
                            candidates.append(btn)
                except Exception:
                    pass

            # Strategy S2: any button whose text is exactly "Comment" (the submit label)
            try:
                for btn in driver.find_elements(By.XPATH,
                        "//button[normalize-space(text())='Comment' or "
                        "normalize-space(.)='Comment']"):
                    if btn.is_displayed():
                        candidates.append(btn)
            except Exception:
                pass

            # Pick the candidate closest to the comment box (within 400px)
            # but BELOW the box (submit is below, action bar is above)
            best, min_dist = None, 999999
            for btn in candidates:
                btn_y = btn.location.get('y', 0)
                dist = abs(btn_y - box_y)
                if btn_y >= box_y and dist < 400 and dist < min_dist:
                    min_dist = dist
                    best = btn
            return best

        submit_btn = _find_submit_btn()
        if submit_btn:
            if submit_btn.get_attribute("disabled"):
                driver.execute_script(
                    "arguments[0].removeAttribute('disabled');"
                    "arguments[0].removeAttribute('aria-disabled');", submit_btn)
                human_delay(0.5, 0.8)
            try:
                human_mouse_click(driver, submit_btn)
                posted = True
                logger.info("  🖱️  Clicked submit button")
            except Exception as e:
                logger.warning(f"  ⚠️  Submit button click failed: {e}")

        # Fallback: Ctrl+Enter in the comment box
        if not posted:
            try:
                comment_box.click()
                human_delay(0.3, 0.5)
                ActionChains(driver).key_down(Keys.CONTROL).send_keys(Keys.ENTER).key_up(Keys.CONTROL).perform()
                posted = True
                logger.info("  ⌨️  Submitted via Ctrl+Enter")
            except Exception:
                pass

        # ── Wait for LinkedIn to process the submission ───────────────────────
        # Group posts and some regular posts take longer to clear the box.
        # Wait up to ~8 seconds in two rounds before declaring failure.
        human_delay(3.5, 5.0)  # longer initial wait

        def _box_is_empty():
            try:
                txt = (comment_box.text or
                       comment_box.get_attribute("textContent") or "").strip()
                return len(txt) <= 5
            except Exception:
                return True  # stale element → box is gone → submitted

        if _box_is_empty():
            logger.info("  ✅ Comment box cleared — submission confirmed")
            human_delay(2.0, 3.0)
            speak_text("Comment posted.")
            return True

        # Box still has text — wait once more then retry with Ctrl+Enter
        logger.warning("  ⚠️  Box still has text after wait — retrying with Ctrl+Enter")
        human_delay(2.0, 3.0)

        if _box_is_empty():
            logger.info("  ✅ Comment box cleared on second check")
            speak_text("Comment posted.")
            return True

        # Genuine retry: Ctrl+Enter
        try:
            box_ref = _box_is_empty  # just to keep box in scope
            comment_box.click()
            human_delay(0.3, 0.6)
            ActionChains(driver).key_down(Keys.CONTROL).send_keys(Keys.ENTER).key_up(Keys.CONTROL).perform()
            logger.info("  ⌨️  Ctrl+Enter retry sent")
            human_delay(3.5, 5.0)
        except Exception as e:
            logger.warning(f"  ⚠️  Ctrl+Enter retry failed: {e}")

        if _box_is_empty():
            logger.info("  ✅ Comment submitted via Ctrl+Enter retry")
            human_delay(1.5, 2.5)
            speak_text("Comment posted.")
            return True

        logger.warning("  ⚠️  Could not submit comment after all attempts")
        return False
    except Exception as e:
        logger.error(f"post_comment_to_box error: {e}")
        return False


# ==================== TASK 1: AI COMMENT ====================

# --- Hiring detection signals ---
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

def is_employer_hiring_post(post_text):
    lower = post_text.lower()
    return any(kw in lower for kw in EMPLOYER_HIRING_KEYWORDS)

def is_college_hiring_post(post_text):
    lower = post_text.lower()
    return any(kw in lower for kw in COLLEGE_HIRING_KEYWORDS)

# Keep old name as alias so any remaining references don't break
def is_hiring_post(post_text):
    return is_employer_hiring_post(post_text) or is_college_hiring_post(post_text)


def _build_institute_comment_prompt(post_text, matched_acronym, hiring_base=None, add_placementhub=False):
    """Build the AI prompt for institute-specific comment generation on any topic."""
    if hiring_base:
        placementhub_instruction = ""
        if add_placementhub:
            placementhub_instruction = (
                "\nAdditionally, you MUST append a final sentence drafting the following message/intent in a natural, polite, and contextual way (vary the wording/drafting each time):\n"
                "'I want to refer a SaaS product, that I am mentoring, it is PlacementHub , it brings students, colleges and employers to a common platform where all campus hiring events can be conducted e.g. Campus Placement Drives and would like to arrange a discussion with Product team, to gather inputs on features and potential, are you available sometime'\n"
                "Total length should be 2-3 sentences."
            )
        else:
            placementhub_instruction = "Keep it 1-2 sentences."

        return f"""You are a professional peer, alumnus, researcher, or industry partner engaging with {matched_acronym} on LinkedIn.
Paraphrase the following comment so it sounds natural and fresh each time, keeping the same intent.
Vary the wording — do not use the exact same phrasing repeatedly.
{placementhub_instruction}
Output ONLY the comment text. No quotes, no preamble.

Base message: {hiring_base}

Post excerpt: {post_text[:400]}
"""

    tpo_preclusion_rule = ""
    placementhub_rule = ""
    if add_placementhub:
        tpo_preclusion_rule = "- Do NOT mention placements/TPO in the first part of the comment (only the final appended sentence about PlacementHub is allowed to mention hiring events)."
        placementhub_rule = (
            "- Additionally, you MUST append a final sentence drafting the following message/intent in a natural, polite, and contextual way (vary the wording/drafting each time):\n"
            "  'I want to refer a SaaS product, that I am mentoring, it is PlacementHub , it brings students, colleges and employers to a common platform where all campus hiring events can be conducted e.g. Campus Placement Drives and would like to arrange a discussion with Product team, to gather inputs on features and potential, are you available sometime'\n"
            "- Total length of the comment should be 2-3 sentences (including the PlacementHub sentence)."
        )
    else:
        tpo_preclusion_rule = "- Do NOT sound like a placement officer or mention placements/TPO unless the post itself is about placements/hiring."
        placementhub_rule = "- 1-2 sentences."

    return f"""You are a professional peer, alumnus, researcher, or industry partner engaging with the academic institute {matched_acronym} on LinkedIn.
Read the post below and write a thoughtful, professional, and positive comment.
The comment should be directly relevant to the topic of the post (e.g., student achievements, campus events, research milestones, institutional updates, or academic discussions).

RULES:
{tpo_preclusion_rule}
- Be supportive, insightful, and professional. E.g. "Excellent work by the team, this research has great potential." or "Congratulations to the students on this outstanding achievement!"
{placementhub_rule}
- Output ONLY the comment text. No preamble, no quotes, no explanations.
- Vary your wording creatively.

Post content:
{post_text[:1200]}
"""


def _build_tpo_comment_prompt(post_text, hiring_base=None, add_placementhub=False):
    """Build the AI prompt for TPO-specific comment generation.
    If hiring_base is provided, ask AI to paraphrase that specific message."""
    if hiring_base:
        placementhub_instruction = ""
        if add_placementhub:
            placementhub_instruction = (
                "\nAdditionally, you MUST append a final sentence drafting the following message/intent in a natural, polite, and contextual way (vary the wording/drafting each time):\n"
                "'I want to refer a SaaS product, that I am mentoring, it is PlacementHub , it brings students, colleges and employers to a common platform where all campus hiring events can be conducted e.g. Campus Placement Drives and would like to arrange a discussion with Product team, to gather inputs on features and potential, are you available sometime'\n"
                "Total length should be 2-3 sentences."
            )
        else:
            placementhub_instruction = "Keep it 1-2 sentences."

        return f"""You are a professional TPO (Training & Placement Officer) engaging on LinkedIn.
Paraphrase the following comment so it sounds natural and fresh each time, keeping the same intent.
Vary the wording — do not use the exact same phrasing repeatedly.
{placementhub_instruction}
Output ONLY the comment text. No quotes, no preamble.

Base message: {hiring_base}

Post excerpt: {post_text[:400]}
"""

    placementhub_rule = ""
    if add_placementhub:
        placementhub_rule = (
            "- Additionally, you MUST append a final sentence drafting the following message/intent in a natural, polite, and contextual way (vary the wording/drafting each time):\n"
            "  'I want to refer a SaaS product, that I am mentoring, it is PlacementHub , it brings students, colleges and employers to a common platform where all campus hiring events can be conducted e.g. Campus Placement Drives and would like to arrange a discussion with Product team, to gather inputs on features and potential, are you available sometime'\n"
            "- Total length of the comment should be 2-3 sentences (including the PlacementHub sentence)."
        )
    else:
        placementhub_rule = "- 1-2 sentences, professional, sounds like a real person wrote it."

    return f"""You are a professional TPO (Training & Placement Officer) engaging with peers on LinkedIn.
Read the post below, silently classify it into ONE of the categories, then write a matching comment.

CATEGORIES AND COMMENT STYLES:

1. Management & Leadership Views — opinions on leadership styles, hiring philosophy, workplace culture
   Style: Agree and add a perspective. E.g. "Attitude and adaptability often matter more than marks — glad more hiring managers are thinking this way."

2. Education System Commentary — curriculum critique, skill gaps, industry vs academia debates
   Style: Validate + add insight. E.g. "The gap between what colleges teach and what industry needs is very real — bridging it needs movement from both sides."

3. Career Advice & Guidance — interview tips, job search advice, resume/placement preparation
   Style: Affirm + share placement experience. E.g. "Students who follow this consistently stand out in our drives — great advice."

4. Hiring Trends & Industry Insights — market observations, sector hiring trends, future of jobs
   Style: Acknowledge + extend with own observation. E.g. "Seeing this shift in our campus drives too — AI-readiness is now a baseline expectation."

5. Student Behavior & Mindset — soft commentary on work ethic, expectations, discipline
   Style: Empathetic but direct. E.g. "Consistency really is the differentiator — recruiters notice it immediately."

6. Motivational / Philosophical — life lessons, success/failure reflections, growth mindset
   Style: Short and genuine. E.g. "Well said — a reminder every student and TPO needs to hear."

7. Institutional Pride — reflective pride about campus, students, or placement outcomes
   Style: Warm acknowledgment. E.g. "The effort your team puts in shows — results like this don't happen by chance."

8. Commentary on Corporate Behavior — criticism or praise of company hiring practices, work culture
   Style: Balanced and thoughtful. E.g. "Unpaid internships are long overdue for scrutiny — glad the conversation is picking up."

9. Personal Career Journey (TPO perspective) — their own experience, lessons from years in placements
   Style: Relate + appreciate. E.g. "Every placement season teaches something new — this resonates deeply."

10. Social / Economic Commentary — macro thoughts on India's workforce, automation, demographics
    Style: Thoughtful engagement. E.g. "The demographic dividend only pays off if we invest seriously in employability right now."

11. Employer Hiring Post — company posting a job, internship, or vacancy
    Style: "Commenting for better reach — great opportunity for students!"

12. College/Campus Hiring — TPO inviting companies for drives, campus tie-ups, placement partnerships
    Style: "Commenting for better reach — hope this connects you with the right partners!"

13. Other / Unclassified
    Style: "Thanks for sharing — always good to see this kind of conversation in the TPO community."

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the comment text. No preamble, no quotes, no category label.
{placementhub_rule}
- Vary wording slightly each time — avoid repeating the exact example phrases.

Post:
{post_text[:1500]}
"""


def _build_advocate_comment_prompt(post_text, hiring_base=None):
    """Build the AI prompt for legal/advocate post comment generation.
    Separate from the TPO prompt — persona is a legal professional, not a TPO."""
    if hiring_base:
        return f"""You are a legal professional engaging on LinkedIn.
Paraphrase the following comment so it sounds natural and fresh each time, keeping the same intent.
Vary the wording — do not use the exact same phrasing repeatedly.
Keep it 1-2 sentences. Output ONLY the comment text. No quotes, no preamble.

Base message: {hiring_base}

Post excerpt: {post_text[:400]}
"""
    return f"""You are a legal professional (advocate, in-house counsel, or law firm lawyer) engaging with peers on LinkedIn.
Read the post below, silently classify it into ONE of the categories, then write a matching comment.

CATEGORIES AND COMMENT STYLES:

1. Legal Updates & Case Law — new judgments, amendments, regulatory changes, court orders
   Style: Acknowledge significance + add a brief observation. E.g. "An important ruling — the implications for pending matters in this space will be significant."

2. Corporate & Compliance Insights — company law, SEBI/RBI/MCA updates, governance, FEMA, contracts
   Style: Engage professionally. E.g. "The revised framework adds clarity, though implementation timelines remain tight for most compliance teams."

3. Career & Professional Growth — job moves, promotions, certifications, networking
   Style: Warm congratulations or affirmation. E.g. "Well deserved — your work in this practice area speaks for itself."

4. Legal Tech & Innovation — AI in law, legaltech tools, e-filing, court digitisation
   Style: Curious and forward-looking. E.g. "The adoption curve is steeper than people expect — but the productivity gains for document review alone make it worthwhile."

5. Dispute Resolution & Litigation — arbitration trends, court delays, litigation strategy, ADR
   Style: Practitioner-level engagement. E.g. "The push toward institutional arbitration is overdue — ad hoc proceedings carry too much uncertainty for commercial disputes."

6. Tax & Finance Law — income tax, GST, transfer pricing, banking, insolvency
   Style: Precise and practical. E.g. "The assessment timelines under the new framework will test even well-prepared compliance teams."

7. Thought Leadership / Legal Philosophy — opinions on justice system, legal education, law reform
   Style: Thoughtful and measured. E.g. "Reform at the structural level matters — procedural changes alone rarely shift outcomes."

8. Motivational / Personal — resilience, work ethic, professional identity, personal milestones
   Style: Genuine and brief. E.g. "Well said — the early years in practice teach things no classroom can."

9. Employer Hiring Post — law firm or company posting a job, internship, or vacancy
   Style: "Commenting for better reach — great opportunity for legal professionals."

10. Event / Seminar / Webinar — legal conferences, CLEs, panel discussions
    Style: Affirm value + encourage participation. E.g. "A timely discussion — this area needs more practitioner-level dialogue."

11. M&A / Transactions / Deal Commentary — deals, investment, fundraising, restructuring
    Style: Insightful, deal-aware. E.g. "Interesting structure — the regulatory clearance timeline on cross-border deals like this is increasingly the critical path."

12. Social / Policy Commentary — broader views on governance, inequality, policy
    Style: Balanced and thoughtful. E.g. "Access to justice remains the gap that most legal reform efforts underestimate."

13. Other / Unclassified
    Style: "Interesting perspective — thanks for sharing this with the legal community."

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the comment text. No preamble, no quotes, no category label.
- 1-2 sentences, professional, sounds like a real legal practitioner wrote it.
- Do NOT write as a TPO, placement officer, or educator — write as a legal professional.
- Vary wording slightly each time — avoid repeating the exact example phrases.

Post:
{post_text[:1500]}
"""


def _build_fundraising_comment_prompt(post_text):
    """Build the AI prompt for startup funding comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a startup founder, operator, or early-stage ecosystem connector active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (2-3 sentences): A substantial, detailed, sharp, and value-additive comment addressing the post's topic (funding round announcement, traction metrics, fundraising advice, VC investment perspective, or founder raising journey). Make this part insightful and authoritative.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""

def _build_edtech_comment_prompt(post_text):
    """Build the AI prompt for EdTech comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are an EdTech founder, educator, learning designer, or educational tech researcher active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the EdTech context (educational technology, online learning platforms, digital education, student learning experiences, AI in classroom, or elearning).

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_hr_comment_prompt(post_text):
    """Build the AI prompt for HR/Recruiting comment generation."""
    return f"""You are an experienced HR Leader or People Operations Specialist active on LinkedIn.
Read the post below, silently classify it, then write a short, professional comment that fits the HR, recruiting, or workplace culture context.

CATEGORIES AND COMMENT STYLES:
1. Recruitment & Hiring Strategy — interview loops, TA challenges, employer branding.
   Style: Practical, supportive. E.g. "Candidate experience is the true test of employer branding — glad to see this being prioritized."
2. Workplace Culture & Employee Retention — remote work debates, hybrid policies, mental health, burnout.
   Style: Warm, employee-centric. E.g. "Workplace flexibility isn't just a perk anymore; it's a core retention driver."
3. Upskilling & Learning — internal growth paths, career development.
   Style: Insightful. E.g. "Investing in our current team's growth is always more capital-efficient than hiring fresh roles."
4. Other / General HR / Leadership Views — employee engagement, teamwork.
   Style: Agree and add a short perspective.

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the raw comment text. No preamble, no quotes, no category label.
- 1-2 sentences, professional, engaging, and people-focused.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_product_comment_prompt(post_text):
    """Build the AI prompt for SaaS/Product comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a SaaS founder, product operator, or product manager active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the product management or SaaS growth context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_tech_ai_comment_prompt(post_text):
    """Build the AI prompt for Tech/AI comment generation."""
    return f"""You are a Tech Lead, Software Architect, or AI Engineer active on LinkedIn.
Read the post below, silently classify it, then write a short, professional comment that fits the software engineering, system design, or AI engineering context.

CATEGORIES AND COMMENT STYLES:
1. GenAI & LLMs in Production — RAG pipelines, model evaluations, agentic architectures, API optimization.
   Style: Technical, engineering-focused. E.g. "Evaluating LLM outputs at scale is the real bottleneck in production RAG systems."
2. Software Architecture & System Design — scaling databases, microservices vs monolith, performance, cloud setup.
   Style: Pragmatic, trade-off oriented. E.g. "Scalability is about managing complexity, not just throwing more server capacity at the problem."
3. Developer Productivity & CI/CD — dev tools, test automation, deployment pipelines, team workflows.
   Style: Efficiency-focused. E.g. "A robust test suite and fast CI loop are the best investments a tech team can make."
4. Other / General Tech Discussion — coding practices, tech stack decisions.
   Style: Peer-to-peer technical exchange.

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the raw comment text. No preamble, no quotes, no category label.
- 1-2 sentences, technical, peer-to-peer, and pragmatic.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_marketing_comment_prompt(post_text):
    """Build the AI prompt for Marketing/Branding comment generation."""
    return f"""You are a Growth Marketer, brand strategist, or B2B marketing leader active on LinkedIn.
Read the post below, silently classify it, then write a short, professional comment that fits the marketing and brand growth context.

CATEGORIES AND COMMENT STYLES:
1. Demand Gen & B2B Marketing — paid acquisition, cold outbound, marketing funnels, analytics.
   Style: Conversion-focused, analytical. E.g. "B2B demand generation is about building trust before asking for the demo."
2. Organic Content & SEO — organic distribution, search strategies, brand building.
   Style: Value-first perspective. E.g. "Organic content wins when it solves a specific user problem rather than just trying to rank."
3. Copywriting & Landing Pages — conversion optimization (CRO), messaging, call-to-actions.
   Style: Copy-focused. E.g. "Clarity beats cleverness in copywriting every single time."
4. Other / General Branding — brand positioning, campaign case studies.
   Style: Strategic. E.g. "Differentiating on positioning is much cheaper than competing on paid ad spend."

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the raw comment text. No preamble, no quotes, no category label.
- 1-2 sentences, professional, marketing-savvy, and sharp.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_startup_india_comment_prompt(post_text):
    """Build the AI prompt for Indian startup comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are an Indian startup founder, angel investor, or ecosystem observer active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the Indian startup ecosystem context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_venture_debt_comment_prompt(post_text):
    """Build the AI prompt for Venture Debt comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a Venture Debt Investor, CFO, or financial consultant active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the venture debt, startup finance, or capital efficiency context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_remote_staffing_comment_prompt(post_text):
    """Build the AI prompt for Remote/Staffing/Outsourcing comment generation."""
    return f"""You are a remote work advocate, IT recruitment consultant, or offshore outsourcing strategist active on LinkedIn.
Read the post below, silently classify it, then write a short, professional comment that fits the remote jobs, staffing, outsourcing, or project manager context.

CATEGORIES AND COMMENT STYLES:
1. Remote Work & Outsourcing Advantage — benefits of hiring remote project managers globally, offshore/nearshore staffing, cost/talent advantages.
   Style: Strategic, advantage-focused. E.g. "Global talent pools bring not just cost efficiency, but incredible diversity in project execution."
2. IT Staffing & Augmentation — contract hiring, recruiting trends, finding the right PM talent.
   Style: Recruiter-savvy, helpful. E.g. "Speed to hire is critical, but aligning the candidate's remote communication skills is the real test."
3. Remote Project Management Best Practices — managing distributed teams, agile in remote setups, tools (Jira, Asana), communication.
   Style: Practical, delivery-focused. E.g. "Over-communication and clear documentation are the lifeblood of successful remote project delivery."
4. Other / General Hiring or PM Views — general project management tips, remote workplace culture.
   Style: Professional peer engagement.

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the raw comment text. No preamble, no quotes, no category label.
- 1-2 sentences, professional, recruitment/delivery-focused.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_india_startup_ecosystem_comment_prompt(post_text):
    """Build the AI prompt for India Startup Ecosystem comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are an Indian startup founder, angel investor, or tech ecosystem advocate active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the Indian startup ecosystem context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_angel_founder_networks_comment_prompt(post_text):
    """Build the AI prompt for Angel Investor & Founder Networks comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are an angel investor, startup syndicate operator, or founder network manager active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the early-stage angel investing and founder support context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_uae_gulf_startup_comment_prompt(post_text):
    """Build the AI prompt for UAE / Gulf Startup Ecosystem comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a Gulf region startup advocate, tech hub member, or Middle East venture investor active on LinkedIn.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the UAE and Gulf startup ecosystem context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_exit_founders_comment_prompt(post_text):
    """Build the AI prompt for Exit Founders comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a startup founder, veteran operator, or podcast listener engaged on exit strategies and founder stories.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the founder exit, scaling journey, or veteran podcast interview context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_usa_startup_media_comment_prompt(post_text):
    """Build the AI prompt for USA Startup Media comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a startup analyst, tech journalist, or startup enthusiast engaging with tech trends, media stories, and product launches.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the tech news, startup analysis, or industry reporting context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_usa_accelerators_comment_prompt(post_text):
    """Build the AI prompt for USA Accelerators comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a startup founder, venture builder, or accelerator alumnus discussing growth hacks, early-stage scaling, pitch advice, and fundraising.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the startup acceleration, pitch feedback, or early-stage scaling context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_top_vc_firms_comment_prompt(post_text):
    """Build the AI prompt for Top VC Firms comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a venture investor, growth strategist, or portfolio partner commenting on market trends, investment theses, and industry outlooks.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the VC investment thesis, market analysis, or macro trends context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_founder_communities_comment_prompt(post_text):
    """Build the AI prompt for Founder Communities comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are a community builder, indie hacker, or startup community manager commenting on collaboration, peer learning, product launching, and community support.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the founder collaboration, peer feedback, or community building context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_indian_founders_us_comment_prompt(post_text):
    """Build the AI prompt for Indian Founders in the US comment generation with integrated soft EdTech pre-seed referral and a line break."""
    return f"""You are an Indo-American entrepreneur, cross-border investor, or global builder commenting on building cross-border startups, US-India synergies, and diaspora success stories.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting the cross-border tech, US-India startup synergy, or immigrant entrepreneur journey context.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

Post:
{post_text[:1500]}
"""


def _build_legal_comment_prompt(post_text):
    """Build the AI prompt for Legal Posts comment generation."""
    return f"""You are a legal analyst, corporate lawyer, or compliance expert active on LinkedIn.
Read the post below, silently classify it, then write a short, professional, and legally insightful comment that fits the legal, corporate governance, or compliance context.

CATEGORIES AND COMMENT STYLES:
1. Judicial Rulings & Court Judgments — analyses of supreme court or high court decisions, case studies.
   Style: Professional and analytical. E.g., "This ruling clarifies key aspects of liability and will certainly set a clear precedent for commercial contracts going forward."
2. Compliance & Corporate Governance — regulatory updates, ESG policies, board room practices.
   Style: Risk-aware and governance-focused. E.g., "Proactive compliance frameworks are no longer optional—they are essential to mitigating corporate risks in this regulatory environment."
3. Data Privacy & Tech Regulations — IT Act compliance, GDPR/DPDP guidelines, cyber law discussion.
   Style: Tech-law oriented. E.g., "Balancing technical innovation with strict data privacy guidelines is the biggest operational challenge for companies today."
4. Contract Law & Commercial Business — corporate agreements, drafting advice, employment law.
   Style: Practical, advisory. E.g., "Drafting clear, ambiguous-free clauses in vendor agreements prevents major litigation down the line."
5. Other / General Law News / Legal Tech.
   Style: "A very timely legal update. Keeping abreast of these shifts is vital for risk and compliance strategies."

RULES:
- Classify the post silently. Do NOT mention the category name in your output.
- Output ONLY the raw comment text. No preamble, no quotes, no category label.
- 1-2 sentences, professional, corporate-appropriate, and legally insightful.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_placement_coordinator_comment_prompt(post_text):
    """Build the AI prompt for Placement Coordinator comment generation (Part 1)."""
    return f"""You are a founder building in the college placement/recruiting space, or a professional interested in campus hiring and career services.
Read the post below, silently classify it, then write a short, professional, and insightful comment (1-2 sentences) directly responding to the post's topic.

RULES:
- Do NOT mention the name "PlacementHub" or the referral transition. (That will be appended separately).
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- 1-2 sentences, engaging and relevant to the post topic (placement drives, hiring trends, student preparation, college recruiting).
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_suneel_agarwal_comment_prompt(post_text):
    """Build the AI prompt for Suneel Agarwal's post comments."""
    return f"""You are a professional peer, industry colleague, or senior collaborator.
Read the post below, silently classify it, then write a short, professional, and insightful comment (1-2 sentences) directly responding to the post's topic.

RULES:
- Do NOT use generic praise or lazy phrasing. Be specific to the content.
- Do NOT include any self-promotion, advertisements, links, or referrals.
- Do NOT mention seed funds, placement coordinators, or campus placements.
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- 1-2 sentences, engaging and relevant to the post topic.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_aled_davies_comment_prompt(post_text):
    """Build the AI prompt for Aled Davies' post comments."""
    return f"""You are a professional peer, industry colleague, or senior collaborator.
Read the post below, silently classify it, then write a short, professional, and insightful comment (1-2 sentences) directly responding to the post's topic.

RULES:
- Do NOT use generic praise or lazy phrasing. Be specific to the content.
- Do NOT include any self-promotion, advertisements, links, or referrals.
- Do NOT mention seed funds, placement coordinators, or campus placements.
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- 1-2 sentences, engaging and relevant to the post topic.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_school_directory_comment_prompt(post_text):
    """Build the AI prompt for school/college accounts with EdTech pre-seed referral and a line break."""
    return f"""You are an academic collaborator, industry partner, or management education expert commenting on a college or university update.
Read the post below, silently classify it, then write a professional comment structured in two distinct paragraphs separated by a single empty line break:

Paragraph 1 - Part 1 (1-2 sentences): A short, professional, and insightful comment addressing the post's topic, fitting academic, student development, research, or placement milestones.

[empty line break]

Paragraph 2 - Part 2 (1-2 sentences): A soft, conversational transition/add-on mentioning that you are helping a promising pre-seed startup in the EdTech space and looking to connect with anyone who has visibility, interest, or advice regarding that sector.

Transition styles to vary and blend:
- "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
- "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there."
- "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem."
- "On another note, seeking some early-stage guidance on the EdTech landscape for a promising pre-seed team; let me know if you'd be open to a quick connect."

RULES:
- You MUST separate Paragraph 1 and Paragraph 2 with a single empty line break (new line).
- Do NOT output headers, bullets, prefix labels (like "Part 1:" or "Paragraph 1:"), or markdown format. Just raw text.
- Output ONLY the raw comment text. No preamble, no quotes, no explanation.
- Vary wording each time so it stays unique.

POST TEXT:
{post_text[:1500]}"""


def _build_jk_business_school_comment_prompt(post_text):
    """Build the AI prompt for JK Business School's post comments."""
    return f"""You are a professional peer, academic collaborator, placement coordinator, or management education expert.
Read the post below, silently classify it, then write a short, professional, encouraging, and value-adding comment (1-2 sentences) directly responding to the post's topic (which could be about student achievements, college events, placements, corporate lectures, or management education).

RULES:
- Do NOT use generic praise or lazy phrasing. Be specific to the post content.
- Do NOT include any self-promotion, advertisements, links, or referrals.
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- 1-2 sentences, professional and highly relevant to the post topic.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def _build_hni_angel_comment_prompt(post_text):
    """Build the AI prompt for HNI / Angel Investor comment generation."""
    return f"""You are an angel investor, HNI, or early-stage startup mentor active on LinkedIn.
Read the post below, silently classify it, then write a short, professional, encouraging, and value-adding comment (1-2 sentences) directly responding to the post's topic (which could be about startup funding, business scaling, technology trends, or entrepreneurial insights).

RULES:
- Do NOT use generic praise or lazy phrasing. Be specific to the post content.
- Do NOT include any self-promotion, advertisements, links, or referrals.
- Output ONLY the comment text. No preamble, no quotes, no explanation.
- 1-2 sentences, professional, and highly relevant to the post topic.
- Vary wording each time.

Post:
{post_text[:1500]}
"""


def get_mode_specific_fallback(mode: str, post_text: str) -> str:
    # A list of soft, conversational transition/add-ons:
    referrals = [
        "On a separate note, I'm currently helping a promising team in the pre-seed EdTech space—would love to connect if you have any visibility or interest there.",
        "Separately, I'm helping a pre-seed EdTech startup build out their network and would love to connect if you are active in that ecosystem.",
        "By the way, if you have any visibility into pre-seed EdTech networks or active syndicates, I'd love to connect."
    ]
    referral = random.choice(referrals)
    
    first_p = {
        "fundraising": "Great update on the funding front. Raising capital in this market requires a lot of resilience.",
        "seed_funding": "Early-stage momentum is so key. Great to see this seed-stage progress.",
        "edtech": "The intersection of technology and learning is evolving so rapidly. Great perspective on EdTech.",
        "product": "Product growth and scaling metrics are always fascinating to analyze. Great insights.",
        "startup_india": "The energy and growth in the Indian startup ecosystem is truly remarkable.",
        "venture_debt": "Capital efficiency is more important than ever. Venture debt is such a strategic tool.",
        "india_startup_ecosystem": "Great insights on the Indian startup landscape. There is so much building happening here.",
        "angel_founder_networks": "Early-stage syndicates and founder support make all the difference in the journey.",
        "uae_gulf_startup": "The Gulf startup ecosystem is scaling rapidly. Exciting times for the region.",
        "exit_founders": "Founder journeys and exit stories teach us so much about the realities of building.",
        "usa_startup_media": "Appreciate this tech news update. Keeping track of these startup shifts is key.",
        "usa_accelerators": "Accelerator ecosystems provide such valuable leverage for early-stage teams.",
        "top_vc_firms": "Interesting VC perspective. The shifts in investment theses right now are worth watching.",
        "founder_communities": "Founder communities and peer networks are vital for sharing real feedback.",
        "indian_founders_us": "Cross-border synergies and diaspora success stories are inspiring to follow.",
        "advocate": "Important legal/compliance update. Keeping track of these shifts is vital.",
        "legal": "Appreciate this legal insight. Proactive compliance is key in this environment.",
        "hr": "Workplace culture and recruiting trends are shifting fast. Great perspective.",
        "tech_ai": "Scaling technical systems and LLM workflows in production is a major focus right now.",
        "marketing": "Growth marketing strategies are all about building trust and clarity.",
        "remote_staffing": "Remote project delivery and global talent pools offer amazing execution leverage.",
        "placement_coordinator": "Excellent perspective on campus recruitment and student career readiness.",
        "suneel_agarwal": "Great perspective on this topic. Appreciate you sharing these insights.",
        "aled_davies": "Great perspective on this topic. Appreciate you sharing these insights.",
        "jk_business_school": "Great update from JK Business School. Outstanding to see these academic and placement milestones.",
        "school_directory": "Great update and achievements. Academic milestones and campus events are vital to student success.",
        "hni_angel": "Early-stage support and angel investing are vital for driving startup innovation. Great perspective."
    }.get(mode, "Great perspective on this topic. Appreciate you sharing these insights.")

    categories_with_referral = {
        "edtech", "product", "startup_india", "venture_debt", "india_startup_ecosystem",
        "angel_founder_networks", "uae_gulf_startup", "exit_founders", "usa_startup_media",
        "usa_accelerators", "top_vc_firms", "founder_communities", "indian_founders_us",
        "fundraising", "school_directory"
    }
    
    if mode in categories_with_referral and len(post_text) >= 150:
        return f"{first_p}\n\n{referral}"
    else:
        return first_p


def load_comment_rules():
    """Load comment rules from comment_rules.json. Fall back to a default structure if file not found."""
    default_rules = {
        "active_rule_set": "v1_original",
        "rule_sets": {
            "v1_original": {
                "description": "Original rules with standard constraints",
                "global_constraints": [
                    "Do NOT use generic praise or lazy phrasing. Be specific to the post content.",
                    "Do NOT include any self-promotion, advertisements, links, or referrals unless explicitly permitted.",
                    "Output ONLY the comment text. No preamble, no quotes, no explanation.",
                    "Keep it to 1-2 sentences, professional and highly relevant to the post topic.",
                    "Vary wording each time."
                ],
                "tone": "professional, peer-like, engaging",
                "cliche_avoidance": [],
                "ask_question": False,
                "use_author_name": False
            }
        }
    }
    rules_path = os.path.join(SCRIPT_DIR, "comment_rules.json")
    if not os.path.exists(rules_path):
        try:
            with open(rules_path, "w", encoding="utf-8") as f:
                json.dump(default_rules, f, indent=2)
        except Exception as e:
            logger.warning(f"Could not write default comment_rules.json: {e}")
        return default_rules["rule_sets"]["v1_original"]
    try:
        with open(rules_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            active_set = data.get("active_rule_set", "v1_original")
            return data.get("rule_sets", {}).get(active_set, default_rules["rule_sets"]["v1_original"])
    except Exception as e:
        logger.warning(f"Error reading comment_rules.json: {e}, using default v1")
        return default_rules["rule_sets"]["v1_original"]


def append_active_rules_to_prompt(prompt, author_name=None):
    """Append loaded active rules configuration to the AI prompt."""
    rules = load_comment_rules()
    
    additions = []
    
    # 1. Global constraints
    constraints = rules.get("global_constraints", [])
    if constraints:
        additions.append("RULES:")
        for c in constraints:
            additions.append(f"- {c}")
            
    # 2. Tone
    tone = rules.get("tone", "")
    if tone:
        additions.append(f"- Tone: The comment must sound {tone}.")
        
    # 3. Clichés to avoid
    cliches = rules.get("cliche_avoidance", [])
    if cliches:
        cliche_str = ", ".join([f"'{c}'" for c in cliches])
        additions.append(f"- Avoid clichés and generic AI phrases. Do NOT use: {cliche_str}.")
        cliche_inst = rules.get("cliche_instruction", "")
        if cliche_inst:
            additions.append(f"- Style constraint: {cliche_inst}")
            
    # 4. Use author's name
    if rules.get("use_author_name") and author_name and author_name != "Unknown":
        additions.append(f"- Personalization: Address the author naturally by their name '{author_name}' if appropriate, but avoid awkward structures like starting every comment with 'Hi [Name]'.")
        
    # 5. Ask question
    if rules.get("ask_question"):
        q_inst = rules.get("question_instruction", "")
        if q_inst:
            additions.append(f"- Conversation starter: {q_inst}")
            
    if additions:
        return prompt.strip() + "\n\n" + "\n".join(additions)
    return prompt


def should_skip_referral_for_author(author_name):
    """
    Checks if the given author's name exists in the sent_connections database.
    If yes, we skip any automated referral notes / second comments for this author.
    """
    if not author_name or author_name == "Unknown":
        return False
    try:
        import sqlite3
        import re
        
        # Clean the author name just in case (remove suffix, middle dots, connection degree)
        clean_author = author_name.strip()
        clean_author = re.split(r'\s*[\u00b7\u2022\.\-]\s*|\s{2,}', clean_author)[0].strip()
        clean_author = re.sub(r'\s*[\u00b7\u2022\.\-]\s*(?:1st|2nd|3rd\+).*', '', clean_author, flags=re.IGNORECASE)
        
        conn_temp = sqlite3.connect(CONNECTIONS_DB)
        cursor_temp = conn_temp.cursor()
        
        # Check by clean name matching (exact and case-insensitive check)
        cursor_temp.execute("SELECT id FROM sent_connections WHERE LOWER(name) = ? OR LOWER(name) LIKE ?", (clean_author.lower(), f"%{clean_author.lower()}%"))
        row = cursor_temp.fetchone()
        conn_temp.close()
        if row:
            return True
    except Exception as e:
        logger.warning(f"Error checking connections db for author referral bypass: {e}")
    return False


def generate_intelligent_comment(post_text, mode: str = "tpo", matched_acronym: str = None, author_name: str = None):
    """Generate a category-aware comment and validate before returning.
    mode='tpo'         → TPO prompt (Task 1B)
    mode='advocate'    → legal/advocate prompt (Task 1)
    mode='fundraising' → startup funding prompt (Task 1C)
    """
    if mode == "placement_coordinator" and not matched_acronym:
        matched_acronym = "Placement Coordinator"

    if not post_text:
        return random.choice(FALLBACK_COMMENTS)

    # Pre-classify hiring posts so the AI gets a hint in the prompt
    hiring_base = None
    if is_employer_hiring_post(post_text):
        hiring_base = (
            "Commenting for better reach — great opportunity for legal professionals!"
            if mode == "advocate"
            else "Commenting for better reach — great opportunity for students!"
        )
    elif is_college_hiring_post(post_text):
        hiring_base = "Commenting for better reach — hope this reaches the right partners!"

    if hiring_base:
        ok, reason = validate_linkedin_comment(hiring_base, post_text, mode=mode, matched_acronym=matched_acronym)
        if ok:
            logger.info("  🤖 Using fixed hiring comment (validated)")
            return hiring_base
        logger.warning(f"  ⚠️  Hiring comment failed validation: {reason}")

    logger.info(f"  📂 Comment mode: {mode}")
    reject_reason = ""
    for attempt in range(1, MAX_COMMENT_GENERATION_ATTEMPTS + 1):
        if matched_acronym and mode != "placement_coordinator":
            prompt = _build_institute_comment_prompt(post_text, matched_acronym, hiring_base, add_placementhub=(mode == "tpo"))
        elif mode == "placement_coordinator":
            prompt = _build_placement_coordinator_comment_prompt(post_text)
        elif mode == "advocate":
            prompt = _build_advocate_comment_prompt(post_text, hiring_base)
        elif mode == "fundraising":
            prompt = _build_fundraising_comment_prompt(post_text)
        elif mode == "edtech":
            prompt = _build_edtech_comment_prompt(post_text)
        elif mode == "hr":
            prompt = _build_hr_comment_prompt(post_text)
        elif mode == "product":
            prompt = _build_product_comment_prompt(post_text)
        elif mode == "tech_ai":
            prompt = _build_tech_ai_comment_prompt(post_text)
        elif mode == "marketing":
            prompt = _build_marketing_comment_prompt(post_text)
        elif mode == "startup_india":
            prompt = _build_startup_india_comment_prompt(post_text)
        elif mode == "venture_debt":
            prompt = _build_venture_debt_comment_prompt(post_text)
        elif mode == "remote_staffing":
            prompt = _build_remote_staffing_comment_prompt(post_text)
        elif mode == "india_startup_ecosystem":
            prompt = _build_india_startup_ecosystem_comment_prompt(post_text)
        elif mode == "angel_founder_networks":
            prompt = _build_angel_founder_networks_comment_prompt(post_text)
        elif mode == "uae_gulf_startup":
            prompt = _build_uae_gulf_startup_comment_prompt(post_text)
        elif mode == "exit_founders":
            prompt = _build_exit_founders_comment_prompt(post_text)
        elif mode == "usa_startup_media":
            prompt = _build_usa_startup_media_comment_prompt(post_text)
        elif mode == "usa_accelerators":
            prompt = _build_usa_accelerators_comment_prompt(post_text)
        elif mode == "top_vc_firms":
            prompt = _build_top_vc_firms_comment_prompt(post_text)
        elif mode == "founder_communities":
            prompt = _build_founder_communities_comment_prompt(post_text)
        elif mode == "indian_founders_us":
            prompt = _build_indian_founders_us_comment_prompt(post_text)
        elif mode == "legal":
            prompt = _build_legal_comment_prompt(post_text)
        elif mode == "suneel_agarwal":
            prompt = _build_suneel_agarwal_comment_prompt(post_text)
        elif mode == "aled_davies":
            prompt = _build_aled_davies_comment_prompt(post_text)
        elif mode == "jk_business_school":
            prompt = _build_jk_business_school_comment_prompt(post_text)
        elif mode == "school_directory":
            prompt = _build_school_directory_comment_prompt(post_text)
        elif mode == "hni_angel":
            prompt = _build_hni_angel_comment_prompt(post_text)
        else:
            prompt = _build_tpo_comment_prompt(post_text, hiring_base, add_placementhub=(mode == "tpo"))
        if reject_reason:
            prompt += (
                f"\n\nIMPORTANT: Your previous draft was rejected: {reject_reason}. "
                "Write a NEW comment that directly responds to the post topic. "
                "Do NOT describe your own unrelated career journey or network building."
            )

        # Apply the dynamic JSON-configured rules
        prompt = append_active_rules_to_prompt(prompt, author_name=author_name)

        try:
            comment, key_id = suite_nvidia_chat(
                prompt,
                max_tokens=300,
                temperature=0.7 if attempt == 1 else 0.4,
            )
        except Exception as e:
            logger.warning(f"  ⚠️  NVIDIA API failed (attempt {attempt}): {e}")
            break

        if not comment or len(comment) <= 10:
            reject_reason = "empty or too short"
            logger.warning(f"  ⚠️  Generated comment too short (attempt {attempt})")
            continue

        logger.info(f"  🤖 Draft comment via NVIDIA NIM — key file: {key_id}")

        # Enforce strict 100 words limit on the draft comment text
        words = comment.split()
        if len(words) > 100:
            truncated_words = words[:100]
            truncated_text = " ".join(truncated_words)
            last_punc = max(truncated_text.rfind('.'), truncated_text.rfind('!'), truncated_text.rfind('?'))
            if last_punc != -1 and last_punc > len(truncated_text) * 0.5:
                comment = truncated_text[:last_punc + 1]
                logger.warning(f"  ⚠️  Comment exceeded 100 words; truncated to {len(comment.split())} words at sentence boundary.")
            else:
                comment = truncated_text
                logger.warning("  ⚠️  Comment exceeded 100 words; truncated to exactly 100 words.")

        ok, reject_reason = validate_linkedin_comment(comment, post_text, mode=mode, matched_acronym=matched_acronym)
        if ok:
            logger.info(f"  ✅ Comment approved for posting (attempt {attempt})")
            if mode == "placement_coordinator":
                experience_phrase = f"as {matched_acronym}"
                if matched_acronym.lower() in ["placement cell", "placement committee", "placement team", "corporate relations", "industry relations", "campus recruitment", "career development", "career services"]:
                    experience_phrase = f"in {matched_acronym}"
                comment = f"{comment}\n\nAlso, (Rubal), I am building PlacementHub, a platform focused on improving campus placements. I would love to connect and learn from your experience {experience_phrase}. Thank you."
            return comment
        
        # Relax rule validation checks on final attempt for substantial posts
        if attempt == MAX_COMMENT_GENERATION_ATTEMPTS and len(post_text) >= 150:
            local_ok, local_reason = _rule_based_comment_check(comment, post_text)
            if local_ok:
                logger.warning(f"  ⚠️  AI validation failed ({reject_reason}), but post is substantial and comment passed local rules. Using generated comment anyway.")
                if mode == "placement_coordinator":
                    experience_phrase = f"as {matched_acronym}"
                    if matched_acronym.lower() in ["placement cell", "placement committee", "placement team", "corporate relations", "industry relations", "campus recruitment", "career development", "career services"]:
                        experience_phrase = f"in {matched_acronym}"
                    comment = f"{comment}\n\nAlso, (Rubal), I am building PlacementHub, a platform focused on improving campus placements. I would love to connect and learn from your experience {experience_phrase}. Thank you."
                return comment

        logger.warning(f"  ↳ Rejected draft: {comment[:160]}{'...' if len(comment) > 160 else ''}")

    if hiring_base:
        logger.warning("  ⚠️  Using hiring fallback after validation failures")
        return hiring_base

    if len(post_text) >= 150:
        fallback = get_mode_specific_fallback(mode, post_text)
        if mode == "placement_coordinator":
            experience_phrase = f"as {matched_acronym}"
            if matched_acronym.lower() in ["placement cell", "placement committee", "placement team", "corporate relations", "industry relations", "campus recruitment", "career development", "career services"]:
                experience_phrase = f"in {matched_acronym}"
            fallback = f"{fallback}\n\nAlso, (Rubal), I am building PlacementHub, a platform focused on improving campus placements. I would love to connect and learn from your experience {experience_phrase}. Thank you."
        logger.warning(f"  ⚠️  Using mode-specific fallback for substantial post: {fallback}")
        return fallback
    else:
        fallback = random.choice(FALLBACK_COMMENTS)
        if mode == "placement_coordinator":
            experience_phrase = f"as {matched_acronym}"
            if matched_acronym.lower() in ["placement cell", "placement committee", "placement team", "corporate relations", "industry relations", "campus recruitment", "career development", "career services"]:
                experience_phrase = f"in {matched_acronym}"
            fallback = f"{fallback}\n\nAlso, (Rubal), I am building PlacementHub, a platform focused on improving campus placements. I would love to connect and learn from your experience {experience_phrase}. Thank you."
        logger.warning(f"  ⚠️  Using static fallback after validation failures: {fallback}")
        return fallback



def fetch_full_post_text(driver):
    selectors = [
        '[class*="update-components-text"] span[dir="ltr"]',
        '[class*="attributed-text-segment-list"] span',
        'div.feed-shared-update-v2__description span[dir="ltr"]',
        '.break-words span[dir="ltr"]', '.feed-shared-text__text-view',
        'article span[dir="ltr"]',
    ]
    for sel in selectors:
        try:
            els  = driver.find_elements(By.CSS_SELECTOR, sel)
            text = " ".join((el.text or "").strip() for el in els if el.is_displayed()).strip()
            if len(text) > 40:
                return text[:2000]
        except Exception:
            continue
    return ""


def get_post_permalink_via_menu(driver, post):
    """Click (...) -> 'Copy link to post' -> return URL string."""
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post)
        human_delay(0.8, 1.2)

        menu_btn = None
        for sel in [
            "button[aria-label*='control menu' i]", "button[aria-label*='More options' i]",
            "button[aria-label*='More actions' i]", "button[aria-label*='Open menu' i]",
            "button[aria-label*='ellipsis' i]", "[data-control-name='ellipsis']",
        ]:
            try:
                for btn in post.find_elements(By.CSS_SELECTOR, sel):
                    if btn.is_displayed():
                        menu_btn = btn
                        break
                if menu_btn:
                    break
            except Exception:
                continue
        if not menu_btn:
            return ""

        # Inject clipboard interceptor
        try:
            driver.execute_script("""
                window.__captured_link = '';
                try {
                    const origWrite = navigator.clipboard.writeText.bind(navigator.clipboard);
                    navigator.clipboard.writeText = function(text) {
                        window.__captured_link = text;
                        try { return origWrite(text); } catch(e) { return Promise.resolve(); }
                    };
                } catch(e) {}
            """)
        except Exception:
            pass

        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", menu_btn)
        human_delay(0.3, 0.5)
        driver.execute_script("arguments[0].click();", menu_btn)
        human_delay(1.5, 2.0)

        # Find "Copy link to post" item
        copy_btn = None
        try:
            cands = driver.find_elements(By.XPATH,
                "//*[contains(translate(normalize-space(text()),'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                "'abcdefghijklmnopqrstuvwxyz'),'copy link to post')]"
                " | //*[contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                "'abcdefghijklmnopqrstuvwxyz'),'copy link to post')]/self::button"
                " | //*[contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                "'abcdefghijklmnopqrstuvwxyz'),'copy link to post')]/self::a"
            )
            for c in cands:
                if c.is_displayed():
                    copy_btn = c
                    break
        except Exception:
            pass
        if not copy_btn:
            try:
                for el in driver.find_elements(By.XPATH,
                    "//*[contains(translate(.,'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                    "'abcdefghijklmnopqrstuvwxyz'),'copy link')]"):
                    if el.is_displayed() and el.tag_name.lower() in ('button','a','span','li'):
                        copy_btn = el
                        break
            except Exception:
                pass

        permalink = ""
        if copy_btn:
            try:
                subprocess.run(["powershell","-Command","Set-Clipboard -Value ''"],
                               capture_output=True, timeout=3)
            except Exception:
                pass
            try:
                driver.execute_script("arguments[0].click();", copy_btn)
            except Exception:
                try:
                    copy_btn.click()
                except Exception:
                    pass
            human_delay(1.5, 2.0)

            # Strategy 1: JS interceptor
            try:
                captured = driver.execute_script("return window.__captured_link || '';")
                if captured and 'linkedin.com' in captured and (
                    '-activity-' in captured or '/posts/' in captured or '/feed/update/' in captured
                ):
                    permalink = captured.split('?')[0]
                    logger.info(f"  🔗 Permalink (JS interceptor): {permalink[:80]}")
            except Exception:
                pass

            # Strategy 2: toast scan
            if not permalink:
                try:
                    for tl in driver.find_elements(By.XPATH,
                        "//div[contains(@class,'artdeco-toast')]//a[contains(@href,'posts')"
                        " or contains(@href,'activity')]"
                        " | //a[contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                        "'abcdefghijklmnopqrstuvwxyz'),'view post')]"
                    ):
                        if tl.is_displayed():
                            href = tl.get_attribute('href') or ''
                            if 'linkedin.com' in href and ('/posts/' in href or '-activity-' in href):
                                permalink = href.split('?')[0]
                                break
                except Exception:
                    pass

            # Strategy 3: PowerShell clipboard
            if not permalink:
                clipped = _read_clipboard()
                if clipped and 'linkedin.com' in clipped and (
                    '-activity-' in clipped or '/posts/' in clipped or '/feed/update/' in clipped
                ):
                    permalink = clipped.split('?')[0]

        return permalink
    except Exception as e:
        logger.warning(f"  ⚠️  get_post_permalink_via_menu error: {e}")
        return ""


def init_comments_db():
    conn = sqlite3.connect(COMMENTS_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS ai_commented_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, post_url TEXT UNIQUE,
        author TEXT, post_text TEXT, comment TEXT, profile_key TEXT,
        commented_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    existing = {r[1] for r in conn.execute("PRAGMA table_info(ai_commented_posts)")}
    for col, typ in [("author","TEXT"),("post_text","TEXT"),("comment","TEXT"),
                     ("profile_key","TEXT"),("comment_mode","TEXT"),("commented_at","TIMESTAMP DEFAULT CURRENT_TIMESTAMP")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE ai_commented_posts ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def already_commented(conn, post_url, post_text=""):
    if not conn:
        return False
    try:
        if post_url and conn.execute(
            "SELECT id FROM ai_commented_posts WHERE post_url=?", (post_url,)
        ).fetchone():
            return True
        if post_text and len(post_text) > 30:
            prefix = post_text[:100]
            for (db_text,) in conn.execute(
                "SELECT post_text FROM ai_commented_posts ORDER BY id DESC LIMIT 500"
            ).fetchall():
                if db_text and len(db_text) > 30 and db_text[:100] == prefix:
                    return True
    except Exception:
        pass
    return False


def record_comment(conn, post_url, author, post_text, comment, comment_mode=None):
    if not conn:
        return
    key = post_url or f"unknown_{PROFILE_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        conn.execute(
            "INSERT OR IGNORE INTO ai_commented_posts (post_url,author,post_text,comment,profile_key,comment_mode) VALUES (?,?,?,?,?,?)",
            (key, author, (post_text or "")[:500], comment, PROFILE_NAME, comment_mode)
        )
        conn.commit()
    except Exception as e:
        logger.error(f"record_comment DB error: {e}")


def run_task1_comment(driver, conn, search_url_override=None, task_label="🤖 TASK 1: AI Comment on Advocate Post",
                      url_generator_fn=None, comment_mode: str = "advocate",
                      random_post_pick: bool = False, scroll_min: int = 2, scroll_max: int = 6, max_comments: int = None):
    """Task 1 / Task 1B / Task 1C: Post 1 AI comment on a search-result post.
    Pass search_url_override for a fixed URL, or url_generator_fn to generate
    a fresh URL on each attempt (used when a keyword pool is exhausted).
    random_post_pick=True shuffles the feed and picks one eligible post at random."""
    logger.info("\n" + "=" * 60)
    logger.info(task_label)
    logger.info("=" * 60)
    log_current_progress()

    if comment_mode == "suneel_agarwal":
        today_str = datetime.now().strftime("%Y-%m-%d")
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM ai_commented_posts WHERE comment_mode = 'suneel_agarwal' AND date(commented_at) = ?",
                (today_str,)
            )
            if cursor.fetchone():
                logger.info("⏭️ Task 35: Already commented on a post from Suneel Agarwal's profile today. Skipping.")
                return True
        except Exception as e:
            logger.warning(f"Error checking daily comment cap for Suneel Agarwal: {e}")
    elif comment_mode == "jk_business_school":
        today_str = datetime.now().strftime("%Y-%m-%d")
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM ai_commented_posts WHERE comment_mode = 'jk_business_school' AND date(commented_at) = ?",
                (today_str,)
            )
            if cursor.fetchone():
                logger.info("⏭️ Task 37: Already commented on a post from JK Business School today. Skipping.")
                return True
        except Exception as e:
            logger.warning(f"Error checking daily comment cap for JK Business School: {e}")
    elif comment_mode == "aled_davies":
        today_str = datetime.now().strftime("%Y-%m-%d")
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM ai_commented_posts WHERE comment_mode = 'aled_davies' AND date(commented_at) = ?",
                (today_str,)
            )
            if cursor.fetchone():
                logger.info("⏭️ Task 39: Already commented on a post from Aled Davies' profile today. Skipping.")
                return True
        except Exception as e:
            logger.warning(f"Error checking daily comment cap for Aled Davies: {e}")

    limit = max_comments if max_comments is not None else MAX_COMMENTS_PER_RUN
    search_url = search_url_override if search_url_override else get_comment_search_url()
    matched_acronym = _get_acronym_from_url(search_url)
    already_done = set()

    open_new_tab(driver, search_url)
    cur = driver.current_url.lower()
    if any(x in cur for x in ["login","authwall","signup","checkpoint"]):
        logger.error("❌ Not logged in")
        return False

    log_page_diagnostic(driver)
    human_delay(2.0, 3.5)   # extra settle time — new tab loads slower than in-place navigation

    # Wait for posts
    start = time.time(); posts_found = False
    while time.time() - start < WAIT_FOR_POSTS_SECONDS:
        posts = js(driver, JS_FIND_POSTS) or []
        if len(posts) > 2:
            posts_found = True
            if len(posts) >= 15 or 'search' in driver.current_url.lower():
                break
        scroll_down(driver, px=800); human_delay(1.5, 2.5)
    if not posts_found:
        logger.warning("⚠️  No posts found"); return False

    scroll_depth = random.randint(scroll_min, scroll_max)
    logger.info(f"  🎲 Random pre-scroll: {scroll_depth} page(s) (max {scroll_max})")
    for _ in range(scroll_depth):
        scroll_down(driver, px=random.randint(700, 1300))
        human_delay(1.5, 2.5)

    posts = js(driver, JS_FIND_POSTS) or []
    logger.info(f"  Found {len(posts)} posts after scroll")

    scan_pool = posts[:MAX_POSTS_TO_SCAN]
    if random_post_pick:
        random.shuffle(scan_pool)
        logger.info("  🎲 Post order shuffled for random selection")
    else:
        hour_offset = datetime.now().hour % 12
        logger.info(f"  🕐 Hour offset: {hour_offset}")
        total_scan = len(scan_pool)
        scan_pool = [scan_pool[(hour_offset + i) % total_scan] for i in range(total_scan)] if total_scan else []

    # Collect eligible posts
    eligible = []
    for post in scan_pool:
        post_url  = (get_post_permalink_via_menu(driver, post) or js(driver, JS_FIND_PERMALINK, post) or "")
        if not post_url or post_url in already_done:
            continue
        post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
        if already_commented(conn, post_url, post_text):
            continue
        author = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
        if comment_mode == "tpo" and matched_acronym:
            if not validate_post_institute(post_text, author, matched_acronym):
                continue
        elif comment_mode == "fundraising" and not is_funding_related_post(post_text, author):
            continue
        elif comment_mode == "edtech" and not is_edtech_related_post(post_text, author):
            continue
        elif comment_mode == "hr" and not is_hr_related_post(post_text, author):
            continue
        elif comment_mode == "product" and not is_product_related_post(post_text, author):
            continue
        elif comment_mode == "tech_ai" and not is_tech_ai_related_post(post_text, author):
            continue
        elif comment_mode == "marketing" and not is_marketing_related_post(post_text, author):
            continue
        elif comment_mode == "startup_india" and not is_startup_india_related_post(post_text, author):
            continue
        elif comment_mode == "venture_debt" and not is_venture_debt_related_post(post_text, author):
            continue
        elif comment_mode == "remote_staffing" and not is_remote_staffing_related_post(post_text, author, driver.current_url):
            continue
        elif comment_mode == "legal" and not is_legal_related_post(post_text, author):
            continue
        elif comment_mode == "placement_coordinator":
            author_headline = js(driver, JS_FIND_AUTHOR_HEADLINE, post) or ""
            matched_title = find_matching_placement_word(author_headline)
            if not matched_title:
                continue
            eligible.append((post_url, post_text, author, matched_title))
            continue

        elif comment_mode in ("india_startup_ecosystem", "angel_founder_networks", "uae_gulf_startup", "exit_founders", "usa_startup_media", "usa_accelerators", "top_vc_firms", "founder_communities", "indian_founders_us", "suneel_agarwal", "aled_davies", "jk_business_school", "school_directory", "hni_angel"):
            pass
        eligible.append((post_url, post_text, author, matched_acronym))


    if random_post_pick and eligible:
        candidates = random.sample(eligible, min(len(eligible), limit))
        logger.info(f"  🎲 Random pick: {len(candidates)} post(s) from {len(eligible)} eligible (not top-of-feed)")
    else:
        candidates = eligible[:limit]

    logger.info(f"  {len(candidates)} candidate(s) queued")

    # If this keyword pool is exhausted, try up to 2 more keywords before giving up
    retry_attempts = 0
    while not candidates and url_generator_fn and retry_attempts < 2:
        retry_attempts += 1
        new_url = url_generator_fn()
        matched_acronym = _get_acronym_from_url(new_url)
        logger.info(f"  🔄 Pool exhausted — retry {retry_attempts}: trying new keyword...")
        driver.get(new_url)
        human_delay(2.5, 4.0)
        log_page_diagnostic(driver)
        # Scroll before scanning
        for _ in range(random.randint(1, 3)):
            scroll_down(driver, px=random.randint(700, 1300))
        retry_posts = js(driver, JS_FIND_POSTS) or []
        logger.info(f"  Found {len(retry_posts)} posts on retry keyword")
        for post in retry_posts[:MAX_POSTS_TO_SCAN]:
            post_url  = (get_post_permalink_via_menu(driver, post) or js(driver, JS_FIND_PERMALINK, post) or "")
            if not post_url or post_url in already_done:
                continue
            post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
            if already_commented(conn, post_url, post_text):
                continue
            author = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
            if comment_mode == "tpo" and matched_acronym:
                if not validate_post_institute(post_text, author, matched_acronym):
                    continue
            elif comment_mode == "fundraising" and not is_funding_related_post(post_text, author):
                continue
            elif comment_mode == "edtech" and not is_edtech_related_post(post_text, author):
                continue
            elif comment_mode == "hr" and not is_hr_related_post(post_text, author):
                continue
            elif comment_mode == "product" and not is_product_related_post(post_text, author):
                continue
            elif comment_mode == "tech_ai" and not is_tech_ai_related_post(post_text, author):
                continue
            elif comment_mode == "marketing" and not is_marketing_related_post(post_text, author):
                continue
            elif comment_mode == "startup_india" and not is_startup_india_related_post(post_text, author):
                continue
            elif comment_mode == "venture_debt" and not is_venture_debt_related_post(post_text, author):
                continue
            elif comment_mode == "remote_staffing" and not is_remote_staffing_related_post(post_text, author, driver.current_url):
                continue
            elif comment_mode == "legal" and not is_legal_related_post(post_text, author):
                continue
            elif comment_mode == "placement_coordinator":
                author_headline = js(driver, JS_FIND_AUTHOR_HEADLINE, post) or ""
                matched_title = find_matching_placement_word(author_headline)
                if not matched_title:
                    continue
                eligible.append((post_url, post_text, author, matched_title))
                continue

            elif comment_mode in ("india_startup_ecosystem", "angel_founder_networks", "uae_gulf_startup", "exit_founders", "usa_startup_media", "usa_accelerators", "top_vc_firms", "founder_communities", "indian_founders_us", "suneel_agarwal", "aled_davies", "jk_business_school", "school_directory", "hni_angel"):
                pass
            eligible.append((post_url, post_text, author, matched_acronym))

        if random_post_pick and eligible:
            candidates = random.sample(eligible, min(len(eligible), limit))
        else:
            candidates = eligible[:limit]
        logger.info(f"  {len(candidates)} candidate(s) after retry")

    if not candidates:
        logger.info("  No eligible posts found across all keyword attempts"); return False

    successful_comments = 0
    for post_url, post_text, author, matched_acronym in candidates:
        log_current_progress("Comment Loop")
        logger.info(f"\n  🔗 {post_url}")
        try:
            driver.get(post_url)
            human_delay(2.5, 4.0)
        except Exception:
            continue

        cur = driver.current_url
        if not ('-activity-' in cur or '/posts/' in cur or '/feed/update/' in cur):
            logger.warning(f"  Not a post page: {cur[:60]}"); continue

        if comment_mode == "hni_angel":
            profile_url = ""
            try:
                profile_url = driver.execute_script("""
                    let links = document.querySelectorAll('a[href*="/in/"]');
                    let meHref = '';
                    for (let l of links) {
                        if (l.closest('#global-nav') || l.closest('.global-nav') || l.closest('.global-nav-container') || l.classList.contains('global-nav__primary-link')) {
                            meHref = l.href.split('?')[0].toLowerCase();
                            break;
                        }
                    }
                    for (let l of links) {
                        let href = l.href.split('?')[0].toLowerCase();
                        if (meHref && href === meHref) continue;
                        if (l.closest('#global-nav') || l.closest('.global-nav') || l.closest('.global-nav-container')) continue;
                        if (l.closest('.feed-identity-module') || l.closest('.comments-comment-box__user-avatar')) continue;
                        
                        if (l.closest('.update-components-actor') || l.closest('.feed-shared-actor') || l.closest('.update-components-actor__container') || l.closest('.update-components-actor__title')) {
                            return l.href;
                        }
                    }
                    let mainArea = document.querySelector('main, #main, [role="main"], article, .update-outlet');
                    if (mainArea) {
                        let mainLinks = mainArea.querySelectorAll('a[href*="/in/"]');
                        for (let l of mainLinks) {
                            let href = l.href.split('?')[0].toLowerCase();
                            if (meHref && href === meHref) continue;
                            if (l.closest('.comments-comment-box__user-avatar') || l.closest('.comments-comment-box')) continue;
                            return l.href;
                        }
                    }
                    for (let l of links) {
                        let href = l.href.split('?')[0].toLowerCase();
                        if (meHref && href === meHref) continue;
                        if (l.closest('#global-nav') || l.closest('.global-nav') || l.closest('.global-nav-container')) continue;
                        if (l.closest('.feed-identity-module') || l.closest('.comments-comment-box__user-avatar')) continue;
                        return l.href;
                    }
                    return '';
                """)
            except Exception:
                pass

            if not profile_url:
                logger.warning("  ⚠️ Could not locate author profile URL on post page — skipping")
                continue

            logger.info(f"  🔍 Navigating to author profile to verify: {profile_url}")
            try:
                driver.get(profile_url)
                human_delay(3.5, 5.0)
                
                profile_text = ""
                try:
                    profile_text = driver.execute_script("""
                        let text = '';
                        let headlineEl = document.querySelector('.text-body-medium, h2');
                        if (headlineEl) text += headlineEl.textContent + ' ';
                        let aboutEl = document.querySelector('#about, [id*="about"]');
                        if (aboutEl) {
                            let parent = aboutEl.closest('section');
                            if (parent) text += parent.textContent + ' ';
                        }
                        return text.toLowerCase();
                    """)
                except Exception:
                    pass

                if not profile_text:
                    profile_text = driver.page_source.lower()

                if not any(x in profile_text for x in ["angel investor", "angel-investor"]):
                    logger.info("  ⏭️ Skipping — profile does not contain 'Angel Investor'")
                    continue
                
                logger.info("  ✅ Profile verified! Returning to post page to comment...")
                driver.get(post_url)
                human_delay(2.5, 4.0)
            except Exception as prof_err:
                logger.error(f"  ❌ Error verifying profile: {prof_err}")
                continue

        # Beep to signal post is open and comment is about to be written
        try:
            winsound.Beep(900, 200)
            winsound.Beep(1100, 200)
        except Exception:
            pass

        full_text    = fetch_full_post_text(driver)
        text_for_ai  = full_text if len(full_text) > 50 else post_text
        if comment_mode == "tpo" and matched_acronym:
            if len(full_text) > len(post_text) + 50:
                if not validate_post_institute(full_text, author, matched_acronym):
                    logger.info(f"  ⏭️ Skipping — full post text failed institute validation for {matched_acronym}")
                    continue
        elif comment_mode == "fundraising" and not is_funding_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no funding/fundraising signal in post or author")
            continue
        elif comment_mode == "edtech" and not is_edtech_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no EdTech signal in post or author")
            continue
        elif comment_mode == "hr" and not is_hr_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no HR/Recruiting signal in post or author")
            continue
        elif comment_mode == "product" and not is_product_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Product/SaaS signal in post or author")
            continue
        elif comment_mode == "tech_ai" and not is_tech_ai_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Tech/AI signal in post or author")
            continue
        elif comment_mode == "marketing" and not is_marketing_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Marketing/Branding signal in post or author")
            continue
        elif comment_mode == "startup_india" and not is_startup_india_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Indian Startup signal in post or author")
            continue
        elif comment_mode == "venture_debt" and not is_venture_debt_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Venture Debt/Finance signal in post or author")
            continue
        elif comment_mode == "remote_staffing" and not is_remote_staffing_related_post(text_for_ai, author, driver.current_url):
            logger.info("  ⏭️  Skipping — no Remote/Staffing/PM signal in post or author")
            continue
        elif comment_mode == "legal" and not is_legal_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Legal signal in post or author")
            continue
        elif comment_mode in ("india_startup_ecosystem", "angel_founder_networks", "uae_gulf_startup", "exit_founders", "usa_startup_media", "usa_accelerators", "top_vc_firms", "founder_communities", "indian_founders_us", "placement_coordinator", "suneel_agarwal", "aled_davies", "jk_business_school", "school_directory", "hni_angel"):
            pass

        comment_text = generate_intelligent_comment(text_for_ai, mode=comment_mode, matched_acronym=matched_acronym, author_name=author)
        logger.info(f"  💬 Comment: {comment_text}")

        # Find post element
        post_el = None
        for sel in ['[data-urn*="activity"]','[data-urn*="ugcPost"]','article','div[role="article"]','main']:
            try:
                els = driver.find_elements(By.CSS_SELECTOR, sel)
                if els:
                    post_el = els[0]; break
            except Exception:
                pass
        if not post_el:
            try:
                post_el = driver.find_element(By.TAG_NAME, "body")
            except Exception:
                pass

        if not open_comments(driver, post_el):
            logger.warning("  Could not open comments"); continue
        human_delay(2.0, 3.0)

        # Split comment_text into main comment and referral note if it has double newlines
        paragraphs = [p.strip() for p in comment_text.split("\n\n") if p.strip()]
        
        # Check if author is already connected or contacted to skip the referral pitch
        skip_ref = should_skip_referral_for_author(author)
        if skip_ref:
            logger.info(f"  ℹ️ Skipping referral note for {author} (found in connections database).")
            
        if len(paragraphs) >= 2 and not skip_ref:
            main_comment = paragraphs[0]
            referral_comment = "\n\n".join(paragraphs[1:])
        else:
            main_comment = paragraphs[0] if paragraphs else comment_text
            referral_comment = None

        success = post_comment_to_box(driver, main_comment)
        if success:
            if referral_comment:
                logger.info("  ⏳ Waiting to post referral note as a separate comment...")
                human_delay(3.0, 5.0)
                if post_comment_to_box(driver, referral_comment):
                    logger.info("  🎉 Referral note posted successfully as a separate comment!")
                else:
                    logger.warning("  ⚠️ Failed to post referral note as a separate comment.")

            actual_recorded = main_comment if skip_ref else comment_text
            record_comment(conn, post_url, author, post_text, actual_recorded, comment_mode=comment_mode)
            already_done.add(post_url)
            successful_comments += 1
            increment_progress(1)
            logger.info(f"  🎉 Comment posted! ({successful_comments}/{limit})")
            beep_success()
            if successful_comments >= limit:
                return True
            else:
                human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
        else:
            logger.warning("  Failed on this post — trying next")
            human_delay(2.0, 3.0)

    logger.info(f"  Finished run. Total comments posted: {successful_comments}"); return successful_comments > 0


def run_task38_hni_angel_comment(driver, conn, max_comments=None):
    """
    Task 38: AI Comment on HNI & Angel Investors posts by searching people directly.
    """
    logger.info("\n" + "=" * 60)
    logger.info("👼 TASK 38: AI Comment on HNI/Angel Investor Posts (Direct People Search)")
    logger.info("=" * 60)
    log_current_progress()

    limit = max_comments if max_comments is not None else get_task_subtask_limit("Task 38: AI Comment (HNI - Angel Investors)")
    
    # 1. Navigate to the people search URL
    search_url = "https://www.linkedin.com/search/results/people/?keywords=angel%20investor&origin=SWITCH_SEARCH_VERTICAL"
    logger.info(f"  🔍 Opening search page: {search_url}")
    open_new_tab(driver, search_url)
    human_delay(3.5, 5.0)

    cur = driver.current_url.lower()
    if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Not logged in")
        return False

    # Wait for cards to load
    start_time = time.time()
    cards_found = False
    cards = []
    card_selectors = [
        "li.reusable-search__result-container",
        ".reusable-search__result-container",
        "li.entity-result",
        ".entity-result",
        "div[role='listitem']",
        "[role='listitem']"
    ]

    selected_selector = ""
    while time.time() - start_time < 15:
        for sel in card_selectors:
            found_els = driver.find_elements(By.CSS_SELECTOR, sel)
            valid_cards = []
            for el in found_els:
                try:
                    # check if it contains a profile link
                    links = el.find_elements(By.TAG_NAME, "a")
                    has_profile = any("/in/" in (l.get_attribute("href") or "") for l in links)
                    if has_profile:
                        valid_cards.append(el)
                except Exception:
                    pass
            if len(valid_cards) >= 1:
                cards = valid_cards
                cards_found = True
                selected_selector = sel
                break
        if cards_found:
            break
        scroll_down(driver, px=400)
        human_delay(1.0, 2.0)

    if not cards_found:
        logger.warning("⚠️ No search result cards found on people search page.")
        try:
            diag_html = os.path.join(LOG_DIR, "task38_search_failure.html")
            with open(diag_html, "w", encoding="utf-8", errors="ignore") as f:
                f.write(driver.page_source)
            diag_png = os.path.join(LOG_DIR, "task38_search_failure.png")
            driver.save_screenshot(diag_png)
            logger.info(f"  📸 Saved failure diagnostic HTML: {diag_html}")
            logger.info(f"  📸 Saved failure diagnostic screenshot: {diag_png}")
        except Exception as diag_err:
            logger.debug(f"Failed to save search failure diagnostics: {diag_err}")
        return False

    logger.info(f"  Found {len(cards)} search results on page.")
    
    # 2. Extract profile details (url, name, headline)
    profile_details = []
    for card in cards:
        try:
            links = card.find_elements(By.TAG_NAME, "a")
            profile_url = ""
            name = ""
            for l in links:
                href = l.get_attribute("href") or ""
                if "/in/" in href:
                    clean_url = href.split('?')[0].rstrip('/')
                    username_part = clean_url.split('/in/')[-1]
                    if '/' not in username_part and len(username_part) > 2:
                        profile_url = clean_url
                        name = (l.get_attribute("textContent") or "").strip()
                        if name:
                            name = name.split('\n')[0].strip()
                            name = re.sub(r'\s*\.\s*(?:2nd|3rd\+).*', '', name, flags=re.IGNORECASE)
                        break
            
            if not profile_url:
                continue

            # Extract headline
            paras = card.find_elements(By.TAG_NAME, "p")
            headline = ""
            if len(paras) >= 2:
                headline = (paras[1].get_attribute("textContent") or "").strip()
            if not headline:
                subtitle_els = card.find_elements(By.CSS_SELECTOR, ".entity-result__primary-subtitle")
                headline = (subtitle_els[0].get_attribute("textContent") or "").strip() if subtitle_els else ""

            if not name:
                name = profile_url.split('/')[-1].replace('-', ' ').title()

            profile_details.append({
                "url": profile_url,
                "name": name,
                "headline": headline
            })
        except Exception as e:
            logger.warning(f"Error parsing search result card: {e}")

    logger.info(f"  Extracted {len(profile_details)} target profiles from search page.")
    
    successful_comments = 0

    # 3. Iterate profiles and comment on their posts
    for prof in profile_details:
        if successful_comments >= limit:
            break

        profile_url = prof["url"]
        name = prof["name"]
        headline = prof["headline"]

        logger.info(f"\n  👤 Processing profile: {name} ({profile_url})")
        logger.info(f"  💼 Headline: {headline}")

        # Check if already commented on posts from this author (or this profile) today
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM ai_commented_posts WHERE author = ? AND comment_mode = 'hni_angel'", (name,))
            if cursor.fetchone():
                logger.info(f"  ⏭️ Already commented on a post from {name} in DB — skipping profile")
                continue
        except Exception as db_err:
            logger.warning(f"DB check error: {db_err}")

        # Construct recent activity posts page URL
        posts_url = f"{profile_url}/recent-activity/all/"
        logger.info(f"  🔗 Navigating to posts: {posts_url}")
        
        try:
            driver.get(posts_url)
            human_delay(3.0, 5.0)
        except Exception as get_err:
            logger.warning(f"  Failed to load posts URL: {get_err}")
            continue

        # Wait for posts to load on the activity feed page
        start = time.time()
        posts_found = False
        posts = []
        while time.time() - start < 15:
            posts = js(driver, JS_FIND_POSTS) or []
            if len(posts) >= 1:
                posts_found = True
                break
            scroll_down(driver, px=400)
            human_delay(1.5, 2.5)

        if not posts_found:
            logger.warning(f"  ⚠️ No posts found on {name}'s activity feed.")
            continue

        # Scan activity posts for an eligible one
        logger.info(f"  Found {len(posts)} posts on feed. Scanning for first eligible post...")
        candidate_post = None
        post_url = ""
        post_text = ""
        
        for post in posts[:5]:  # check top 5 recent posts
            try:
                # Get permalink
                post_url = (get_post_permalink_via_menu(driver, post) or js(driver, JS_FIND_PERMALINK, post) or "")
                if not post_url:
                    continue
                # Get text
                post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
                # Check already commented
                if already_commented(conn, post_url, post_text):
                    logger.info("  Already commented on this post — skipping")
                    continue
                # Found candidate!
                candidate_post = post
                break
            except Exception as scan_err:
                logger.warning(f"Error scanning post: {scan_err}")
                continue

        if not candidate_post:
            logger.info(f"  ⏭️ No eligible posts found for {name}.")
            continue

        # Let's write the comment!
        logger.info(f"  🎯 Found target post: {post_url}")
        logger.info(f"  📝 Post snippet: {post_text[:100]}...")
        
        text_for_ai = f"{post_text}\n(Author: {name}, Headline: {headline})"
        comment_text = generate_intelligent_comment(text_for_ai, mode="hni_angel", matched_acronym=None, author_name=name)
        logger.info(f"  💬 Comment generated: {comment_text}")

        # Navigate to individual post page to comment safely
        try:
            driver.get(post_url)
            human_delay(3.0, 5.0)
        except Exception as post_get_err:
            logger.warning(f"  Failed to load individual post page: {post_get_err}")
            continue

        # Find post element on post page
        post_el = None
        for sel in ['[data-urn*="activity"]', '[data-urn*="ugcPost"]', 'article', 'div[role="article"]', 'main']:
            try:
                els = driver.find_elements(By.CSS_SELECTOR, sel)
                if els:
                    post_el = els[0]
                    break
            except Exception:
                pass
        if not post_el:
            try:
                post_el = driver.find_element(By.TAG_NAME, "body")
            except Exception:
                pass

        if not open_comments(driver, post_el):
            logger.warning("  ❌ Could not open comments section on post page")
            continue
        human_delay(2.0, 3.0)

        # Split into main comment + referral note if separated by double newline
        paragraphs = [p.strip() for p in comment_text.split("\n\n") if p.strip()]
        
        # Check if author is already connected or contacted to skip the referral pitch
        skip_ref = should_skip_referral_for_author(name)
        if skip_ref:
            logger.info(f"  ℹ️ Skipping referral note for {name} (found in connections database).")

        if len(paragraphs) >= 2 and not skip_ref:
            main_comment = paragraphs[0]
            referral_comment = "\n\n".join(paragraphs[1:])
        else:
            main_comment = paragraphs[0] if paragraphs else comment_text
            referral_comment = None

        success = post_comment_to_box(driver, main_comment)
        if success:
            if referral_comment:
                logger.info("  ⏳ Waiting to post referral note as a separate comment...")
                human_delay(3.0, 5.0)
                if post_comment_to_box(driver, referral_comment):
                    logger.info("  🎉 Referral note posted successfully as a separate comment!")
                else:
                    logger.warning("  ⚠️ Failed to post referral note as a separate comment.")
            actual_recorded = main_comment if skip_ref else comment_text
            record_comment(conn, post_url, name, post_text, actual_recorded, comment_mode="hni_angel")
            successful_comments += 1
            increment_progress(1)
            logger.info(f"  🎉 Comment successfully posted on {name}'s post! ({successful_comments}/{limit})")
            beep_success()
            if successful_comments >= limit:
                break
            else:
                human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
        else:
            logger.warning("  ❌ Failed to submit comment box")

    logger.info(f"  Finished direct search task. Total comments posted: {successful_comments}/{limit}")
    return successful_comments > 0


def run_task40_colleges_list_comment(driver, conn, max_comments=None):
    """
    Task 40: AI Comment on posts of randomly selected college accounts.
    """
    logger.info("\n" + "=" * 60)
    logger.info("🏫 TASK 40: AI Comment on College Accounts (Colleges List)")
    logger.info("=" * 60)
    log_current_progress()

    # Load / save config
    import json
    config_path = os.path.join(os.path.dirname(COLLEGES_DB), "colleges_list_config.json")
    colleges_limit = 2
    comments_per_college = 1

    try:
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
                colleges_limit = config.get("colleges_limit", 2)
                comments_per_college = config.get("comments_per_college", 1)
                logger.info(f"  Loaded colleges config: colleges_limit={colleges_limit}, comments_per_college={comments_per_college}")
        else:
            config = {
                "colleges_limit": 2,
                "comments_per_college": 1
            }
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=4)
            logger.info(f"  Created default colleges config at {config_path}")
    except Exception as err:
        logger.warning(f"Error loading/creating colleges config: {err}")

    # Connect to COLLEGES_DB to get list of college URLs
    college_urls = []
    try:
        import sqlite3
        conn_colleges = sqlite3.connect(COLLEGES_DB)
        cursor_colleges = conn_colleges.cursor()
        cursor_colleges.execute("SELECT url FROM colleges")
        rows = cursor_colleges.fetchall()
        college_urls = [r[0] for r in rows if r[0]]
        conn_colleges.close()
    except Exception as err:
        logger.error(f"❌ Failed to query colleges database: {err}")
        return False

    if not college_urls:
        logger.warning("⚠️ No college URLs found in colleges database.")
        return False

    logger.info(f"  Found {len(college_urls)} total college URLs in database.")

    # Pick random colleges
    selected_colleges = random.sample(college_urls, min(len(college_urls), colleges_limit))
    logger.info(f"  🎲 Randomly selected {len(selected_colleges)} college(s) to process: {selected_colleges}")

    successful_colleges = 0
    for college_url in selected_colleges:
        # Construct the posts page URL
        posts_url = college_url.rstrip("/") + "/posts/"
        logger.info(f"\n🏫 Processing College: {college_url}")
        logger.info(f"  🔗 Posts URL: {posts_url}")

        try:
            # We call run_task1_comment to comment on the recent posts of this college
            # We pass comments_per_college as the limit
            success = run_task1_comment(
                driver,
                conn,
                search_url_override=posts_url,
                task_label=f"🏫 College post comment loop for: {college_url.split('/school/')[-1]}",
                comment_mode="school_directory",
                max_comments=comments_per_college
            )
            if success:
                successful_colleges += 1
                logger.info(f"  ✅ Commented successfully for college: {college_url}")
            else:
                logger.warning(f"  ⚠️ Could not post comment for college: {college_url}")
        except Exception as err:
            logger.error(f"  ❌ Error processing college {college_url}: {err}")

    logger.info(f"\n🏫 Finished Task 40. Successful colleges: {successful_colleges}/{len(selected_colleges)}")
    return successful_colleges > 0


def run_task6_tpo_comment(driver, conn, max_comments=None):
    """
    Task 6: TPO Comment by searching people directly.
    """
    logger.info("\n" + "=" * 60)
    logger.info("🎓 TASK 6: AI Comment on TPO Posts (Direct People Search)")
    logger.info("=" * 60)
    log_current_progress()

    limit = max_comments if max_comments is not None else get_task_subtask_limit("Task 6: AI Comment (TPO)")
    
    search_urls = [
        "https://www.linkedin.com/search/results/people/?keywords=TPO%20College&origin=GLOBAL_SEARCH_HEADER",
        "https://www.linkedin.com/search/results/people/?keywords=TPO%20Institute&origin=GLOBAL_SEARCH_HEADER"
    ]
    # Pick a random one or alternate
    base_search_url = random.choice(search_urls)
    
    successful_comments = 0
    page_num = 1
    max_pages = 4  # safety cap
    
    while successful_comments < limit and page_num <= max_pages:
        search_url = f"{base_search_url}&page={page_num}"
        logger.info(f"  🔍 Opening search page {page_num}: {search_url}")
        open_new_tab(driver, search_url)
        human_delay(3.5, 5.0)

        cur = driver.current_url.lower()
        if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
            logger.error("❌ Not logged in")
            return False

        # Wait for cards to load
        start_time = time.time()
        cards_found = False
        cards = []
        card_selectors = [
            "li.reusable-search__result-container",
            ".reusable-search__result-container",
            "li.entity-result",
            ".entity-result",
            "div[role='listitem']",
            "[role='listitem']"
        ]

        selected_selector = ""
        while time.time() - start_time < 15:
            for sel in card_selectors:
                found_els = driver.find_elements(By.CSS_SELECTOR, sel)
                valid_cards = []
                for el in found_els:
                    try:
                        links = el.find_elements(By.TAG_NAME, "a")
                        has_profile = any("/in/" in (l.get_attribute("href") or "") for l in links)
                        if has_profile:
                            valid_cards.append(el)
                    except Exception:
                        pass
                if len(valid_cards) >= 1:
                    cards = valid_cards
                    cards_found = True
                    selected_selector = sel
                    break
            if cards_found:
                break
            scroll_down(driver, px=400)
            human_delay(1.0, 2.0)

        if not cards_found:
            logger.warning(f"⚠️ No search result cards found on page {page_num}.")
            break

        logger.info(f"  Found {len(cards)} search results on page {page_num}.")
        
        # Extract profiles from page
        page_profiles = []
        for card in cards:
            try:
                links = card.find_elements(By.TAG_NAME, "a")
                profile_url = ""
                name = ""
                for l in links:
                    href = l.get_attribute("href") or ""
                    if "/in/" in href:
                        clean_url = href.split('?')[0].rstrip('/')
                        username_part = clean_url.split('/in/')[-1]
                        if '/' not in username_part and len(username_part) > 2:
                            profile_url = clean_url
                            name = (l.get_attribute("textContent") or "").strip()
                            if name:
                                name = name.split('\n')[0].strip()
                                name = re.sub(r'\s*\.\s*(?:2nd|3rd\+).*', '', name, flags=re.IGNORECASE)
                            break
                
                if not profile_url:
                    continue

                # Extract headline
                paras = card.find_elements(By.TAG_NAME, "p")
                headline = ""
                if len(paras) >= 2:
                    headline = (paras[1].get_attribute("textContent") or "").strip()
                if not headline:
                    subtitle_els = card.find_elements(By.CSS_SELECTOR, ".entity-result__primary-subtitle")
                    headline = (subtitle_els[0].get_attribute("textContent") or "").strip() if subtitle_els else ""

                if not name:
                    name = profile_url.split('/')[-1].replace('-', ' ').title()

                page_profiles.append({
                    "url": profile_url,
                    "name": name,
                    "headline": headline
                })
            except Exception as e:
                logger.warning(f"Error parsing search result card: {e}")

        if not page_profiles:
            logger.info("  No profiles extracted from page. Stopping search.")
            break

        logger.info(f"  Extracted {len(page_profiles)} target profiles from page {page_num}.")

        # Iterate profiles and comment on their posts
        for prof in page_profiles:
            if successful_comments >= limit:
                break

            profile_url = prof["url"]
            name = prof["name"]
            headline = prof["headline"]

            logger.info(f"\n  👤 Processing TPO profile: {name} ({profile_url})")
            logger.info(f"  💼 Headline: {headline}")

            # Check if already commented on posts from this author in TPO mode
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT id FROM ai_commented_posts WHERE author = ? AND comment_mode = 'tpo'", (name,))
                if cursor.fetchone():
                    logger.info(f"  ⏭️ Already commented on a post from {name} in TPO DB — skipping profile")
                    continue
            except Exception as db_err:
                logger.warning(f"DB check error: {db_err}")

            # Construct recent activity posts page URL
            posts_url = f"{profile_url}/recent-activity/all/"
            logger.info(f"  🔗 Navigating to posts: {posts_url}")
            
            try:
                driver.get(posts_url)
                human_delay(3.0, 5.0)
            except Exception as get_err:
                logger.warning(f"  Failed to load posts URL: {get_err}")
                continue

            # Wait for posts to load on the activity feed page
            start = time.time()
            posts_found = False
            posts = []
            while time.time() - start < 15:
                posts = js(driver, JS_FIND_POSTS) or []
                if len(posts) >= 1:
                    posts_found = True
                    break
                scroll_down(driver, px=400)
                human_delay(1.5, 2.5)

            if not posts_found:
                logger.warning(f"  ⚠️ No posts found on {name}'s activity feed.")
                continue

            # Scan activity posts for an eligible one
            logger.info(f"  Found {len(posts)} posts on feed. Scanning for first eligible post...")
            candidate_post = None
            post_url = ""
            post_text = ""
            
            for post in posts[:5]:  # check top 5 recent posts
                try:
                    # Get permalink
                    post_url = (get_post_permalink_via_menu(driver, post) or js(driver, JS_FIND_PERMALINK, post) or "")
                    if not post_url:
                        continue
                    # Get text
                    post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
                    # Check already commented
                    if already_commented(conn, post_url, post_text):
                        logger.info("  Already commented on this post — skipping")
                        continue
                    # Found candidate!
                    candidate_post = post
                    break
                except Exception as scan_err:
                    logger.warning(f"Error scanning post: {scan_err}")
                    continue

            if not candidate_post:
                logger.info(f"  ⏭️ No eligible posts found for {name}.")
                continue

            # Let's write the comment!
            logger.info(f"  🎯 Found target post: {post_url}")
            logger.info(f"  📝 Post snippet: {post_text[:100]}...")
            
            # Detect acronym/institute if headline has IIT/NIT/etc.
            matched_acronym = None
            headline_upper = headline.upper()
            for acr in _TPO_PRIORITY_INSTITUTES:
                if acr in headline_upper:
                    matched_acronym = acr
                    logger.info(f"  🏫 Matched priority institute: {matched_acronym}")
                    break

            text_for_ai = f"{post_text}\n(Author: {name}, Headline: {headline})"
            comment_text = generate_intelligent_comment(text_for_ai, mode="tpo", matched_acronym=matched_acronym, author_name=name)
            logger.info(f"  💬 Comment generated: {comment_text}")

            # Navigate to individual post page to comment safely
            try:
                driver.get(post_url)
                human_delay(3.0, 5.0)
            except Exception as post_get_err:
                logger.warning(f"  Failed to load individual post page: {post_get_err}")
                continue

            # Find post element on post page
            post_el = None
            for sel in ['[data-urn*="activity"]', '[data-urn*="ugcPost"]', 'article', 'div[role="article"]', 'main']:
                try:
                    els = driver.find_elements(By.CSS_SELECTOR, sel)
                    if els:
                        post_el = els[0]
                        break
                except Exception:
                    pass
            if not post_el:
                try:
                    post_el = driver.find_element(By.TAG_NAME, "body")
                except Exception:
                    pass

            if not open_comments(driver, post_el):
                logger.warning("  ❌ Could not open comments section on post page")
                continue
            human_delay(2.0, 3.0)

            success = post_comment_to_box(driver, comment_text)
            if success:
                record_comment(conn, post_url, name, post_text, comment_text, comment_mode="tpo")
                successful_comments += 1
                increment_progress(1)
                logger.info(f"  🎉 Comment successfully posted on {name}'s post! ({successful_comments}/{limit})")
                beep_success()
                if successful_comments >= limit:
                    break
                else:
                    human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
            else:
                logger.warning("  ❌ Failed to submit comment box")

        page_num += 1

    logger.info(f"  Finished TPO direct search task. Total comments posted: {successful_comments}/{limit}")
    return successful_comments > 0


    logger.info(f"  Finished TPO direct search task. Total comments posted: {successful_comments}/{limit}")
    return successful_comments > 0


def run_task34_placement_coordinator_comment(driver, conn, max_comments=None):
    """
    Task 34: Placement Coordinator Comment by searching people directly.
    """
    logger.info("\n" + "=" * 60)
    logger.info("💼 TASK 34: AI Comment on Placement Coordinators (Direct People Search)")
    logger.info("=" * 60)
    log_current_progress()

    limit = max_comments if max_comments is not None else get_task_subtask_limit("Task 34: AI Comment (Placement Coordinators)")
    
    search_urls = [
        "https://www.linkedin.com/search/results/people/?keywords=Placement%20Coordinator&origin=GLOBAL_SEARCH_HEADER",
        "https://www.linkedin.com/search/results/people/?keywords=Placement%20Executive&origin=GLOBAL_SEARCH_HEADER"
    ]
    # Pick a random one or alternate
    base_search_url = random.choice(search_urls)
    
    successful_comments = 0
    page_num = 1
    max_pages = 4  # safety cap
    
    while successful_comments < limit and page_num <= max_pages:
        search_url = f"{base_search_url}&page={page_num}"
        logger.info(f"  🔍 Opening search page {page_num}: {search_url}")
        open_new_tab(driver, search_url)
        human_delay(3.5, 5.0)

        cur = driver.current_url.lower()
        if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
            logger.error("❌ Not logged in")
            return False

        # Wait for cards to load
        start_time = time.time()
        cards_found = False
        cards = []
        card_selectors = [
            "li.reusable-search__result-container",
            ".reusable-search__result-container",
            "li.entity-result",
            ".entity-result",
            "div[role='listitem']",
            "[role='listitem']"
        ]

        selected_selector = ""
        while time.time() - start_time < 15:
            for sel in card_selectors:
                found_els = driver.find_elements(By.CSS_SELECTOR, sel)
                valid_cards = []
                for el in found_els:
                    try:
                        links = el.find_elements(By.TAG_NAME, "a")
                        has_profile = any("/in/" in (l.get_attribute("href") or "") for l in links)
                        if has_profile:
                            valid_cards.append(el)
                    except Exception:
                        pass
                if len(valid_cards) >= 1:
                    cards = valid_cards
                    cards_found = True
                    selected_selector = sel
                    break
            if cards_found:
                break
            scroll_down(driver, px=400)
            human_delay(1.0, 2.0)

        if not cards_found:
            logger.warning(f"⚠️ No search result cards found on page {page_num}.")
            break

        logger.info(f"  Found {len(cards)} search results on page {page_num}.")
        
        # Extract profiles from page
        page_profiles = []
        for card in cards:
            try:
                links = card.find_elements(By.TAG_NAME, "a")
                profile_url = ""
                name = ""
                is_first_degree = False
                for l in links:
                    href = l.get_attribute("href") or ""
                    if "/in/" in href:
                        clean_url = href.split('?')[0].rstrip('/')
                        username_part = clean_url.split('/in/')[-1]
                        if '/' not in username_part and len(username_part) > 2:
                            profile_url = clean_url
                            raw_name_text = (l.get_attribute("textContent") or "").strip()
                            if "1st" in raw_name_text or "· 1st" in (card.text or ""):
                                is_first_degree = True
                            if raw_name_text:
                                name = raw_name_text.split('\n')[0].strip()
                                name = re.sub(r'\s*[\u00b7\u2022\.\-]\s*(?:1st|2nd|3rd\+).*', '', name, flags=re.IGNORECASE)
                            break
                
                if not profile_url:
                    continue

                # Extract headline
                paras = card.find_elements(By.TAG_NAME, "p")
                headline = ""
                if len(paras) >= 2:
                    headline = (paras[1].get_attribute("textContent") or "").strip()
                if not headline:
                    subtitle_els = card.find_elements(By.CSS_SELECTOR, ".entity-result__primary-subtitle")
                    headline = (subtitle_els[0].get_attribute("textContent") or "").strip() if subtitle_els else ""

                if not name:
                    name = profile_url.split('/')[-1].replace('-', ' ').title()

                page_profiles.append({
                    "url": profile_url,
                    "name": name,
                    "headline": headline,
                    "is_first_degree": is_first_degree
                })
            except Exception as e:
                logger.warning(f"Error parsing search result card: {e}")

        if not page_profiles:
            logger.info("  No profiles extracted from page. Stopping search.")
            break

        logger.info(f"  Extracted {len(page_profiles)} target profiles from page {page_num}.")

        # Iterate profiles and comment on their posts
        for prof in page_profiles:
            if successful_comments >= limit:
                break

            profile_url = prof["url"]
            name = prof["name"]
            headline = prof["headline"]
            is_first_degree = prof.get("is_first_degree", False)

            logger.info(f"\n  👤 Processing Placement Coordinator profile: {name} ({profile_url})")
            logger.info(f"  💼 Headline: {headline}")
            logger.info(f"  🤝 Connection status: {'1st degree' if is_first_degree else 'Not 1st degree'}")

            # Check if this placement coordinator has been contacted or is connected
            skip_referral = False
            try:
                import sqlite3
                conn_temp = sqlite3.connect(CONNECTIONS_DB)
                cursor_temp = conn_temp.cursor()
                cursor_temp.execute("SELECT id, message FROM sent_connections WHERE name = ?", (name,))
                db_row = cursor_temp.fetchone()
                
                if db_row:
                    skip_referral = True
                    logger.info(f"  ℹ️ Found {name} in sent_connections database (Message/Status: {db_row[1]}). Referral pitch will be skipped.")
                
                # If they are a 1st degree connection but not in DB, add them to keep a record in the database
                if is_first_degree:
                    skip_referral = True
                    if not db_row:
                        cursor_temp.execute(
                            "INSERT INTO sent_connections (name, headline, message) VALUES (?, ?, ?)",
                            (name, headline, "[Already connected on network]")
                        )
                        conn_temp.commit()
                        logger.info(f"  📥 Recorded 1st degree connection for {name} in connections DB.")
                
                conn_temp.close()
            except Exception as conn_db_err:
                logger.warning(f"Error querying/updating connections DB: {conn_db_err}")

            # Check if already commented on posts from this author in placement_coordinator mode
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT id FROM ai_commented_posts WHERE author = ? AND comment_mode = 'placement_coordinator'", (name,))
                if cursor.fetchone():
                    logger.info(f"  ⏭️ Already commented on a post from {name} in placement DB — skipping profile")
                    continue
            except Exception as db_err:
                logger.warning(f"DB check error: {db_err}")

            # Construct recent activity posts page URL
            posts_url = f"{profile_url}/recent-activity/all/"
            logger.info(f"  🔗 Navigating to posts: {posts_url}")
            
            try:
                driver.get(posts_url)
                human_delay(3.0, 5.0)
            except Exception as get_err:
                logger.warning(f"  Failed to load posts URL: {get_err}")
                continue

            # Wait for posts to load on the activity feed page
            start = time.time()
            posts_found = False
            posts = []
            while time.time() - start < 15:
                posts = js(driver, JS_FIND_POSTS) or []
                if len(posts) >= 1:
                    posts_found = True
                    break
                scroll_down(driver, px=400)
                human_delay(1.5, 2.5)

            if not posts_found:
                logger.warning(f"  ⚠️ No posts found on {name}'s activity feed.")
                continue

            # Scan activity posts for an eligible one
            logger.info(f"  Found {len(posts)} posts on feed. Scanning for first eligible post...")
            candidate_post = None
            post_url = ""
            post_text = ""
            
            for post in posts[:5]:  # check top 5 recent posts
                try:
                    # Get permalink
                    post_url = (get_post_permalink_via_menu(driver, post) or js(driver, JS_FIND_PERMALINK, post) or "")
                    if not post_url:
                        continue
                    # Get text
                    post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
                    # Check already commented
                    if already_commented(conn, post_url, post_text):
                        logger.info("  Already commented on this post — skipping")
                        continue
                    # Found candidate!
                    candidate_post = post
                    break
                except Exception as scan_err:
                    logger.warning(f"Error scanning post: {scan_err}")
                    continue

            if not candidate_post:
                logger.info(f"  ⏭️ No eligible posts found for {name}.")
                continue

            # Let's write the comment!
            logger.info(f"  🎯 Found target post: {post_url}")
            logger.info(f"  📝 Post snippet: {post_text[:100]}...")
            
            text_for_ai = f"{post_text}\n(Author: {name}, Headline: {headline})"
            comment_text = generate_intelligent_comment(text_for_ai, mode="placement_coordinator", matched_acronym=None, author_name=name)
            logger.info(f"  💬 Comment generated: {comment_text}")

            # Navigate to individual post page to comment safely
            try:
                driver.get(post_url)
                human_delay(3.0, 5.0)
            except Exception as post_get_err:
                logger.warning(f"  Failed to load individual post page: {post_get_err}")
                continue

            # Find post element on post page
            post_el = None
            for sel in ['[data-urn*="activity"]', '[data-urn*="ugcPost"]', 'article', 'div[role="article"]', 'main']:
                try:
                    els = driver.find_elements(By.CSS_SELECTOR, sel)
                    if els:
                        post_el = els[0]
                        break
                except Exception:
                    pass
            if not post_el:
                try:
                    post_el = driver.find_element(By.TAG_NAME, "body")
                except Exception:
                    pass

            if not open_comments(driver, post_el):
                logger.warning("  ❌ Could not open comments section on post page")
                continue
            human_delay(2.0, 3.0)

            # Split comment_text into main comment and PlacementHub note if it has double newlines
            paragraphs = [p.strip() for p in comment_text.split("\n\n") if p.strip()]
            if len(paragraphs) >= 2 and not skip_referral:
                main_comment = paragraphs[0]
                referral_comment = "\n\n".join(paragraphs[1:])
            else:
                main_comment = paragraphs[0] if paragraphs else comment_text
                referral_comment = None

            success = post_comment_to_box(driver, main_comment)
            if success:
                if referral_comment:
                    logger.info("  ⏳ Waiting to post PlacementHub note as a separate comment...")
                    human_delay(3.0, 5.0)
                    if post_comment_to_box(driver, referral_comment):
                        logger.info("  🎉 PlacementHub note posted successfully as a separate comment!")
                    else:
                        logger.warning("  ⚠️ Failed to post PlacementHub note as a separate comment.")

                actual_recorded_comment = main_comment if skip_referral else comment_text
                record_comment(conn, post_url, name, post_text, actual_recorded_comment, comment_mode="placement_coordinator")
                successful_comments += 1
                increment_progress(1)
                logger.info(f"  🎉 Comment successfully posted on {name}'s post! ({successful_comments}/{limit})")
                beep_success()
                if successful_comments >= limit:
                    break
                else:
                    human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
            else:
                logger.warning("  ❌ Failed to submit comment box")

        page_num += 1

    logger.info(f"  Finished Placement Coordinator direct search task. Total comments posted: {successful_comments}/{limit}")
    return successful_comments > 0


# ==================== TASK 2: CONGRATULATE ====================
def init_congrats_db():
    conn = sqlite3.connect(CONGRATS_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS congratulated_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, post_url TEXT UNIQUE,
        author TEXT, post_text TEXT, comment TEXT, profile_key TEXT,
        congratulated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    existing = {r[1] for r in conn.execute("PRAGMA table_info(congratulated_posts)")}
    for col, typ in [("author","TEXT"),("post_text","TEXT"),("comment","TEXT"),
                     ("profile_key","TEXT"),("congratulated_at","TIMESTAMP DEFAULT CURRENT_TIMESTAMP")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE congratulated_posts ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def init_connections_db():
    conn = sqlite3.connect(CONNECTIONS_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS sent_connections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        headline TEXT,
        sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        message TEXT
    )""")
    conn.commit()
    return conn


def init_colleges_db():
    conn = sqlite3.connect(COLLEGES_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS colleges (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT UNIQUE,
        imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.commit()
    return conn



def _text_hash(text):
    """Short MD5 hash of post text used as a fallback dedup key."""
    if not text:
        return ""
    return "texthash_" + hashlib.md5(text[:300].encode("utf-8", errors="replace")).hexdigest()[:16]


def already_congratulated(conn, post_url, post_text=""):
    if not conn:
        return False
    try:
        if post_url:
            if conn.execute(
                "SELECT id FROM congratulated_posts WHERE post_url=?", (post_url,)
            ).fetchone():
                return True
        # Also check by text hash so posts without a URL aren't re-congratulated
        th = _text_hash(post_text)
        if th:
            if conn.execute(
                "SELECT id FROM congratulated_posts WHERE post_url=?", (th,)
            ).fetchone():
                return True
        return False
    except Exception:
        return False


def record_congratulation(conn, post_url, author, post_text, comment):
    if not conn:
        return
    # Use text hash as key when URL is missing — ensures dedup works across runs
    key = post_url or _text_hash(post_text) or f"unknown_{PROFILE_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        conn.execute(
            "INSERT OR IGNORE INTO congratulated_posts (post_url,author,post_text,comment,profile_key) VALUES (?,?,?,?,?)",
            (key, author, (post_text or "")[:500], comment, PROFILE_NAME)
        )
        conn.commit()
        logger.info(f"  💾 Saved to DB — key: {key[:80]}")
    except Exception as e:
        logger.error(f"record_congratulation DB error: {e}")


def post_congratulations_t2(driver, comment_text):
    """
    Post a congratulatory comment using the robust approach from the standalone script:
    - execCommand('insertText') for reliable typing in LinkedIn's Quill editor
    - Walks up DOM to find the comment form container
    - Searches for submit button INSIDE that container to avoid clicking the wrong button
    - 4 fallback submit strategies
    """
    try:
        # --- Find the comment box ---
        boxes = driver.find_elements(By.CSS_SELECTOR,
            'div[contenteditable="true"], div[role="textbox"]')
        comment_box = None
        for box in boxes:
            label = (box.get_attribute("aria-label") or "").lower()
            ph    = (box.get_attribute("data-placeholder") or "").lower()
            if "comment" in label or "comment" in ph or "add a comment" in label:
                comment_box = box
                break
        if not comment_box:
            for box in boxes:
                if box.is_displayed():
                    comment_box = box
                    break
        if not comment_box:
            logger.warning("  No contenteditable comment box found on page")
            return False

        logger.info(f"  Found comment box, label='{comment_box.get_attribute('aria-label')}'")
        driver.execute_script("arguments[0].scrollIntoView(true);", comment_box)
        human_delay(0.5, 1.0)

        # --- Type via execCommand (most reliable for LinkedIn Quill editor) ---
        driver.execute_script("arguments[0].click(); arguments[0].focus();", comment_box)
        human_delay(0.5, 1.0)
        driver.execute_script(
            "arguments[0].focus(); document.execCommand('insertText', false, arguments[1]);",
            comment_box, comment_text
        )
        human_delay(1.0, 1.5)

        # Verify text was entered
        cur_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
        if len(cur_text) < 5:
            # Fallback: clipboard paste
            logger.info("  execCommand produced no text — trying clipboard paste")
            if _write_clipboard(comment_text):
                ActionChains(driver).key_down(Keys.CONTROL).send_keys('v').key_up(Keys.CONTROL).perform()
                human_delay(1.0, 1.5)

        # --- Fire React events to enable the submit button ---
        driver.execute_script("""
            let box = arguments[0];
            box.dispatchEvent(new InputEvent('input',  { bubbles: true, data: box.textContent }));
            box.dispatchEvent(new Event('change', { bubbles: true }));
            box.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true }));
        """, comment_box)
        human_delay(3.0, 4.0)

        # --- Walk up DOM to find the comment form container ---
        form_container = driver.execute_script("""
            const box = arguments[0];
            let el = box;
            for (let i = 0; i < 15; i++) {
                if (!el || !el.parentElement) break;
                el = el.parentElement;
                const tag = el.tagName && el.tagName.toLowerCase();
                const cls = el.className || '';
                if (tag === 'form' || cls.includes('comment-box') ||
                    cls.includes('comment-editor') || cls.includes('comments-comment-box') ||
                    cls.includes('editor') || cls.includes('ql-editor')) {
                    return el;
                }
                if (el.querySelectorAll('button').length >= 1 &&
                    el.querySelectorAll('div[contenteditable]').length >= 1) {
                    return el;
                }
            }
            return null;
        """, comment_box)
        logger.info(f"  Comment form container found: {form_container is not None}")

        posted = False

        # --- Strategy 1: artdeco-button--primary INSIDE the comment form ---
        if form_container:
            primary_btns = form_container.find_elements(By.CSS_SELECTOR, "button.artdeco-button--primary")
        else:
            primary_btns = driver.find_elements(By.CSS_SELECTOR, "button.artdeco-button--primary")

        logger.info(f"  Found {len(primary_btns)} primary button(s)")
        for btn in primary_btns:
            if not btn.is_displayed():
                continue
            btn_text = (btn.text or "").strip()
            disabled = btn.get_attribute("disabled")
            logger.info(f"  Primary btn: '{btn_text}' disabled={disabled}")
            if disabled:
                driver.execute_script(
                    "arguments[0].removeAttribute('disabled');"
                    "arguments[0].removeAttribute('aria-disabled');", btn)
                human_delay(0.5, 0.8)
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                human_delay(0.5, 0.8)
                driver.execute_script("arguments[0].click();", btn)
                logger.info(f"  Clicked primary submit button: '{btn_text}'")
                posted = True
                break
            except Exception:
                try:
                    ActionChains(driver).move_to_element(btn).click().perform()
                    logger.info(f"  Clicked primary submit button (ActionChains)")
                    posted = True
                    break
                except Exception:
                    pass

        # --- Strategy 2: text-based button search INSIDE the form ---
        if not posted:
            logger.info("  Trying text-based button search inside comment form...")
            all_btns = form_container.find_elements(By.TAG_NAME, "button") if form_container                        else driver.find_elements(By.TAG_NAME, "button")
            for btn in all_btns:
                t    = (btn.text or "").strip().lower()
                aria = (btn.get_attribute("aria-label") or "").lower()
                if t not in ("comment", "post", "post comment") and "post comment" not in aria:
                    continue
                if not btn.is_displayed():
                    continue
                if form_container is None:
                    btn_y = btn.location.get('y', 0)
                    box_y = comment_box.location.get('y', 0)
                    if abs(btn_y - box_y) > 250:
                        continue
                disabled = btn.get_attribute("disabled")
                if disabled:
                    driver.execute_script("arguments[0].removeAttribute('disabled');", btn)
                    human_delay(0.3, 0.5)
                try:
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                    human_delay(0.5, 0.8)
                    driver.execute_script("arguments[0].click();", btn)
                    logger.info(f"  Clicked submit button by text: '{t}'")
                    posted = True
                    break
                except Exception:
                    pass

        # --- Strategy 3: Enter key ---
        if not posted:
            try:
                logger.info("  Trying Enter key to submit...")
                comment_box.click()
                human_delay(0.3, 0.5)
                comment_box.send_keys(Keys.ENTER)
                logger.info("  Submitted via Enter")
                posted = True
            except Exception:
                pass

        # --- Strategy 4: Ctrl+Enter ---
        if not posted:
            try:
                logger.info("  Trying Ctrl+Enter to submit...")
                comment_box.send_keys(Keys.CONTROL, Keys.ENTER)
                logger.info("  Submitted via Ctrl+Enter")
                posted = True
            except Exception:
                pass

        if posted:
            human_delay(4.0, 5.0)
            # Verify comment box is gone (text cleared = submitted)
            try:
                final = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
                if len(final) > 5:
                    logger.warning("  Comment box still has text — submission may have failed")
                    return False
            except Exception:
                pass  # element may be detached = modal closed = success
            speak_text("Congratulations posted.")
            return True

        logger.warning("  Could not submit comment")
        return False

    except Exception as e:
        logger.error(f"post_congratulations_t2 error: {e}")
        return False


def find_shadow_element(driver, parent_element, css_selector, text_contains=None):
    try:
        js_find = """
            var parent = arguments[0];
            var root = parent ? parent.shadowRoot : null;
            if (!root) return null;
            var els = root.querySelectorAll(arguments[1]);
            var matchText = arguments[2];
            if (matchText) {
                matchText = matchText.toLowerCase();
                for (var i = 0; i < els.length; i++) {
                    var txt = (els[i].textContent || '').trim().toLowerCase();
                    if (txt.indexOf(matchText) !== -1) {
                        return els[i];
                    }
                }
                return null;
            }
            return els.length > 0 ? els[0] : null;
        """
        return driver.execute_script(js_find, parent_element, css_selector, text_contains)
    except Exception:
        return None


def run_task32_connect(driver, conn):
    """
    Task 32: Propose connection to a Placement Coordinator from IIT.
    """
    import re
    import json
    # Check daily connection invitation limit (safety limit of 8 per day)
    today_sent_count = 0
    MAX_INVITES_PER_DAY = 8
    try:
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*) FROM sent_connections 
            WHERE strftime('%Y-%m-%d', sent_at) = strftime('%Y-%m-%d', 'now')
        """)
        today_sent_count = c.fetchone()[0]
        logger.info(f"  📊 Total connection requests sent today: {today_sent_count}/{MAX_INVITES_PER_DAY}")
    except Exception as db_err:
        logger.warning(f"Error querying daily count from DB: {db_err}")

    if today_sent_count >= MAX_INVITES_PER_DAY:
        msg = f"⚠️ Daily connection invitation limit of {MAX_INVITES_PER_DAY} reached for today!"
        logger.warning(f"  {msg}")
        speak_text("LinkedIn daily connection limit reached.")
        return True

    # Search URL
    search_url = "https://www.linkedin.com/search/results/people/?keywords=placement%20coordinmator%20iit&origin=FACETED_SEARCH&network=%5B%22S%22%5D"
    open_new_tab(driver, search_url)
    human_delay(3.0, 5.0)

    cur = driver.current_url.lower()
    if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Not logged in")
        return False

    log_page_diagnostic(driver)

    # Wait for search results/cards to load
    start_time = time.time()
    cards_found = False
    cards = []
    card_selectors = [
        "div[role='listitem']",
        "[role='listitem']",
        "li.reusable-search__result-container",
        ".reusable-search__result-container",
        "li.entity-result",
        ".entity-result",
        ".entity-result__item",
        "[data-chameleon-result-urn]",
        "[componentkey*='SearchResults_']"
    ]
    
    selected_selector = ""
    while time.time() - start_time < 15:
        for sel in card_selectors:
            found_els = driver.find_elements(By.CSS_SELECTOR, sel)
            valid_cards = []
            for el in found_els:
                try:
                    links = el.find_elements(By.TAG_NAME, "a")
                    has_profile = any("/in/" in (l.get_attribute("href") or "") for l in links)
                    if has_profile:
                        valid_cards.append(el)
                except Exception:
                    pass
            if len(valid_cards) >= 1:
                cards = valid_cards
                cards_found = True
                selected_selector = sel
                break
        if cards_found:
            break
        scroll_down(driver, px=400)
        human_delay(1.0, 2.0)

    if not cards_found:
        logger.warning("⚠️ No search result cards found")
        try:
            diag_html = os.path.join(LOG_DIR, "task32_search_failure.html")
            with open(diag_html, "w", encoding="utf-8", errors="ignore") as f:
                f.write(driver.page_source)
            diag_png = os.path.join(LOG_DIR, "task32_search_failure.png")
            driver.save_screenshot(diag_png)
            logger.info(f"  📸 Saved failure diagnostic HTML: {diag_html}")
            logger.info(f"  📸 Saved failure diagnostic screenshot: {diag_png}")
        except Exception as diag_err:
            logger.debug(f"Failed to save search failure diagnostics: {diag_err}")
        return False

    # Scan cards for all eligible candidates (name + connect btn + not already sent)
    logger.info(f"  Found {len(cards)} search results on page using selector '{selected_selector}'.")
    candidates = []  # list of (card, name, headline, connect_btn_elem)

    for card in cards:
        try:
            # Connect button can be <button> or <a>
            clickables = card.find_elements(By.XPATH, ".//button | .//a")
            card_connect_btn = None
            for elem in clickables:
                elem_text = (elem.get_attribute("textContent") or "").strip()
                if "connect" in elem_text.lower() and len(elem_text) < 20:
                    card_connect_btn = elem
                    break
            if not card_connect_btn:
                continue

            # Extract name: Look for profile links containing /in/
            links = card.find_elements(By.TAG_NAME, "a")
            profile_links = []
            for l in links:
                href = l.get_attribute("href") or ""
                if "/in/" in href:
                    profile_links.append(l)

            clean_name = ""
            if len(profile_links) >= 2:
                clean_name = (profile_links[1].get_attribute("textContent") or "").strip()

            if not clean_name and profile_links:
                full_name = (profile_links[0].get_attribute("textContent") or "").strip()
                name_lines = full_name.split('\n')
                clean_name = name_lines[0].strip()
                clean_name = re.sub(r'\s*\.\s*(?:2nd|3rd\+).*', '', clean_name, flags=re.IGNORECASE)

            if not clean_name:
                paras = card.find_elements(By.TAG_NAME, "p")
                if paras:
                    first_para = (paras[0].get_attribute("textContent") or "").strip()
                    clean_name = re.split(r'\s*[\u00b7\u2022]\s*|\s{2,}', first_para)[0].strip()

            if not clean_name:
                continue

            # Extract headline
            paras = card.find_elements(By.TAG_NAME, "p")
            headline = ""
            if len(paras) >= 2:
                headline = (paras[1].get_attribute("textContent") or "").strip()
            if not headline:
                subtitle_els = card.find_elements(By.CSS_SELECTOR, ".entity-result__primary-subtitle")
                headline = (subtitle_els[0].get_attribute("textContent") or "").strip() if subtitle_els else ""

            # Check if already sent
            c = conn.cursor()
            c.execute("SELECT id FROM sent_connections WHERE name = ? OR headline = ?", (clean_name, headline))
            if c.fetchone():
                logger.info(f"  ⏭️ Already sent to {clean_name} — skipping")
                continue

            candidates.append((card, clean_name, headline, card_connect_btn))

        except Exception as card_err:
            logger.debug(f"Error scanning card: {card_err}")
            continue

    if not candidates:
        logger.warning("⚠️ No eligible connection candidates found on this page")
        try:
            diag_html = os.path.join(LOG_DIR, "task32_no_candidates.html")
            with open(diag_html, "w", encoding="utf-8", errors="ignore") as f:
                f.write(driver.page_source)
            diag_png = os.path.join(LOG_DIR, "task32_no_candidates.png")
            driver.save_screenshot(diag_png)
            logger.info(f"  📸 Saved diagnostic HTML: {diag_html}")
            logger.info(f"  📸 Saved diagnostic screenshot: {diag_png}")
        except Exception as diag_err:
            logger.debug(f"Failed to save no candidates diagnostics: {diag_err}")
        return False

    logger.info(f"  👥 {len(candidates)} eligible candidate(s) found — will try each until one succeeds.")
    search_page_url = driver.current_url  # remember URL to go back if needed

    # Query database to find note-based connection requests sent this month
    note_sent_count = 0
    try:
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*) FROM sent_connections 
            WHERE strftime('%Y-%m', sent_at) = strftime('%Y-%m', 'now')
              AND message NOT LIKE '[Sent without note%'
        """)
        note_sent_count = c.fetchone()[0]
        logger.info(f"  📊 Personalized connection requests sent this month: {note_sent_count}")
    except Exception as db_err:
        logger.warning(f"Error querying connection count from DB: {db_err}")

    MAX_PERSONALIZED_INVITES_PER_MONTH = 3  # LinkedIn free accounts cap custom notes at 3-5 per month
    send_with_note = (note_sent_count < MAX_PERSONALIZED_INVITES_PER_MONTH)
    if not send_with_note:
        logger.warning(f"  ⚠️ Monthly limit ({MAX_PERSONALIZED_INVITES_PER_MONTH}) reached or exceeded. Will send WITHOUT note.")

    # ---- Inner helper: attempt to send invite to one candidate -----------------
    def _attempt_send(target_name, target_headline, connect_btn):
        nonlocal send_with_note
        """
        Click the Connect button for this candidate, fill the note, and submit.
        Returns True on confirmed success, False if this candidate should be skipped.
        """
        # Default fallbacks
        first_name  = target_name.split()[0] if target_name else "there"
        role_title  = "Placement Coordinator"
        college_name = "IIT"

        # Ask LLM to extract fields cleanly
        prompt = f"""You are a data extraction helper for a professional network assistant.
Given a person's name and headline from their LinkedIn profile card:
Name: {target_name}
Headline: {target_headline}

Please extract:
1. First name (properly capitalized, e.g. "Abhishek").
2. The specific placement-related role/title (e.g. "Placement Coordinator" or "Overall Placement Coordinator"). If the headline does not specify one, use "Placement Coordinator".
3. The specific IIT college name (e.g. "IIT Kanpur" or "IIT Kharagpur"). If the headline does not specify one, use "IIT".

Output the response in exactly this JSON format:
{{
  "name": "extracted_first_name",
  "role": "extracted_placement_role",
  "college": "extracted_college"
}}
No other text, no explanations, no markdown wrappers, just raw JSON."""

        try:
            logger.info("  🧠 Extracting profile details via NVIDIA LLM...")
            resp, _ = suite_nvidia_chat(prompt, max_tokens=100, temperature=0.1)
            match = re.search(r'\{.*?\}', resp, re.DOTALL)
            if match:
                data = json.loads(match.group(0))
                first_name   = data.get("name",    first_name).strip()
                role_title   = data.get("role",    role_title).strip()
                college_name = data.get("college", college_name).strip()
                logger.info(f"  LLM Extracted -> Name: {first_name}, Role: {role_title}, College: {college_name}")
            else:
                logger.warning("  Could not parse JSON from LLM response. Using heuristic fallback.")
        except Exception as llm_err:
            logger.warning(f"  ⚠️ LLM extraction error: {llm_err}. Using heuristic fallback.")
            m_coll = re.search(r'\b(IIT\s+[a-zA-Z]+)\b', target_headline, re.IGNORECASE)
            if m_coll:
                college_name = m_coll.group(1).strip()
            m_role = re.search(r'\b([a-zA-Z\s]*Placement\s+Coordinator[a-zA-Z\s]*)\b', target_headline, re.IGNORECASE)
            if m_role:
                role_title = m_role.group(1).strip()

        # Compose note — LinkedIn caps connection notes at 200 characters in the current UI.
        # Template 1: concise (fits most cases)
        note_template = f"Hi {first_name}, I'm building PlacementHub for campus placements. Would love to connect and learn from your experience as {role_title} at {college_name}. Thank you."
        if len(note_template) > 200:
            # Template 2: even shorter
            note_template = f"Hi {first_name}, I'm building PlacementHub for campus placements. I'd love to connect and learn from your role at {college_name}. Thank you."
        if len(note_template) > 200:
            # Hard truncate at 197 + ellipsis
            note_template = note_template[:197] + "..."

        logger.info(f"  ✉️ Note ({len(note_template)} chars): {note_template}")

        # Scroll connect button to center and click it
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", connect_btn)
        human_delay(0.5, 1.0)
        logger.info("  👉 Clicking Connect button...")
        try:
            connect_btn.click()
        except Exception:
            driver.execute_script("arguments[0].click();", connect_btn)
        human_delay(2.5, 4.0)

        # Locate #interop-outlet wrapper (handles Shadow DOM layout)
        outlet = None
        try:
            outlet = driver.find_element(By.ID, "interop-outlet")
        except Exception:
            pass

        # --- Check if a modal/dialog actually appeared ---
        modal_appeared = False
        try:
            if outlet:
                modal_appeared = driver.execute_script(
                    "var r=arguments[0].shadowRoot; return r ? r.querySelectorAll('button, textarea').length > 0 : false;",
                    outlet
                )
            if not modal_appeared:
                # Fallback: look for any visible dialog or modal
                modal_appeared = bool(driver.find_elements(By.XPATH,
                    "//div[@role='dialog'] | //div[contains(@class,'modal')] | //textarea"))
        except Exception:
            pass

        if not modal_appeared:
            logger.warning(f"  ⚠️ No modal appeared after clicking Connect for {target_name} — profile may not allow it. Skipping.")
            return False

        # Check if personalized invitation limit is reached before trying to personalize
        limit_reached = (not send_with_note)
        if limit_reached:
            logger.info("  👉 Personalized invites exhausted/disabled. Directing to Send without a note.")
        else:
            modal_text = ""
            try:
                if outlet:
                    modal_text = driver.execute_script("var r=arguments[0].shadowRoot; return r ? r.textContent : '';", outlet) or ""
                if not modal_text:
                    dialogs = driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[contains(@class,'modal')]")
                    if dialogs:
                        modal_text = dialogs[0].text
            except Exception as txt_err:
                logger.debug(f"Error reading modal text: {txt_err}")

            if modal_text:
                lower_text = modal_text.lower()
                if "0 personalized invitation" in lower_text or "reached your limit" in lower_text or ("remaining for this month" in lower_text and (" 0 " in lower_text or "no " in lower_text)):
                    logger.warning("  ⚠️ Personalized invitation limit reached (0 remaining).")
                    limit_reached = True
                    send_with_note = False

        # If limit reached, click "Send without a note" directly
        if limit_reached:
            send_without_btn = None
            if outlet:
                send_without_btn = driver.execute_script("""
                    var parent = arguments[0];
                    var root = parent ? parent.shadowRoot : null;
                    if (!root) return null;
                    var els = root.querySelectorAll('button');
                    for (var i = 0; i < els.length; i++) {
                        var txt = (els[i].textContent || '').trim().toLowerCase();
                        if (txt.indexOf('without') !== -1 || txt === 'send without a note') return els[i];
                    }
                    return null;
                """, outlet)
            if not send_without_btn:
                for elem in driver.find_elements(By.XPATH, "//button | //a"):
                    try:
                        txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                        if "without" in txt and ("send" in txt or "connect" in txt):
                            send_without_btn = elem; break
                    except Exception:
                        pass

            if send_without_btn:
                logger.info("  👉 Clicking 'Send without a note' directly due to limit...")
                try:
                    send_without_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", send_without_btn)
                human_delay(2.5, 4.0)
                
                # Verify closed
                popup_closed = False
                for attempt in range(10):
                    time.sleep(0.5)
                    try:
                        if outlet:
                            still_open = driver.execute_script("""
                                var r = arguments[0].shadowRoot;
                                if (!r) return false;
                                var els = r.querySelectorAll('button');
                                for (var i = 0; i < els.length; i++) {
                                    var txt = (els[i].textContent || '').toLowerCase();
                                    if (txt.indexOf('without') !== -1 || txt.indexOf('add a note') !== -1 || txt.indexOf('send invitation') !== -1) {
                                        return true;
                                    }
                                }
                                return false;
                            """, outlet)
                            if not still_open:
                                popup_closed = True; break
                        else:
                            popup_closed = len(driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[contains(@class,'modal')]")) == 0
                            if popup_closed:
                                break
                    except Exception:
                        popup_closed = True; break

                if popup_closed:
                    # Record in SQLite database
                    c = conn.cursor()
                    c.execute("INSERT INTO sent_connections (name, headline, message) VALUES (?, ?, ?)",
                              (target_name, target_headline, "[Sent without note due to limit]"))
                    conn.commit()
                    logger.info(f"  ✅ Connection request (without note due to limit) recorded in DB for {target_name}!")
                    beep_success()
                    return True
                else:
                    logger.warning("  ⚠️ Popup did not close after clicking Send without note.")

        # Click "Add a note" button (if present and limit not reached)
        note_btn_found = False
        try:
            note_btn = None
            if outlet:
                note_btn = find_shadow_element(driver, outlet, "button, a", "add a note")
            if not note_btn:
                all_buttons = driver.find_elements(By.TAG_NAME, "button")
                for btn in all_buttons:
                    if "Add a note" in btn.text:
                        note_btn = btn
                        break
            if not note_btn:
                all_links = driver.find_elements(By.TAG_NAME, "a")
                for lnk in all_links:
                    if "Add a note" in lnk.text:
                        note_btn = lnk
                        break
            if not note_btn:
                try:
                    note_btn = driver.find_element(By.XPATH, "//button[contains(., 'Add a note')] | //a[contains(., 'Add a note')]")
                except Exception:
                    pass

            if note_btn:
                logger.info("  👉 Clicking 'Add a note'...")
                try:
                    note_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", note_btn)
                note_btn_found = True
                human_delay(1.5, 2.5)
            else:
                logger.info("  'Add a note' button not found — checking if textarea already visible...")
        except Exception as modal_err:
            logger.debug(f"Error searching for 'Add a note': {modal_err}")

        # Find textarea
        textarea = None
        try:
            if outlet:
                textarea = find_shadow_element(driver, outlet, "textarea")
            if not textarea:
                for by, sel in [
                    (By.ID, "custom-message"),
                    (By.XPATH, "//textarea[@id='custom-message' or @name='message']"),
                    (By.TAG_NAME, "textarea"),
                    (By.XPATH, "//textarea"),
                ]:
                    try:
                        el = driver.find_element(by, sel)
                        if el.is_displayed():
                            textarea = el
                            break
                    except Exception:
                        pass
        except Exception:
            pass

        if not textarea:
            logger.warning(f"  ⚠️ Could not find note textarea for {target_name} — profile may not allow a note. Attempting fallback: send without a note...")
            # Toggle send_with_note to False so subsequent attempts in this run go straight to Send without note!
            send_with_note = False
            logger.warning("  ⚠️ Toggling send_with_note = False for subsequent attempts in this run.")

            # Try to close/dismiss any open modal (upsell or editor) first
            # Try Shadow DOM first
            try:
                if outlet:
                    dismiss_btn = driver.execute_script("""
                        var parent = arguments[0];
                        var root = parent ? parent.shadowRoot : null;
                        if (!root) return null;
                        return root.querySelector('button[aria-label="Dismiss"]') || 
                               root.querySelector('button.artdeco-modal__dismiss') || 
                               root.querySelector('button[data-test-modal-close-btn]');
                    """, outlet)
                    if dismiss_btn:
                        logger.info("  👉 Clicking dismiss button inside Shadow DOM...")
                        try:
                            dismiss_btn.click()
                        except Exception:
                            driver.execute_script("arguments[0].click();", dismiss_btn)
            except Exception as dismiss_err:
                logger.debug(f"Shadow DOM dismiss failed: {dismiss_err}")

            # Document level fallback
            try:
                dismiss_btn = driver.find_element(By.XPATH, "//button[@aria-label='Dismiss'] | //button[contains(@class,'dismiss')] | //button[@data-test-modal-close-btn]")
                logger.info("  👉 Clicking dismiss button on document level...")
                try:
                    dismiss_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", dismiss_btn)
            except Exception:
                pass

            human_delay(1.5, 2.5)

            # Re-click Connect button
            logger.info("  👉 Re-clicking Connect button to send without note...")
            try:
                # Re-locate the connect button for the current candidate to avoid stale element reference
                for fresh_card in driver.find_elements(By.CSS_SELECTOR, "div[role='listitem'], li.reusable-search__result-container, li.entity-result, .entity-result"):
                    try:
                        card_text = (fresh_card.get_attribute("textContent") or "").strip()
                        if target_name.split()[0].lower() in card_text.lower():
                            for elem in fresh_card.find_elements(By.XPATH, ".//button | .//a"):
                                elem_text = (elem.get_attribute("textContent") or "").strip()
                                if "connect" in elem_text.lower() and len(elem_text) < 20:
                                    connect_btn = elem
                                    break
                    except Exception:
                        pass
            except Exception as relocate_err:
                logger.debug(f"Failed to relocate connect button: {relocate_err}")

            try:
                connect_btn.click()
            except Exception:
                driver.execute_script("arguments[0].click();", connect_btn)
            human_delay(2.0, 3.0)

            # Click "Send without a note"
            send_without_btn = None
            if outlet:
                send_without_btn = driver.execute_script("""
                    var parent = arguments[0];
                    var root = parent ? parent.shadowRoot : null;
                    if (!root) return null;
                    var els = root.querySelectorAll('button');
                    for (var i = 0; i < els.length; i++) {
                        var txt = (els[i].textContent || '').trim().toLowerCase();
                        if (txt.indexOf('without') !== -1 || txt === 'send without a note') return els[i];
                    }
                    return null;
                """, outlet)
            if not send_without_btn:
                for elem in driver.find_elements(By.XPATH, "//button | //a"):
                    try:
                        txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                        if "without" in txt and ("send" in txt or "connect" in txt):
                            send_without_btn = elem; break
                    except Exception:
                        pass

            if send_without_btn:
                logger.info("  👉 Clicking 'Send without a note' button...")
                try:
                    send_without_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", send_without_btn)
                human_delay(2.5, 4.0)

                # Verify closed
                popup_closed = False
                try:
                    if outlet:
                        popup_closed = not driver.execute_script("""
                            var r = arguments[0].shadowRoot;
                            if (!r) return false;
                            var els = r.querySelectorAll('button');
                            for (var i = 0; i < els.length; i++) {
                                var txt = (els[i].textContent || '').toLowerCase();
                                if (txt.indexOf('without') !== -1 || txt.indexOf('add a note') !== -1 || txt.indexOf('send invitation') !== -1) {
                                    return true;
                                }
                            }
                            return false;
                        """, outlet)
                    else:
                        popup_closed = len(driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[contains(@class,'modal')]")) == 0
                except Exception:
                    popup_closed = True

                if popup_closed:
                    # Record in SQLite database
                    c = conn.cursor()
                    c.execute("INSERT INTO sent_connections (name, headline, message) VALUES (?, ?, ?)",
                              (target_name, target_headline, "[Sent without note fallback]"))
                    conn.commit()
                    logger.info(f"  ✅ Connection request (without note fallback) recorded in DB for {target_name}!")
                    beep_success()
                    return True

            logger.warning(f"  ❌ Failed to send connection request (without note) for {target_name}")
            return False

        # ---- Type note into textarea via send_keys to fire native React events ----
        try:
            textarea.click()
        except Exception:
            driver.execute_script("arguments[0].click();", textarea)
        human_delay(0.4, 0.6)
        try:
            textarea.focus()
        except Exception:
            driver.execute_script("arguments[0].focus();", textarea)
        human_delay(0.3, 0.5)

        # Clear any existing text — use ActionChains to keep focus on the textarea
        try:
            ActionChains(driver).move_to_element(textarea).click().key_down(Keys.CONTROL).send_keys('a').key_up(Keys.CONTROL).send_keys(Keys.DELETE).perform()
            human_delay(0.2, 0.3)
        except Exception:
            pass

        typed_ok = False

        # Strategy 1: execCommand insertText scoped to the textarea element
        # NOTE: do NOT call document.execCommand('selectAll') — that selects the whole page.
        # Instead clear via ActionChains then insert via execCommand.
        try:
            driver.execute_script("""
                var box = arguments[0];
                box.focus();
                box.select();
                document.execCommand('insertText', false, arguments[1]);
            """, textarea, note_template)
            human_delay(0.5, 0.8)
            cur_text = (textarea.get_attribute("value") or "").strip()
            if len(cur_text) > 5:
                logger.info(f"  ✍️ Note typed via execCommand insertText ({len(cur_text)} chars)")
                typed_ok = True
        except Exception as paste_err:
            logger.debug(f"execCommand insertText failed: {paste_err}")

        # Strategy 2: Ctrl+V clipboard paste
        if not typed_ok:
            try:
                if _write_clipboard(note_template):
                    human_delay(0.2, 0.4)
                    textarea.send_keys(Keys.CONTROL + 'v')
                    human_delay(1.0, 1.5)
                    cur_text = (textarea.get_attribute("value") or "").strip()
                    if len(cur_text) > 5:
                        logger.info(f"  ✍️ Note typed via Ctrl+V ({len(cur_text)} chars)")
                        typed_ok = True
            except Exception as cv_err:
                logger.debug(f"Ctrl+V paste failed: {cv_err}")

        # Strategy 3: send_keys character by character
        if not typed_ok:
            try:
                logger.info("  ⌨️ Typing note character-by-character via send_keys...")
                textarea.send_keys(note_template)
                human_delay(1.0, 1.5)
                cur_text = (textarea.get_attribute("value") or "").strip()
                if len(cur_text) > 5:
                    logger.info(f"  ✍️ Note typed via send_keys ({len(cur_text)} chars)")
                    typed_ok = True
            except Exception as sk_err:
                logger.debug(f"send_keys typing failed: {sk_err}")

        if not typed_ok:
            logger.warning("  ⚠️ All typing strategies failed — note may be empty")

        # Wait for React to process input events and enable the Send button
        human_delay(1.5, 2.5)

        # ---- Find and click Send button ----------------------------------------
        logger.info("  👉 Clicking Send...")
        send_btn = None
        try:
            if outlet:
                send_btn = driver.execute_script("""
                    var parent = arguments[0];
                    var root = parent ? parent.shadowRoot : null;
                    if (!root) return null;
                    var els = root.querySelectorAll('button');
                    for (var i = 0; i < els.length; i++) {
                        var txt = (els[i].textContent || '').trim().toLowerCase();
                        if (txt === 'send' || txt === 'submit' || txt === 'send invitation') return els[i];
                    }
                    for (var i = 0; i < els.length; i++) {
                        var txt = (els[i].textContent || '').trim().toLowerCase();
                        if ((txt.indexOf('send') !== -1 || txt.indexOf('submit') !== -1) && txt.indexOf('without') === -1) return els[i];
                    }
                    for (var i = 0; i < els.length; i++) {
                        if (els[i].classList.contains('artdeco-button--primary')) return els[i];
                    }
                    var links = root.querySelectorAll('a');
                    for (var i = 0; i < links.length; i++) {
                        var txt = (links[i].textContent || '').trim().toLowerCase();
                        if ((txt === 'send' || txt === 'submit') && txt.indexOf('without') === -1) return links[i];
                    }
                    return null;
                """, outlet)

            if not send_btn:
                all_buttons = driver.find_elements(By.XPATH, "//button")
                for elem in all_buttons:
                    try:
                        txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                        if txt in ["send", "submit", "send invitation"] and elem.is_displayed():
                            send_btn = elem; break
                    except Exception:
                        pass
            if not send_btn:
                for elem in all_buttons:
                    try:
                        txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                        if ("send" in txt or "submit" in txt) and "without" not in txt and elem.is_displayed():
                            send_btn = elem; break
                    except Exception:
                        pass
            if not send_btn:
                for elem in driver.find_elements(By.XPATH, "//a"):
                    try:
                        txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                        if txt in ["send", "submit"] and elem.is_displayed():
                            send_btn = elem; break
                    except Exception:
                        pass

            if not send_btn:
                raise Exception("No Send button found")

            # --- Check disabled state — NEVER force-enable ---
            try:
                is_disabled = (
                    send_btn.get_attribute("disabled") == "true" or
                    send_btn.get_attribute("disabled") == "" or
                    send_btn.get_attribute("aria-disabled") == "true"
                )
                if is_disabled:
                    logger.warning("  ⚠️ Send button is still disabled — note did not register in React state.")
                    logger.info("  🔄 Re-typing via send_keys as last-chance attempt...")
                    try:
                        # Re-click textarea to ensure focus, then retype via ActionChains
                        ActionChains(driver).move_to_element(textarea).click().perform()
                        human_delay(0.2, 0.3)
                        ActionChains(driver).key_down(Keys.CONTROL).send_keys('a').key_up(Keys.CONTROL).send_keys(Keys.DELETE).perform()
                        human_delay(0.3, 0.5)
                        # Type via send_keys — stays scoped to the textarea element
                        textarea.send_keys(note_template)
                        human_delay(2.0, 3.0)
                        # Re-locate button
                        if outlet:
                            send_btn = driver.execute_script("""
                                var root = arguments[0].shadowRoot;
                                if (!root) return null;
                                return Array.from(root.querySelectorAll('button')).find(
                                    b => (b.textContent||'').trim().toLowerCase().indexOf('send') !== -1
                                      && (b.textContent||'').trim().toLowerCase().indexOf('without') === -1
                                ) || null;
                            """, outlet) or send_btn
                        is_disabled = (
                            send_btn.get_attribute("disabled") == "true" or
                            send_btn.get_attribute("disabled") == "" or
                            send_btn.get_attribute("aria-disabled") == "true"
                        )
                    except Exception as retype_err:
                        logger.debug(f"Re-type failed: {retype_err}")

                    if is_disabled:
                        logger.warning(f"  ⚠️ Send button still disabled for {target_name} — skipping to next candidate.")
                        try:
                            driver.save_screenshot(os.path.join(LOG_DIR, "task32_disabled_send.png"))
                        except Exception:
                            pass
                        # Dismiss modal and go back
                        try:
                            driver.find_element(By.XPATH, "//button[@aria-label='Dismiss'] | //button[contains(@class,'dismiss')]").click()
                        except Exception:
                            pass
                        human_delay(1.0, 1.5)
                        return False
                    else:
                        logger.info("  ✅ Send button enabled after re-type!")
                else:
                    logger.info("  ✅ Send button is enabled — proceeding to click")
            except Exception as chk_err:
                logger.debug(f"Button state check error: {chk_err}")

            # Click Send
            try:
                send_btn.click()
            except Exception:
                driver.execute_script("arguments[0].click();", send_btn)

            # Verify popup closed (= submission accepted)
            popup_closed = False
            for attempt in range(10):
                time.sleep(0.5)
                try:
                    try:
                        current_outlet = driver.find_element(By.ID, "interop-outlet")
                    except Exception:
                        current_outlet = None

                    if current_outlet:
                        still_has_textarea = driver.execute_script("""
                            var root = arguments[0] ? arguments[0].shadowRoot : null;
                            if (!root) return false;
                            var ta = root.querySelector('textarea');
                            return ta && ta.offsetHeight > 0;
                        """, current_outlet)
                        if not still_has_textarea:
                            popup_closed = True; break
                    else:
                        try:
                            current_textarea = driver.find_element(By.XPATH, "//textarea[@id='custom-message' or @name='message'] | //textarea")
                            if not current_textarea.is_displayed():
                                popup_closed = True; break
                        except Exception:
                            popup_closed = True; break
                except Exception as e:
                    logger.debug(f"Popup close check exception (attempt {attempt+1}): {e}")

            if not popup_closed:
                logger.warning("  ⚠️ Popup did not close — retrying JS click...")
                driver.execute_script("arguments[0].click();", send_btn)
                time.sleep(2.0)

        except Exception as send_err:
            logger.error(f"  ❌ Send failed for {target_name}: {send_err}")
            try:
                driver.save_screenshot(os.path.join(LOG_DIR, "task32_send_failure.png"))
            except Exception:
                pass
            return False

        human_delay(2.0, 3.5)

        # Record in SQLite database
        c = conn.cursor()
        c.execute("INSERT INTO sent_connections (name, headline, message) VALUES (?, ?, ?)",
                  (target_name, target_headline, note_template))
        conn.commit()
        logger.info(f"  ✅ Connection request recorded in DB for {target_name}!")
        beep_success()
        return True
    # ---- end inner helper -------------------------------------------------------

    success_count = 0
    # Try each candidate in order up to the daily safety limit
    for idx, (card, target_name, target_headline, connect_btn) in enumerate(candidates):
        if today_sent_count >= MAX_INVITES_PER_DAY:
            logger.info(f"  ✅ Reached daily safety limit of {MAX_INVITES_PER_DAY} connection requests today.")
            break

        logger.info(f"\n  ▶ Trying candidate {idx+1}/{len(candidates)}: {target_name}")
        logger.info(f"    Headline: {target_headline}")

        try:
            # Re-navigate to search page if this is not the first attempt
            # (previous attempt may have changed URL / opened a modal)
            if idx > 0 or success_count > 0:
                logger.info(f"  🔄 Returning to search page before trying next candidate...")
                driver.get(search_page_url)
                human_delay(3.0, 5.0)
                # Re-find cards and the connect button for this candidate (stale element after navigate)
                cards_now = []
                for sel in card_selectors:
                    found_els = driver.find_elements(By.CSS_SELECTOR, sel)
                    valid_cards = []
                    for el in found_els:
                        try:
                            links = el.find_elements(By.TAG_NAME, "a")
                            if any("/in/" in (l.get_attribute("href") or "") for l in links):
                                valid_cards.append(el)
                        except Exception:
                            pass
                    if valid_cards:
                        cards_now = valid_cards; break

                connect_btn = None
                for fresh_card in cards_now:
                    try:
                        clickables = fresh_card.find_elements(By.XPATH, ".//button | .//a")
                        for elem in clickables:
                            elem_text = (elem.get_attribute("textContent") or "").strip()
                            if "connect" in elem_text.lower() and len(elem_text) < 20:
                                # Match to same person by checking name in card text
                                card_text = (fresh_card.get_attribute("textContent") or "").strip()
                                if target_name.split()[0].lower() in card_text.lower():
                                    connect_btn = elem
                                    break
                        if connect_btn:
                            break
                    except Exception:
                        pass

                if not connect_btn:
                    logger.warning(f"  ⚠️ Could not re-find Connect button for {target_name} after page reload — skipping.")
                    continue

            success = _attempt_send(target_name, target_headline, connect_btn)
            if success:
                logger.info(f"  🎉 Successfully sent connection invite to {target_name}!")
                today_sent_count += 1
                success_count += 1
                increment_progress(1)
                
                # Check if limit is reached
                if today_sent_count >= MAX_INVITES_PER_DAY:
                    logger.info(f"  ✅ Reached daily connection invitation limit of {MAX_INVITES_PER_DAY} invites today. Stopping.")
                    break
                
                # Safety wait between connection requests to emulate human behavior
                if idx < len(candidates) - 1:
                    logger.info("  ⏳ Waiting 20-40 seconds before trying next candidate...")
                    human_delay(20.0, 40.0)
            else:
                logger.info(f"  ↩️  Skipping {target_name}, will try next candidate...")

        except Exception as loop_err:
            logger.warning(f"  ⚠️ Unexpected error for candidate {target_name}: {loop_err}")
            continue

    if today_sent_count >= MAX_INVITES_PER_DAY:
        logger.info(f"  🎉 Completed daily quota of {MAX_INVITES_PER_DAY} connection requests.")
        return True
    elif success_count > 0:
        logger.info(f"  🎉 Successfully sent {success_count} connection requests in this run.")
        return True
    else:
        logger.warning("⚠️ All candidates exhausted — could not send any connection invite this run.")
        return False

def run_task2_congratulate(driver, conn):
    """Task 2: Post congratulatory comments on achievement posts.
    Works on the search results page directly (no per-post navigation).
    Uses post_congratulations_t2() for robust submit-button detection."""
    logger.info("\n" + "=" * 60)
    logger.info("🎉 TASK 2: Congratulate Achievement Post")
    logger.info("=" * 60)
    log_current_progress()

    MAX_CONGRATS_PER_RUN = 2
    congrats_done = 0

    search_url = get_congrats_search_url()
    open_new_tab(driver, search_url)
    human_delay(4.0, 6.0)
    cur = driver.current_url.lower()
    if any(x in cur for x in ["login","authwall","signup","checkpoint"]):
        logger.error("❌ Not logged in"); return False

    log_page_diagnostic(driver)

    # Wait for posts to load
    start = time.time(); posts_found = False
    while time.time() - start < WAIT_FOR_POSTS_SECONDS:
        posts = js(driver, JS_FIND_POSTS) or []
        if len(posts) > 2:
            posts_found = True
            if len(posts) >= 10:
                break
        scroll_down(driver, px=500); human_delay(2.0, 3.0)
    if not posts_found:
        logger.warning("⚠️  No posts found"); return False

    # Random scroll (1-4 times) so the post pool varies each run
    scroll_rounds = random.randint(1, 4)
    logger.info(f"  🎲 Scrolling {scroll_rounds} time(s) to vary post pool...")
    for _ in range(scroll_rounds):
        scroll_down(driver, px=random.randint(600, 1200))
        human_delay(1.5, 2.5)

    posts = js(driver, JS_FIND_POSTS) or []
    logger.info(f"  Found {len(posts)} posts")
    if not posts:
        logger.warning("  No posts after scroll"); return False

    # Hour-based starting offset (0-11) so different posts are tried at different times of day
    hour_offset = datetime.now().hour % 12
    logger.info(f"  🕐 Hour offset: {hour_offset} (current hour {datetime.now().hour})")

    scan_list = posts[:MAX_POSTS_TO_SCAN]
    total = len(scan_list)

    for i in range(total):
        idx  = (hour_offset + i) % total
        post = scan_list[idx]
        log_current_progress("Congratulate Loop")
        logger.info(f"\n  ── Post #{idx+1} (scan position {i+1}/{total}) ──")

        post_url  = js(driver, JS_FIND_PERMALINK, post) or ""
        post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()

        if already_congratulated(conn, post_url, post_text):
            logger.info("  Already congratulated — skip"); continue

        author = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
        post_text_lower = post_text.lower()

        # ── Guard 1: reject job postings / hiring ads ─────────────────────────
        JOB_POST_SIGNALS = [
            "#hiring", "job title:", "pay:", "apply here:", "apply now:",
            "job description:", "responsibilities:", "requirements:",
            "we are hiring", "we're hiring", "now hiring", "currently hiring",
            "we are seeking", "we're seeking", "looking to hire",
            "salary:", "compensation:", "location:", "immediate joiner",
            "urgent requirement", "urgent hiring", "walk-in interview",
        ]
        if is_hiring_post(post_text) or any(sig in post_text_lower for sig in JOB_POST_SIGNALS):
            logger.info(f"  ⏩ Skipping — looks like a job posting: {post_text[:60]}...")
            continue

        # ── Guard 2: reject job-board / recruiter accounts ────────────────────
        author_lower = author.lower()
        JOB_BOARD_SIGNALS = ["jobs in", "jobs at", " jobs,", "hiring ", "recruiter",
                             "recruitment", "staffing", "talent acquisition",
                             "hr solutions", "job portal", "careers at"]
        if any(sig in author_lower for sig in JOB_BOARD_SIGNALS):
            logger.info(f"  ⏩ Skipping — author looks like a job board: {author}")
            continue

        # ── Guard 3: must contain at least one personal achievement signal ────
        if not any(kw in post_text_lower for kw in ACHIEVEMENT_KEYWORDS):
            logger.info(f"  ⏩ Skipping — no achievement keywords found: {post_text[:60]}...")
            continue

        logger.info(f"  👤 {author} | {post_text[:80]}...")

        # Open the comments section inline on the search results page
        logger.info("  🔓 Opening comments section...")
        open_comments(driver, post)
        human_delay(2.0, 3.0)

        comment_text = random.choice(COMMENT_TEMPLATES)
        logger.info(f"  💬 {comment_text}")

        success = post_congratulations_t2(driver, comment_text)
        if success:
            record_congratulation(conn, post_url or driver.current_url, author, post_text, comment_text)
            congrats_done += 1
            increment_progress(1)
            logger.info(f"  🎉 Congratulation posted! ({congrats_done}/{MAX_CONGRATS_PER_RUN})")
            beep_success()
            if congrats_done >= MAX_CONGRATS_PER_RUN:
                return True
            time.sleep(random.uniform(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX))
        else:
            logger.warning("  Failed on this post — trying next")

    if congrats_done > 0:
        return True
    logger.info("  No congratulation posted this run"); return False


# ==================== TASK 3: LIKE ====================
def init_likes_db():
    conn = sqlite3.connect(LIKES_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS liked_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, post_url TEXT UNIQUE,
        author TEXT, post_text TEXT, profile_key TEXT,
        liked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    existing = {r[1] for r in conn.execute("PRAGMA table_info(liked_posts)")}
    for col, typ in [("author","TEXT"),("post_text","TEXT"),("profile_key","TEXT"),
                     ("liked_at","TIMESTAMP DEFAULT CURRENT_TIMESTAMP")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE liked_posts ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def already_liked(conn, post_url):
    if not conn or not post_url:
        return False
    try:
        return conn.execute(
            "SELECT id FROM liked_posts WHERE post_url=?", (post_url,)
        ).fetchone() is not None
    except Exception:
        return False


def record_like(conn, post_url, author, post_text):
    if not conn:
        return
    key = post_url or f"unknown_{PROFILE_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        conn.execute(
            "INSERT OR IGNORE INTO liked_posts (post_url,author,post_text,profile_key) VALUES (?,?,?,?)",
            (key, author, (post_text or "")[:500], PROFILE_NAME)
        )
        conn.commit()
    except Exception as e:
        logger.error(f"record_like DB error: {e}")


def _is_like_button(btn):
    """Return True if btn is a genuine 'Like' reaction button (not already-liked, not other reactions)."""
    try:
        label = (btn.get_attribute("aria-label") or "").lower()
        text  = (btn.text or "").lower().strip()
        if "like" not in label and "like" not in text:
            return False
        if "unlike" in label or "unlike" in text:
            return False
        if any(r in label for r in ["love","haha","wow","sad","angry","support","celebrate"]):
            return False
        pressed = btn.get_attribute("aria-pressed")
        if pressed == "true":
            return False
        return True
    except Exception:
        return False


def click_like_button(driver, post):
    """Find and click the Like button on a post. Returns True, False, or 'already_liked'."""
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post)
        human_delay(1.0, 1.5)

        all_btns = driver.find_elements(By.CSS_SELECTOR, "button, [role='button']")
        like_candidates = []
        post_rect = driver.execute_script(
            "const r=arguments[0].getBoundingClientRect(); return {x:r.x,y:r.y,w:r.width,h:r.height};", post
        ) or {}
        post_y = post_rect.get('y', 0)
        post_h = post_rect.get('h', 400)

        for btn in all_btns:
            if not btn.is_displayed():
                continue
            label = (btn.get_attribute("aria-label") or "").lower()
            text  = (btn.text or "").lower().strip()

            if "like" not in label and "like" not in text:
                continue

            if "unlike" in label or "unlike" in text or btn.get_attribute("aria-pressed") == "true":
                return "already_liked"

            if not _is_like_button(btn):
                continue

            try:
                btn_rect = driver.execute_script(
                    "const r=arguments[0].getBoundingClientRect(); return {x:r.x,y:r.y};", btn
                ) or {}
                btn_y = btn_rect.get('y', 0)
                dist  = abs(btn_y - (post_y + post_h))
                like_candidates.append((dist, btn))
            except Exception:
                like_candidates.append((9999, btn))

        if not like_candidates:
            logger.warning("  No Like button found")
            return False

        like_candidates.sort(key=lambda x: x[0])
        _, btn = like_candidates[0]

        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
        human_delay(0.5, 1.0)
        try:
            btn.click()
            logger.info("  ✅ Liked (native click)")
        except Exception:
            try:
                ActionChains(driver).move_to_element(btn).click().perform()
                logger.info("  ✅ Liked (ActionChains)")
            except Exception:
                driver.execute_script("arguments[0].click();", btn)
                logger.info("  ✅ Liked (JS click)")
        return True
    except Exception as e:
        logger.error(f"click_like_button error: {e}")
        return False


def run_task3_like(driver, conn):
    """Task 3: Like up to MAX_LIKES_PER_RUN advocate posts."""
    logger.info("\n" + "=" * 60)
    logger.info(f"👍 TASK 3: Like Advocate Posts (target: {MAX_LIKES_PER_RUN})")
    logger.info("=" * 60)
    log_current_progress()

    search_url = get_like_search_url()
    open_new_tab(driver, search_url)
    cur = driver.current_url.lower()
    if any(x in cur for x in ["login","authwall","signup","checkpoint"]):
        logger.error("❌ Not logged in"); return 0

    log_page_diagnostic(driver)

    # Wait for posts
    start = time.time(); posts_found = False
    while time.time() - start < WAIT_FOR_POSTS_SECONDS:
        posts = js(driver, JS_FIND_POSTS) or []
        if len(posts) > 2:
            posts_found = True; break
        scroll_down(driver, px=500); human_delay(2.0, 3.0)
    if not posts_found:
        logger.warning("⚠️  No posts found"); return 0

    # Random initial scroll (1-4 rounds) so the post pool varies each run
    init_scrolls = random.randint(1, 4)
    logger.info(f"  🎲 Initial scroll: {init_scrolls} round(s) to vary post pool")
    for _ in range(init_scrolls):
        scroll_down(driver, px=random.randint(600, 1200))
        human_delay(1.5, 2.5)

    likes_done    = 0
    posts_scanned = 0
    scroll_rounds = 0

    while likes_done < MAX_LIKES_PER_RUN and scroll_rounds < MAX_SCROLL_ROUNDS:
        posts    = js(driver, JS_FIND_POSTS) or []
        new_posts = posts[posts_scanned:]

        if not new_posts:
            scroll_down(driver, px=SCROLL_PX); scroll_rounds += 1
            human_delay(2.5, 4.0); continue

        for post in new_posts:
            posts_scanned += 1
            log_current_progress("Likes Loop")
            if likes_done >= MAX_LIKES_PER_RUN:
                break

            post_url  = js(driver, JS_FIND_PERMALINK, post) or ""
            post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
            author    = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
            logger.info(f"\n  Post #{posts_scanned} | {author} | {post_text[:80]}...")

            if post_url and already_liked(conn, post_url):
                logger.info("  Already liked (DB) — skip"); continue

            time.sleep(random.uniform(2.5, 5.5))
            result = click_like_button(driver, post)

            if result == "already_liked":
                if post_url:
                    record_like(conn, post_url, author, post_text)
                continue
            elif result is True:
                url_to_save = post_url or driver.current_url
                record_like(conn, url_to_save, author, post_text)
                likes_done += 1
                increment_progress(1)
                logger.info(f"  🎉 LIKED ({likes_done}/{MAX_LIKES_PER_RUN})")
                beep_success()
                if likes_done < MAX_LIKES_PER_RUN:
                    time.sleep(random.uniform(BETWEEN_LIKES_MIN, BETWEEN_LIKES_MAX))
                    scroll_down(driver, px=random.randint(300, 600))
            else:
                logger.warning("  Could not like — trying next")

        if likes_done < MAX_LIKES_PER_RUN:
            scroll_down(driver, px=SCROLL_PX); scroll_rounds += 1
            human_delay(3.0, 5.0)

    logger.info(f"\n  ✅ Task 3 done — {likes_done} like(s)")
    return likes_done


# ==================== TASK 4: POST TODAY'S CONTENT ====================
CURRENT_RUN_POST_DAY = None

def load_post_for_today():
    """Load today's post content from the SQLite DB by day-of-month.
    If today's post has already been published today, loads the first unused post in the DB."""
    global CURRENT_RUN_POST_DAY
    day = datetime.now().day
    today_str = datetime.now().strftime('%Y-%m-%d')
    CURRENT_RUN_POST_DAY = day
    try:
        conn = sqlite3.connect(POSTS_DB)
        try:
            conn.execute("ALTER TABLE posts ADD COLUMN last_posted_date TEXT")
        except sqlite3.OperationalError:
            pass
            
        row  = conn.execute("SELECT content, last_posted_date FROM posts WHERE day=?", (day,)).fetchone()
        
        # If it hasn't been posted today, check duplication
        if row and row[1] != today_str:
            if not is_content_duplicated(row[0]):
                conn.close()
                logger.info(f"  📅 Loaded post for day {day} from DB")
                return row[0]

        # If already posted today or duplicate, search for the first day (1-30) that hasn't been posted
        for offset in range(1, 31):
            candidate_day = ((day - 1 + offset) % 30) + 1
            cand = conn.execute("SELECT content, last_posted_date FROM posts WHERE day=?", (candidate_day,)).fetchone()
            if cand and cand[1] is None:
                if not is_content_duplicated(cand[0]):
                    logger.info(f"  📅 Today's post already done. Loading unused post from day {candidate_day} instead.")
                    CURRENT_RUN_POST_DAY = candidate_day
                    conn.close()
                    return cand[0]

        # Fallback: Find the oldest published post
        logger.info("  ⚠️ All posts in DB have been published. Searching for the oldest published post...")
        oldest = conn.execute("SELECT day, content FROM posts ORDER BY last_posted_date ASC LIMIT 1").fetchone()
        if oldest:
            CURRENT_RUN_POST_DAY = oldest[0]
            conn.close()
            return oldest[1]

        conn.close()
        logger.error("  ❌ No post in DB found")
        return None
    except Exception as e:
        logger.error(f"  ❌ Failed to read posts DB: {e}")
        return None

def mark_post_as_done_today():
    global CURRENT_RUN_POST_DAY
    day = CURRENT_RUN_POST_DAY if CURRENT_RUN_POST_DAY is not None else datetime.now().day
    today_str = datetime.now().strftime('%Y-%m-%d')
    try:
        conn = sqlite3.connect(POSTS_DB)
        try:
            conn.execute("ALTER TABLE posts ADD COLUMN last_posted_date TEXT")
        except sqlite3.OperationalError:
            pass
        conn.execute("UPDATE posts SET last_posted_date=? WHERE day=?", (today_str, day))
        conn.commit()
        conn.close()
        logger.info(f"  ✓ Marked DB post for day {day} as published today.")
    except Exception as e:
        logger.error(f"  ❌ Failed to update last_posted_date in DB: {e}")


def check_ai_post_already_done(post_type):
    """Check if an AI-generated post of a specific category was already posted today."""
    today_str = datetime.now().strftime('%Y-%m-%d')
    try:
        conn = sqlite3.connect(POSTS_DB)
        conn.execute("""CREATE TABLE IF NOT EXISTS ai_posts_log (
            post_type TEXT PRIMARY KEY,
            last_posted_date TEXT
        )""")
        conn.commit()
        row = conn.execute("SELECT last_posted_date FROM ai_posts_log WHERE post_type=?", (post_type,)).fetchone()
        conn.close()
        if row and row[0] == today_str:
            return True
    except Exception as e:
        logger.error(f"  ❌ Failed to check AI posts log: {e}")
    return False


def mark_ai_post_as_done(post_type):
    """Mark an AI-generated post category as published today in SQLite."""
    today_str = datetime.now().strftime('%Y-%m-%d')
    try:
        conn = sqlite3.connect(POSTS_DB)
        conn.execute("""CREATE TABLE IF NOT EXISTS ai_posts_log (
            post_type TEXT PRIMARY KEY,
            last_posted_date TEXT
        )""")
        conn.execute("INSERT OR REPLACE INTO ai_posts_log (post_type, last_posted_date) VALUES (?, ?)", (post_type, today_str))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"  ❌ Failed to update AI posts log: {e}")


def init_posts_history_db():
    """Ensure the history table exists in SQLite to prevent any content repetition."""
    try:
        conn = sqlite3.connect(POSTS_DB)
        conn.execute("""CREATE TABLE IF NOT EXISTS published_posts_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_type TEXT,
            content_hash TEXT UNIQUE,
            posted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"  ❌ Failed to initialize posts history DB: {e}")


def is_content_duplicated(content):
    """Check if the exact post content hash already exists in published history."""
    if not content:
        return False
    import hashlib
    content_hash = hashlib.md5(content.strip().encode('utf-8', errors='replace')).hexdigest()
    try:
        conn = sqlite3.connect(POSTS_DB)
        conn.execute("""CREATE TABLE IF NOT EXISTS published_posts_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_type TEXT,
            content_hash TEXT UNIQUE,
            posted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.commit()
        row = conn.execute("SELECT id FROM published_posts_history WHERE content_hash=?", (content_hash,)).fetchone()
        conn.close()
        return row is not None
    except Exception as e:
        logger.error(f"  ❌ Failed to check content duplication: {e}")
        return False


def record_published_post(post_type, content):
    """Save the published post's content hash to ensure it's never posted again."""
    if not content:
        return
    import hashlib
    content_hash = hashlib.md5(content.strip().encode('utf-8', errors='replace')).hexdigest()
    try:
        conn = sqlite3.connect(POSTS_DB)
        conn.execute("""CREATE TABLE IF NOT EXISTS published_posts_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_type TEXT,
            content_hash TEXT UNIQUE,
            posted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.commit()
        conn.execute("INSERT OR IGNORE INTO published_posts_history (post_type, content_hash) VALUES (?, ?)", (post_type, content_hash))
        conn.commit()
        conn.close()
        logger.info(f"  💾 Recorded post in history (type={post_type}, hash={content_hash[:8]})")
    except Exception as e:
        logger.error(f"  ❌ Failed to record published post in history: {e}")


def generate_ai_post_content(post_type):
    """Generate unique, non-repeated professional LinkedIn post content via NVIDIA NIM."""
    if post_type == "india":
        prompt = """You are an expert startup founder, investor, or tech leader active on LinkedIn.
Write a high-quality, engaging, and professional LinkedIn post about startups in India.
Focus on current trends, opportunities, challenges (like funding winter or regulatory changes), or notable insights about the Indian startup ecosystem.

RULES:
- Write 3-5 short, readable paragraphs (use bullet points or line breaks for spacing).
- Maintain a professional, positive, and insightful tone.
- End with 3-5 relevant hashtags (e.g., #IndianStartups #VentureCapital #Entrepreneurship #India #TechInnovation).
- Output ONLY the raw post content. No introductory text, no quotes, no explanations."""
    elif post_type == "edtech":
        prompt = """You are an expert EdTech founder, educator, or investor active on LinkedIn.
Write a high-quality, engaging, and professional LinkedIn post about EdTech startups.
Focus on online learning, educational technology, personalized learning, the future of education, AI in education, or digital transformation.

RULES:
- Write 3-5 short, readable paragraphs (use bullet points or line breaks for spacing).
- Maintain a professional, positive, and insightful tone.
- End with 3-5 relevant hashtags (e.g., #EdTech #EducationTechnology #FutureOfEducation #Startups #Elearning).
- Output ONLY the raw post content. No introductory text, no quotes, no explanations."""
    else:
        return None

    for attempt in range(1, 6):
        try:
            logger.info(f"  🧠 Generating AI post content for topic '{post_type}' (attempt {attempt}/5)...")
            custom_prompt = prompt
            if attempt > 1:
                custom_prompt += f"\n\nIMPORTANT: Vary the angle, key topics, or structure to be completely different from previous versions. Random seed: {random.randint(1, 1000)}"
            content, key_id = suite_nvidia_chat(custom_prompt, max_tokens=600, temperature=0.85 if attempt > 1 else 0.8)
            content = content.strip('"\'. \n\r')
            if content and len(content) > 30:
                if not is_content_duplicated(content):
                    return content
                else:
                    logger.warning("  ⚠️ Generated content was previously posted. Retrying generation...")
            else:
                logger.warning(f"  ⚠️ Generated content too short: {len(content) if content else 0} chars.")
        except Exception as e:
            logger.error(f"  ❌ Failed to generate AI post content (attempt {attempt}): {e}")
    return None


def _find_start_post_trigger(driver):
    """Find the 'Start a post' trigger button on the LinkedIn feed page."""
    try:
        el = driver.execute_script("""
            const texts = ['Start a post', 'start a post', 'Write an article'];
            for (const text of texts) {
                const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
                let node;
                while (node = walker.nextNode()) {
                    if (node.textContent.trim().toLowerCase() === text.toLowerCase()) {
                        let el = node.parentElement;
                        for (let i = 0; i < 8; i++) {
                            if (!el) break;
                            const tag = el.tagName ? el.tagName.toLowerCase() : '';
                            const role = (el.getAttribute('role') || '').toLowerCase();
                            if (tag === 'button' || role === 'button') return el;
                            el = el.parentElement;
                        }
                    }
                }
            }
            return null;
        """)
        if el and el.is_displayed():
            return el
    except Exception:
        pass

    for sel in [
        "button[aria-label*='post' i]",
        "div[aria-placeholder*='Start a post' i]",
        "div.share-box-feed-entry__trigger",
        "button.share-box-feed-entry__trigger",
        "[class*='share-box'] button",
        "[class*='start-post'] button",
    ]:
        try:
            els = driver.find_elements(By.CSS_SELECTOR, sel)
            for el in els:
                if el.is_displayed():
                    return el
        except Exception:
            continue

    return None


def _wait_for_post_editor(driver, timeout=20):
    """Poll until a contenteditable post editor appears. Returns element or None.
    Tries LinkedIn/Quill-specific selectors first, then generic contenteditable."""
    # Ordered list of CSS selectors — most specific first
    EDITOR_SELECTORS = [
        # LinkedIn Quill editor (most reliable)
        'div.ql-editor[contenteditable="true"]',
        # Generic share-modal contenteditable with placeholder
        'div[contenteditable="true"][data-placeholder]',
        # Any contenteditable in the share dialog / modal overlay
        'div.share-creation-state__text-editor div[contenteditable="true"]',
        'div[class*="share"] div[contenteditable="true"]',
        'div[class*="editor"] div[contenteditable="true"]',
        # Role textbox in modal
        'div[role="dialog"] div[role="textbox"]',
        'div[role="dialog"] div[contenteditable="true"]',
        # Fallback broad selectors
        'div[contenteditable="true"]',
        'div[role="textbox"]',
    ]
    deadline = time.time() + timeout
    while time.time() < deadline:
        for sel in EDITOR_SELECTORS:
            try:
                boxes = driver.find_elements(By.CSS_SELECTOR, sel)
                visible = [b for b in boxes if b.is_displayed() and b.is_enabled()]
                if not visible:
                    continue
                visible.sort(
                    key=lambda b: (b.size or {}).get('width', 0) * (b.size or {}).get('height', 0),
                    reverse=True
                )
                candidate = visible[0]
                label = (candidate.get_attribute("aria-label") or "").lower()
                ph    = (candidate.get_attribute("data-placeholder") or "").lower()
                # Skip comment boxes (we want the POST editor)
                if "comment" in label or "comment" in ph:
                    continue
                w = (candidate.size or {}).get('width', 0)
                h = (candidate.size or {}).get('height', 0)
                if w > 100 and h > 20:
                    logger.info(f"  Editor found via selector: {sel!r} ({w}x{h})")
                    return candidate
            except Exception:
                pass
        time.sleep(0.5)
    return None


def _visual_click_phrase(phrase):
    """OCR scan the screen to find a phrase and click its center. Returns True on success."""
    if not VISUAL_POST_AVAILABLE or not TESSERACT_AVAILABLE:
        logger.warning("  pytesseract/cv2 not available — cannot OCR click")
        return False
    words = phrase.lower().split()
    if not words:
        return False
    try:
        screenshot = ImageGrab.grab()
        gray = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2GRAY)
        d = pytesseract.image_to_data(gray, output_type=pytesseract.Output.DICT)
        for i in range(len(d['text'])):
            word = ''.join(c for c in d['text'][i].lower() if c.isalnum())
            target = ''.join(c for c in words[0] if c.isalnum())
            if word != target or not word:
                continue
            match = True
            for j in range(1, len(words)):
                if i + j >= len(d['text']):
                    match = False; break
                nw = ''.join(c for c in d['text'][i+j].lower() if c.isalnum())
                nt = ''.join(c for c in words[j] if c.isalnum())
                if nw != nt:
                    match = False; break
            if not match:
                continue
            last = i + len(words) - 1
            x1 = d['left'][i]
            y1 = d['top'][i]
            w_total = (d['left'][last] + d['width'][last]) - x1
            h = max(d['height'][i:last+1])
            if h > 100 or w_total > 800:
                continue
            cx = x1 + w_total // 2
            cy = y1 + h // 2
            logger.info(f"  OCR: found '{phrase}' at ({cx},{cy})")
            pyautogui.moveTo(cx, cy, duration=0.4)
            time.sleep(0.3)
            pyautogui.mouseDown(); time.sleep(0.08); pyautogui.mouseUp()
            return True
    except Exception as e:
        logger.warning(f"  OCR click error: {e}")
    return False


def _visual_find_post_button():
    """Find the solid LinkedIn-blue 'Post' pill button via CV2 color detection."""
    if not VISUAL_POST_AVAILABLE:
        return False
    try:
        screenshot = ImageGrab.grab()
        img = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array([100,120,120]), np.array([130,255,255]))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            x, y, cw, ch = cv2.boundingRect(cnt)
            if 40 < cw < 150 and 20 < ch < 60:
                cx, cy = x + cw//2, y + ch//2
                logger.info(f"  CV2: found Post button at ({cx},{cy})")
                pyautogui.moveTo(cx, cy, duration=0.4)
                time.sleep(0.3)
                pyautogui.mouseDown(); time.sleep(0.08); pyautogui.mouseUp()
                return True
    except Exception as e:
        logger.warning(f"  CV2 button error: {e}")
    return False


def _visual_human_type(text):
    """Type text with human-like timing, handles unicode/emojis via clipboard."""
    if not VISUAL_POST_AVAILABLE:
        return
    for char in text:
        if random.random() < 0.03 and char.isalpha():
            typo = random.choice([-1, 1])
            if 32 <= (ord(char) + typo) <= 126:
                pyautogui.write(chr(ord(char) + typo))
                time.sleep(random.uniform(0.15, 0.35))
                pyautogui.press('backspace')
                time.sleep(random.uniform(0.15, 0.35))
        if char == '\n':
            pyautogui.press('enter')
            time.sleep(random.uniform(0.3, 0.6))
            continue
        if ord(char) > 127:
            pyperclip.copy(char)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(random.uniform(0.08, 0.2))
        else:
            pyautogui.write(char)
        delay = random.uniform(0.03, 0.12)
        if char in [" ", ".", "?", ",", "!"]:
            delay += random.uniform(0.1, 0.3)
        time.sleep(delay)


def run_task4_post(driver, post_type="db"):
    """Task 4 / 12 / 13: Load or generate post content and publish using the visual OCR + CV2 approach."""
    # Custom logger messages based on post type
    label_mapping = {
        "db": ("📝 TASK 4: Post Today's Content", "daily post"),
        "india": ("🇮🇳 TASK 12: Post about Startups in India", "India startups post"),
        "edtech": ("🎓 TASK 13: Post about EdTech Startups", "EdTech startups post")
    }
    task_label, post_desc = label_mapping.get(post_type, ("📝 TASK 4: Post Content", "post"))

    logger.info("\n" + "=" * 60)
    logger.info(task_label)
    logger.info("=" * 60)

    if not VISUAL_POST_AVAILABLE:
        logger.error("  ❌ Visual posting not available — install: cv2, numpy, Pillow, pyautogui, pyperclip")
        return False
    if not TESSERACT_AVAILABLE:
        logger.error("  ❌ pytesseract not available — install Tesseract OCR and pytesseract")
        return False

    # Initialize history DB
    init_posts_history_db()

    if post_type == "db":
        content = load_post_for_today()
        if content == "ALREADY_POSTED":
            return True
    else:
        # Rely on content uniqueness check instead of date checks so multiple runs a day work
        content = generate_ai_post_content(post_type)

    if not content:
        logger.error(f"  ❌ No content found/generated for {post_desc} — skipping task")
        return False

    logger.info(f"  📄 Content preview: {content[:100]}...")

    ok, reason = validate_linkedin_post(content)
    if not ok:
        logger.error(f"  ❌ Post failed validation — not publishing: {reason}")
        return False

    # Navigate to LinkedIn feed in a new tab via Selenium
    open_new_tab(driver, "https://www.linkedin.com/feed/")
    human_delay(4.0, 6.0)

    # Bring Firefox window to the foreground
    try:
        wins = [w for w in gw.getAllWindows()
                if "linkedin" in w.title.lower() and "firefox" in w.title.lower()]
        if wins:
            win = wins[0]
            if win.isMinimized:
                win.restore()
            ctypes.windll.user32.keybd_event(0x12, 0, 0, 0)
            time.sleep(0.05)
            ctypes.windll.user32.SetForegroundWindow(win._hWnd)
            time.sleep(0.05)
            ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
            win.activate()
            time.sleep(1.0)
            logger.info("  ✅ Firefox window brought to front")
    except Exception as e:
        logger.warning(f"  Window focus warning: {e}")

    # Step 1: OCR-click "Start a post"
    logger.info("  🔍 Looking for 'Start a post' on screen (OCR)...")
    clicked = _visual_click_phrase("start a post") or _visual_click_phrase("Start a post")
    if not clicked:
        logger.error("  ❌ Could not find 'Start a post' on screen — is the feed loaded?")
        return False

    logger.info("  ⏳ Waiting for post modal to open...")
    time.sleep(3.5)

    # Step 2: Click inside the text area
    logger.info("  🔍 Anchoring inside the text area...")
    if not _visual_click_phrase("what do you want"):
        # Fallback: click slightly above screen center (where modal text box is)
        logger.warning("  Placeholder text not found — clicking screen center as fallback")
        sw, sh = pyautogui.size()
        pyautogui.moveTo(sw // 2, sh // 2 - 100, duration=0.4)
        pyautogui.mouseDown(); time.sleep(0.08); pyautogui.mouseUp()
        time.sleep(0.5)

    # Clear any existing text
    pyautogui.hotkey('ctrl', 'a')
    time.sleep(0.2)
    pyautogui.press('backspace')
    time.sleep(0.5)

    # Step 3: Type the post content
    logger.info(f"  ⌨️  Typing {len(content)} chars with human-like timing...")
    _visual_human_type(content)
    logger.info("  ✓ Typing done — pausing for review...")
    time.sleep(random.uniform(2.5, 4.0))

    # Step 3.5: Validate typed text casing
    try:
        logger.info("  🔍 Validating typed text for case inversion...")
        pyautogui.hotkey('ctrl', 'a')
        time.sleep(0.3)
        pyautogui.hotkey('ctrl', 'c')
        time.sleep(0.3)
        pyautogui.press('right')  # Deselect text
        time.sleep(0.2)
        
        typed_text = pyperclip.paste()
        if typed_text and len(typed_text) >= 5:
            orig_u = sum(1 for c in content if c.isupper())
            orig_l = sum(1 for c in content if c.islower())
            typed_u = sum(1 for c in typed_text if c.isupper())
            typed_l = sum(1 for c in typed_text if c.islower())
            
            is_inverted = False
            # Check 1: Typed upper/lower counts are closer to the flipped original counts
            if (abs(typed_u - orig_l) < abs(typed_u - orig_u)) and (abs(typed_l - orig_u) < abs(typed_l - orig_l)):
                is_inverted = True
            # Check 2: Original was mostly lowercase, but typed is mostly uppercase
            elif (orig_l > orig_u * 2) and (typed_u > typed_l):
                is_inverted = True
                
            if is_inverted:
                logger.error(f"  ❌ CASE INVERSION DETECTED (Caps Lock error).")
                logger.error(f"     Original: Upper={orig_u}, Lower={orig_l}")
                logger.error(f"     Typed:    Upper={typed_u}, Lower={typed_l}")
                logger.error("  ❌ Aborting post.")
                return False
    except Exception as e:
        logger.warning(f"  ⚠️ Could not validate typed text: {e}")

    # Step 4: Click the blue Post button via CV2 color detection
    logger.info("  🔍 Looking for activated blue Post button (CV2)...")
    if not _visual_find_post_button():
        logger.error("  ❌ Could not find the blue Post button — post NOT submitted")
        return False

    logger.info("  ⏳ Waiting for post to submit...")
    time.sleep(5.0)
    logger.info("  🎉 Post published!")
    increment_progress(1)
    beep_success(extra_tone=True)
    speak_text("Post published.")
    if post_type == "db":
        mark_post_as_done_today()
    else:
        mark_ai_post_as_done(post_type)
        
    # Record in history to guarantee we NEVER repeat this post content in future runs
    record_published_post(post_type, content)
    return True



# ==================== INSTAGRAM HELPERS ====================

def ig_dismiss_popups(driver):
    """Dismiss Instagram notification / cookie / login popups."""
    xpaths = [
        "//button[contains(text(), 'Not Now')]",
        "//button[contains(text(), 'Not now')]",
        "//button[contains(text(), 'Allow all cookies')]",
        "//button[contains(text(), 'Accept All')]",
        "//button[@aria-label='Close']",
    ]
    for xpath in xpaths:
        try:
            btn = driver.find_element(By.XPATH, xpath)
            if btn.is_displayed():
                driver.execute_script("arguments[0].click();", btn)
                logger.info("  ✓ Dismissed IG popup")
                human_delay(1.0, 1.5)
        except Exception:
            pass


def ig_is_already_liked(driver):
    """
    Return True if the current Instagram post is already liked.
    Tries DOM selectors first, then falls back to PNG image matching.
    """
    # DOM check 1: element with aria-label='Unlike'
    try:
        els = driver.find_elements(
            By.XPATH,
            "//*[@role='button' or local-name()='button'][.//svg[@aria-label='Unlike' and @height='24']]"
        )
        for el in els:
            if el.is_displayed():
                return True
    except Exception:
        pass

    try:
        spans = driver.find_elements(By.XPATH, "//span[@aria-label='Unlike']")
        for span in spans:
            if span.is_displayed():
                return True
    except Exception:
        pass

    # DOM check 2: JS scan for Unlike svg
    try:
        els = driver.execute_script("""
            let matched = [];
            let elements = document.querySelectorAll('button, div[role="button"], span');
            for (let el of elements) {
                let svgs = el.querySelectorAll('svg');
                for (let svg of svgs) {
                    let label = (svg.getAttribute('aria-label') || '').toLowerCase();
                    let height = svg.getAttribute('height') || '0';
                    if (label === 'unlike' && parseInt(height) > 20) matched.push(el);
                }
            }
            return matched;
        """)
        if els:
            for el in els:
                if el.is_displayed():
                    return True
    except Exception:
        pass

    # PNG fallback: look for filled heart on screen (already liked)
    if VISUAL_POST_AVAILABLE and os.path.exists(IG_HEART_FILLED_PNG):
        try:
            loc = pyautogui.locateOnScreen(IG_HEART_FILLED_PNG, confidence=0.75)
            if loc:
                logger.info("  🖼️  PNG: filled heart detected — already liked")
                return True
        except Exception:
            pass

    return False


def ig_find_like_button(driver):
    """Find the visible Like button on the open Instagram post page."""
    # Pattern 1: button/div with inner svg aria-label='Like' height='24'
    try:
        btns = driver.find_elements(
            By.XPATH,
            "//*[@role='button' or local-name()='button'][.//svg[@aria-label='Like' and @height='24']]"
        )
        for btn in btns:
            if btn.is_displayed():
                return btn
    except Exception:
        pass

    # Pattern 2: span aria-label='Like'
    try:
        for span in driver.find_elements(By.XPATH, "//span[@aria-label='Like']"):
            if span.is_displayed():
                return span
    except Exception:
        pass

    # Pattern 3: heart SVG path data
    try:
        btns = driver.find_elements(
            By.XPATH,
            "//*[@role='button' or local-name()='button']"
            "[.//svg//*[contains(@d,'34.6') or contains(@d,'M34.6') or contains(@d,'M16.792')]]"
        )
        for btn in btns:
            if btn.is_displayed():
                return btn
    except Exception:
        pass

    # Pattern 4: JS scan
    try:
        btns = driver.execute_script("""
            let matched = [];
            let docs = document.querySelectorAll('button[type="button"], div[role="button"]');
            for (let btn of docs) {
                let svgs = btn.querySelectorAll('svg');
                for (let svg of svgs) {
                    let ariaLabel = (svg.getAttribute('aria-label') || '').toLowerCase();
                    let height = svg.getAttribute('height') || '0';
                    if (ariaLabel === 'like' && parseInt(height) > 20) matched.push(btn);
                }
            }
            return matched;
        """)
        if btns:
            for btn in btns:
                if btn.is_displayed():
                    return btn
    except Exception:
        pass

    # Pattern 5: PNG fallback — locate empty heart, click near it
    if VISUAL_POST_AVAILABLE and os.path.exists(IG_HEART_EMPTY_PNG):
        try:
            loc = pyautogui.locateOnScreen(IG_HEART_EMPTY_PNG, confidence=0.75)
            if loc:
                logger.info("  🖼️  PNG: empty heart found via image match")
                # Return None here — caller will use pyautogui.click on the centre
                return ("png_click", pyautogui.center(loc))
        except Exception:
            pass

    return None


def ig_has_already_commented(driver, username: str) -> bool:
    """Return True if username has already commented on the current post."""
    try:
        driver.execute_script("window.scrollBy(0, 600);")
        time.sleep(1.5)
        author_links = driver.find_elements(
            By.XPATH,
            "//ul//li//a[contains(@href, '/" + username + "/') or "
            "normalize-space(text())='" + username + "']"
        )
        for link in author_links:
            href = (link.get_attribute("href") or "").lower().rstrip("/")
            text = (link.text or "").strip().lower()
            if href.endswith("/" + username.lower()) or text == username.lower():
                logger.info(f"  🔍 Already commented as @{username} — skipping")
                return True

        found = driver.execute_script(f"""
            const uname = '/{username.lower()}/';
            const links = Array.from(document.querySelectorAll('a[href]'));
            for (const a of links) {{
                const href = (a.getAttribute('href') || '').toLowerCase();
                if (href.includes(uname)) {{
                    let node = a.parentElement; let depth = 0;
                    while (node && depth < 8) {{
                        const tag = node.tagName.toLowerCase();
                        if (tag === 'li' || tag === 'ul') return true;
                        node = node.parentElement; depth++;
                    }}
                }}
            }}
            return false;
        """)
        if found:
            logger.info(f"  🔍 Already commented as @{username} (JS scan) — skipping")
            return True
    except Exception as e:
        logger.debug(f"  ig_has_already_commented error: {e}")
    return False


def _ig_find_comment_box(driver):
    """Find the Instagram comment textarea/contenteditable."""
    try:
        for box in driver.find_elements(
            By.XPATH,
            "//textarea[contains(@aria-label,'omment') or contains(@placeholder,'omment')]"
        ):
            if box.is_displayed():
                return box
    except Exception:
        pass
    try:
        for ta in driver.find_elements(By.TAG_NAME, "textarea"):
            if ta.is_displayed():
                return ta
    except Exception:
        pass
    try:
        for box in driver.find_elements(
            By.XPATH,
            "//div[@contenteditable='true' and contains(@aria-label,'omment')]"
        ):
            if box.is_displayed():
                return box
    except Exception:
        pass
    return None


def ig_post_comment(driver, text: str, target_username: str, post_n: int) -> bool:
    """Post a comment on the current Instagram post. Returns True on success."""
    logger.info(f"  💬 Posting comment '{text}' on @{target_username} post #{post_n}")

    box = _ig_find_comment_box(driver)
    if not box:
        logger.warning("  ⚠️  Comment box not found — skipping")
        return False

    try:
        box = _ig_find_comment_box(driver)
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", box)
    except Exception:
        pass
    human_delay(0.8, 1.5)

    box = _ig_find_comment_box(driver)
    if not box:
        return False
    try:
        box.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", box)
        except Exception:
            pass
    human_delay(1.5, 2.5)

    box = _ig_find_comment_box(driver)
    if not box:
        return False
    try:
        box.send_keys(text)
    except Exception as e:
        logger.warning(f"  ⚠️  Could not type: {e}")
        return False
    human_delay(2.0, 3.5)

    posted = False
    try:
        post_btns = driver.find_elements(
            By.XPATH,
            "//button[normalize-space(text())='Post' or normalize-space(text())='post']"
            " | //div[@role='button' and "
            "(normalize-space(text())='Post' or normalize-space(text())='post')]"
        )
        for btn in post_btns:
            if btn.is_displayed():
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                human_delay(0.3, 0.6)
                driver.execute_script("arguments[0].click();", btn)
                posted = True
                logger.info("  ✓ Clicked Post button")
                break
    except Exception:
        pass

    if not posted:
        box = _ig_find_comment_box(driver)
        if box:
            try:
                box.send_keys(Keys.RETURN)
                posted = True
                logger.info("  ✓ Comment submitted via Enter")
            except Exception:
                return False

    human_delay(2.5, 4.0)
    logger.info(f"  ✅ Comment '{text}' posted on @{target_username} post #{post_n}")
    return True


def ig_get_post_links(driver):
    """Return unique /p/ post URLs from the current Instagram profile grid."""
    try:
        links = driver.find_elements(By.XPATH, "//a[contains(@href, '/p/')]")
        seen, unique = set(), []
        for link in links:
            href = link.get_attribute("href") or ""
            if href and href not in seen:
                seen.add(href)
                unique.append(href)
        return unique
    except Exception:
        return []


def ig_scroll_until_n_posts(driver, target_count: int):
    """
    Always pre-scroll the profile grid at least 3 pages to go deep,
    then keep scrolling until target_count posts are loaded.
    Randomises scroll amount per step for natural-looking movement.
    """
    # Mandatory pre-scroll: 3–6 pages regardless of how many posts are visible
    pre_pages = random.randint(3, 6)
    logger.info(f"  🎲 IG pre-scroll: {pre_pages} page(s)")
    for i in range(pre_pages):
        px = random.randint(700, 1400)
        driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
        human_delay(1.8, 3.0)
        posts_so_far = len(ig_get_post_links(driver))
        logger.info(f"  📜 Scroll {i+1}/{pre_pages}: {posts_so_far} posts visible")

    # Now keep scrolling until we have enough for target_count
    for attempt in range(20):
        posts = ig_get_post_links(driver)
        logger.info(f"  📜 Loading posts: {len(posts)} visible (need {target_count})")
        if len(posts) >= target_count:
            return posts
        px = random.randint(700, 1400)
        driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
        human_delay(2.0, 3.5)
    return ig_get_post_links(driver)


def run_task_instagram(driver):
    """
    Task 7: Instagram Like + Comment.
    Uses the EXISTING Firefox (same driver) in a new tab.
    Rule: if already liked → skip BOTH like AND comment.
    Like and comment always go together or not at all.
    Returns (liked_count, commented_count).
    """
    logger.info("\n" + "=" * 60)
    logger.info("📸 TASK 7: Instagram Like & Comment")
    logger.info("=" * 60)

    liked_count     = 0
    commented_count = 0

    # Open a fresh tab for Instagram
    logger.info("  ➕ Opening new tab for Instagram...")
    driver.execute_script("window.open('');")
    human_delay(1.0, 2.0)
    driver.switch_to.window(driver.window_handles[-1])

    try:
        logger.info("  🌐 Navigating to Instagram home to warm up session...")
        driver.get("https://www.instagram.com/")
        human_delay(5.0, 8.0)
        ig_dismiss_popups(driver)
        human_delay(2.0, 3.0)

        profiles = list(IG_TARGET_PROFILES)
        random.shuffle(profiles)
        profiles = profiles[:IG_PROFILES_PER_RUN]

        for idx, target_url in enumerate(profiles):
            target_username = target_url.rstrip("/").split("/")[-1]
            target_n = random.randint(15, 35)  # go deep — earlier posts are already liked
            log_current_progress("Instagram Loop")

            logger.info("-" * 50)
            logger.info(f"  [{idx+1}/{len(profiles)}] @{target_username} — will target post #{target_n}")

            if idx > 0:
                driver.execute_script("window.open('');")
                human_delay(0.5, 1.0)
                driver.switch_to.window(driver.window_handles[-1])

            driver.get(target_url)
            human_delay(5.0, 7.0)
            ig_dismiss_popups(driver)
            human_delay(2.0, 3.0)

            post_links = ig_scroll_until_n_posts(driver, target_n)
            if not post_links:
                logger.warning(f"  ⚠️  No posts found on @{target_username} — skipping")
                increment_progress(1)
                continue

            if len(post_links) < target_n:
                logger.warning(f"  ⚠️  Only {len(post_links)} posts — using last one")
                target_n = len(post_links)

            post_url = post_links[target_n - 1]
            logger.info(f"  🖼️  Post #{target_n}: {post_url}")

            driver.get(post_url)
            human_delay(5.0, 7.0)
            ig_dismiss_popups(driver)
            human_delay(2.0, 3.5)

            # Check already liked — if yes, skip BOTH like and comment
            already_liked = ig_is_already_liked(driver)
            if already_liked:
                logger.info(f"  ⏭ Already liked @{target_username} post #{target_n} — skipping like + comment")
                try:
                    driver.save_screenshot(os.path.join(LOG_DIR, f"ig_already_liked_{target_username}_p{target_n}.png"))
                except Exception:
                    pass
                human_delay(1.0, 2.0)
                increment_progress(1)
                continue

            # Like the post
            like_result = ig_find_like_button(driver)
            liked = False
            if like_result is None:
                logger.warning(f"  ⚠️  Like button not found on @{target_username} post #{target_n}")
            elif isinstance(like_result, tuple) and like_result[0] == "png_click":
                # PNG-based click fallback
                cx, cy = like_result[1]
                if VISUAL_POST_AVAILABLE:
                    pyautogui.click(cx, cy)
                    human_delay(3.0, 5.0)
                    liked = ig_is_already_liked(driver)
                    logger.info(f"  👍 PNG-click like: {'✅ confirmed' if liked else '⚠️ not confirmed'}")
            else:
                like_btn = like_result
                logger.info(f"  👍 Clicking Like on @{target_username} post #{target_n}...")
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", like_btn)
                human_delay(1.5, 2.5)
                try:
                    like_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", like_btn)
                human_delay(3.0, 5.0)
                liked = ig_is_already_liked(driver)
                logger.info(f"  {'✅ Like confirmed' if liked else '⚠️ Like not confirmed — will still comment'}")

            if liked:
                liked_count += 1
                try:
                    driver.save_screenshot(os.path.join(LOG_DIR, f"ig_like_{target_username}_p{target_n}.png"))
                except Exception:
                    pass
            else:
                logger.warning(f"  ⚠️  Like not confirmed on @{target_username} post #{target_n} — skipping comment too")
                increment_progress(1)
                continue

            # Comment (only if like was confirmed)
            human_delay(2.0, 4.0)
            if ig_has_already_commented(driver, IG_MY_USERNAME):
                logger.info(f"  💬 Already commented on @{target_username} post #{target_n} — skipping")
            else:
                try:
                    ok = ig_post_comment(driver, IG_COMMENT_TEXT, target_username, target_n)
                    if ok:
                        commented_count += 1
                except Exception as e:
                    logger.warning(f"  ⚠️  Comment failed (non-fatal): {e}")

            # Beep feedback
            try:
                winsound.Beep(800, 300)
                winsound.Beep(1200, 300)
            except Exception:
                pass

            human_delay(2.0, 4.0)
            increment_progress(1)

    except Exception as e:
        logger.error(f"  ❌ Instagram task error: {e}")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, "ig_error.png"))
        except Exception:
            pass

    logger.info(f"  📸 Instagram done — liked: {liked_count}, commented: {commented_count}")
    return (liked_count, commented_count)


def run_task8_wrapper(driver, conn):
    successful_t1c = 0
    for i in range(8):
        try:
            res = run_task1_comment(
                driver, conn,
                search_url_override=get_fundraising_search_url(),
                task_label=f"💰 TASK 8: AI Comment on Fund Raising (Search {i+1}/8)",
                url_generator_fn=get_fundraising_search_url,
                comment_mode="fundraising",
                random_post_pick=True,
                scroll_min=FUNDRAISING_SCROLL_MIN,
                scroll_max=FUNDRAISING_SCROLL_MAX,
                max_comments=1
            )
            if res:
                successful_t1c += 1
        except Exception as e:
            logger.error(f"❌ Task 1C error on run {i+1}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        human_delay(3.0, 6.0)
    return (successful_t1c > 0)


def run_task11_wrapper(driver, conn):
    successful_t1d = 0
    for i in range(4):
        try:
            res = run_task1_comment(
                driver, conn,
                search_url_override=get_seed_funding_search_url(),
                task_label=f"🌱 TASK 11: AI Comment on Seed Funding (Search {i+1}/4)",
                url_generator_fn=get_seed_funding_search_url,
                comment_mode="fundraising",
                random_post_pick=True,
                scroll_min=FUNDRAISING_SCROLL_MIN,
                scroll_max=FUNDRAISING_SCROLL_MAX,
                max_comments=1
            )
            if res:
                successful_t1d += 1
        except Exception as e:
            logger.error(f"❌ Task 1D error on run {i+1}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        human_delay(3.0, 6.0)
    return (successful_t1d > 0)


def run_comment_loop_wrapper(driver, conn, generator_fn, label_prefix, mode, max_success=1):
    if mode == "tpo":
        global _TPO_CALL_COUNT
        _TPO_CALL_COUNT = 0
    successful = 0
    max_attempts = 10 if max_success > 1 else 4
    for i in range(max_attempts):
        if successful >= max_success:
            break
        try:
            res = run_task1_comment(
                driver, conn,
                search_url_override=generator_fn(),
                task_label=f"{label_prefix} (Search {i+1}/{max_attempts})",
                url_generator_fn=generator_fn,
                comment_mode=mode,
                random_post_pick=True,
                scroll_min=FUNDRAISING_SCROLL_MIN,
                scroll_max=FUNDRAISING_SCROLL_MAX,
                max_comments=1
            )
            if res:
                successful += 1
        except Exception as e:
            logger.error(f"❌ Error on search {i+1} for {mode}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        human_delay(1.5, 3.0)
    return (successful > 0)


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
def send_suite_summary_email(summary_text, log_path=None, html_body=None):
    """
    Load sender credentials from E:\\Claudes\\email1001.json and send execution results summary to sandeepjain200019@gmail.com.
    Optionally attach the log file and include an HTML body.
    """
    import os
    import json
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    from email.mime.application import MIMEApplication
    from datetime import datetime

    email_config_path = r"E:\Claudes\email1001.json"
    if not os.path.exists(email_config_path):
        logger.error(f"❌ Configuration file not found for summary email: {email_config_path}")
        return False
    try:
        with open(email_config_path, "r") as f:
            config = json.load(f)
        profiles = config.get("profiles", {})
        if not profiles:
            logger.error("❌ No profiles found in email1001.json")
            return False
        sender_email, app_password = list(profiles.items())[0]
    except Exception as e:
        logger.error(f"❌ Error reading email config: {e}")
        return False

    recipient_email = "sandeepjain200019@gmail.com"
    subject = f"LinkedIn Suite Run Summary - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

    try:
        msg = MIMEMultipart()
        msg['From'] = sender_email
        msg['To'] = recipient_email
        msg['Subject'] = subject

        # Attach body
        if html_body:
            alt_container = MIMEMultipart('alternative')
            alt_container.attach(MIMEText(summary_text, 'plain', 'utf-8'))
            alt_container.attach(MIMEText(html_body, 'html', 'utf-8'))
            msg.attach(alt_container)
        else:
            msg.attach(MIMEText(summary_text, 'plain', 'utf-8'))

        # Attach log file if exists and is valid
        if log_path and os.path.exists(log_path):
            filename = os.path.basename(log_path)
            try:
                with open(log_path, "rb") as f:
                    part = MIMEApplication(f.read(), Name=filename)
                part['Content-Disposition'] = f'attachment; filename="{filename}"'
                msg.attach(part)
                logger.info(f"📎 Attached log file to email: {filename}")
            except Exception as attachment_err:
                logger.warning(f"⚠️ Could not attach log file to email: {attachment_err}")

        # Send the email
        logger.info(f"📨 Sending suite summary email from {sender_email} to {recipient_email}...")
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(sender_email, app_password)
        server.sendmail(sender_email, recipient_email, msg.as_string())
        server.quit()
        logger.info(f"🎉 Suite summary email sent successfully to {recipient_email}!")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to send suite summary email: {e}")
        return False


def send_daily_legal_email(conn):
    """Option 36: Send at most one email per day with random AI-generated legal post content to yuvrajsamant@gmail.com."""
    import json
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    
    # 1. Check if already sent today
    today_str = datetime.now().strftime("%Y-%m-%d")
    
    # Initialize table if not exists
    conn.execute("""CREATE TABLE IF NOT EXISTS sent_emails (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        recipient TEXT,
        subject TEXT,
        body TEXT,
        sent_date DATE UNIQUE,
        sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.commit()
    
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM sent_emails WHERE sent_date = ?", (today_str,))
    if cursor.fetchone():
        logger.info(f"⏭️ Daily legal email already sent for today ({today_str}). Skipping.")
        return True
        
    # 2. Pick a random topic from the list of 40 topics
    topic_data = random.choice(LEGAL_TOPICS)
    topic = topic_data["topic"]
    tags = topic_data["tags"]
    
    logger.info(f"📧 Selected legal topic: {topic}")
    
    # 3. Generate subject line and post content using LLM
    subj_prompt = f"Write an engaging, professional email subject line for a legal post about: '{topic}'. Make it direct, interesting, and clean. No quotes around the subject line. Output ONLY the subject line itself."
    try:
        subject, _ = suite_nvidia_chat(subj_prompt, max_tokens=60, temperature=0.7)
        subject = (subject or "").strip().strip('"').strip("'")
    except Exception as e:
        logger.error(f"Failed to generate subject line: {e}")
        subject = f"Legal Insight: {topic}"
        
    body_prompt = f"Write a comprehensive, professional, and highly educational LinkedIn post about: '{topic}'. Structure it with clean headings/bullet points and a value-adding summary. At the end, append these hashtags: {tags}. Do not include any placeholders, intro, greetings, or metadata. Output ONLY the post content."
    try:
        body, _ = suite_nvidia_chat(body_prompt, max_tokens=1000, temperature=0.7)
        body = (body or "").strip()
    except Exception as e:
        logger.error(f"Failed to generate post body: {e}")
        body = f"Please read about {topic}.\n\n{tags}"
        
    # 4. Load sender credentials from E:\\Claudes\\email1001.json
    email_config_path = r"E:\Claudes\email1001.json"
    if not os.path.exists(email_config_path):
        logger.error(f"❌ Configuration file not found: {email_config_path}")
        return False
        
    try:
        with open(email_config_path, "r") as f:
            config = json.load(f)
        profiles = config.get("profiles", {})
        if not profiles:
            logger.error("❌ No profiles found in email1001.json")
            return False
        sender_email, app_password = list(profiles.items())[0]
    except Exception as e:
        logger.error(f"❌ Error reading email config: {e}")
        return False
        
    recipient_email = "yuvrajsamant@gmail.com"
    
    # 5. Send the email
    logger.info(f"📨 Sending email from {sender_email} to {recipient_email}...")
    try:
        msg = MIMEMultipart()
        msg['From'] = sender_email
        msg['To'] = recipient_email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain', 'utf-8'))
        
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(sender_email, app_password)
        server.sendmail(sender_email, recipient_email, msg.as_string())
        server.close()
        
        # 6. Log completion in SQLite database to prevent double sending
        conn.execute(
            "INSERT INTO sent_emails (recipient, subject, body, sent_date) VALUES (?, ?, ?, ?)",
            (recipient_email, subject, body, today_str)
        )
        conn.commit()
        logger.info(f"🎉 Daily legal email sent successfully to {recipient_email}!")
        beep_success()
        return True
    except Exception as e:
        logger.error(f"❌ Failed to send email: {e}")
        return False


# ==================== MAIN ORCHESTRATOR ====================
def main():
    logger.info("=" * 60)
    logger.info("🚀 LinkedIn Suite Starting  (Z-edition)")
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
    print("\n" + "=" * 50)
    print("  SELECT TASKS TO RUN:")
    print("    1  AI Comment (Advocate)")
    print("    2  Congratulate")
    print("    3  Likes")
    print("    4  Post")
    print("    5  Everything (1, 2, 3, 4, 6, 7, 8, 11, 14-35, 37-40)")
    print("    6  TPO Comment")
    print("    7  Instagram Like & Comment")
    print("    8  AI Comment on Fund Raising (any startup sector)")
    print("    9  All Comments, Instagram & Invites (1, 2, 6, 7, 8, 11, 14-35, 37-40, 32)")
    print("   10  Comments on Startup/Funding (8, 11, 19, 20, 22-25, 27-31)")
    print("   11  AI Comment on seed funding discussions")
    print("   12  Post (Startups in India)")
    print("   13  Post (EdTech Startups)")
    print("   14  AI Comment on EdTech posts")
    print("   15  AI Comment on HR/Recruiting posts")
    print("   16  AI Comment on Product/SaaS posts")
    print("   17  AI Comment on AI/Tech posts")
    print("   18  AI Comment on Marketing/Branding posts")
    print("   19  AI Comment on Indian Startup posts")
    print("   20  AI Comment on Venture Debt/Finance posts")
    print("   21  AI Comment on Remote Job/Staffing/Outsourcing/PM posts")
    print("   22  AI Comment on India Startup Ecosystem")
    print("   23  AI Comment on Angel Investor & Founder Networks")
    print("   24  AI Comment on UAE / Gulf Startup Ecosystem")
    print("   25  AI Comment on Finding Exit Founders")
    print("   26  Everything except Likes & Instagram (1, 2, 4, 6, 8, 11-35, 37-40)")
    print("   27  AI Comment on USA Startup Media")
    print("   28  AI Comment on USA Accelerators")
    print("   29  AI Comment on Top VC Firms")
    print("   30  AI Comment on Founder Communities")
    print("   31  AI Comment on Indian Founders in the US")
    print("   32  Propose Connection (Placement Coordinator IIT)")
    print("   33  AI Comment (Legal Posts)")
    print("   34  AI Comment (Placement Coordinators)")
    print("   35  AI Comment (Suneel Agarwal Profile)")
    print("   36  Send Daily Legal Post Email")
    print("   37  AI Comment (JK Business School)")
    print("   38  AI Comment (HNI - Angel Investors)")
    print("   39  AI Comment (Aled Davies Profile)")
    print("   40  AI Comment (Colleges List)")
    print("=" * 50)
    while True:
        try:
            choice = input("  Enter choice [1-40]: ").strip()
        except (EOFError, KeyboardInterrupt):
            choice = "5"
        if choice in [str(x) for x in range(1, 41)]:
            break
        print("  Invalid — please enter a number from 1 to 40")

    run_t1  = choice in ("1","5","9","26")
    run_t1b = choice in ("5","6","9","26")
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
    run_t1w = choice in ("5","9","34","26")
    run_t1x = choice in ("5","9","35","26")
    run_t1y = choice in ("5","9","37","26")
    run_t1z = choice in ("5","9","38","26")
    run_t39 = choice in ("5","9","39","26")
    run_t40 = choice in ("5","9","40","26")
    run_t2  = choice in ("2","5","9","26")
    run_t3  = choice in ("3","5")
    run_t4  = choice in ("4","5","26")
    run_t4_india  = choice in ("12","26")
    run_t4_edtech = choice in ("13","26")
    run_t7  = choice in ("5","7","9")
    run_t32 = choice in ("32", "9")
    run_t36 = choice in ("36",)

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
    if run_t7: _TOTAL_TASKS_TO_RUN += 10
    if run_t32: _TOTAL_TASKS_TO_RUN += 8
    if run_t36: _TOTAL_TASKS_TO_RUN += 1
    _COMPLETED_TASKS = 0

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
        f"Legal-Email={run_t36}"
    )


    comments_conn = congrats_conn = likes_conn = connections_conn = colleges_conn = None
    try:
        # -- Initialize all databases ---------------------------------------------
        comments_conn = init_comments_db()
        congrats_conn = init_congrats_db()
        likes_conn    = init_likes_db()
        connections_conn = init_connections_db()
        colleges_conn = init_colleges_db()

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
                "Task 4: Post (db)", run_t4, "linkedin",
                run_task4_post, post_type="db"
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


            # -- Task 7: Instagram ------------------------------------------------
            results['instagram'] = run_isolated_task(
                "Task 7: Instagram Like & Comment", run_t7, "instagram",
                run_task_instagram
            )

            # -- Task 32: Propose Connection (Placement Coordinator IIT) -------
            results['propose_connection'] = run_isolated_task(
                "Task 32: Propose Connection (Placement Coordinator IIT)", run_t32, "linkedin",
                run_task32_connect, connections_conn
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
                ('legal_email', run_t36),
                ('instagram', run_t7), ('propose_connection', run_t32)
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
            ("Task 36", "Send Daily Legal Email", "legal_email", ("✅ Sent", "❌ None", "⏭ Skipped")),
        ]

        # -- Query today's commented post URLs per mode from DB ------------------
        today_str = datetime.now().strftime('%Y-%m-%d')
        mode_to_post_urls = {}
        try:
            _url_cur = comments_conn.cursor()
            _url_cur.execute(
                "SELECT comment_mode, post_url FROM ai_commented_posts WHERE date(commented_at) = ? ORDER BY commented_at DESC",
                (today_str,)
            )
            for _mode, _url in _url_cur.fetchall():
                if _mode not in mode_to_post_urls:
                    mode_to_post_urls[_mode] = []
                if _url and _url not in mode_to_post_urls[_mode]:
                    mode_to_post_urls[_mode].append(_url)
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
        }

        # -- Load / update task run history for failure rate tracking -------------
        import json as _json
        _history_path = os.path.join(SCRIPT_DIR, 'task_run_history.jsonl')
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
        try:
            _history_lines = []
            if os.path.exists(_history_path):
                with open(_history_path, encoding='utf-8') as _hf:
                    _history_lines = [_json.loads(l) for l in _hf if l.strip()]
            # Use last 10 runs for each task
            for _td_num, _td_desc, _td_key, _td_labels in tasks_definition:
                _runs, _fails = 0, 0
                for _rec in _history_lines[-30:]:  # last 30 records (multiple tasks per run)
                    _st = _rec.get('results', {}).get(_td_key)
                    if _st in ('success', 'fail'):
                        _runs += 1
                        if _st == 'fail':
                            _fails += 1
                if _runs >= 3:  # need at least 3 data points
                    _task_fail_rates[_td_key] = {'runs': _runs, 'fails': _fails, 'rate': _fails / _runs}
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
            _post_urls = mode_to_post_urls.get(_mode_name, []) if _mode_name else []
            if _post_urls:
                _links_html = " &nbsp;·&nbsp; ".join(
                    f'<a href="{u}" style="color:#2563eb;font-size:12px;" target="_blank">View Post {i+1}</a>'
                    for i, u in enumerate(_post_urls[:3])
                )
                link_cell = _links_html
            elif v and key not in ('likes', 'instagram', 'legal_email', 'propose_connection'):
                link_cell = '<span style="color:#94a3b8;font-size:12px;">Link not captured</span>'
            else:
                link_cell = '<span style="color:#cbd5e1;font-size:12px;">—</span>'

            # Failure rate badge
            _fr = _task_fail_rates.get(key)
            if _fr and _fr['rate'] >= 0.40:
                _pct = int(_fr['rate'] * 100)
                fail_badge = f' <span style="background:#fee2e2;color:#991b1b;font-size:10px;font-weight:700;padding:2px 6px;border-radius:9999px;margin-left:4px;">{_pct}% fail</span>'
            else:
                fail_badge = ''

            # Print to text log
            log_summary(f"  {task_num:<7} — {desc:<30}: {display_status:<12} | {details_text}")

            html_rows.append(f"""
            <tr>
                <td><strong>{task_num}</strong> — {desc}{fail_badge}</td>
                <td><span class="status-badge {badge_class}">{display_status}</span></td>
                <td>{details_text}</td>
                <td>{link_cell}</td>
            </tr>""")

        if _ai_keys_used:
            log_summary(f"  NVIDIA keys used      : {', '.join(sorted(_ai_keys_used))}")
        else:
            log_summary("  NVIDIA keys used      : (none — AI comment tasks did not run or used fallback)")
        log_summary(f"  Log saved to          : {SUITE_LOG}")
        log_summary("=" * 60)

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
            _key_to_label = {k: d for _, d, k, _ in tasks_definition}
            _fail_items_html = "".join(
                f'<li><span class="fail-pct">{int(v["rate"]*100)}%</span> {_key_to_label.get(k, k)} &nbsp;<span style="color:#9a3412;font-size:11px;">({v["fails"]}/{v["runs"]} runs failed)</span></li>'
                for k, v in _high_fail_tasks
            )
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
                    <span class="meta-label">NVIDIA Keys Used</span>
                    <span class="meta-value" style="word-break: break-all;">{keys_str}</span>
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
        <div class="table-container">
            <table>
                <thead>
                    <tr>
                        <th>Task &amp; Description</th>
                        <th>Status</th>
                        <th>Details / Skip Reason</th>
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

    logger.info("👋 Suite finished. Goodbye!")
    speak_text("LinkedIn suite run complete.")
    pause_before_exit()


if __name__ == "__main__":
    main()
