"""Fresh wording for every campaign tweet.
HeyRoute first, then NVIDIA NIM keys, then DeepSeek, then the campaign's own sentence variants (or its original message).
Every rewrite is checked so no fact, URL or the {HANDLE} slot is lost, and the wording never repeats an earlier tweet.
"""
import os
import re
import glob
import json
import random
from typing import Optional, Tuple

from openai import OpenAI

from campaign_paths import (NVIDIA_KEYS_DIR, NVIDIA_BASE_URL, NVIDIA_MODEL, DEEPSEEK_KEY_PATH, HEYROUTE_KEY_PATH,
                            MAX_BODY_CHARS)
from x_poster import diag_log

HANDLE_TOKEN = "{HANDLE}"
HEYROUTE_TIMEOUT = 60.0
NVIDIA_TIMEOUT = 15.0
DEEPSEEK_TIMEOUT = 30.0
LLM_MAX_TOKENS = 400
MAX_HEYROUTE_ATTEMPTS = 2
MAX_NVIDIA_ATTEMPTS = 3
MAX_OPENINGS_TO_AVOID = 15


# ── Keys (same layout as the shared E:\Claudes\nvidia_keys folder) ──────────

def _load_heyroute_key() -> Optional[dict]:
    """Read heyroute.json (api_key, base_url, model); None when missing or incomplete."""
    try:
        with open(HEYROUTE_KEY_PATH, encoding="utf-8-sig") as f:
            data = json.load(f)
        api_key = (data.get("api_key") or "").strip()
        base_url = (data.get("base_url") or "").strip()
        model = (data.get("model") or "").strip()
        if not api_key or not base_url or not model:
            raise ValueError("api_key, base_url and model are required")
        return {"api_key": api_key, "base_url": base_url, "model": model}
    except Exception as e:
        diag_log(f"LLM HeyRoute key unavailable ({HEYROUTE_KEY_PATH}): {e}")
        return None


def _discover_nvidia_key_files() -> list:
    if not os.path.isdir(NVIDIA_KEYS_DIR):
        raise FileNotFoundError(f"NVIDIA keys directory not found at {NVIDIA_KEYS_DIR}")
    key_files = []
    for path in sorted(glob.glob(os.path.join(NVIDIA_KEYS_DIR, "*.json"))):
        name = os.path.basename(path)
        if name.startswith(("_", ".")) or ".example" in name.lower() or name == "expired_keys.json":
            continue
        if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(HEYROUTE_KEY_PATH)):
            continue
        key_files.append(path)
    if not key_files:
        raise FileNotFoundError(f"No NVIDIA key JSON files found in {NVIDIA_KEYS_DIR}")
    return key_files


def _load_nvidia_key(key_path: str) -> dict:
    with open(key_path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid key file (not a JSON object): {key_path}")
    api_key = (data.get("api_key") or "").strip()
    if not api_key.startswith("nvapi-"):
        raise ValueError(f"Missing or invalid api_key in {key_path}")
    return {
        "key_id": os.path.basename(key_path),
        "api_key": api_key,
        "model": (data.get("model") or NVIDIA_MODEL).strip(),
        "base_url": (data.get("base_url") or NVIDIA_BASE_URL).strip(),
    }


def is_english(text: str) -> bool:
    text = re.sub(r"[\u2010-\u2027\u20b9]", "", text)  # dashes, curly quotes, ellipsis, rupee sign
    return not re.findall(r'[^\x00-\x7F\u00C0-\u024F\u1E00-\u1EFF\s\U0001F300-\U0001FAFF]', text)


# ── Checks ──────────────────────────────────────────────────────────────────

def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


def message_urls(message: str) -> list:
    return [u.rstrip(".,;:!?)") for u in re.findall(r"https?://\S+", message)]


def _phrase_found(phrase: str, text: str) -> bool:
    """Case-insensitive match; word-boundaries so '7' does not match '2027'."""
    pattern = re.escape(phrase.strip())
    if re.match(r"\w", phrase.strip()):
        pattern = r"(?<!\w)" + pattern
    if re.search(r"\w$", phrase.strip()):
        pattern += r"(?!\w)"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _paragraphs(text: str) -> int:
    return len([p for p in text.split("\n\n") if p.strip()])


def validate_body(body: str, campaign: dict, used_templates: set) -> Optional[str]:
    """Return a rejection reason, or None when the body is usable."""
    if not body:
        return "empty"
    if not is_english(body):
        return "non-English output"
    if body.count(HANDLE_TOKEN) != 1:
        return f"{HANDLE_TOKEN} appears {body.count(HANDLE_TOKEN)} times"
    if re.search(re.escape(HANDLE_TOKEN) + r"[ \t]*(\n|$)", body):
        return f"{HANDLE_TOKEN} at end of a line"
    if re.search(r"@\w", body):
        return "contains another @mention"
    for url in message_urls(campaign["message"]):
        if url not in body:
            return f"URL {url} missing or altered"
    for group in campaign["must_keep"]:
        if not any(_phrase_found(alt, body) for alt in group.split("|") if alt.strip()):
            return f"missing fact: {group}"
    if len(body) > MAX_BODY_CHARS:
        return f"too long ({len(body)} > {MAX_BODY_CHARS})"
    if _paragraphs(body) < min(3, _paragraphs(campaign["message"])):
        return "not split into paragraphs"
    if normalize(body) in used_templates:
        return "same wording as an earlier tweet"
    return None


# ── LLM ─────────────────────────────────────────────────────────────────────

def _system_prompt(campaign: dict) -> str:
    msg_len = len(campaign["message"])
    low, high = int(msg_len * 0.8), min(int(msg_len * 1.1), MAX_BODY_CHARS)
    urls = message_urls(campaign["message"])
    keep_lines = "; ".join(" / ".join(a.strip() for a in g.split("|") if a.strip()) for g in campaign["must_keep"])
    return (
        "You rewrite a campaign tweet for X (Twitter) so that every copy reads differently. "
        "Change the sentence structure, vocabulary and opening line creatively, but keep the same meaning and tone. "
        "RULES: "
        "1. Output MUST be in English only. "
        "2. Keep EVERY fact, number, name and claim from the original. Do not invent new facts or numbers. "
        + (f"These points must stay (any listed wording is fine): {keep_lines}. " if keep_lines else "")
        + (f"3. Write these URLs exactly as given: {' '.join(urls)} " if urls else "3. Do not add URLs. ")
        + f"4. The placeholder {HANDLE_TOKEN} must appear EXACTLY ONCE, where the original asks it for help, "
        f"in the middle of a sentence (for example 'Can {HANDLE_TOKEN} guide us on ...'). Never put it at the end of a line. "
        "5. No hashtags, no @mentions, no emojis, no quotation marks around the text. "
        f"6. Length: {low} to {high} characters in total (never more than {MAX_BODY_CHARS}). "
        "Use short paragraphs with a blank line between paragraphs, like the original. "
        "7. Return ONLY the rewritten tweet, no explanations."
    )


def _clean_llm_body(text: str) -> str:
    text = (text or "").strip()
    lines = text.splitlines()
    if lines and re.match(r"(?i)^\s*(here('s| is)|sure\b|rewritten)", lines[0]):
        lines = lines[1:]
    text = "\n".join(lines)
    text = text.replace("\u201c", "").replace("\u201d", "").replace("\u2018", "'").replace("\u2019", "'")
    text = re.sub(r"[\[<(]\s*HANDLE\s*[\]>)]", HANDLE_TOKEN, text)
    text = re.sub(r"\{\s*HANDLE\s*\}", HANDLE_TOKEN, text)
    text = re.sub(r"(?<![\w/])#\w+", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip().strip('"').strip()


def _used_openings(used_templates: set) -> list:
    """First sentence of each earlier tweet, so the next one can open differently."""
    openings = []
    for t in sorted(used_templates):
        first = re.split(r"(?<=[.?!])\s", t, maxsplit=1)[0].strip()
        if first and first not in openings:
            openings.append(first)
    return openings[:MAX_OPENINGS_TO_AVOID]


def _ask_llm(client, model: str, campaign: dict, timeout: float, used_templates: set) -> str:
    user_prompt = f"Rewrite this tweet:\n\n{campaign['message']}"
    openings = _used_openings(used_templates)
    if openings:
        user_prompt += ("\n\nEarlier copies already opened like this. Use a clearly different opening line "
                        "and different phrasing throughout:\n" + "\n".join(f"- {o}" for o in openings))
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _system_prompt(campaign)},
            {"role": "user", "content": user_prompt},
        ],
        temperature=1.0,
        max_tokens=LLM_MAX_TOKENS,
        timeout=timeout,
    )
    return _clean_llm_body(response.choices[0].message.content or "")


def _fallback_body(campaign: dict, used_templates: set) -> Tuple[str, str]:
    """Random combination of the campaign's sentence variants; original message if none fit."""
    variants = campaign.get("variants") or []
    if variants:
        for _ in range(100):
            body = "\n\n".join(random.choice(group) for group in variants)
            if validate_body(body, campaign, used_templates) is None:
                return body, "variants"
        diag_log(f"campaign={campaign['id']!r} no unused valid variant combination found")
    return campaign["message"], "original"


def rewrite_message(campaign: dict, used_templates: set) -> Tuple[str, str]:
    """Returns (body with {HANDLE} placeholder, source e.g. heyroute / key17.json / deepseek / variants / original)."""
    heyroute = _load_heyroute_key()
    for attempt in range(1, (MAX_HEYROUTE_ATTEMPTS if heyroute else 0) + 1):
        try:
            client = OpenAI(api_key=heyroute["api_key"], base_url=heyroute["base_url"], timeout=HEYROUTE_TIMEOUT,
                            max_retries=0)
            body = _ask_llm(client, heyroute["model"], campaign, HEYROUTE_TIMEOUT, used_templates)
            reason = validate_body(body, campaign, used_templates)
            if reason:
                raise ValueError(f"rejected: {reason}")
            diag_log(f"LLM rewrite OK with HeyRoute model={heyroute['model']!r}")
            return body, "heyroute"
        except Exception as e:
            diag_log(f"LLM rewrite HeyRoute FAIL attempt={attempt} error={e}")
    if heyroute:
        diag_log("LLM rewrite HeyRoute failed, attempting NVIDIA keys...")

    try:
        key_files = _discover_nvidia_key_files()
    except FileNotFoundError as e:
        key_files = []
        diag_log(f"LLM NVIDIA keys unavailable: {e}")

    tried = set()
    for attempt in range(1, min(MAX_NVIDIA_ATTEMPTS, len(key_files)) + 1):
        key_path = random.choice([p for p in key_files if p not in tried])
        tried.add(key_path)
        try:
            key = _load_nvidia_key(key_path)
            client = OpenAI(api_key=key["api_key"], base_url=key["base_url"], timeout=NVIDIA_TIMEOUT, max_retries=0)
            body = _ask_llm(client, key["model"], campaign, NVIDIA_TIMEOUT, used_templates)
            reason = validate_body(body, campaign, used_templates)
            if reason:
                raise ValueError(f"rejected: {reason}")
            diag_log(f"LLM rewrite OK key={key['key_id']!r} model={key['model']!r}")
            return body, key["key_id"]
        except Exception as e:
            diag_log(f"LLM rewrite FAIL key={os.path.basename(key_path)!r} attempt={attempt} error={e}")

    diag_log("LLM rewrite NVIDIA keys failed, attempting DeepSeek fallback...")
    try:
        if not os.path.isfile(DEEPSEEK_KEY_PATH):
            raise FileNotFoundError(f"DeepSeek key file not found at {DEEPSEEK_KEY_PATH}")
        with open(DEEPSEEK_KEY_PATH, encoding="utf-8-sig") as f:
            ds_data = json.load(f)
        ds_api_key = (ds_data.get("api_key") or "").strip()
        ds_base_url = (ds_data.get("base_url") or "https://api.deepseek.com/v1").strip()
        ds_model = (ds_data.get("model") or "deepseek-chat").strip()
        if not ds_api_key:
            raise ValueError("DeepSeek API key is empty")
        client = OpenAI(api_key=ds_api_key, base_url=ds_base_url, timeout=DEEPSEEK_TIMEOUT, max_retries=0)
        body = _ask_llm(client, ds_model, campaign, DEEPSEEK_TIMEOUT, used_templates)
        reason = validate_body(body, campaign, used_templates)
        if reason:
            raise ValueError(f"rejected: {reason}")
        diag_log(f"LLM rewrite OK with DeepSeek model={ds_model!r}")
        return body, "deepseek"
    except Exception as e:
        diag_log(f"LLM rewrite DeepSeek fallback FAIL: {e}")

    diag_log("LLM rewrite all providers failed, using campaign variants")
    return _fallback_body(campaign, used_templates)
