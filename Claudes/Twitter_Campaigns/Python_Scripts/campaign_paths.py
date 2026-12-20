"""Canonical paths and settings for the Twitter_Campaigns project (safe when the folder is renamed).
Settings come from config.json in the project root; anything missing falls back to the defaults below.
"""
from __future__ import annotations

import os
import sys
import json


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLAUDES_DIR = os.path.dirname(ROOT_DIR)
CONFIG_PATH = os.path.join(ROOT_DIR, "config.json")


def _load_config(path: str) -> dict:
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {}


_config = _load_config(CONFIG_PATH)


def _get(key: str, default):
    val = _config.get(key)
    return default if val in (None, "") else val


def _path(key: str, default: str) -> str:
    val = str(_get(key, default))
    if not os.path.isabs(val):
        val = os.path.normpath(os.path.join(ROOT_DIR, val))
    return val


DB_PATH         = _path("db_path",         os.path.join(ROOT_DIR, "Database", "campaigns.db"))
LOGS_DIR        = _path("logs_dir",        os.path.join(ROOT_DIR, "logs"))
SCREENSHOTS_DIR = os.path.join(LOGS_DIR, "screenshots")
CAMPAIGNS_DIR   = _path("campaigns_dir",   os.path.join(ROOT_DIR, "campaigns"))
HANDLES_DIR     = _path("handles_dir",     os.path.join(ROOT_DIR, "handles"))

# Shared AI keys live outside every project (E:\Claudes\nvidia_keys, E:\Claudes\keysai)
NVIDIA_KEYS_DIR   = _path("nvidia_keys_dir",   os.path.join(CLAUDES_DIR, "nvidia_keys"))
NVIDIA_BASE_URL   = _get("nvidia_base_url",    "https://integrate.api.nvidia.com/v1")
NVIDIA_MODEL      = _get("nvidia_model",       "meta/llama-3.2-11b-vision-instruct")
DEEPSEEK_KEY_PATH = _path("deepseek_key_path", os.path.join(CLAUDES_DIR, "keysai", "deepseek_key.json"))
HEYROUTE_KEY_PATH = _path("heyroute_key_path", os.path.join(CLAUDES_DIR, "nvidia_keys", "heyroute.json"))

MARIONETTE_PORT          = int(_get("firefox_marionette_port", 2828))
# Mac: dedicated Firefox profile inside this project, on its own Marionette port
# (LinkedIn + Naukri jain35 use 2828, Naukri Gomathy uses 2829).
IS_MAC                   = sys.platform == "darwin"
FIREFOX_PROFILE_DIR      = os.path.join(ROOT_DIR, "firefox_profile")
if IS_MAC:
    MARIONETTE_PORT = int(_get("firefox_marionette_port_mac", 2830))
MAX_ATTEMPTS_PER_HANDLE  = int(_get("max_attempts_per_handle", 3))
MIN_DAYS_BETWEEN_TAGS    = int(_get("min_days_between_tags_same_handle", 7))
MAX_BODY_CHARS           = int(_get("max_body_chars", 800))

# Pause between tweets when run_state_campaign.py posts several in one run
BATCH_DELAY_MIN_SECONDS  = int(_get("batch_delay_min_seconds", 180))
BATCH_DELAY_MAX_SECONDS  = int(_get("batch_delay_max_seconds", 420))

# Tweets posted per run of run_other_states_campaign.py (one cycle) and the pause between them
TWEETS_PER_CYCLE         = int(_get("tweets_per_cycle", 2))
HANDLES_PER_TWEET        = max(1, int(_get("handles_per_tweet", 1)))
# Pending handles from these states are taken first (in order); when none remain, original id order resumes.
PRIORITY_STATES          = [str(s).strip() for s in (_get("priority_states", []) or []) if str(s).strip()]
CM_HANDLES_CSV           = _path("cm_handles_csv", os.path.join(ROOT_DIR, "handles", "india_28_state_chief_ministers_x_handles.csv"))
TAG_STATE_CM             = bool(_get("tag_state_cm", True))
CYCLE_DELAY_MIN_SECONDS  = int(_get("cycle_delay_min_seconds", 15))
CYCLE_DELAY_MAX_SECONDS  = int(_get("cycle_delay_max_seconds", 15))

# End-of-cycle report email (Gmail app password in email1001.json)
BREVO_CONFIG_PATH      = _path("brevo_config_path", os.path.join(CLAUDES_DIR, "Brevo", "Brevo", "quizsandeep@gmail.com", "mail_config.json"))
REPORT_RECEIVER_EMAIL  = _get("report_receiver_email", "jainsandeep729@gmail.com")
REPORT_RECEIVER_NAME   = _get("report_receiver_name",  "Sandeep Jain")
