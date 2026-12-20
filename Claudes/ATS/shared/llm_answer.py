"""DeepSeek fallback for screening questions that have no rule in ATS\\config\\answers.json.

    from shared.llm_answer import ask_llm
    ans = ask_llm("What made you apply?", kind="text", options=None, job="Program Manager | Acme")

Returns the answer, or None when the model cannot answer from the candidate's real profile (caller must then
mark the job needs_review). For choice questions the answer is always one of `options`.

Key lookup (first non-empty): env DEEPSEEK_API_KEY, ATS\\config\\deepseek_key.json,
ATS\\shared\\nvidia_keys\\deepseek.json, ATS\\shared\\keysai\\deepseek_key.json.
Every call is appended to ATS\\data\\llm_qa_log.jsonl so the answers can be reviewed; repeats are cached.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

import requests

ATS = Path(__file__).resolve().parents[1]
SHARED = ATS / "shared"    # self-contained copies: nvidia_llm.py, nvidia_keys\, keysai\ (ATS runs without Claudes\)
CACHE = ATS / "data" / "llm_answers.json"
LOG = ATS / "data" / "llm_qa_log.jsonl"
_PROFILE: str | None = None


def _key() -> dict | None:
    if os.environ.get("DEEPSEEK_API_KEY"):
        return {"api_key": os.environ["DEEPSEEK_API_KEY"].strip(),
                "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
                "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")}
    for p in (ATS / "config" / "deepseek_key.json", SHARED / "nvidia_keys" / "deepseek.json",
              SHARED / "keysai" / "deepseek_key.json"):  # first file with a non-empty api_key wins
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if (d.get("api_key") or "").strip():
            return {"api_key": d["api_key"].strip(), "base_url": d.get("base_url") or "https://api.deepseek.com",
                    "model": d.get("model") or "deepseek-chat"}
    return None


def _profile() -> str:
    """Facts the model may use: applicant.json (no secrets), CV text, and the fixed answers already approved."""
    global _PROFILE
    if _PROFILE is not None:
        return _PROFILE
    a = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
    skip = ("password", "pwd", "_note", "cv_path", "address_line", "postal", "phone", "email")
    facts = {k: v for k, v in a.items() if not any(s in k.lower() for s in skip)}
    cv = ""
    try:
        import docx
        d = docx.Document(str((ATS / a["cv_path"]).resolve()))
        cv = "\n".join(p.text for p in d.paragraphs if p.text.strip())
        for t in d.tables:
            for row in t.rows:
                cv += "\n" + " | ".join(c.text.strip() for c in row.cells)
    except Exception:
        pass
    approved = []
    try:
        for r in json.loads((ATS / "config" / "answers.json").read_text(encoding="utf-8"))["rules"]:
            ans = r.get("answer", r.get("text"))
            if ans is not None and r.get("type") not in ("skip", "file"):
                approved.append(f"- question matching /{r['match'][:60]}/ -> {str(ans)[:80]}")
    except Exception:
        pass
    _PROFILE = ("APPLICANT FACTS (json):\n" + json.dumps(facts, ensure_ascii=False)[:3000]
                + "\n\nCV TEXT:\n" + cv[:7000]
                + "\n\nANSWERS THE APPLICANT HAS ALREADY APPROVED:\n" + "\n".join(approved[:60]))
    return _PROFILE


SYSTEM = """You fill in a job application form for the applicant described below, in the first person.
Hard rules:
1. Use ONLY facts in the profile. Never invent employers, tools, certifications, degrees, years of experience,
   numbers, or domain experience. If the profile does not clearly support an answer, reply {"answer": null}.
2. Yes/No or experience questions about a specific skill, industry or tool (e.g. BMS, embedded, SDLC): answer
   only if the CV clearly shows it; otherwise {"answer": null}. A "No" must also be supported (CV clearly lacks it
   AND the question is a plain eligibility question); when unsure use null.
   Qualifications: a degree with a named branch/specialisation (e.g. "B.Tech (Electronics)") is YES only if the
   profile states that exact branch; a degree listed without its branch is NOT enough -> null.
3. For choice questions the answer must be copied exactly from the given options.
4. For free text: 2-5 sentences, plain professional English, no flattery, no placeholders, no markdown,
   mention the company/role only as given in the job line. Numbers: digits only when a number is asked.
5. Reply with JSON only: {"answer": <string or null>}."""


def _load_cache() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _company(job: str) -> str:
    """'Title | Company Pvt Ltd | Jobs by Workable' -> 'company' (first word, lowercase)."""
    parts = [p.strip() for p in job.split("|")]
    name = parts[1] if len(parts) > 1 else ""
    words = re.findall(r"[A-Za-z0-9]+", name)
    return words[0].lower() if words and len(words[0]) >= 4 else " ".join(words).lower()


def _ck(question: str, options, scope: str) -> str:
    q = re.sub(r"\s+", " ", re.sub(r"^\s*\*\s*", "", question)).strip().lower()
    o = sorted(x.strip().lower() for x in options) if options else []
    return hashlib.sha1(f"{q}|{o}|{scope}".encode()).hexdigest()


def _deepseek(system: str, user: str, max_tokens: int, json_mode: bool) -> str:
    key = _key()
    if not key:
        raise RuntimeError("no DeepSeek key")
    body = {"model": key["model"], "temperature": 0.2, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    r = requests.post(key["base_url"].rstrip("/") + "/chat/completions", timeout=60, json=body,
                      headers={"Authorization": "Bearer " + key["api_key"]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


def _nvidia(system: str, user: str, max_tokens: int) -> str:
    sys.path.insert(0, str(ATS))
    from shared.nvidia_llm import nvidia_chat  # copy in ATS\shared; reads ATS\shared\nvidia_keys and \keysai
    text, _ = nvidia_chat(user, system, max_tokens=max_tokens, temperature=0.2, log_fn=None, timeout_seconds=30)
    return text


def llm_chat(system: str, user: str, *, critical: bool = True, max_tokens: int = 400, json_mode: bool = False) -> str:
    """Route a call by priority.
    critical=True  (default; anything submitted in the applicant's name or needed while a form is open):
                   DeepSeek first, NVIDIA only if DeepSeek fails.
    critical=False (background / non-urgent work: summaries, pre-drafts, classification): NVIDIA first,
                   DeepSeek only if NVIDIA fails."""
    order = (("DeepSeek", lambda: _deepseek(system, user, max_tokens, json_mode)),
             ("NVIDIA", lambda: _nvidia(system, user, max_tokens)))
    if not critical:
        order = order[::-1]
    last = None
    for name, call in order:
        try:
            return call()
        except Exception as e:
            last = e
            print(f"  {name} failed: {str(e).splitlines()[0][:100]}")
    raise RuntimeError(f"all LLM providers failed: {last}")


def _json_answer(text: str):
    m = re.search(r"\{.*\}", text, re.S)  # NVIDIA models may wrap the JSON in prose / code fences
    return json.loads(m.group(0) if m else text).get("answer")


def ask_llm(question: str, kind: str = "text", options: list[str] | None = None, job: str = "",
            critical: bool = True) -> str | None:
    """Saved answer first (no key needed). The LLM is called only for a question never answered before, or
    one whose saved answer is company-specific and this is a different company.
    Screening answers are submitted in the applicant's name, so they are critical (DeepSeek) by default."""
    if len(re.sub(r"[\W_]+", "", question or "")) < 8:  # no real question text (label not found): never guess
        return None
    cache = _load_cache()
    comp = _company(job)
    for scope in ("*", comp):
        hit = cache.get(_ck(question, options, scope))
        if hit:  # answer null = the LLM could not answer from the profile; fill it in by hand in llm_answers.json
            return hit.get("answer") or None
    user = f"JOB: {job}\nQUESTION: {question}\nTYPE: {kind}\n"
    if options:
        user += "OPTIONS: " + json.dumps(options, ensure_ascii=False) + "\n"
    try:
        ans = _json_answer(llm_chat(SYSTEM + "\n\n" + _profile(), user, critical=critical, json_mode=True))
    except Exception as e:  # network / key / parse problems: behave as "no answer", and do not save
        print("  LLM error:", str(e).splitlines()[0][:100])
        return None
    ans = ans.strip() if isinstance(ans, str) and ans.strip() else None
    if ans and options:  # must be one of the options
        ans = next((o for o in options if o.strip().lower() == ans.lower()), None) or \
              next((o for o in options if re.search(rf"^\s*{re.escape(ans)}\b", o, re.I)), None)
    if ans and re.search(r"\[(your|company|name|insert)[^\]]*\]|lorem", ans, re.I):
        ans = None
    if True:  # save it, including "no answer" (null) so the key is not used again for it
        # reusable everywhere unless the question or the answer names this company
        specific = bool(comp) and (comp in question.lower() or comp in (ans or "").lower())
        scope = comp if specific else "*"
        cache[_ck(question, options, scope)] = {"question": question, "options": options, "answer": ans,
                                                "scope": scope, "first_job": job}
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"job": job, "q": question, "options": options, "answer": ans}, ensure_ascii=False) + "\n")
    return ans
