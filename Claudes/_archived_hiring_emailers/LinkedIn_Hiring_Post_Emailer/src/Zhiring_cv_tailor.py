# Zhiring_cv_tailor.py
"""Per-post CV variants: rewrite tagline + professional summary (DeepSeek),
weave post keywords, save a labeled copy, attach under the same label."""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

from Zhiring_config import logger, CV_PATH, CV_ATTACHMENT_NAME, SCRIPT_DIR, SETTINGS, SENDER_NAME
from Zhiring_prompts import ai_chat, load_cv_text, _parse_json_reply

# Paragraph markers in Profile Sandeep Sep26.docx (see temp/_cv_paras.txt dump)
_SUMMARY_HEADING = "PROFESSIONAL SUMMARY"
_NAME_MARKERS = ("SANDEEP JAIN",)
_CONTACT_HINTS = ("+91", "@", "linkedin.com", "📞", "✉️")
_TITLE_PREFIX_RE = re.compile(
    r"^(?:application\s+for|we(?:'|’)re\s+hiring:?|were\s+hiring:?|hiring:?|role:?|position:?)\s+",
    re.I,
)
_EMPTY_ATTR = {"", "n/a", "na", "unknown", "tbd", "none", "null", "-"}
_SKIP_COMPANY_TOKENS = _EMPTY_ATTR | {"inc", "ltd", "llc", "the", "www", "co", "com", "corp", "pvt", "private", "limited"}
# Placeholder / pipeline labels — not real job titles for the attachment filename.
_UNDECIDED_TITLES = _EMPTY_ATTR | {
    "cold outreach", "cold email", "cold mail", "outreach", "recruiter list",
    "email collection", "hiring post", "linkedin post", "inbox", "brevo",
}

TAILOR_CV_PER_POST = bool(SETTINGS.get("tailor_cv_per_post", True))
GENERATED_CV_DIR = (SETTINGS.get("generated_cv_dir") or os.path.join(SCRIPT_DIR, "generated_cvs")).strip()

_TAILOR_SYSTEM = (
    "You rewrite CV header lines for ATS keyword filtering. "
    "Stay truthful to the candidate's real experience. "
    "Return ONLY valid JSON with keys tagline, summary, keywords_used."
)


def _sanitize_filename(text: str, max_len: int = 120) -> str:
    """Keep a clean label; never cut mid-word."""
    text = (text or "").strip()
    text = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    if not text:
        return "Sandeep Jain CV"
    if len(text) <= max_len:
        return text
    cut = text[:max_len].rsplit(" ", 1)[0].rstrip(" .")
    return cut or text[:max_len].rstrip(" .")


def _clean_job_title(title: str) -> str:
    title = re.sub(r"\s+", " ", (title or "").strip())
    title = _TITLE_PREFIX_RE.sub("", title).strip(" -–—|:•")
    return title


def _company_first_word(company: str) -> str:
    """Exactly the first word of the company name, or '' if the post has no company."""
    company = re.sub(r"\s+", " ", (company or "").strip())
    if not company or company.lower() in _EMPTY_ATTR:
        return ""
    company = re.sub(r"^https?://", "", company, flags=re.I)
    company = company.split("/")[0].strip()
    first = re.split(r"[\s,]+", company, 1)[0].strip()
    if "." in first and " " not in first:
        # peopletech.com / www.tcs.com → first domain label only
        parts = [p for p in first.split(".") if p and p.lower() != "www"]
        first = parts[0] if parts else first
    first = first.strip(".,;:!?()[]{}\"'")
    if not first or first.lower() in _SKIP_COMPANY_TOKENS:
        return ""
    return first


def _filename_attribute(verdict: dict | None) -> str:
    """
    Optional trailing label only:
    - location when present (e.g. Saudi Arabia, UAE) — keep multi-word place names
    - else company first word only when a company exists (e.g. TCS)
    - if neither location nor company → omit (no invented company)
    """
    verdict = verdict or {}
    location = re.sub(r"\s+", " ", (verdict.get("location") or "").strip())
    if location:
        loc = re.split(r"[(\[|/]", location, 1)[0].strip(" -–—|:•")
        if "," in loc:
            loc = loc.split(",", 1)[0].strip()
        loc = re.sub(r"\s+\d{4,}\b.*$", "", loc).strip(" -–—|:•")
        if loc.lower() not in _EMPTY_ATTR:
            return loc

    return _company_first_word((verdict.get("company") or "").strip())


def cv_file_stem(verdict: dict | None = None) -> str:
    """
    Label style: 'Sandeep Jain Program Manager UAE' / '... TCS' / title-only if no attr.
    Always starts with the candidate name; never a sentence subject line.
    If the job title cannot be decided (missing or placeholder like 'cold outreach'),
    the stem is just 'Sandeep Jain' (plus location/company first word when present).
    """
    name = (SENDER_NAME or "Sandeep Jain").strip() or "Sandeep Jain"
    title = _clean_job_title((verdict or {}).get("job_title") or "")
    if title.casefold() in _UNDECIDED_TITLES:
        title = ""
    attr = _filename_attribute(verdict)
    parts = [name]
    if title:
        parts.append(title)
    if attr:
        parts.append(attr)
    return _sanitize_filename(" ".join(parts))


def unique_cv_save_path(stem: str, when: datetime | None = None) -> str:
    """
    Saved filename: 'Sandeep Jain {title} {attribute}.docx'.
    Duplicate stems get _2, _3, ... before the extension.
    """
    del when  # kept for call-site compatibility; date is not part of the label
    stem = _sanitize_filename(stem) or "Sandeep Jain CV"
    os.makedirs(GENERATED_CV_DIR, exist_ok=True)
    base = stem
    path = os.path.join(GENERATED_CV_DIR, f"{base}.docx")
    if not os.path.exists(path):
        return path
    n = 2
    while True:
        path = os.path.join(GENERATED_CV_DIR, f"{base}_{n}.docx")
        if not os.path.exists(path):
            return path
        n += 1


def _set_paragraph_text(paragraph, text: str) -> None:
    """Replace paragraph text while keeping the first run's formatting when possible."""
    text = (text or "").strip()
    if paragraph.runs:
        paragraph.runs[0].text = text
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(text)


def _find_tagline_and_summary(paragraphs):
    """Return (tagline_para, summary_para) or (None, None)."""
    tagline = None
    summary = None
    after_summary_heading = False
    for p in paragraphs:
        t = (p.text or "").strip()
        if not t:
            continue
        if t.upper() == _SUMMARY_HEADING:
            after_summary_heading = True
            continue
        if after_summary_heading and summary is None and len(t) > 40:
            summary = p
            after_summary_heading = False
            continue
        if tagline is None:
            upper = t.upper()
            if any(upper.startswith(m) for m in _NAME_MARKERS):
                continue
            if any(h in t for h in _CONTACT_HINTS):
                continue
            if "|" in t or "•" in t or len(t) < 160:
                tagline = p
    return tagline, summary


def _draft_tailored_lines(post_text: str, verdict: dict | None, current_tagline: str, current_summary: str):
    """Ask AI for a new tagline + summary that weave post keywords. Returns dict or None."""
    verdict = verdict or {}
    job_title = (verdict.get("job_title") or "").strip()
    company = (verdict.get("company") or "").strip()
    location = (verdict.get("location") or "").strip()
    cv_excerpt = load_cv_text(4500)
    prompt = f"""Rewrite only the CV tagline and professional summary for this hiring post.

JOB TITLE: {job_title or '(unknown)'}
COMPANY: {company or '(unknown)'}
LOCATION: {location or '(unknown)'}

HIRING POST:
{(post_text or '')[:3500]}

CURRENT TAGLINE:
{current_tagline}

CURRENT PROFESSIONAL SUMMARY:
{current_summary}

CANDIDATE CV (truth source — do not invent employers or degrees):
{cv_excerpt}

RULES:
- tagline: one line, ~8–16 words, pipe-separated role/domain phrases that match the post (e.g. "Program Leader | Telecom Delivery | PMO").
- summary: 3–5 sentences, first person avoided (third-person CV style like the current summary). Naturally include important keywords from the post so ATS keyword filters match (tools, domain, certifications, role nouns). Do not fabricate experience.
- keywords_used: array of 5–12 keywords/phrases taken from the post that you wove into tagline and/or summary.
- Keep claims consistent with the CV. No salary, visa lies, or new employers.
- Return ONLY JSON: {{"tagline":"...","summary":"...","keywords_used":["..."]}}"""

    for prefer in ("deepseek", "nvidia"):
        try:
            raw, key_id = ai_chat(prompt, _TAILOR_SYSTEM, prefer=prefer, max_tokens=900, temperature=0.45)
        except Exception as e:
            logger.warning(f"  ⚠️ CV tailor AI failed ({prefer}): {e}")
            continue
        data = _parse_json_reply(raw) or {}
        tagline = re.sub(r"\s+", " ", str(data.get("tagline") or "")).strip().strip('"')
        summary = re.sub(r"\s+", " ", str(data.get("summary") or "")).strip().strip('"')
        keywords = data.get("keywords_used") or []
        if not isinstance(keywords, list):
            keywords = []
        keywords = [re.sub(r"\s+", " ", str(k)).strip() for k in keywords if str(k).strip()]
        if len(tagline) >= 12 and len(summary) >= 80:
            logger.info(f"  🧾 CV lines tailored by {key_id} (keywords: {', '.join(keywords[:8])})")
            return {"tagline": tagline, "summary": summary, "keywords_used": keywords}
        logger.warning(f"  ⚠️ CV tailor draft from {key_id} too short — trying next provider")
    return None


def build_tailored_cv(
    post_text: str,
    email_subject: str,
    verdict: dict | None = None,
    *,
    force: bool = False,
) -> tuple[str, str]:
    """
    Build a post-specific CV copy (.docx on disk).
    Returns (disk_path, attachment_display_name).
    Disk + email attachment use: 'Sandeep Jain {title} {location|companyFirstWord}'.
    On failure, falls back to the master CV_PATH / CV_ATTACHMENT_NAME.
    """
    fallback_name = CV_ATTACHMENT_NAME or f"{os.path.splitext(os.path.basename(CV_PATH))[0] or 'CV'}.pdf"
    stem = cv_file_stem(verdict)
    display_name = f"{stem}.pdf"
    if not (force or TAILOR_CV_PER_POST):
        return CV_PATH, fallback_name
    if not CV_PATH or not os.path.exists(CV_PATH):
        logger.error(f"  ❌ Master CV missing: {CV_PATH}")
        return CV_PATH, fallback_name

    try:
        from docx import Document
    except Exception as e:
        logger.warning(f"  ⚠️ python-docx unavailable — using master CV: {e}")
        return CV_PATH, fallback_name

    try:
        doc = Document(CV_PATH)
        tagline_p, summary_p = _find_tagline_and_summary(doc.paragraphs)
        if tagline_p is None or summary_p is None:
            logger.warning("  ⚠️ Could not locate tagline/summary paragraphs — using master CV")
            return CV_PATH, fallback_name

        draft = _draft_tailored_lines(
            post_text, verdict, tagline_p.text.strip(), summary_p.text.strip()
        )
        save_path = unique_cv_save_path(stem)
        if not draft:
            # Still save a labeled copy of the master so every send has a file artifact
            shutil.copy2(CV_PATH, save_path)
            logger.warning(f"  ⚠️ CV tailor AI unavailable — saved untailored copy: {save_path}")
            return save_path, display_name

        _set_paragraph_text(tagline_p, draft["tagline"])
        _set_paragraph_text(summary_p, draft["summary"])
        doc.save(save_path)
        meta_path = str(Path(save_path).with_suffix(".json"))
        try:
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "email_subject": email_subject,
                        "attachment_name": display_name,
                        "file_stem": stem,
                        "job_title": (verdict or {}).get("job_title", ""),
                        "company": (verdict or {}).get("company", ""),
                        "location": (verdict or {}).get("location", ""),
                        "tagline": draft["tagline"],
                        "summary": draft["summary"],
                        "keywords_used": draft["keywords_used"],
                    },
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
        except Exception:
            pass
        logger.info(f"  💾 Tailored CV saved: {save_path}")
        logger.info(f"  📎 Email will attach as: {display_name}")
        return save_path, display_name
    except Exception as e:
        logger.error(f"  ❌ CV tailor failed — using master CV: {e}")
        return CV_PATH, fallback_name
