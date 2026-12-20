"""Shared answer logic for guest-form ATS projects (Breezy HR, Teamtailor, Zoho Recruit, Manatal, UKG, ADP...).

Order for every screening question:
  1. config/answers.json rule (your approved answers)
  2. DeepSeek via shared/llm_answer.py (from your CV + approved answers)
  3. fallback that keeps the application in consideration (user decision 2026-12-08: getting the application
     submitted comes first; a small risk is acceptable): Yes for willingness/ability questions, No for
     relatives/convictions/sponsorship, agree for acknowledgements, a neutral sentence for required free text.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ATS = Path(__file__).resolve().parents[1]
A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
RULES = json.loads((ATS / "config" / "answers.json").read_text(encoding="utf-8"))["rules"]
ST = json.loads((ATS / "config" / "search_terms.json").read_text(encoding="utf-8"))
CV = (ATS / A["cv_path"]).resolve()
COVER = (ATS / "config" / "cover_letter.md").read_text(encoding="utf-8").strip()
DIGITS = re.sub(r"\D", "", A["phone"])[-10:]
TEXT_FALLBACK = "Please see my CV for details; happy to discuss."
SUMMARY_FALLBACK = ("Programme and delivery leader with 25+ years in technology delivery, GCC set-up and operations, "
                    "portfolio management and building teams across India, Europe, the Middle East and the US. "
                    "Most recently set up and scaled an India Global Capability Centre from 5 to 50 people.")
_CONFLICT = re.compile(r"related|relative|family|employ(ed|ee) (of|by)|convicted|terminated|non-?compete|sponsor|"
                       r"visa|clearance|restrict|disciplinary|dismissed", re.I)


def _llm(question: str, kind: str, options, job: str):
    try:
        from shared.llm_answer import ask_llm
        return ask_llm(question, kind, options, job)
    except Exception:
        return None


INDIA = True   # set per job with set_job_location(): outside India the rules' "abroad" answers apply
_INDIA_RE = re.compile(r"india|bengaluru|bangalore|mumbai|pune|hyderabad|chennai|delhi|gurgaon|gurugram|noida|kolkata|"
                       r"ahmedabad|kochi|coimbatore|jaipur|chandigarh|indore|nagpur|vadodara|thane|mysore|trivandrum", re.I)


def set_job_location(location: str) -> bool:
    """Record where the job is (empty = India). Returns True for India."""
    global INDIA
    loc = (location or "").strip()
    # "Chakan, MH, IN, 410501": country code IN last (or before a 6-digit PIN); "Indianapolis, IN, US" is not India
    code_in = bool(re.search(r",\s*IN\s*(,\s*\d{6})?\s*$", loc))
    INDIA = not loc or code_in or (bool(_INDIA_RE.search(loc)) and not re.search(r",\s*IN\s*,\s*US\b", loc))
    return INDIA


_LOC_JS = r"""() => {
  const out = [];
  const add = a => { if (!a) return; const x = a.address || a;
    out.push([x.addressLocality, x.addressRegion, x.addressCountry && (x.addressCountry.name || x.addressCountry)]
      .filter(Boolean).join(', ')); };
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    let d; try { d = JSON.parse(s.textContent); } catch (e) { continue; }
    for (const j of [].concat(d['@graph'] || d)) {
      if (!j || !/JobPosting/i.test(j['@type'] || '')) continue;
      [].concat(j.jobLocation || []).forEach(add);
      [].concat(j.applicantLocationRequirements || []).forEach(add);
    }
  }
  return out.filter(Boolean).join(' | ');
}"""


def job_location_from_page(pg) -> str:
    """Location from the posting's JobPosting data (schema.org), '' when the page has none."""
    try:
        return (pg.evaluate(_LOC_JS) or "")[:200]
    except Exception:
        return ""


def rule_for(q: str) -> dict | None:
    for r in RULES:
        if re.search(r["match"], q, re.I):
            return r if INDIA or not r.get("abroad") else {**r, **r["abroad"]}
    return None


def text_answer(q: str) -> str | None:
    r = rule_for(q)
    if not r or r.get("type") in ("skip", "file", "check"):
        return None
    if re.search(r"experience", r["match"], re.I) and re.search(
            r"experience\b.{0,25}?\b(in|with|as|working|managing|handling|on|using|leading)\b", q, re.I) \
            and not re.search(r"\b(total|overall)\b", q, re.I):
        return None                      # the total-experience rule never answers a skill-specific question
    ans = r.get("answer") if r.get("answer") is not None else r.get("text")
    if ans is None:
        return None
    if r.get("type") == "number" and re.search(r"ctc|salary|compensation|pay", r["match"], re.I) and str(ans).isdigit():
        amount = int(ans) // 12 if re.search(r"month", q, re.I) else int(ans)
        if not INDIA:
            return f"USD {amount:,}"                     # abroad answers are already in USD
        return f"{amount / 100000:g} LPA" if re.search(r"lakh|lac\b|lpa", q, re.I) else f"INR {amount:,}"
    if r.get("type") == "date" and str(ans).startswith("+"):
        return (dt.date.today() + dt.timedelta(days=int(re.sub(r"\D", "", str(ans)) or 14))).strftime("%d/%m/%Y")
    return str(ans)


def choice_answer(q: str, options: list[str]) -> str | None:
    r = rule_for(q)
    if not r or r.get("type") == "skip":
        return None
    for pref in r.get("answer_regex_order") or []:          # optional preference order, best first
        hit = next((o for o in options if re.search(pref, o, re.I)), None)
        if hit:
            return hit
    want = r.get("answer_regex") or (rf"^\s*{re.escape(str(r['answer']))}\b" if r.get("answer") else None)
    return next((o for o in options if want and re.search(want, o, re.I)), None)


def best_option(q: str, options: list[str]) -> str | None:
    real = [o for o in options if o.strip() and not re.match(r"select|choose|--|please", o, re.I)]
    if not real:
        return None
    pats = (r"^\s*no\b|false", r"prefer not|decline") if _CONFLICT.search(q) else (r"^\s*yes\b|true", r"agree|accept")
    for p in pats:
        for o in real:
            if re.search(p, o, re.I):
                return o
    return real[0]


def answer_text(q: str, job: str, required: bool) -> tuple[str | None, str]:
    """(answer, source) for a free-text question."""
    a = text_answer(q)
    if a:
        return a, "rule"
    if q and len(q) > 5:
        a = _llm(q, "text", None, job)
        if a:
            return a, "DeepSeek"
    return (TEXT_FALLBACK, "GUESSED") if required else (None, "")


def answer_choice(q: str, options: list[str], job: str, required: bool, kind: str = "select") -> tuple[str | None, str]:
    a = choice_answer(q, options)
    if a:
        return a, "rule"
    if q and len(q) > 5:
        a = _llm(q, kind, options, job)
        if a:
            return a, "DeepSeek"
    if required:
        a = best_option(q, options)
        return (a, "GUESSED") if a else (None, "")
    return None, ""


def experience_summary(job: str) -> str:
    s = _llm("Experience summary: summarise my experience for this application in 2-4 sentences", "text", None, job)
    return s if s and len(s) > 60 else SUMMARY_FALLBACK


def title_ok(title: str) -> bool:
    t = (title or "").lower()
    inc = [k.lower() for k in ST.get("apply_title_keywords", [])]
    exc = [k.lower() for k in ST.get("apply_title_exclude", [])]
    return (not inc or any(k in t for k in inc)) and not any(k in t for k in exc)


def captcha_present(pg) -> list[str]:
    out = []
    for fr in pg.frames:
        if re.search(r"recaptcha|hcaptcha|turnstile|challenges\.cloudflare|captcha-delivery|arkose", fr.url, re.I):
            try:
                bb = fr.frame_element().bounding_box()
                if bb and bb["width"] > 40 and bb["height"] > 40:
                    out.append(re.sub(r"https?://([^/]+).*", r"\1", fr.url))
            except Exception:
                pass
    try:
        if pg.locator("input[name*=captcha i]:visible").count():
            out.append("captcha field")
    except Exception:
        pass
    return out


CONFIRM_RE = re.compile(r"application (has been |was )?(submitted|received|sent)|thank you for (applying|your (application|interest))|"
                        r"successfully (applied|submitted)|we.ve received your application|thanks for applying", re.I)
