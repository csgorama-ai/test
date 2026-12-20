# excis_prompts.py
# DeepSeek for comment generation + DeepSeek vision (deepseek-flash) for image OCR.
import os
import re
import json
import base64
import random

from excis_config import (
    logger, _ai_keys_used, _ai_key_stats, HEYROUTE_KEY_PATH, DEEPSEEK_KEY_PATH,
    BRAND_NAME, BRAND_ABOUT, COMMENT_FALLBACKS, COMMENT_MIN_WORDS, COMMENT_MAX_WORDS,
    IG_COMMENT_MAX_CHARS, IG_CAPTION_MIN_WORDS, IG_TARGET_HANDLE, COMMENT_RECENT_VARIANTS_TO_AVOID,
)

_DEEPSEEK_KEY = None
# Vision OCR uses deepseek-flash (same API key); override via vision_model in deepseek_key.json
_DEEPSEEK_VISION_MODEL = "deepseek-flash"


def _load_deepseek_key():
    global _DEEPSEEK_KEY, _DEEPSEEK_VISION_MODEL
    try:
        with open(DEEPSEEK_KEY_PATH, "r", encoding="utf-8-sig") as f:
            d = json.load(f)
        api_key = (d.get("api_key") or "").strip()
        base_url = (d.get("base_url") or "https://api.deepseek.com/v1").strip()
        model = (d.get("model") or "deepseek-chat").strip()
        vision_model = (d.get("vision_model") or _DEEPSEEK_VISION_MODEL).strip()
        if api_key and "PASTE" not in api_key:
            _DEEPSEEK_KEY = {"api_key": api_key, "base_url": base_url, "model": model}
            _DEEPSEEK_VISION_MODEL = vision_model
    except Exception as e:
        logger.warning(f"  ⚠️ DeepSeek key unavailable ({DEEPSEEK_KEY_PATH}): {e}")


_load_deepseek_key()


def _load_heyroute_key():
    try:
        with open(HEYROUTE_KEY_PATH, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        api_key = (data.get("api_key") or "").strip()
        base_url = (data.get("base_url") or "").strip()
        model = (data.get("model") or "").strip()
        if not api_key or not base_url or not model:
            return None
        return {"api_key": api_key, "base_url": base_url, "model": model}
    except Exception as e:
        logger.warning(f"  ⚠️ HeyRoute key unavailable ({HEYROUTE_KEY_PATH}): {e}")
        return None


HEYROUTE_KEY = _load_heyroute_key()
HEYROUTE_KEY_ID = os.path.basename(HEYROUTE_KEY_PATH)


def log_ai_provider_config():
    if _DEEPSEEK_KEY:
        logger.info(f"  AI provider : DeepSeek ({_DEEPSEEK_KEY['model']}) — deepseek_key.json (priority)")
        logger.info(f"  Vision OCR  : DeepSeek ({_DEEPSEEK_VISION_MODEL}) — image text extraction")
    else:
        logger.warning("  ⚠️ DeepSeek key not configured — skipping")
    if HEYROUTE_KEY:
        logger.info(f"  AI fallback : HeyRoute ({HEYROUTE_KEY['model']}) — {HEYROUTE_KEY_ID}")
    try:
        from nvidia_llm import discover_nvidia_key_files, NVIDIA_KEYS_DIR, NVIDIA_MODEL
        key_files = discover_nvidia_key_files()
        names = [p.name for p in key_files]
        logger.info(f"  AI fallback : NVIDIA NIM ({NVIDIA_MODEL})")
        logger.info(f"  Keys folder : {NVIDIA_KEYS_DIR}")
        logger.info(f"  Keys pool   : {len(names)} file(s) — {', '.join(names)}")
    except Exception as e:
        logger.warning(f"  AI NVIDIA keys unavailable: {e}")


def _record_ai_key_result(key_id: str, ok: bool):
    if key_id not in _ai_key_stats:
        _ai_key_stats[key_id] = {"success": 0, "fail": 0}
    _ai_key_stats[key_id]["success" if ok else "fail"] += 1
    ai_calls = sum(s.get("success", 0) + s.get("fail", 0) for s in _ai_key_stats.values())
    ai_fails = sum(s.get("fail", 0) for s in _ai_key_stats.values())
    logger.info(f"  AI Usage (Cumulative): {ai_calls - ai_fails}/{ai_calls} Successful")


def caption_has_text(caption: str) -> bool:
    """True if caption has enough real words (hashtags / @mentions / emojis not counted)."""
    if not (caption or "").strip():
        return False
    words = []
    for token in re.findall(r"\S+", caption):
        t = token.strip()
        if t.startswith("#") or t.startswith("@"):
            continue
        letters = re.sub(r"[^\w]", "", t, flags=re.UNICODE)
        if len(letters) >= 2:
            words.append(letters)
    return len(words) >= IG_CAPTION_MIN_WORDS


def caption_matches(text: str, keywords) -> bool:
    lower = f" {(text or '').lower()} "
    return any(k in lower for k in keywords)


def extract_text_from_image_bytes(image_bytes: bytes, mime: str = "image/jpeg") -> str:
    """
    Use DeepSeek vision (deepseek-flash) to OCR / extract visible text from a post image.
    Returns extracted text, or '' on failure.
    """
    if not image_bytes or not _DEEPSEEK_KEY:
        return ""
    try:
        import httpx
        from openai import OpenAI

        b64 = base64.b64encode(image_bytes).decode("ascii")
        data_url = f"data:{mime};base64,{b64}"
        prompt = (
            "Extract ALL visible text from this Instagram post image. "
            "Copy the wording exactly as shown (headlines, body text, labels, captions on the graphic). "
            "Do not describe the image. Do not invent text that is not visible. "
            "If there is no readable text, reply with exactly: NO_TEXT"
        )
        logger.info(f"  🔎 DeepSeek vision OCR via {_DEEPSEEK_VISION_MODEL} ({len(image_bytes)} bytes)...")
        client = OpenAI(
            api_key=_DEEPSEEK_KEY["api_key"],
            base_url=_DEEPSEEK_KEY["base_url"],
            timeout=httpx.Timeout(90, connect=15.0),
            max_retries=1,
        )
        response = client.chat.completions.create(
            model=_DEEPSEEK_VISION_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }],
            max_tokens=800,
            temperature=0.1,
        )
        text = (response.choices[0].message.content or "").strip()
        _ai_keys_used.add("deepseek_key.json(vision)")
        if not text or text.upper().replace(" ", "") in ("NO_TEXT", "NOTEXT"):
            _record_ai_key_result("deepseek_key.json(vision)", True)
            logger.info("  🔎 DeepSeek vision: no readable text in image")
            return ""
        _record_ai_key_result("deepseek_key.json(vision)", True)
        logger.info(f"  🔎 DeepSeek vision OCR: {text[:160]}{'...' if len(text) > 160 else ''}")
        return text
    except Exception as e:
        _record_ai_key_result("deepseek_key.json(vision)", False)
        logger.warning(f"  ⚠️ DeepSeek vision OCR failed: {str(e)[:180]}")
        return ""


def suite_chat(user_prompt: str, system_prompt: str | None = None, **kwargs) -> tuple[str, str]:
    """DeepSeek first → HeyRoute → NVIDIA NIM. Returns (text, key_id)."""
    comment, key_id = "", ""

    if _DEEPSEEK_KEY:
        try:
            import httpx
            from openai import OpenAI
            logger.info(f"DeepSeek key selected: deepseek_key.json model={_DEEPSEEK_KEY['model']}")
            client = OpenAI(
                api_key=_DEEPSEEK_KEY["api_key"],
                base_url=_DEEPSEEK_KEY["base_url"],
                timeout=httpx.Timeout(60, connect=10.0),
                max_retries=1,
            )
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": user_prompt})
            response = client.chat.completions.create(
                model=_DEEPSEEK_KEY["model"],
                messages=messages,
                max_tokens=kwargs.get("max_tokens", 300),
                temperature=kwargs.get("temperature", 0.85),
            )
            comment = (response.choices[0].message.content or "").strip()
            if not comment:
                raise RuntimeError("empty response")
            key_id = "deepseek_key.json"
            _ai_keys_used.add(key_id)
            _record_ai_key_result(key_id, True)
        except Exception as e:
            _record_ai_key_result("deepseek_key.json", False)
            logger.warning(f"  ⚠️ DeepSeek call failed: {str(e)[:150]} — falling back")
            comment, key_id = "", ""

    if not key_id and HEYROUTE_KEY:
        try:
            import httpx
            from openai import OpenAI
            client = OpenAI(
                api_key=HEYROUTE_KEY["api_key"],
                base_url=HEYROUTE_KEY["base_url"],
                timeout=httpx.Timeout(60, connect=10.0),
                max_retries=1,
            )
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": user_prompt})
            response = client.chat.completions.create(
                model=HEYROUTE_KEY["model"], messages=messages,
                max_tokens=kwargs.get("max_tokens", 300),
                temperature=kwargs.get("temperature", 0.85),
            )
            comment = (response.choices[0].message.content or "").strip()
            if not comment:
                raise RuntimeError("empty response")
            key_id = HEYROUTE_KEY_ID
            _ai_keys_used.add(key_id)
            _record_ai_key_result(key_id, True)
        except Exception as e:
            _record_ai_key_result(HEYROUTE_KEY_ID, False)
            logger.warning(f"  ⚠️ HeyRoute call failed: {str(e)[:150]} — falling back to NVIDIA")
            comment, key_id = "", ""

    if not key_id:
        from nvidia_llm import nvidia_chat
        comment, key_id = nvidia_chat(
            user_prompt, system_prompt, log_fn=logger.info, **kwargs,
        )
        _ai_keys_used.add(key_id)
        _record_ai_key_result(key_id, True)

    return comment, key_id


_AI_META_TEXT_PATTERNS = (
    r"\b(here is|here's)\s+(a|the|my|your)\s+(rewritten|revised|new|comment|version|variant)\b",
    r"^\s*(comment|rewritten|revised|version|output|draft)\s*[:\-]",
    r"\bas an ai\b",
)


def _clean_comment(text: str) -> str:
    text = (text or "").strip().strip('"\'""` \n\r')
    text = re.sub(r"^```(?:\w+)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    lines = [ln for ln in text.splitlines() if not re.search(_AI_META_TEXT_PATTERNS[0], ln, re.I)]
    text = "\n".join(lines).strip() if lines else text
    for pat in _AI_META_TEXT_PATTERNS:
        text = re.sub(pat, "", text, flags=re.I | re.M).strip()
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > IG_COMMENT_MAX_CHARS:
        text = text[:IG_COMMENT_MAX_CHARS].rsplit(" ", 1)[0].strip()
    return text


def _word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text or ""))


def generate_comment(post_context: str, recent_comments: list | None = None,
                     other_comments: list | None = None) -> tuple[str, str]:
    """
    Write one contextual Instagram comment for an Excis post.
    Returns (comment_text, source_key_id). Falls back to a canned line if AI fails.
    """
    recent_comments = recent_comments or []
    other_comments = other_comments or []

    context_block = ""
    if (post_context or "").strip():
        context_block = f'\n\nPost content (caption and/or text read from the image):\n"""{post_context.strip()[:800]}"""'
    if other_comments:
        joined = " | ".join(c[:120] for c in other_comments[:4])
        context_block += f"\n\nOther people's comments on this post (for tone only, do not copy):\n{joined}"

    avoid_block = ""
    if recent_comments:
        listed = "\n".join(f"- {c[:180]}" for c in recent_comments[:COMMENT_RECENT_VARIANTS_TO_AVOID])
        avoid_block = f"\n\nDo NOT repeat or closely paraphrase these recent comments:\n{listed}"

    system = (
        f"You write short, professional Instagram comments engaging with {BRAND_NAME} posts. "
        f"{BRAND_ABOUT} Sound like a thoughtful professional, not a bot or a sales pitch."
    )
    prompt = (
        f"Write ONE Instagram comment ({COMMENT_MIN_WORDS}-{COMMENT_MAX_WORDS} words) that responds "
        f"specifically to this {BRAND_NAME} / @{IG_TARGET_HANDLE} post.\n"
        "Rules:\n"
        "- Be specific to the post content above (compliance topic, tip, update, or announcement).\n"
        "- Warm, professional tone. No hashtags, no @mentions, no URLs, no sales pitch.\n"
        "- Plain text only. Output ONLY the comment, nothing else."
        + context_block
        + avoid_block
    )

    try:
        raw, key_id = suite_chat(prompt, system, max_tokens=280, temperature=0.85)
        cleaned = _clean_comment(raw)
        wc = _word_count(cleaned)
        if cleaned and COMMENT_MIN_WORDS <= wc <= COMMENT_MAX_WORDS + 20:
            logger.info(f"  🤖 AI comment via {key_id} ({wc} words): {cleaned[:100]}...")
            return cleaned, key_id
        if cleaned and wc >= 8:
            logger.info(f"  🤖 AI comment via {key_id} (accepted, {wc} words): {cleaned[:100]}...")
            return cleaned, key_id
        logger.warning(f"  ⚠️ AI comment rejected (words={wc}) — using fallback")
    except Exception as e:
        logger.warning(f"  ⚠️ Comment generation failed: {e} — using fallback")

    fallback = random.choice(COMMENT_FALLBACKS)
    return fallback, "fallback"
