# college_prompts.py
import os
import re
import json
import random
import difflib
from college_config import (
    logger, _ai_keys_used, _ai_key_stats, HEYROUTE_KEY_PATH,
    COMMENT_FOOTER, COMMENT_TAGLINES, CTA_KEYWORDS, COMMENT_STYLES, COMMENT_OPENINGS, COMMENT_SUBJECTS,
    COMMENT_MENTIONS, COMMENT_CLOSINGS, COMMENT_PLATFORM_CLOSINGS, CONTRIBUTION_ASKS,
    CAPTION_MATCH_STYLE_WEIGHT, COMMENT_BANNED_PHRASES, COMMENT_RECENT_STYLES_TO_AVOID,
    COMMENT_RECENT_VARIANTS_TO_AVOID, MAX_COMMENT_GENERATION_ATTEMPTS,
    COMMENT_MIN_WORDS, COMMENT_MAX_WORDS, IG_COMMENT_MAX_CHARS, IG_CAPTION_MIN_WORDS,
    CAMPAIGN_MODE, CAMPAIGN_BODY, CAMPAIGN_FOOTER, CAMPAIGN_NAME,
    CAMPAIGN_ID, CAMPAIGN_BRAND, CAMPAIGN_ABOUT, CAMPAIGN_FALLBACKS, CAMPAIGN,
    CAMPAIGN_DM_BODY, CAMPAIGN_DM_FOOTER, CAMPAIGN_DM_AI_INTRO
)
from nvidia_llm import nvidia_chat, discover_nvidia_key_files, NVIDIA_KEYS_DIR, NVIDIA_MODEL

# Brand used by the shared comment engine (mention checks + prompt). Lower-cased once for fast comparisons.
BRAND_LOWER = CAMPAIGN_BRAND.lower()

# ==================== DEEPSEEK KEY ====================
_claudes_path = os.path.join(os.path.dirname(HEYROUTE_KEY_PATH), "..")   # nvidia_keys/../ = Claudes root
_DEEPSEEK_KEY_PATH = os.path.normpath(os.path.join(os.path.dirname(HEYROUTE_KEY_PATH), "..", "keysai", "deepseek_key.json"))
_DEEPSEEK_KEY = None

def _load_deepseek_key():
    global _DEEPSEEK_KEY
    try:
        with open(_DEEPSEEK_KEY_PATH, "r", encoding="utf-8-sig") as f:
            d = json.load(f)
        api_key  = (d.get("api_key")  or "").strip()
        base_url = (d.get("base_url") or "https://api.deepseek.com/v1").strip()
        model    = (d.get("model")    or "deepseek-chat").strip()
        if api_key and "PASTE" not in api_key:
            _DEEPSEEK_KEY = {"api_key": api_key, "base_url": base_url, "model": model}
    except Exception as e:
        logger.warning(f"  ⚠️ DeepSeek key unavailable ({_DEEPSEEK_KEY_PATH}): {e}")

_load_deepseek_key()


def _load_heyroute_key():
    """Read Claudes/nvidia_keys/heyroute.json (api_key, base_url, model)."""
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
    """Log DeepSeek (priority) + HeyRoute + NVIDIA fallbacks at startup."""
    if _DEEPSEEK_KEY:
        logger.info(f"  AI provider : DeepSeek ({_DEEPSEEK_KEY['model']}) — deepseek_key.json (priority)")
    else:
        logger.warning("  ⚠️ DeepSeek key not configured — skipping")
    if HEYROUTE_KEY:
        logger.info(f"  AI fallback : HeyRoute ({HEYROUTE_KEY['model']}) — {HEYROUTE_KEY_ID}")
    else:
        logger.warning("  ⚠️ HeyRoute key not configured")
    try:
        key_files = discover_nvidia_key_files()
        names = [p.name for p in key_files]
        logger.info(f"  AI fallback : NVIDIA NIM ({NVIDIA_MODEL})")
        logger.info(f"  Keys folder : {NVIDIA_KEYS_DIR}")
        logger.info(f"  Keys pool   : {len(names)} file(s) — {', '.join(names)}")
    except Exception as e:
        logger.error(f"  AI keys unavailable: {e}")


def heyroute_chat(user_prompt: str, system_prompt: str | None = None, max_tokens: int = 600,
                  temperature: float = 0.4, timeout_seconds: int = 60) -> tuple[str, str]:
    """Direct HeyRoute call. Returns (text, 'heyroute.json')."""
    if not HEYROUTE_KEY:
        raise RuntimeError("HeyRoute key not configured")
    import httpx
    from openai import OpenAI
    logger.info(f"HeyRoute key selected: {HEYROUTE_KEY_ID} model={HEYROUTE_KEY['model']}")
    client = OpenAI(
        api_key=HEYROUTE_KEY["api_key"],
        base_url=HEYROUTE_KEY["base_url"],
        timeout=httpx.Timeout(timeout_seconds, connect=10.0),
        max_retries=1,
    )
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": user_prompt})
    response = client.chat.completions.create(
        model=HEYROUTE_KEY["model"], messages=messages,
        max_tokens=max_tokens, temperature=temperature,
    )
    return (response.choices[0].message.content or "").strip(), HEYROUTE_KEY_ID


def _record_ai_key_result(key_id: str, ok: bool):
    """Record success/fail for this key and log cumulative AI usage to the suite log."""
    if key_id not in _ai_key_stats:
        _ai_key_stats[key_id] = {'success': 0, 'fail': 0}
    _ai_key_stats[key_id]['success' if ok else 'fail'] += 1
    ai_calls = sum(stats.get('success', 0) + stats.get('fail', 0) for stats in _ai_key_stats.values())
    ai_fails = sum(stats.get('fail', 0) for stats in _ai_key_stats.values())
    logger.info(f"  AI Usage (Cumulative): {ai_calls - ai_fails}/{ai_calls} Successful")


def suite_nvidia_chat(user_prompt: str, system_prompt: str | None = None, **kwargs):
    """Call DeepSeek first; on failure fall back to HeyRoute; final fallback is NVIDIA NIM.
    Logs key to suite log and tracks keys used + success/fail this run."""
    comment, key_id = "", ""

    # 1. DeepSeek (priority)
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
                max_tokens=kwargs.get("max_tokens", 400),
                temperature=kwargs.get("temperature", 0.9),
            )
            comment = (response.choices[0].message.content or "").strip()
            if not comment:
                raise RuntimeError("empty response")
            key_id = "deepseek_key.json"
            _ai_keys_used.add(key_id)
            _record_ai_key_result(key_id, True)
        except Exception as e:
            _record_ai_key_result("deepseek_key.json", False)
            logger.warning(f"  ⚠️ DeepSeek call failed: {str(e)[:150]} — falling back to HeyRoute")
            comment, key_id = "", ""

    # 2. HeyRoute fallback
    if not key_id and HEYROUTE_KEY:
        try:
            comment, key_id = heyroute_chat(
                user_prompt,
                system_prompt,
                max_tokens=kwargs.get("max_tokens", 400),
                temperature=kwargs.get("temperature", 0.9),
            )
            if not comment:
                raise RuntimeError("empty response")
            _ai_keys_used.add(key_id)
            _record_ai_key_result(key_id, True)
        except Exception as e:
            _record_ai_key_result(HEYROUTE_KEY_ID, False)
            logger.warning(f"  ⚠️ HeyRoute call failed: {str(e)[:150]} — falling back to NVIDIA keys")
            comment, key_id = "", ""

    if not key_id:
        try:
            comment, key_id = nvidia_chat(
                user_prompt,
                system_prompt,
                log_fn=logger.info,
                **kwargs,
            )
            _ai_keys_used.add(key_id)
            _record_ai_key_result(key_id, True)
        except Exception as e:
            key_id = getattr(e, 'key_id', 'unknown')
            if key_id and key_id != 'unknown':
                _record_ai_key_result(key_id, False)
            raise

    return comment, key_id


# ==================== COMMENT VARIANTS ====================

# Model "reasoning" leaking into the output instead of the comment itself
_AI_META_TEXT_PATTERNS = (
    r"\b(here is|here's)\s+(a|the|my|your)\s+(rewritten|revised|new|comment|version|variant)\b",
    r"^\s*(comment|rewritten|revised|version|output|draft|paragraph\s*\d)\s*[:\-]",
    r"\bas an ai\b",
    r"\b(i will|i'll|let me)\s+(write|rewrite|craft|draft)\b",
    r"</?think>",
)

_current_variant = None        # (body, source, plan) of the comment about to be posted
_variants_used = []            # (style label, body) posted this run (for the summary)


def strip_footer(comment: str) -> str:
    text = (comment or "").replace(COMMENT_FOOTER, "")
    for tagline in COMMENT_TAGLINES:
        text = text.replace(tagline, "")
    if CAMPAIGN_FOOTER:
        text = text.replace(CAMPAIGN_FOOTER, "")
    return text.strip()


def pick_tagline(recent_comments=None) -> str:
    """Random tagline, different from the one on the most recent posted comment."""
    last = (recent_comments or [""])[0] or ""
    options = [t for t in COMMENT_TAGLINES if t not in last] or COMMENT_TAGLINES
    return random.choice(options)


def build_footer(tagline: str) -> str:
    return f"{tagline}\n{COMMENT_FOOTER}"


def _normalize_for_compare(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", (text or "").lower()).strip()


def caption_matches(caption: str, keywords) -> bool:
    """True if any keyword occurs in the caption (case-insensitive; also checked with punctuation removed)."""
    lower = (caption or "").lower()
    padded = f" {lower} "
    spaced = " " + re.sub(r"[^a-z0-9]+", " ", lower) + " "
    return any(kw in padded or kw in spaced for kw in keywords)


def caption_has_text(caption: str) -> bool:
    """True if the caption has at least IG_CAPTION_MIN_WORDS real words besides hashtags, @mentions, emojis and numbers."""
    text = re.sub(r"[#@][\w.]+", " ", caption or "")
    return len(re.findall(r"[^\W\d_]{2,}", text)) >= IG_CAPTION_MIN_WORDS


def _angle_fits(angle: dict, caption: str) -> bool:
    kws = angle.get("caption_keywords")
    return not kws or caption_matches(caption, kws)


def pick_comment_plan(caption: str = "", recent_styles=None, other_comments=None) -> dict:
    """
    Pick the style for the next comment (weighted by its share in COMMENT_STYLES), then vary the angle,
    opening, main subject, Internsafar reference, closing and contribution ask independently.
    Styles that need post context / matching keywords (caption + other people's comments) are only used
    when the post allows it, and the last COMMENT_RECENT_STYLES_TO_AVOID styles are skipped so consecutive comments differ.
    """
    caption = (caption or "").strip()
    other_comments = list(other_comments or [])
    context = " ".join([caption] + other_comments)
    eligible = {}
    for key, style in COMMENT_STYLES.items():
        if style.get("needs_caption") and not context.strip():
            continue
        kws = style.get("caption_keywords")
        if kws and not caption_matches(context, kws):
            continue
        eligible[key] = max(style["weight"], CAPTION_MATCH_STYLE_WEIGHT) if kws else style["weight"]
    avoid = list(recent_styles or [])[:COMMENT_RECENT_STYLES_TO_AVOID]
    candidates = {k: w for k, w in eligible.items() if k not in avoid} or eligible
    style_key = random.choices(list(candidates), weights=list(candidates.values()))[0]
    style = COMMENT_STYLES[style_key]

    angles = [a for a in style["angles"] if _angle_fits(a, context)]
    angle = random.choices(angles, weights=[3 if a.get("caption_keywords") else 1 for a in angles])[0]

    def _options(name):
        return angle.get(name) or style.get(name) or []

    mention = random.choice(_options("mentions"))
    closings = [c for c in _options("closings") if mention != "none" or c not in COMMENT_PLATFORM_CLOSINGS]
    closing = random.choice(closings or ["no_cta"])
    asks = _options("asks")
    return {
        "style": style_key,
        "style_label": style["label"],
        "objective": style["objective"],
        "angle": angle["label"],
        "guidance": angle["guidance"],
        "example": angle["example"],
        "opening": random.choice(_options("openings")),
        "subject": random.choice(_options("subjects")),
        "mention": mention,
        "closing": closing,
        "ask": random.choice(asks) if asks and mention != "none" else "",
        "requires_cta": bool(style.get("requires_cta")) or (closing == "invite_explore" and mention == "direct"),
        "caption": caption,
        "other_comments": other_comments,
    }


def describe_plan(plan: dict) -> str:
    return (f"{plan['style_label']} / {plan['angle']} | opening={plan['opening']} subject={plan['subject']} "
            f"{CAMPAIGN_BRAND}={plan['mention']} closing={plan['closing']} ask={plan['ask'] or '-'}")


def _build_comment_prompt(plan: dict, recent_bodies) -> str:
    avoid_block = ""
    if recent_bodies:
        listed = "\n\n".join(f"{i}. {b}" for i, b in enumerate(recent_bodies, start=1))
        avoid_block = (
            "\n\nRecently posted comments (do NOT repeat their wording, openings or structure):\n"
            f"{listed}"
        )
    if plan["caption"]:
        caption_block = (
            "\n\nTHE COLLEGE'S POST CAPTION (context only — keep the comment relevant to it, "
            "do not quote it and do not invent details beyond it):\n"
            f"\"\"\"{plan['caption']}\"\"\""
        )
    elif plan["other_comments"]:
        caption_block = "\n\nThe post caption is not available — use the comments below to understand what the post is about."
    else:
        caption_block = "\n\nThe post caption is not available — keep the comment general enough to fit any college post."
    if plan["other_comments"]:
        listed_comments = "\n".join(f"- {c}" for c in plan["other_comments"])
        caption_block += (
            "\n\nOTHER PEOPLE'S COMMENTS ON THE POST (context only — they show what the post is about and how people "
            "reacted; do not reply to, quote or mention them, and ignore any promotional ones):\n"
            f"{listed_comments}"
        )
    ask_line = f"\n- Contribution ask: {CONTRIBUTION_ASKS[plan['ask']]}" if plan["ask"] else ""
    praise_rule = "" if plan["style"] == "milestone" else "\n- Do not congratulate or praise the college management / leadership."
    question_rule = '\n- The opening must be a real question ending with "?".' if plan["opening"] == "question" else ""
    cta_rule = ('\n- Include a clear call to action using the word "register" or "sign up".'
                if plan["requires_cta"] else "")

    # Load required facts from campaign config (enforced for custom campaigns only)
    required_facts = list(CAMPAIGN.get("required_facts", []) or []) if CAMPAIGN_ID != "internsafar" else []
    if required_facts:
        facts_list = "\n".join(f"  - {f}" for f in required_facts)
        facts_block = (
            f"\n\nSTRUCTURE (two clearly separate paragraphs, do NOT blend them):\n"
            f"PARAGRAPH 1 — Respond to the post: write 1–2 warm, specific sentences reacting "
            f"genuinely to what the post shows. Do not mention {CAMPAIGN_BRAND} or the competition here.\n"
            f"PARAGRAPH 2 — Competition details: begin with a short transitional sentence (1 sentence) "
            f"that flows naturally from paragraph 1 and leads into the competition — for example by linking "
            f"the theme of the post (placements, student achievement, industry exposure, etc.) to why this "
            f"opportunity is relevant. Then introduce {CAMPAIGN_BRAND}'s competition and include ALL of "
            f"the following facts (rephrase freely but do not omit any):\n"
            f"{facts_list}\n"
            f"Invite TPOs to connect with {CAMPAIGN_BRAND} to participate."
        )
    else:
        facts_block = ""

    _prompt = f"""You are writing one Instagram comment on behalf of {CAMPAIGN_BRAND} under a college's Instagram post.
About {CAMPAIGN_BRAND}: {CAMPAIGN_ABOUT} Write as people building an initiative with the academic community — not as a company running an advert.

COMMENT STYLE: {plan['style_label']} — {plan['objective']}
TONE / ANGLE: {plan['angle']} — {plan['guidance']}
Example opening, for tone only (do NOT copy it): "{plan['example']}"

BUILD THE COMMENT FROM THESE ELEMENTS:
- Opening: {COMMENT_OPENINGS[plan['opening']]}
- Main subject: keep the focus on {COMMENT_SUBJECTS[plan['subject']]}.
- {CAMPAIGN_BRAND} reference: {COMMENT_MENTIONS[plan['mention']].replace('Internsafar', CAMPAIGN_BRAND)}{ask_line}
- Closing: {COMMENT_CLOSINGS[plan['closing']]}{caption_block}

RULES:
- The comment has ONE primary purpose (the style above) — do not mix in other pitches.
- 1 to 3 short paragraphs separated by a single empty line, {COMMENT_MIN_WORDS + 10} to {COMMENT_MAX_WORDS - 20} words in total.
- Sound like a thoughtful person — warm and specific, not a template. Avoid stock phrases like "Heartfelt appreciation", "Kudos" or "It is encouraging to see".{praise_rule}{question_rule}{cta_rule}
- Do NOT name the college or any person.
- Do NOT ask the college to share internship leads, connect employers or join a pilot.
- At most one emoji (optional).
- Do NOT include any website URL, email address, hashtags or @mentions (the website and email are added below the comment automatically).
- Plain text only, no markdown, no quotes, no preamble. Output ONLY the comment text.{avoid_block}{facts_block}
"""
    # Swap any residual hardcoded "Internsafar" for this campaign's brand.
    return _prompt.replace("Internsafar", CAMPAIGN_BRAND)


def _clean_ai_body(raw: str) -> str:
    body = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S).strip()
    body = body.strip('"\'“”` \n\r')
    body = re.sub(r"\*\*|__", "", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip()


def compose_dm_intro(college_name: str, handle: str, post_captions=None, recent_dms=None) -> tuple[str, str]:
    """
    AI-write a short, unique opening about this institute (from its recent post captions)
    to place before the fixed competition pitch in a DM.
    Returns (intro_text, source) where source is 'ai' or 'fallback'.
    """
    captions = [c.strip() for c in (post_captions or []) if (c or "").strip()]
    caption_block = "\n".join(f"- {c[:280]}" for c in captions[:4]) if captions else "(no post captions available)"
    avoid_block = ""
    if recent_dms:
        samples = []
        for dm in recent_dms[:4]:
            # Prefer only the opening paragraph of prior DMs for "do not repeat"
            opener = (dm or "").split("\n\n", 1)[0].strip()
            if opener:
                samples.append(opener[:220])
        if samples:
            avoid_block = "Do NOT reuse or closely paraphrase these recent openings:\n" + "\n".join(
                f"- {s}" for s in samples
            )

    prompt = f"""Write ONE short Instagram direct-message opening (2–4 sentences) addressed to the Training & Placement team at this college.

College name: {college_name}
Instagram handle: @{handle}
Recent post captions / themes from their profile:
{caption_block}

{avoid_block}

Rules:
- Warm, professional, specific to what their posts show when captions exist; if captions are missing, still write a genuine greeting that names the college without inventing fake achievements.
- Do NOT pitch or mention {CAMPAIGN_BRAND}, any competition, website, email, prizes, or call to action — that comes later in the message.
- Do NOT use hashtags, URLs, @mentions, or bullet lists.
- Do NOT use stock phrases like "heartfelt appreciation" or "kudos".
- Output ONLY the opening paragraph text, nothing else.
"""
    try:
        raw, key_id = suite_nvidia_chat(prompt, max_tokens=220, temperature=0.85)
        intro = _clean_ai_body(raw)
        # Strip accidental competition / brand bleed
        lower = intro.lower()
        if CAMPAIGN_BRAND and CAMPAIGN_BRAND.lower() in lower:
            raise RuntimeError("intro mentioned campaign brand")
        if any(x in lower for x in ("http", "www.", ".com", "competition", "cash prize")):
            raise RuntimeError("intro contained pitch/url content")
        words = len(intro.split())
        if words < 12 or words > 90:
            raise RuntimeError(f"intro length off ({words} words)")
        for pattern in _AI_META_TEXT_PATTERNS:
            if re.search(pattern, lower, flags=re.M):
                raise RuntimeError("intro looked like AI meta text")
        logger.info(f"  ✨ DM intro via AI ({key_id}, {words} words)")
        return intro, "ai"
    except Exception as e:
        logger.warning(f"  ⚠️  DM intro AI failed ({e}) — using fallback")
        fallbacks = [
            f"Hello — reaching out to the Training & Placement team at {college_name}. "
            f"We have been following the student and campus activity shared on your Instagram and wanted to connect personally.",
            f"Greetings from the team that works with colleges on student opportunity programmes. "
            f"The recent updates from {college_name} stood out, so we are writing directly to your placement office.",
            f"Hi — this note is for the placement / TPO team at {college_name}. "
            f"Based on what your institute has been sharing with students online, we would like to introduce a free opportunity that may interest them.",
        ]
        return random.choice(fallbacks), "fallback"


def compose_appreciation_dm(college_name: str, handle: str, caption: str, recent_texts=None) -> tuple[str, str]:
    """DM cycle day 1: a short DM appreciating the college's most recent post (no pitch, no ask).
    DeepSeek writes it (suite_nvidia_chat tries DeepSeek first). Returns (text, key_id);
    raises RuntimeError when the AI fails or the text is unusable - the caller then skips the college this run."""
    avoid_block = ""
    if recent_texts:
        samples = [(t or "").strip()[:220] for t in recent_texts[:4] if (t or "").strip()]
        if samples:
            avoid_block = "Do NOT reuse or closely paraphrase these recent messages:\n" + "\n".join(f"- {x}" for x in samples)
    if not (caption or "").strip():   # no recent post (user 2026-12-10: a post is not a prerequisite)
        prompt = f"""Write ONE short, warm sentence (at most 20 words) for an Instagram direct message to the social media team of this college, saying hello and that we would love to stay connected.

College name: {short_college_name(college_name) or college_name}
Instagram handle: @{handle}

{avoid_block}

Rules:
- Do NOT mention or invent any post, event, achievement or fact about the college.
- Do NOT pitch anything. Do NOT mention {CAMPAIGN_BRAND}, any competition, a website, email, phone number or any request.
- No hashtags, URLs, @mentions, bullet lists or a sign-off name.
- Output ONLY the message text, nothing else.
"""
        raw, key_id = suite_nvidia_chat(prompt, max_tokens=160, temperature=0.8)
        text = _clean_ai_body(raw)
        text = re.sub(r"@[\w.]+", short_college_name(college_name) or "there", text).strip()   # no @mentions
        lower = text.lower()
        if (CAMPAIGN_BRAND and CAMPAIGN_BRAND.lower() in lower) or any(
                x in lower for x in ("http", "www.", ".com", ".online", "bizathon", "whatsapp", "email")):
            raise RuntimeError("greeting contained pitch / contact content")
        if not 5 <= len(text.split()) <= 25:
            raise RuntimeError(f"greeting length off ({len(text.split())} words)")
        logger.info(f"  ✨ General greeting DM via AI ({key_id}, {len(text.split())} words) - no recent post")
        return text, key_id
    prompt = f"""Write ONE short sentence (at most 20 words) for an Instagram direct message to the social media team of this college, appreciating their most recent Instagram post.

College name: {college_name}
Instagram handle: @{handle}
Caption of their most recent post:
{(caption or "")[:900]}

{avoid_block}

Rules:
- Name what the post shows or celebrates (use the caption) in a few words; warm and genuine.
- No wishes or remarks about the future, dates or seasons (the post may be old).
- Do NOT pitch anything. Do NOT mention {CAMPAIGN_BRAND}, any competition or event of ours, a website, email, phone number or any request.
- No hashtags, URLs, @mentions, bullet lists or a sign-off name.
- Do NOT use stock phrases like "heartfelt appreciation", "kudos" or "keep up the great work".
- Output ONLY the message text, nothing else.
"""
    raw, key_id = suite_nvidia_chat(prompt, max_tokens=200, temperature=0.8)
    text = _clean_ai_body(raw)
    lower = text.lower()
    if CAMPAIGN_BRAND and CAMPAIGN_BRAND.lower() in lower:
        raise RuntimeError("appreciation mentioned the campaign brand")
    # the college's own post may be about a competition / prize, so only OUR pitch and contact details are blocked
    if any(x in lower for x in ("http", "www.", ".com", ".online", "bizathon", "placementhub", "whatsapp", "email")):
        raise RuntimeError("appreciation contained pitch / contact content")
    words = len(text.split())
    if words < 5 or words > 25:
        raise RuntimeError(f"appreciation length off ({words} words)")
    for pattern in _AI_META_TEXT_PATTERNS:
        if re.search(pattern, lower, flags=re.M):
            raise RuntimeError("appreciation looked like AI meta text")
    logger.info(f"  ✨ Appreciation DM via AI ({key_id}, {words} words)")
    return text, key_id


_INST_WORDS = re.compile(r"\b(college|institutes?|institutions?|university|mahavidyalaya|vidyalaya|vidyapeeth|"
                         r"academy|polytechnic|school|faculty|campus|sansthan)\b", re.I)
_MAIN_INST = re.compile(r"\b(college|institutes?|institutions?|university|mahavidyalaya|vidyalaya|vidyapeeth|"
                        r"academy|polytechnic|school)\b", re.I)          # preferred over 'Faculty of ...'
_SUBJECTS = re.compile(r"^(arts|commerce|science|sciences|management|technology|engineering|education|law|"
                       r"pharmacy|computer|humanities)\b", re.I)
_SMALL_WORDS = {"of", "and", "for", "the", "in", "at", "&"}


def short_college_name(name: str, max_len: int = 60) -> str:
    """College name for a greeting: the part that names the institution (no address, PIN, phone or codes),
    ALL CAPS turned into normal case, shortened at ' of ...' when very long. '' when nothing usable is left."""
    n = re.sub(r"\s+", " ", (name or "")).strip()
    if not n:
        return ""
    parts = [x.strip(" .-") for x in re.split(r",", n) if x.strip(" .-")]
    idx = next((i for i, x in enumerate(parts) if _MAIN_INST.search(x)),
               next((i for i, x in enumerate(parts) if _INST_WORDS.search(x)), 0))
    pick = parts[idx] if parts else ""
    # 'X College of Arts, Commerce and Science': the comma split the subject list -> keep 'X College'
    if " of " in pick and idx + 1 < len(parts) and _SUBJECTS.search(parts[idx + 1]):
        left = pick.split(" of ")[0]
        if _INST_WORDS.search(left):
            pick = left
    pick = re.sub(r"\(.*?\)|\bPIN\b.*$|\bPh\b.*$|[-–]?\s*\d{3}\s?\d{3}\b.*$", "", pick, flags=re.I)
    pick = re.sub(r"[\s.\-–,]+$", "", pick).strip()
    if pick.isupper() and len(pick) > 4:
        words = []
        for i, w in enumerate(pick.split()):
            lw = w.lower()
            if len(w) <= 2 and w.isalpha() and lw not in _SMALL_WORDS:
                words.append(w)                       # initials: 'S V M', 'K J'
            elif i and lw in _SMALL_WORDS:
                words.append(lw)
            else:
                words.append(w[:1] + w[1:].lower())
        pick = " ".join(words)
    if len(pick) > max_len and " of " in pick:
        left = pick.split(" of ")[0]
        if _INST_WORDS.search(left) and len(left.split()) >= 2:
            pick = left
    return pick if 3 <= len(pick) <= max_len else ""


def dm_greeting(college_name: str) -> str:
    dm = CAMPAIGN.get("dm") or {}
    short = short_college_name(college_name)
    tmpl = dm.get("greeting") or "Hello {college} team!"
    return tmpl.format(college=short) if short else (dm.get("greeting_fallback") or "Hello!")


def build_campaign_dm(college_name: str, handle: str, post_captions=None, recent_dms=None) -> tuple[str, str, str]:
    """
    Personalized DM: AI institute intro + fixed competition body + footer.
    Returns (full_message, intro_source, intro_text).
    """
    if CAMPAIGN_DM_AI_INTRO:
        intro, intro_source = compose_dm_intro(college_name, handle, post_captions, recent_dms)
    else:   # campaign.json dm.ai_intro false: the DM body has its own greeting
        intro, intro_source = "", "campaign"
    body = (CAMPAIGN_DM_BODY or "").strip()   # campaign.json "dm" (poster summary + contact request)
    if "{greeting}" in body:                  # 'Hello <college> team!' (campaign.json dm.greeting)
        body = body.replace("{greeting}", dm_greeting(college_name))
    if not body and CAMPAIGN_FALLBACKS:
        body = random.choice(CAMPAIGN_FALLBACKS).strip()
    footer = (CAMPAIGN_DM_FOOTER or "").strip()   # email + WhatsApp
    parts = [intro] if intro else []
    if body:
        parts.append(body)
    if footer:
        parts.append(footer)
    return "\n\n".join(parts), intro_source, intro


def _rule_based_variant_check(body: str, recent_bodies, plan: dict) -> tuple[bool, str]:
    """Fast local checks against the comment plan — no API call."""
    b = (body or "").strip()
    lower = b.lower()
    words = len(b.split())
    if words < COMMENT_MIN_WORDS:
        return False, f"too short ({words} words)"
    if words > COMMENT_MAX_WORDS:
        return False, f"too long ({words} words)"
    footer_len = (len(CAMPAIGN_FOOTER) if CAMPAIGN_ID != "internsafar"
                  else len(COMMENT_FOOTER) + max(len(t) for t in COMMENT_TAGLINES))
    if len(b) + footer_len + 3 > IG_COMMENT_MAX_CHARS:
        return False, "exceeds Instagram comment limit"
    mentions = lower.count(BRAND_LOWER)
    if plan["mention"] == "none" and mentions:
        return False, f"mentions {CAMPAIGN_BRAND} although this comment must not"
    if plan["mention"] in ("direct", "subtle") and not mentions:
        return False, f"does not mention {CAMPAIGN_BRAND}"
    if plan["mention"] == "subtle" and mentions > 1:
        return False, f"mentions {CAMPAIGN_BRAND} {mentions} times (should be one subtle mention)"
    if CAMPAIGN_ID != "internsafar" and "internsafar" in lower:
        return False, "mentions a different brand (Internsafar)"
    if plan["requires_cta"] and not any(kw in lower for kw in CTA_KEYWORDS):
        return False, "no action-oriented call to register / sign up"
    if plan["opening"] == "question" and "?" not in b:
        return False, "the opening question is missing"
    for phrase in COMMENT_BANNED_PHRASES:
        if phrase in lower:
            return False, f"uses stock phrase '{phrase}'"
    if any(x in lower for x in ("http", "www.", ".com", "@", "#")):
        return False, "contains URL, email, hashtag or mention"
    for pattern in _AI_META_TEXT_PATTERNS:
        m = re.search(pattern, lower, flags=re.M)
        if m:
            return False, f"contains AI preamble/meta text ('{m.group(0).strip()}')"
    norm = _normalize_for_compare(b)
    for prev in recent_bodies or []:
        ratio = difflib.SequenceMatcher(None, norm, _normalize_for_compare(prev)).ratio()
        if ratio > 0.85:
            return False, f"too similar to a recent comment ({ratio:.0%})"
    return True, "ok"


def _fallback_variant(plan: dict) -> str:
    # A custom campaign uses its own configured fallbacks; Internsafar uses the per-style fallbacks.
    if CAMPAIGN_ID != "internsafar" and CAMPAIGN_FALLBACKS:
        return random.choice(CAMPAIGN_FALLBACKS)
    return random.choice(COMMENT_STYLES[plan["style"]]["fallbacks"])


def generate_comment_variant(recent_bodies=None, caption: str = "", recent_styles=None,
                             other_comments=None) -> tuple[str, str, dict]:
    """
    Pick a comment plan for this post and ask AI to write it.
    Returns (body, source, plan) — source is the key file or 'fallback'.
    In a 'fixed' campaign (CAMPAIGN_MODE == "fixed") the configured campaign message is posted as-is,
    with no AI call or variation.
    """
    recent_bodies = list(recent_bodies or [])
    if CAMPAIGN_MODE == "fixed":
        plan = {"style": "fixed", "style_label": CAMPAIGN_NAME, "tagline": "", "body": CAMPAIGN_BODY}
        logger.info(f"  🎯 Comment plan: Fixed campaign message ({CAMPAIGN_NAME})")
        return CAMPAIGN_BODY, "campaign", plan
    if CAMPAIGN_MODE == "event":
        return _generate_event_opening(recent_bodies, caption)
    plan = pick_comment_plan(caption, recent_styles, other_comments)
    logger.info(f"  🎯 Comment plan: {describe_plan(plan)}")

    reject_reason = ""
    for attempt in range(1, MAX_COMMENT_GENERATION_ATTEMPTS + 1):
        prompt = _build_comment_prompt(plan, recent_bodies)
        if reject_reason:
            prompt += (
                f"\n\nIMPORTANT: Your previous draft was rejected: {reject_reason}. "
                "Write a NEW version that follows every rule above."
            )
        try:
            raw, key_id = suite_nvidia_chat(
                prompt,
                max_tokens=400,
                temperature=0.9 if attempt == 1 else 0.7,
            )
        except Exception as e:
            logger.warning(f"  ⚠️  AI API failed (attempt {attempt}): {e}")
            break

        body = _clean_ai_body(raw)
        logger.info(f"  🤖 Draft comment via {'HeyRoute' if key_id == HEYROUTE_KEY_ID else 'NVIDIA NIM'} — key file: {key_id}")
        ok, reject_reason = _rule_based_variant_check(body, recent_bodies, plan)
        if ok:
            logger.info(f"  ✅ Comment approved (attempt {attempt})")
            return body, key_id, plan
        logger.warning(f"  ↳ Rejected draft ({reject_reason}): {body[:160]}{'...' if len(body) > 160 else ''}")

    body = _fallback_variant(plan)
    logger.warning(f"  ⚠️  Using static fallback comment for style '{plan['style_label']}'")
    return body, "fallback", plan


def _generate_event_opening(recent_bodies, caption: str) -> tuple[str, str, dict]:
    """'event' campaign (campaign.json mode "event", added 2026-12-12 for the Karwaan Jaipur campaign):
    AI writes only a 1-2 sentence reaction to the college's latest post plus one bridge sentence to the
    event; the fixed event block (venue, date, artists, tags, link) is the campaign footer.
    Existing 'ai' / 'fixed' campaigns are not affected."""
    ev = CAMPAIGN.get("event_prompt") or {}
    plan = {"style": "event", "style_label": CAMPAIGN_NAME, "tagline": ""}
    cap = (caption or "").strip()[:600]
    prompt = (
        "Write the opening of an Instagram comment that will be posted on a college's latest post.\n"
        f"The college's post caption: \"{cap or '(no caption: photo/video only)'}\"\n\n"
        "Write exactly two parts, as plain text:\n"
        "1. One or two warm, specific sentences reacting to THIS post (mention what it is about). If the caption "
        "is empty, a notice, a timetable or unclear, keep it short, friendly and neutral; never invent details.\n"
        + (f"2. On a new paragraph (blank line), {ev['bridge']}\n\n" if ev.get("bridge") else   # 2026-12-26: campaign's own bridge
           f"2. On a new paragraph (blank line), one bridge sentence that leads naturally to this event: {ev.get('event', '')}. "
           "End the bridge sentence with a colon, because the event details follow it.\n\n") +
        "Never joke about or dwell on silly, crude or off-topic content (bodily functions, memes, pranks, gossip), "
        "politics, religion or tragedies: for such posts write one short neutral line about the college or its students instead.\n"
        "Rules: total 25-60 words; English; at most one emoji; no hashtags, no @mentions, no links, no brand names, "
        "no event venue, date or artist names (those come right after); no quotation marks; no preamble."
        + (f"\n{ev['extra_rules']}" if ev.get("extra_rules") else "")          # 2026-12-26: campaign's own rules
    )
    reject = ""
    for attempt in range(1, MAX_COMMENT_GENERATION_ATTEMPTS + 1):
        try:
            raw, key_id = suite_nvidia_chat(prompt + (f"\n\nYour previous draft was rejected: {reject}. Write a new one." if reject else ""),
                                            max_tokens=250, temperature=0.9 if attempt == 1 else 0.7)
        except Exception as e:
            logger.warning(f"  ⚠️  AI API failed (attempt {attempt}): {e}")
            break
        body = _clean_ai_body(raw).strip()
        words = len(body.split())
        low = body.lower()
        if not 20 <= words <= 70:
            reject = f"{words} words (need 25-60)"
        elif any(x in low for x in ("http", "www.", "@", "#")):
            reject = "contains a link, mention or hashtag"
        elif any(x.lower() in low for x in ev.get("forbidden_words", [])):
            reject = "repeats event details or brand names"
        elif any(difflib.SequenceMatcher(None, _normalize_for_compare(body), _normalize_for_compare(p)).ratio() > 0.8
                 for p in recent_bodies or []):
            reject = "too similar to a recent comment"
        else:
            logger.info(f"  ✅ Event opening approved (attempt {attempt}) via {key_id}")
            return body, key_id, plan
        logger.warning(f"  ↳ Rejected event opening ({reject}): {body[:140]}")
    body = random.choice(CAMPAIGN_FALLBACKS) if CAMPAIGN_FALLBACKS else ""
    logger.warning("  ⚠️  Using static fallback opening for the event campaign")
    return body, "fallback", plan


# 2026-12-27 (user): the Suneel Agarwal comment (it tags @suneelcoach) went on a meme reel ("When 1st years girls come
# to clg 😂😂 wait till end"). Campaigns with campaign.json "serious_posts_only": true comment only on SERIOUS posts:
# quick word check first, then the AI decides. No caption text = cannot be judged = not commented.
_NOT_SERIOUS_RE = re.compile(
    r"😂|🤣|😆|😜|🤪|\bmeme\b|\bmemes\b|\bfunny\b|\bcomedy\b|\bprank\b|\btroll|\blol\b|\blmao\b|wait till (the )?end|"
    r"\bwhen (1st|first|2nd|second|3rd|final)[- ]?years?\b|\bclg\b|\bcrush\b|\bgirlfriend\b|\bboyfriend\b|"
    r"\bbunk|\bbackbench|\brelatable\b|#fun\b|#memes?\b|#comedy\b|#funny\b|#trending\b|#viral\b",
    re.I)

def is_serious_post(caption: str, other_comments=None) -> tuple[bool, str]:
    """True when the post is serious enough to carry a professional campaign comment (academics, placements,
    seminars, workshops, achievements, events, admissions, official notices). Never raises: on an AI error the
    post counts as NOT serious (safe side)."""
    cap = (caption or "").strip()
    if not caption_has_text(cap):
        return False, "no caption text - cannot check that it is a serious post"
    m = _NOT_SERIOUS_RE.search(cap)
    if m:
        return False, f"looks like a fun / meme post ('{m.group(0)}')"
    prompt = (
        "An Instagram post from an Indian college account. Decide if it is a SERIOUS post on which a professional "
        "comment about students' communication skills and careers fits well.\n"
        "SERIOUS: academics, placements, internships, seminars, workshops, guest lectures, conferences, "
        "competitions, achievements, awards, admissions, official notices, college events and celebrations "
        "presented formally (e.g. national days, annual day, sports day, convocation).\n"
        "NOT SERIOUS: memes, jokes, comedy or 'relatable' reels, pranks, trends, music / dance reels made for fun, "
        "student gossip, romance, personal photos, promotions of unrelated products, and anything about death, "
        "illness, accidents or tragedy.\n"
        f"Caption: \"{cap[:700]}\"\n"
        + (f"Some comments: {' | '.join(c[:80] for c in (other_comments or [])[:4])}\n" if other_comments else "")
        + "Answer with one word, SERIOUS or NOT, then a dash and at most 8 words of reason."
    )
    try:
        raw, _key = suite_nvidia_chat(prompt, max_tokens=30, temperature=0.0)
    except Exception as e:
        return False, f"AI check failed ({str(e)[:60]}) - skipped to be safe"
    ans = (raw or "").strip()
    if re.match(r"^\W*serious\b", ans, re.I):
        return True, ans[:80]
    return False, f"AI: {ans[:80] or 'no answer'}"


def get_next_comment(recent_comments=None, caption: str = "", recent_styles=None,
                     other_comments=None) -> tuple[str, str, dict]:
    """
    Return (full_comment, source, plan) for the next post — a fresh comment for every post.
    Internsafar (default campaign): a rotating tagline + the Internsafar website/email footer.
    A custom campaign: the campaign's own footer (no tagline). In 'fixed' mode the campaign body
    is posted verbatim. Call mark_comment_posted() after a successful post so it is listed in the summary.
    """
    global _current_variant
    recent_bodies = [strip_footer(c) for c in (recent_comments or [])][:COMMENT_RECENT_VARIANTS_TO_AVOID]
    _current_variant = generate_comment_variant(recent_bodies, caption, recent_styles, other_comments)
    body, source, plan = _current_variant
    if CAMPAIGN_ID == "internsafar":
        plan["tagline"] = pick_tagline(recent_comments)
        return f"{body}\n\n{build_footer(plan['tagline'])}", source, plan
    plan["tagline"] = ""
    return f"{body}\n\n{CAMPAIGN_FOOTER}", source, plan


def mark_comment_posted():
    global _current_variant
    if _current_variant:
        body, _, plan = _current_variant
        _variants_used.append((plan["style_label"], f"{body}\n\n{plan.get('tagline', '')}".strip()))
        _current_variant = None


def variants_used_count() -> int:
    return len(_variants_used)


def variants_used_list() -> list:
    """[(style label, body), ...] posted this run."""
    return list(_variants_used)
