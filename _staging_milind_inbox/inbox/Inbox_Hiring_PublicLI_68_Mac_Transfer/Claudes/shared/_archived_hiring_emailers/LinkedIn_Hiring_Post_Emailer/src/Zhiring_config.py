# Zhiring_config.py
import os
import sys
import json
import logging
import importlib.util
from datetime import datetime
from pathlib import Path

PYGETWINDOW_AVAILABLE = importlib.util.find_spec("pygetwindow") is not None

# Path to LLM keys
_claudes = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _claudes is None:
    raise ImportError("Claudes root not found (expected ...\\Claudes\\nvidia_keys)")
sys.path.insert(0, str(_claudes))
sys.path.insert(0, str(_claudes / 'scripts'))

SCRIPT_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR   = os.path.join(SCRIPT_DIR, "config")
DATA_DIR     = os.path.join(SCRIPT_DIR, "data")
LOG_DIR      = os.path.join(SCRIPT_DIR, "logs_and_reports")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)
_ENTRY_SCRIPT = os.path.basename(sys.argv[0] if sys.argv and sys.argv[0] else "").lower()
LOG_PREFIX   = "hiring_search" if _ENTRY_SCRIPT.startswith("zhiring_search") else "hiring_emailer"
SUITE_LOG    = os.path.join(LOG_DIR, f"{LOG_PREFIX}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

HIRING_DB         = os.path.join(DATA_DIR, "hiring_post_emails.db")
SOURCES_JSON      = os.path.join(CONFIG_DIR, "hiring_sources.json")
SETTINGS_JSON     = os.path.join(CONFIG_DIR, "hiring_email_settings.json")
SEARCH_JSON       = os.path.join(CONFIG_DIR, "hiring_search.json")
SEARCH_TERMS_JSON = os.path.join(CONFIG_DIR, "hiring_search_terms.json")
DEEPSEEK_KEY_PATH = os.path.join(str(_claudes), "keysai", "deepseek_key.json")
HEYROUTE_KEY_PATH = os.path.join(str(_claudes), "nvidia_keys", "heyroute.json")

# Port Firefox must be listening on for Marionette (default 2828)
MARIONETTE_PORT = 2828
LINKEDIN_FEED_URL = "https://www.linkedin.com/feed/"
LINKEDIN_CONTENT_SEARCH_URL = "https://www.linkedin.com/search/results/content/"

# -- Shared timing ------------------------------------------------------------
WAIT_FOR_POSTS_SECONDS  = 15
SCROLL_PX               = 900
HUMAN_DELAY_MIN         = 0.5
HUMAN_DELAY_MAX         = 2.0


def setup_logging():
    fmt  = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s\n', datefmt='%Y-%m-%d %H:%M:%S')
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('openai').setLevel(logging.WARNING)
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)
    fh = logging.FileHandler(SUITE_LOG, encoding='utf-8')
    fh.setFormatter(fmt)
    root.addHandler(fh)
    return logging.getLogger(__name__)

logger = setup_logging()


def load_json_config(path, default=None):
    """Load a JSON config file; return `default` (or {}) if missing/invalid."""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        logger.warning(f"⚠️ Config file not found: {path}")
    except Exception as e:
        logger.error(f"❌ Error loading {path}: {e}")
    return default if default is not None else {}


SETTINGS = load_json_config(SETTINGS_JSON)
SOURCES  = load_json_config(SOURCES_JSON)

SENDER_EMAIL        = SETTINGS.get("sender_email", "jainsandeep729@gmail.com")
SENDER_NAME         = SETTINGS.get("sender_name", "Sandeep Jain")
EMAIL_CONFIG_PATH   = SETTINGS.get("email_config_path", os.path.join(str(_claudes), "Job_Application_FAQs", "email_config729.json"))
CV_PATH             = SETTINGS.get("cv_path", os.path.join(str(_claudes), "Job_Application_FAQs", "Profile Sandeep Sep26.docx"))
# Master CV stays .docx for editing/tailoring; emails always attach a PDF with this display name.
_cv_attach_raw      = SETTINGS.get("cv_attachment_name") or os.path.basename(CV_PATH)
CV_ATTACHMENT_NAME  = f"{os.path.splitext(_cv_attach_raw)[0] or 'CV'}.pdf"
REPLY_TO            = (SETTINGS.get("reply_to") or "").strip()
TEST_RECIPIENT      = (SETTINGS.get("test_recipient") or "csgorama@gmail.com").strip()
SUMMARY_EMAIL_TO    = (SETTINGS.get("summary_email_to", SENDER_EMAIL) or "").strip()
# Brevo SMTP (quizsandeep) — used only for multi-email / collection posts; single-email apps stay on Gmail.
BREVO_MAIL_CONFIG_PATH = (SETTINGS.get("brevo_mail_config_path") or os.path.join(
    str(_claudes), "Brevo", "Brevo", "quizsandeep@gmail.com", "mail_config.json"
)).strip()
SIGNATURE_LINES     = SETTINGS.get("signature", [SENDER_NAME])
MAX_APPLICATIONS_PER_CYCLE = int(SETTINGS.get("max_applications_per_cycle", 1))
SAME_EMAIL_COOLDOWN_DAYS = int(SETTINGS.get("same_email_cooldown_days", 2))
MAX_POSTS_TO_SCAN   = int(SETTINGS.get("max_posts_to_scan_per_source", 10))
MAX_SCROLL_ROUNDS   = int(SETTINGS.get("max_scroll_rounds", 6))
DRY_RUN_DEFAULT     = bool(SETTINGS.get("dry_run", False))
AI_SECOND_OPINION   = bool(SETTINGS.get("ai_second_opinion", False))
CANDIDATE_PREFS     = SETTINGS.get("candidate_preferences", {})
BLOCKED_EMAIL_DOMAINS = [d.lower() for d in SETTINGS.get("blocked_email_domains", [])]
OWN_EMAILS          = [e.lower() for e in SETTINGS.get("own_emails", [SENDER_EMAIL])]
FEED_HIRING_HINTS   = [k.lower() for k in SETTINGS.get("feed_hiring_hints", ["hiring", "@"])]
AUTO_ADD_PROFILES   = bool(SOURCES.get("auto_add_profiles", True))
MAX_PROFILE_MINUTES = float(SOURCES.get("max_profile_minutes", 15))

# Phrases that hint at a non-English language requirement or a location /
# citizenship / work-authorisation restriction. Hits are passed to the AI as
# hints; the AI decides whether the requirement is mandatory or nice-to-have.
LANGUAGE_HINT_WORDS = [w.lower() for w in SETTINGS.get("language_hint_words", [])]
LOCATION_RESTRICTION_HINTS = [w.lower() for w in SETTINGS.get("location_restriction_hints", [])]

# -- Keyword search (Zhiring_search_suite.py) ---------------------------------
SEARCH       = load_json_config(SEARCH_JSON) if LOG_PREFIX == "hiring_search" else {}
SEARCH_TERMS_CONFIG = load_json_config(SEARCH_TERMS_JSON) if LOG_PREFIX == "hiring_search" else {}
SEARCH_TERMS             = [str(t).strip() for t in SEARCH_TERMS_CONFIG.get("search_terms", []) if str(t).strip()]
SEARCH_TERM_MINUTES      = {str(t).strip(): float(m) for t, m in SEARCH_TERMS_CONFIG.get("term_minutes", {}).items()}
SEARCH_SORT_BY_LATEST    = bool(SEARCH.get("sort_by_latest", True))
SEARCH_DATE_POSTED       = (SEARCH.get("date_posted") or "").strip()
SEARCH_MINUTES_PER_TERM  = float(SEARCH.get("minutes_per_term", 5))
SEARCH_MAX_MINUTES       = float(SEARCH.get("max_search_minutes", 30))
SEARCH_MAX_APPLICATIONS  = int(SEARCH.get("max_applications_per_cycle", 1))
SEARCH_LIKED_POSTS_PER_CYCLE = int(SEARCH.get("liked_posts_per_cycle", 3))
SEARCH_MAX_POSTS_PER_PROFILE = int(SEARCH.get("max_posts_per_profile", 5))


# ==================== JAVASCRIPT STRINGS ====================
# Post-card finder: every post card on an activity page / feed / single-post page
# has a "..." control-menu button and a social action bar (Like / Repost).
# Walk up from each menu button to the smallest ancestor that also contains the
# action bar; stop if the ancestor swallows a second menu button (went too far).
JS_FIND_POST_CARDS = """
    const menuSel = "button[aria-label*='control menu' i], button[aria-label*='More options' i]," +
                    " button[aria-label*='More actions' i], button[aria-label*='Open menu' i]";
    const actionSel = "button[aria-label*='React' i], button[aria-label*='Like' i], button[aria-label*='Repost' i]";
    const root = document.querySelector('main') || document.body;
    const isMenu = b => !/comment/i.test(b.getAttribute('aria-label') || '');
    const menus = Array.from(root.querySelectorAll(menuSel)).filter(b => isMenu(b) && b.offsetParent !== null);
    const hasAction = el => {
        if (el.querySelector(actionSel)) return true;
        return Array.from(el.querySelectorAll('button')).some(b => /^(like|repost)$/i.test((b.innerText || '').trim()));
    };
    const cards = [];
    for (const m of menus) {
        let el = m.parentElement;
        for (let i = 0; i < 20 && el && el !== root; i++) {
            const menuCount = Array.from(el.querySelectorAll(menuSel)).filter(isMenu).length;
            if (menuCount > 1) { el = null; break; }
            if (hasAction(el)) break;
            el = el.parentElement;
        }
        if (el && el !== root && cards.indexOf(el) === -1 && (el.innerText || '').trim().length > 40) {
            cards.push(el);
        }
    }
    if (cards.length) return cards;
    const legacy = root.querySelectorAll('[data-urn*="activity"], [data-urn*="ugcPost"], div.feed-shared-update-v2');
    return Array.from(legacy).filter(el => (el.innerText || '').trim().length > 40);
"""

JS_FIND_TEXT = """
    const element = arguments[0];
    const textSelectors = [
        '.update-components-text', '.feed-shared-inline-show-more-text',
        '.feed-shared-update-v2__description', '[class*="update-components-text"]',
        '[class*="commentary"]', '[data-test-id="main-feed-activity-card__commentary"]',
        '[class*="attributed-text-segment-list"]', '.break-words', 'span[dir="ltr"]'
    ];
    for (const sel of textSelectors) {
        const el = element.querySelector(sel);
        if (el) {
            const text = (el.innerText || el.textContent || '').trim();
            if (text.length > 40) return text;
        }
    }
    return '';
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
        if (h.includes('/feed/update/')) {
            let cleanUrl = h.startsWith('http') ? h : 'https://www.linkedin.com' + h;
            return cleanUrl.split('?')[0];
        }
    }
    let el = element;
    for (let i = 0; i < 8; i++) {
        const urn = el.getAttribute && el.getAttribute('data-urn');
        if (urn && (urn.includes('activity') || urn.includes('ugcPost'))) {
            return 'https://www.linkedin.com/feed/update/' + urn;
        }
        el = el.parentElement;
        if (!el) break;
    }
    const embeds = element.querySelectorAll('[data-urn]');
    for (const em of embeds) {
        const urn = em.getAttribute('data-urn');
        if (urn && (urn.includes('activity') || urn.includes('ugcPost'))) {
            return 'https://www.linkedin.com/feed/update/' + urn;
        }
    }
    return '';
"""

JS_FIND_AUTHOR = """
    const element = arguments[0];
    const selectors = [
        'span.feed-shared-actor__name', '[class*="update-components-actor__name"]',
        '[class*="actor-name"]', 'span[data-test-id="actor-name"]', 'a[data-test-id="actor-name"]'
    ];
    for (const selector of selectors) {
        const author = element.querySelector(selector);
        if (author) { const name = (author.innerText || '').split('\\n')[0].trim(); if (name.length > 1) return name; }
    }
    return '';
"""

# Click the first inline "…more" / "see more" toggle inside the element (expands truncated post text).
JS_EXPAND_SEE_MORE = """
    const element = arguments[0] || document.querySelector('main') || document.body;
    const btns = Array.from(element.querySelectorAll('button, [role="button"]'));
    for (const b of btns) {
        const t = (b.innerText || '').replace(/\\s+/g, ' ').trim().toLowerCase();
        const a = (b.getAttribute('aria-label') || '').toLowerCase();
        if (['…more', '...more', '… more', '... more', 'more', 'see more', '…see more'].includes(t) ||
            a.includes('see more') || (b.className || '').toString().includes('see-more')) {
            if (b.offsetParent !== null) { b.click(); return true; }
        }
    }
    return false;
"""
