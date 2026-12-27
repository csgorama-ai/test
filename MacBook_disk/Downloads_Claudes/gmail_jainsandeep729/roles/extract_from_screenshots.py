#!/usr/bin/env python3
"""Extract LinkedIn post emails/URLs from Google SERP screenshots (OCR).

Reads PNGs under roles/screenshots/google_cv/, OCRs with tesseract, pulls
emails + linkedin.com/posts URLs, merges into roles/data/google_cv_scraped_posts.json
with de-dupe by URL and by email.

Usage:
  .../python -u roles/extract_from_screenshots.py
  .../python -u roles/extract_from_screenshots.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

DIR = Path(__file__).resolve().parent
ROOT = DIR.parent
SHOT_DIR = DIR / "screenshots" / "google_cv"
DATA = DIR / "data"
POSTS_JSON = DATA / "google_cv_scraped_posts.json"

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
POST_URL_RE = re.compile(
    r"https?://(?:[a-z]{2}\.)?(?:www\.)?linkedin\.com/posts/[^\s\"'<>]+",
    re.I,
)
# OCR often breaks URLs; also catch path-only crumbs
POST_PATH_RE = re.compile(
    r"(?:linkedin\.com/posts/|linkedin\.com\s*[›>]\s*posts\s*[›>]\s*)([^\s\"'<>]+)",
    re.I,
)


def ocr_image(path: Path) -> str:
    # macOS Homebrew tesseract
    proc = subprocess.run(
        ["tesseract", str(path), "stdout", "--psm", "6"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 and not proc.stdout.strip():
        raise SystemExit(f"tesseract failed on {path.name}: {proc.stderr.strip()}")
    return proc.stdout or ""


def clean_url(url: str) -> str:
    u = url.strip().rstrip(").,;]>\"'")
    u = re.sub(r"\s+", "", u)
    if u.startswith("//"):
        u = "https:" + u
    if not u.lower().startswith("http"):
        u = "https://" + u.lstrip("/")
    # normalize host
    u = re.sub(r"^https?://linkedin\.com/", "https://www.linkedin.com/", u, flags=re.I)
    return u.split("?")[0].rstrip("/")


def extract_from_text(text: str, source: str) -> list[dict]:
    emails = []
    seen_e = set()
    for m in EMAIL_RE.finditer(text):
        e = m.group(0).lower()
        if e.endswith((".png", ".jpg", ".gif", ".webp")):
            continue
        if "linkedin.com" in e or "example.com" in e:
            continue
        if e in seen_e:
            continue
        seen_e.add(e)
        emails.append(e)

    urls = []
    seen_u = set()
    for m in POST_URL_RE.finditer(text.replace("\n", "")):
        u = clean_url(m.group(0))
        if "linkedin.com/posts/" not in u.lower():
            continue
        key = u.lower()
        if key in seen_u:
            continue
        seen_u.add(key)
        urls.append(u)
    if not urls:
        for m in POST_PATH_RE.finditer(text.replace("\n", " ")):
            frag = m.group(1).strip().rstrip(").,;")
            if not frag:
                continue
            u = clean_url(f"https://www.linkedin.com/posts/{frag}")
            key = u.lower()
            if key in seen_u:
                continue
            seen_u.add(key)
            urls.append(u)

    # One row per email (send uses emails_found[0]). Do not pile every
    # page email onto a single URL row — that breaks de-dupe and sending.
    now = datetime.now(timezone.utc).isoformat()
    snippet = text[:500].replace("\n", " ")
    # Optional OCR typo fixes seen in Google SERP captures
    fix = {
        "hr@techinovigq.com": "hr@techinoviq.com",
    }
    emails = [fix.get(e, e) for e in emails]
    refined = []
    for e in emails:
        refined.append(
            {
                "url": urls[0] if len(urls) == 1 else "",
                "title": "",
                "snippet": snippet,
                "emails_found": [e],
                "content_source": "google_cv_screenshot_ocr",
                "screenshot": source,
                "scraped_at": now,
                "applied": False,
                "all_urls_in_shot": urls,
            }
        )
    return refined


def load_posts() -> list[dict]:
    if POSTS_JSON.is_file():
        return json.loads(POSTS_JSON.read_text(encoding="utf-8"))
    return []


def save_posts(posts: list[dict]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    POSTS_JSON.write_text(json.dumps(posts, indent=2), encoding="utf-8")


def merge_dedupe(existing: list[dict], new_rows: list[dict]) -> tuple[list[dict], int]:
    """De-dupe by URL (if present) else by first email. Skip already-applied."""
    by_key: dict[str, dict] = {}
    for p in existing:
        url = (p.get("url") or "").strip().lower()
        emails = [e.lower() for e in (p.get("emails_found") or [])]
        key = url if url else (f"email:{(emails[0] if emails else '')}")
        if key and key != "email:":
            by_key[key] = p

    added = 0
    for row in new_rows:
        url = (row.get("url") or "").strip().lower()
        emails = [e.lower() for e in (row.get("emails_found") or [])]
        keys = []
        if url:
            keys.append(url)
        for e in emails:
            keys.append(f"email:{e}")
        if not keys:
            continue
        # Skip if any key already exists
        hit_existing = None
        for k in keys:
            if k in by_key:
                hit_existing = by_key[k]
                break
        if hit_existing is not None:
            # merge emails into existing
            prev_emails = {
                e.lower() for e in (hit_existing.get("emails_found") or [])
            }
            for e in emails:
                if e not in prev_emails:
                    hit_existing.setdefault("emails_found", []).append(e)
            if url and not hit_existing.get("url"):
                hit_existing["url"] = row["url"]
            continue
        # new
        by_key[keys[0]] = row
        for k in keys[1:]:
            by_key[k] = row
        added += 1

    # unique by identity
    seen_id = set()
    out = []
    for p in by_key.values():
        i = id(p)
        if i in seen_id:
            continue
        seen_id.add(i)
        out.append(p)
    return out, added


def main() -> None:
    ap = argparse.ArgumentParser(description="OCR Google SERP screenshots → posts JSON")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--dir",
        type=Path,
        default=SHOT_DIR,
        help=f"Screenshot folder (default {SHOT_DIR})",
    )
    args = ap.parse_args()
    shot_dir: Path = args.dir
    if not shot_dir.is_dir():
        raise SystemExit(f"Missing screenshot folder: {shot_dir}")

    images = sorted(
        list(shot_dir.glob("*.png"))
        + list(shot_dir.glob("*.jpg"))
        + list(shot_dir.glob("*.jpeg"))
        + list(shot_dir.glob("*.webp"))
    )
    if not images:
        raise SystemExit(f"No images in {shot_dir}")

    print(f"Screenshots: {len(images)} in {shot_dir}")
    all_new: list[dict] = []
    for img in images:
        print(f"\n=== OCR {img.name} ===")
        text = ocr_image(img)
        rows = extract_from_text(text, source=img.name)
        emails = sorted(
            {e for r in rows for e in (r.get("emails_found") or [])}
        )
        urls = sorted({(r.get("url") or "") for r in rows if r.get("url")})
        print(f"  emails: {emails or '(none)'}")
        print(f"  urls: {len(urls)}")
        for u in urls[:8]:
            print(f"    {u[:100]}")
        all_new.extend(rows)

    existing = load_posts()
    merged, added = merge_dedupe(existing, all_new)
    print(f"\nExisting: {len(existing)} | New unique rows: {added} | Total: {len(merged)}")

    if args.dry_run:
        print("Dry-run — not writing", POSTS_JSON)
        return

    save_posts(merged)
    print(f"Wrote {POSTS_JSON}")
    print(
        "Send: python -u profiles/send_job_applications.py "
        f"--posts {POSTS_JSON}"
    )


if __name__ == "__main__":
    main()
