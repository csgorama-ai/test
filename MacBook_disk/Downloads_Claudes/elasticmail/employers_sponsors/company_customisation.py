"""Company-specific mail draft customisation via NVIDIA NIM (DeepSeek fallback)."""

from __future__ import annotations

import sys
from pathlib import Path

CLAUDES_ROOT = Path("/Users/sandeepjain/Downloads/Claudes")
if str(CLAUDES_ROOT) not in sys.path:
    sys.path.insert(0, str(CLAUDES_ROOT))

STATIC_PRAISE = (
    "I follow {company}'s mission and recognise the operational rigour needed "
    "to scale delivery & projects across new markets."
)

SYSTEM_PROMPT = (
    "You customise one professional sentence for a job-outreach email. "
    "Write exactly one sentence that shows genuine interest in the company "
    "and recognises the operational rigour needed to scale delivery and projects "
    "across markets. Be specific but do not invent facts, awards, or numbers. "
    "No quotes, no greeting, no signature, no markdown."
)


def static_company_praise(company_name: str) -> str:
    name = (company_name or "").strip() or "your organization"
    return STATIC_PRAISE.format(company=name)


def _clean_line(text: str) -> str:
    line = (text or "").strip().strip('"').strip("'")
    line = " ".join(line.split())
    if line and not line.endswith((".", "!", "?")):
        line += "."
    return line


def _chat_openai_compatible(
    *,
    api_key: str,
    base_url: str,
    model: str,
    user_prompt: str,
    timeout_seconds: int = 12,
) -> str:
    import httpx
    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=httpx.Timeout(timeout_seconds, connect=5.0),
        max_retries=0,
    )
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        max_tokens=120,
        temperature=0.55,
    )
    return (response.choices[0].message.content or "").strip()


def _try_deepseek(user_prompt: str, log_fn=print) -> tuple[str, str] | None:
    from nvidia_llm import load_deepseek_key

    ds = load_deepseek_key()
    if not ds:
        if log_fn:
            log_fn("  [Warn] DeepSeek key not available for fallback.")
        return None
    if log_fn:
        log_fn(f"DeepSeek key selected: deepseek_key.json model={ds['model']}")
    text = _chat_openai_compatible(
        api_key=ds["api_key"],
        base_url=ds["base_url"],
        model=ds["model"],
        user_prompt=user_prompt,
    )
    line = _clean_line(text)
    if not line:
        return None
    return line, "deepseek_key.json"


def generate_company_praise(
    company_name: str,
    website: str = "",
    *,
    enabled: bool = True,
    log_fn=print,
) -> tuple[str, str]:
    """
    Returns (praise_sentence, source_label).
    Prefer NVIDIA keys; fall back to DeepSeek; then static sentence.
    """
    name = (company_name or "").strip() or "your organization"
    if not enabled:
        return static_company_praise(name), "static"

    user_prompt = (
        f"Company: {name}\n"
        f"Website: {(website or '').strip() or 'unknown'}\n"
        "Context: US H1B sponsor outreach for Delivery / Project Management / PMO / GCC scaling.\n"
        "Sentence style example: "
        f"I follow {name}'s mission and recognise the operational rigour needed "
        "to scale delivery & projects across new markets.\n"
        "Adapt that idea to this company without inventing unverifiable claims."
    )

    # 1) NVIDIA (shared rotator; may itself attempt DeepSeek on retryable errors)
    try:
        from nvidia_llm import nvidia_chat

        text, key_id = nvidia_chat(
            user_prompt,
            system_prompt=SYSTEM_PROMPT,
            max_tokens=120,
            temperature=0.55,
            log_fn=log_fn,
            max_attempts=4,
            timeout_seconds=12,
        )
        line = _clean_line(text)
        if line:
            return line, key_id
    except Exception as exc:
        if log_fn:
            log_fn(f"  [Warn] NVIDIA praise failed ({exc}); trying DeepSeek fallback.")

    # 2) Explicit DeepSeek fallback (covers NVIDIA model EOL / non-retryable errors)
    try:
        result = _try_deepseek(user_prompt, log_fn=log_fn)
        if result:
            return result
    except Exception as exc:
        if log_fn:
            log_fn(f"  [Warn] DeepSeek fallback failed ({exc}); using static sentence.")

    # 3) Static template
    return static_company_praise(name), "static"
