# Zhiring_prompts.py
import os
import re
import json
import time
import zipfile

from Zhiring_config import (
    logger, DEEPSEEK_KEY_PATH, HEYROUTE_KEY_PATH, AI_SECOND_OPINION, CV_PATH, CANDIDATE_PREFS, BLOCKED_EMAIL_DOMAINS,
    OWN_EMAILS, LANGUAGE_HINT_WORDS, LOCATION_RESTRICTION_HINTS, SENDER_NAME
)


def _load_deepseek_key():
    """Read E:\\Claudes\\keysai\\deepseek_key.json (api_key, base_url, model)."""
    try:
        with open(DEEPSEEK_KEY_PATH, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        api_key = (data.get("api_key") or "").strip()
        if not api_key or "PASTE_YOUR_DEEPSEEK_KEY" in api_key:
            return None
        return {
            "api_key": api_key,
            "base_url": (data.get("base_url") or "https://api.deepseek.com/v1").strip(),
            "model": (data.get("model") or "deepseek-chat").strip(),
        }
    except Exception as e:
        logger.warning(f"  ⚠️ DeepSeek key unavailable ({DEEPSEEK_KEY_PATH}): {e}")
        return None


DEEPSEEK_KEY = _load_deepseek_key()


def _load_heyroute_key():
    """Read E:\\Claudes\\nvidia_keys\\heyroute.json (api_key, base_url, model)."""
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

# The shared nvidia_llm looks for the DeepSeek key under Claudes\scripts\keysai\
# (which does not exist); expose it via env vars so its fallback works here.
if DEEPSEEK_KEY and not os.environ.get("DEEPSEEK_API_KEY"):
    os.environ["DEEPSEEK_API_KEY"] = DEEPSEEK_KEY["api_key"]
    os.environ["DEEPSEEK_BASE_URL"] = DEEPSEEK_KEY["base_url"]
    os.environ["DEEPSEEK_MODEL"] = DEEPSEEK_KEY["model"]

from nvidia_llm import nvidia_chat, discover_nvidia_key_files, NVIDIA_MODEL


def log_ai_provider_config():
    """Log DeepSeek first, then the NVIDIA fallback (filenames only, never the secret)."""
    if DEEPSEEK_KEY:
        logger.info(f"  AI provider : DeepSeek ({DEEPSEEK_KEY['model']}) — {os.path.basename(DEEPSEEK_KEY_PATH)} (priority)")
    else:
        logger.warning("  ⚠️ DeepSeek key not configured — NVIDIA only")
    try:
        names = [p.name for p in discover_nvidia_key_files()]
        logger.info(f"  AI fallback : NVIDIA NIM ({NVIDIA_MODEL}) — {len(names)} key file(s)")
    except Exception as e:
        logger.error(f"  NVIDIA keys unavailable: {e}")
    logger.info(f"  AI second opinion : {'ON (DeepSeek re-checks every verdict)' if AI_SECOND_OPINION else 'OFF'}")


def deepseek_chat(user_prompt: str, system_prompt: str | None = None, max_tokens: int = 600,
                  temperature: float = 0.4, timeout_seconds: int = 60) -> tuple[str, str]:
    """Direct DeepSeek call. Returns (text, 'deepseek_key.json')."""
    if not DEEPSEEK_KEY:
        raise RuntimeError("DeepSeek key not configured")
    import httpx
    from openai import OpenAI
    logger.info(f"DeepSeek key selected: deepseek_key.json model={DEEPSEEK_KEY['model']}")
    client = OpenAI(
        api_key=DEEPSEEK_KEY["api_key"],
        base_url=DEEPSEEK_KEY["base_url"],
        timeout=httpx.Timeout(timeout_seconds, connect=10.0),
        max_retries=1,
    )
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": user_prompt})
    response = client.chat.completions.create(
        model=DEEPSEEK_KEY["model"], messages=messages,
        max_tokens=max_tokens, temperature=temperature,
    )
    return (response.choices[0].message.content or "").strip(), "deepseek_key.json"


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


_PROVIDER_ORDER = {
    "heyroute": ["heyroute", "deepseek", "nvidia"],
    "nvidia": ["nvidia", "deepseek"],
    "deepseek": ["deepseek", "nvidia"],
}
_PROVIDER_LABELS = {"heyroute": "HeyRoute", "nvidia": "NVIDIA", "deepseek": "DeepSeek"}

# Per-provider call outcomes for this run (shown in the summary report).
AI_CALL_STATS = {p: {"ok": 0, "failed": 0, "seconds": 0.0, "last_error": ""} for p in _PROVIDER_LABELS}


def _provider_of(key_id: str) -> str:
    """Provider that actually answered (nvidia_chat can fall back to DeepSeek internally)."""
    if key_id == HEYROUTE_KEY_ID:
        return "heyroute"
    if key_id == "deepseek_key.json":
        return "deepseek"
    return "nvidia"


def provider_sequence(prefer: str = "deepseek") -> list[str]:
    """DeepSeek first, NVIDIA if that call fails. HeyRoute is not called."""
    order = _PROVIDER_ORDER.get(prefer, _PROVIDER_ORDER["deepseek"])
    return [p for p in order if p != "heyroute"] or ["deepseek", "nvidia"]


def ai_chat(user_prompt: str, system_prompt: str | None = None, prefer: str = "deepseek",
            max_tokens: int = 600, temperature: float = 0.4) -> tuple[str, str]:
    """Call DeepSeek first; on failure fall back to NVIDIA.
    Returns (text, key_id). Raises if both fail."""
    order = provider_sequence(prefer)
    last_err = None
    for provider in order:
        started = time.monotonic()
        try:
            if provider == "heyroute":
                text, key_id = heyroute_chat(user_prompt, system_prompt, max_tokens=max_tokens, temperature=temperature)
            elif provider == "deepseek":
                text, key_id = deepseek_chat(user_prompt, system_prompt, max_tokens=max_tokens, temperature=temperature)
            else:
                text, key_id = nvidia_chat(user_prompt, system_prompt, max_tokens=max_tokens, temperature=temperature,
                                           log_fn=logger.info, max_attempts=3, timeout_seconds=40)
            stats = AI_CALL_STATS[_provider_of(key_id)]
            stats["ok"] += 1
            stats["seconds"] += time.monotonic() - started
            return text, key_id
        except Exception as e:
            last_err = e
            stats = AI_CALL_STATS[provider]
            stats["failed"] += 1
            stats["last_error"] = str(e)[:150]
            logger.warning(f"  ⚠️ {provider} call failed: {str(e)[:150]}")
    raise RuntimeError(f"All AI providers failed: {last_err}")


def ai_call_summary_lines() -> list[str]:
    """Summary-report lines: how many AI calls each provider answered successfully this run."""
    lines = ["  AI calls this run          :"]
    for p, label in _PROVIDER_LABELS.items():
        if p == "heyroute":
            label = f"{label} ({HEYROUTE_KEY_ID})"
            if not HEYROUTE_KEY:
                lines.append(f"    ➖ {label:<24}: not configured")
                continue
        s = AI_CALL_STATS[p]
        total = s["ok"] + s["failed"]
        if not total:
            lines.append(f"    ➖ {label:<24}: not used")
            continue
        icon = "✅" if not s["failed"] else ("❌" if not s["ok"] else "⚠️")
        avg = f", avg {s['seconds'] / s['ok']:.1f}s" if s["ok"] else ""
        lines.append(f"    {icon} {label:<24}: {s['ok']}/{total} successful{avg}")
        if s["failed"]:
            lines.append(f"       last error: {s['last_error']}")
    return lines


def log_ai_call_summary():
    for line in ai_call_summary_lines():
        logger.info(line)


# ==================== CV ====================
_CV_TEXT_CACHE = None


def load_cv_text(max_chars: int = 6000) -> str:
    """Plain text of the .docx CV (stdlib zip/xml — no python-docx dependency)."""
    global _CV_TEXT_CACHE
    if _CV_TEXT_CACHE is not None:
        return _CV_TEXT_CACHE
    text = ""
    try:
        with zipfile.ZipFile(CV_PATH) as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="replace")
        xml = re.sub(r"</w:p>", "\n", xml)
        xml = re.sub(r"<w:tab/>", " ", xml)
        text = re.sub(r"<[^>]+>", "", xml)
        text = (text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                    .replace("&quot;", '"').replace("&apos;", "'"))
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
    except Exception as e:
        logger.error(f"  ❌ Could not read CV text from {CV_PATH}: {e}")
    _CV_TEXT_CACHE = text[:max_chars]
    return _CV_TEXT_CACHE


# ==================== EMAIL EXTRACTION ====================
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_GLUED_TLD_RE = re.compile(r"^(com|net|org|edu|gov)[a-z]+$")
_LONG_TLDS = {"company", "community", "computer", "network", "education", "organic"}
_COMMON_TLDS = {"com", "net", "org", "edu", "gov", "biz", "info", "in", "io", "co", "ai", "uk", "us", "ae", "sa"}


def _fix_glued_tld(raw: str) -> str:
    """Email run into the next word ('jack@acme.comPlease', 'jack@acme.complease',
    'jack@acme.com.Please') -> 'jack@acme.com'."""
    labels = raw.split("@", 1)[-1].split(".")
    if len(labels) >= 3 and re.fullmatch(r"[A-Z][a-z]{2,}", labels[-1]) and labels[-2].lower() in _COMMON_TLDS:
        return raw.rsplit(".", 1)[0]
    head, _, tld = raw.rpartition(".")
    m = re.match(r"[a-z]{2,}(?=[A-Z])", tld)
    if m:
        return f"{head}.{m.group(0)}"
    m = _GLUED_TLD_RE.match(tld.lower())
    if m and tld.lower() not in _LONG_TLDS:
        return f"{head}.{m.group(1)}"
    return raw


def extract_emails(text: str) -> list[str]:
    """Emails in the post text, de-obfuscating '[at]' / '(dot)' styles. Excludes own/blocked addresses."""
    t = text or ""
    t = re.sub(r"\s*[\[\(\{]\s*at\s*[\]\)\}]\s*", "@", t, flags=re.I)
    t = re.sub(r"\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*", ".", t, flags=re.I)
    found = []
    for raw in _EMAIL_RE.findall(t):
        email = _fix_glued_tld(raw.strip(".-_")).lower()
        domain = email.split("@", 1)[-1]
        if email in OWN_EMAILS:
            continue
        if any(domain == d or domain.endswith("." + d) for d in BLOCKED_EMAIL_DOMAINS):
            continue
        if re.search(r"\.(png|jpe?g|gif|webp|svg)$", email):
            continue
        if email not in found:
            found.append(email)
    return found


# ==================== POST AUTHOR ====================
_ACTIVITY_LINE_RE = re.compile(r"\b(reposted|likes?|liked|loves|celebrates|supports|finds|commented on)\b.*\bthis\b", re.I)


def extract_poster_name(post_text: str) -> str:
    """Post author's name from the header LinkedIn puts above the post text
    ('Feed post\\n\\nTamer Omar, MBA, PMP\\n\\n • Following ...' -> 'Tamer Omar'); '' if not found."""
    lines = [ln.strip() for ln in (post_text or "").splitlines() if ln.strip()]
    if not lines or lines[0].lower() != "feed post":
        return ""
    for line in lines[1:4]:
        if _ACTIVITY_LINE_RE.search(line):
            continue
        if line.startswith("•"):
            break
        if "/" in line:
            continue
        name = re.split(r"[,|(]", line)[0]
        name = re.sub(r"[^\w\s.'\-]", "", name).strip()
        if 2 <= len(name) <= 60:
            return name
    return ""


# ==================== REQUIREMENT HINTS ====================
def find_requirement_hints(post_text: str) -> dict:
    """Keyword hits for non-English language and location/citizenship/work-permit restrictions."""
    low = (post_text or "").lower()

    def _hits(words):
        out = []
        for w in words:
            pattern = r"(?<![a-z])" + re.escape(w) + r"(?![a-z])"
            m = re.search(pattern, low)
            if m:
                s, e = max(0, m.start() - 60), min(len(low), m.end() + 60)
                out.append(f"'{w}' … {low[s:e].strip()} …".replace("\n", " "))
        return out

    return {
        "language": _hits(LANGUAGE_HINT_WORDS),
        "location": _hits(LOCATION_RESTRICTION_HINTS),
    }


# ==================== JSON PARSING ====================
def _parse_json_reply(raw: str) -> dict | None:
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I | re.M)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        try:
            return json.loads(re.sub(r",\s*([}\]])", r"\1", m.group(0)))
        except Exception:
            return None


def _as_bool(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("true", "yes", "1", "y")


# ==================== RELEVANCE CHECK ====================
_JUDGE_SYSTEM = (
    "You are a meticulous recruitment screener. You read a LinkedIn post and a candidate profile "
    "and return ONLY a strict JSON object — no prose, no markdown."
)


def _build_judge_prompt(post_text: str, emails: list[str], hints: dict) -> str:
    prefs = CANDIDATE_PREFS
    relevant = "\n".join(f"  - {r}" for r in prefs.get("relevant_roles", []))
    not_relevant = "\n".join(f"  - {r}" for r in prefs.get("not_relevant_roles", []))
    lang_hints = "\n".join(f"  - {h}" for h in hints.get("language", [])) or "  (none)"
    loc_hints = "\n".join(f"  - {h}" for h in hints.get("location", [])) or "  (none)"
    return f"""CANDIDATE
- Current location: {prefs.get('current_location', 'Pune, India')}
- Citizenship: {prefs.get('citizenship', 'Indian')}
- Work authorization: {prefs.get('work_authorization', 'India only')}
- Languages: {', '.join(prefs.get('languages', ['English']))}
- Relevant role families:
{relevant}
- NOT relevant:
{not_relevant}

CANDIDATE CV (summary):
{load_cv_text(3500)}

LINKEDIN POST:
\"\"\"{post_text[:4000]}\"\"\"

EMAILS FOUND IN POST: {', '.join(emails)}

KEYWORD HINTS (may be false alarms — decide from the post wording):
Language hints:
{lang_hints}
Location / citizenship / work-permit hints:
{loc_hints}

TASK — answer each question strictly from the post text:
1. is_hiring_post: Is this post advertising a real job opening (not a gig/task marketplace, not a course, not self-promotion)?
2. job_title, company, location: as stated in the post ("" if unknown).
3. non_english_language_required: true ONLY if the post makes a language other than English MANDATORY
   (e.g. "Arabic speaker required", "must be fluent in German", "native French"). "a plus", "preferred",
   "nice to have", "advantage" => false.
4. location_or_permit_restricted: true if the candidate MUST already be located/resident in a specific country,
   OR must be a citizen/national/permanent resident of it, OR must already hold a work permit / visa / work
   authorization / right to work for it, OR needs a security clearance, OR "no visa sponsorship"
   — UNLESS that country is India (candidate is in India, Indian citizen). Roles explicitly open to
   candidates anywhere / globally remote => false. "Remote (US only)", "UAE residents only",
   "must have valid UAE visa", "EU work permit required" => true.
   The job merely being located in another country (e.g. "Location: Dubai, UAE") is NOT a restriction:
   set true ONLY when the post explicitly states one of the requirements above; if it is silent, set false.
5. is_relevant: true only if the role matches the candidate's relevant role families and seniority
   (senior program/project/delivery/product/operations/GCC/IT leadership) and does NOT fall in the
   not-relevant list.
6. apply_email: the single email from EMAILS FOUND that candidates should send CVs to.

WHEN IN DOUBT, LEAN TOWARDS APPLYING — applying costs nothing, missing a good job does.
If the post is ambiguous or a clear decision cannot be made on any question, choose the answer that
allows the application: is_hiring_post=true, non_english_language_required=false,
location_or_permit_restricted=false, is_relevant=true (for borderline / adjacent roles or unclear seniority).
Reject only on clear, explicit evidence in the post.

Return exactly this JSON:
{{"is_hiring_post": true/false, "job_title": "", "company": "", "location": "",
 "non_english_language_required": true/false, "language_detail": "",
 "location_or_permit_restricted": true/false, "location_detail": "",
 "is_relevant": true/false, "relevance_reason": "", "apply_email": ""}}"""


def _normalize_verdict(data: dict, emails: list[str]) -> dict:
    v = {
        "is_hiring_post": _as_bool(data.get("is_hiring_post")),
        "job_title": str(data.get("job_title") or "").strip(),
        "company": str(data.get("company") or "").strip(),
        "location": str(data.get("location") or "").strip(),
        "non_english_language_required": _as_bool(data.get("non_english_language_required")),
        "language_detail": str(data.get("language_detail") or "").strip(),
        "location_or_permit_restricted": _as_bool(data.get("location_or_permit_restricted")),
        "location_detail": str(data.get("location_detail") or "").strip(),
        "is_relevant": _as_bool(data.get("is_relevant")),
        "relevance_reason": str(data.get("relevance_reason") or "").strip(),
        "apply_email": str(data.get("apply_email") or "").strip().lower(),
    }
    if v["apply_email"] not in emails:
        # Accept the AI's address only as the clean form of an extracted one with a word glued on.
        ai_email = v["apply_email"]
        glued = ai_email and _EMAIL_RE.fullmatch(ai_email) and any(
            e.startswith(ai_email) and re.fullmatch(r"[a-z]{3,}", e[len(ai_email):]) for e in emails)
        v["apply_email"] = ai_email if glued else (emails[0] if emails else "")
    return v


def verdict_passes(v: dict) -> tuple[bool, str]:
    """Final go/no-go and the reason (used for logging and the DB)."""
    if not v.get("is_hiring_post"):
        return False, "not_hiring"
    if v.get("non_english_language_required"):
        return False, "language_required"
    if v.get("location_or_permit_restricted"):
        return False, "location_or_permit_restricted"
    if not v.get("is_relevant"):
        return False, "not_relevant"
    return True, "relevant"


def _judge_once(post_text, emails, hints, prefer):
    raw, key_id = ai_chat(_build_judge_prompt(post_text, emails, hints), _JUDGE_SYSTEM,
                          prefer=prefer, max_tokens=500, temperature=0.1)
    data = _parse_json_reply(raw)
    if data is None:
        raise ValueError(f"unparseable AI verdict: {raw[:200]}")
    return _normalize_verdict(data, emails), key_id


def judge_hiring_post(post_text: str, emails: list[str]) -> dict | None:
    """DeepSeek gives the verdict (NVIDIA fallback). With ai_second_opinion on, DeepSeek also re-checks a
    verdict that did not come from DeepSeek: a relevant verdict needs DeepSeek's confirmation; a rejection
    is overturned if DeepSeek passes it.
    Returns the verdict dict (with 'decision' and 'decision_reason'), or None if AI is unavailable."""
    hints = find_requirement_hints(post_text)
    if hints["language"]:
        logger.info(f"  🔤 Language hints: {hints['language'][:3]}")
    if hints["location"]:
        logger.info(f"  🌍 Location/permit hints: {hints['location'][:3]}")

    first_prefer = "deepseek"
    try:
        first, key_id = _judge_once(post_text, emails, hints, prefer=first_prefer)
    except Exception as e:
        logger.warning(f"  ⚠️ First AI verdict failed: {e}")
        return None
    ok, reason = verdict_passes(first)
    label = "Verdict #1" if AI_SECOND_OPINION else "Verdict"
    logger.info(f"  🧠 {label} ({key_id}): {reason} | {first['job_title']} @ {first['company']} "
                f"({first['location']}) | lang={first['language_detail'] or '-'} | loc={first['location_detail'] or '-'}")

    final = first
    if AI_SECOND_OPINION and key_id != "deepseek_key.json" and DEEPSEEK_KEY:
        try:
            second, key_id2 = _judge_once(post_text, emails, hints, prefer="deepseek")
        except Exception as e:
            second, key_id2 = None, ""
            logger.warning(f"  ⚠️ DeepSeek second opinion failed ({e})")
        if ok and key_id2 != "deepseek_key.json":
            # A relevant verdict is applied only when DeepSeek confirms it; retry next cycle.
            logger.warning("  ⚠️ DeepSeek could not confirm the relevant verdict — not applying this cycle")
            return None
        if second is not None:
            ok2, reason2 = verdict_passes(second)
            logger.info(f"  🧠 Verdict #2 ({key_id2}): {reason2} | {second['relevance_reason'][:150]}")
            if ok and not ok2:
                logger.info("  ⚖️ DeepSeek does not confirm the relevant verdict — not applying")
                final, ok, reason = second, ok2, reason2
            elif not ok and ok2:
                logger.info("  ⚖️ Models disagree — in doubt, going ahead with the application")
                final, ok, reason = second, ok2, reason2
        else:
            logger.warning("  ⚠️ Keeping first verdict")

    final["decision"] = ok
    final["decision_reason"] = reason
    return final


# ==================== EMAIL COMPOSITION ====================
_COMPOSE_SYSTEM = (
    "You write concise, specific, professional job-application emails. "
    "You return ONLY a strict JSON object with keys 'subject' and 'body' — no markdown, no prose."
)

_PLACEHOLDER_RE = re.compile(r"\[[^\]]{2,40}\]|\{[^}]{2,40}\}|<[^>]{2,40}>|your name|hiring manager's name|company name", re.I)


def _build_compose_prompt(post_text: str, verdict: dict, poster_name: str = "") -> str:
    return f"""Write a job-application email from {SENDER_NAME} replying to the LinkedIn hiring post below.
The CV is attached to the email.

JOB (from post): title="{verdict.get('job_title', '')}", company="{verdict.get('company', '')}", location="{verdict.get('location', '')}"
POST AUTHOR (the LinkedIn profile that published the post): "{poster_name or 'unknown'}"

LINKEDIN POST:
\"\"\"{post_text[:4000]}\"\"\"

CANDIDATE CV:
{load_cv_text(5000)}

RULES
- Subject: specific to this role (job title, and company if known), under 110 characters.
  If the post asks for a specific subject line / job code / reference, use it exactly.
- Greeting — address the person who will receive the email, in this order of preference:
  1) If the post body (not the author header at the top) names the person to send the CV to or to contact
     (e.g. "send your CV to Priya at ...", "contact Rahul Mehta"), use that person's first name: "Dear Priya,".
  2) Otherwise, if the POST AUTHOR is a person (not a company, page or group), use the author's first name: "Dear Tamer,".
  3) Otherwise "Dear Hiring Team,".
- Body: 120-200 words, plain text, 3 short paragraphs:
  1) the exact role being applied for and where it was seen (LinkedIn post),
  2) 2-3 concrete, truthful CV achievements that match the post's requirements (numbers where the CV has them),
  3) availability for a conversation and a note that the CV is attached.
- Do not state current location, notice period, salary, or CTC. Those facts are appended automatically after the body.
- If the post asks for other specific details (years of experience, visa status, and so on), include those
  that the CV supports; never invent facts not in the CV.
- No placeholders, no brackets, no emojis, no bullet symbols, no links.
- Do NOT add a sign-off or signature (no "Best regards", no name) — it is appended automatically.

Return exactly: {{"subject": "...", "body": "..."}}"""


def _validate_email_draft(subject: str, body: str) -> tuple[bool, str]:
    if not subject or len(subject) > 150:
        return False, "bad subject length"
    if len(body) < 300 or len(body) > 2500:
        return False, f"bad body length ({len(body)})"
    if _PLACEHOLDER_RE.search(subject) or _PLACEHOLDER_RE.search(body):
        return False, "placeholder text found"
    return True, "ok"


def candidate_details_block() -> str:
    """Fixed facts appended to every application email (wording comes from candidate_preferences)."""
    prefs = CANDIDATE_PREFS
    rows = (
        ("Current Location", prefs.get("current_location")),
        ("Notice Period", prefs.get("notice_period")),
        ("Salary Expectations", prefs.get("salary_expectations")),
    )
    lines = [f"{label}: {str(value).strip()}" for label, value in rows if str(value or "").strip()]
    return "\n".join(lines)


def _strip_signoff(body: str) -> str:
    """Remove any trailing sign-off the model added anyway (signature is appended separately)."""
    lines = body.rstrip().splitlines()
    signoff = re.compile(r"^\s*(best|kind|warm)?\s*(regards|wishes|sincerely|thanks|thank you)[,.!]?\s*$", re.I)
    for i in range(len(lines) - 1, max(-1, len(lines) - 5), -1):
        if signoff.match(lines[i]):
            return "\n".join(lines[:i]).rstrip()
    while lines and SENDER_NAME.lower() in lines[-1].lower() and len(lines[-1]) < 40:
        lines.pop()
    return "\n".join(lines).rstrip()


def compose_application_email(post_text: str, verdict: dict, poster_name: str = "") -> tuple[str, str] | None:
    """DeepSeek drafts the email; NVIDIA is used if that call fails or the draft is rejected.
    Returns (subject, body) or None.
    The greeting uses a recipient named in the post, else the post author (poster_name), else 'Hiring Team'."""
    prompt = _build_compose_prompt(post_text, verdict, poster_name)
    for prefer in ("deepseek", "nvidia"):
        try:
            raw, key_id = ai_chat(prompt, _COMPOSE_SYSTEM, prefer=prefer, max_tokens=800, temperature=0.5)
        except Exception as e:
            logger.warning(f"  ⚠️ Email composition failed ({prefer}): {e}")
            continue
        data = _parse_json_reply(raw) or {}
        subject = re.sub(r"\s+", " ", str(data.get("subject") or "")).strip().strip('"')
        body = _strip_signoff(str(data.get("body") or "").replace("\\n", "\n").strip())
        ok, why = _validate_email_draft(subject, body)
        if ok:
            details = candidate_details_block()
            if details:
                body = f"{body.rstrip()}\n\n{details}"
            logger.info(f"  ✍️ Email drafted by {key_id}")
            return subject, body
        logger.warning(f"  ⚠️ Draft from {key_id} rejected: {why}")
    return None
