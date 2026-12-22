"""
Script 4 — HTML status report for Campus Hiring Drive.

Shows search-window coverage, Script 7 runs, and contacts/posts from the latest CSVs.
No email-sending section (this project only extracts contacts).
Opens the report in Microsoft Edge by default.
"""

from __future__ import annotations

import argparse
import csv
import html
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT))

from shared.common import (  # noqa: E402
    DATA_DIR,
    connect_db,
    find_edge_path,
    now_iso,
    uncovered_dates,
    window_dates,
)

REPORTS_DIR = DATA_DIR / "reports"
INBOX = ROOT / "inbox"
PROCESSED = ROOT / "processed"
SCRAPED = ROOT / "scraped_text"
CSV_DIR = ROOT / "csv"


def esc(value) -> str:
    if value is None:
        return ""
    return html.escape(str(value))


def trunc(value, n: int = 80) -> str:
    s = "" if value is None else str(value)
    s = " ".join(s.split())
    if len(s) <= n:
        return s
    return s[: n - 1] + "…"


def rows_to_table(headers: list[str], rows: list[list], empty: str = "No rows.") -> str:
    if not rows:
        return f'<p class="empty">{esc(empty)}</p>'
    thead = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = []
    for row in rows:
        tds = "".join(f"<td>{cell}</td>" for cell in row)
        body.append(f"<tr>{tds}</tr>")
    return (
        '<div class="table-wrap"><table>'
        f"<thead><tr>{thead}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody>"
        "</table></div>"
    )


def latest_csv(prefix: str) -> Path | None:
    """Newest CSV under csv\\ (also checks project root for any leftover older files)."""
    stamped = list(CSV_DIR.glob(f"{prefix}_*.csv")) + list(ROOT.glob(f"{prefix}_*.csv"))
    plain = [p for p in (CSV_DIR / f"{prefix}.csv", ROOT / f"{prefix}.csv") if p.exists()]
    candidates = stamped + plain
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def read_csv_rows(path: Path | None) -> list[dict]:
    if not path or not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def build_report(conn) -> str:
    today = date.today()
    generated = now_iso()
    window = window_dates(today)
    uncovered = uncovered_dates(conn, today)
    covered = [d for d in window if d not in uncovered]

    contacts_path = latest_csv("campus_contacts")
    posts_path = latest_csv("campus_posts")
    contacts = read_csv_rows(contacts_path)
    posts = read_csv_rows(posts_path)

    with_email = sum(1 for c in contacts if (c.get("Email") or "").strip())
    with_phone = sum(1 for c in contacts if (c.get("Phone") or "").strip())
    inbox_n = len(list(INBOX.glob("*.html"))) if INBOX.is_dir() else 0
    processed_n = len(list(PROCESSED.glob("*.html"))) if PROCESSED.is_dir() else 0
    scraped_n = len(list(SCRAPED.glob("*.txt"))) if SCRAPED.is_dir() else 0

    # Search window
    covered_set = {d.isoformat() for d in covered}
    window_rows = []
    for d in window:
        iso = d.isoformat()
        if iso in covered_set:
            meta = conn.execute(
                "SELECT covered_at, run_id FROM covered_search_dates WHERE search_date = ?",
                (iso,),
            ).fetchone()
            window_rows.append(
                [
                    esc(d.strftime("%d %b %Y")),
                    '<span class="badge badge-covered">covered</span>',
                    esc(meta["covered_at"] if meta else ""),
                    esc(meta["run_id"] if meta else ""),
                ]
            )
        else:
            window_rows.append(
                [
                    esc(d.strftime("%d %b %Y")),
                    '<span class="badge badge-uncovered">uncovered</span>',
                    "",
                    "",
                ]
            )

    # Script 7 runs (latest few)
    run_rows = []
    for r in conn.execute(
        """
        SELECT run_id, created_at, after_date, before_date, dates_json
        FROM search_runs
        ORDER BY created_at DESC
        LIMIT 5
        """
    ):
        run_rows.append(
            [
                esc(r["created_at"]),
                esc(r["run_id"]),
                esc(r["after_date"]),
                esc(r["before_date"]),
                esc(trunc(r["dates_json"], 100)),
            ]
        )

    # Contacts by likely type
    type_counts: dict[str, int] = {}
    for c in contacts:
        t = (c.get("Likely type") or "(blank)").strip() or "(blank)"
        type_counts[t] = type_counts.get(t, 0) + 1
    type_rows = [
        [esc(t), esc(n)]
        for t, n in sorted(type_counts.items(), key=lambda kv: -kv[1])
    ]

    # Posts scrape status
    scrape_counts: dict[str, int] = {}
    for p in posts:
        s = (p.get("Scrape status") or "(blank)").strip() or "(blank)"
        scrape_counts[s] = scrape_counts.get(s, 0) + 1
    scrape_rows = [
        [esc(s), esc(n)]
        for s, n in sorted(scrape_counts.items(), key=lambda kv: -kv[1])
    ]

    # Recent contacts (cap 80)
    contact_rows = []
    for c in contacts[-80:][::-1]:
        link = ""
        if c.get("Post URL"):
            link = (
                f'<a href="{esc(c["Post URL"])}" target="_blank" rel="noopener">post</a>'
            )
        contact_rows.append(
            [
                esc(trunc(c.get("Name"), 40)),
                esc(trunc(c.get("College"), 40)),
                esc(c.get("Email")),
                esc(trunc(c.get("Phone"), 30)),
                esc(trunc(c.get("Likely type"), 35)),
                esc(c.get("Extracted on")),
                link,
            ]
        )

    # Recent posts (cap 40)
    post_rows = []
    for p in posts[-40:][::-1]:
        link = ""
        if p.get("Post URL"):
            link = (
                f'<a href="{esc(p["Post URL"])}" target="_blank" rel="noopener">post</a>'
            )
        post_rows.append(
            [
                esc(trunc(p.get("Poster / Title"), 50)),
                esc(p.get("Scrape status")),
                esc(p.get("Emails") and "yes" or ""),
                esc(p.get("Phones") and "yes" or ""),
                esc(p.get("First found on")),
                link,
            ]
        )

    contacts_label = contacts_path.name if contacts_path else "(none yet)"
    posts_label = posts_path.name if posts_path else "(none yet)"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Campus Hiring Drive Status Report — {esc(today.isoformat())}</title>
<style>
:root {{
  --ink:#152033; --muted:#667085; --line:#e5e7eb; --bg:#f4f6fa; --card:#fff;
  --blue:#2563eb; --green:#15803d; --amber:#b45309; --red:#b91c1c;
}}
* {{ box-sizing:border-box; }}
body {{
  margin:0; padding:28px 16px 48px;
  background:var(--bg); color:var(--ink);
  font:15px/1.45 "Segoe UI", Arial, sans-serif;
}}
main {{ max-width:1100px; margin:0 auto; }}
h1 {{ margin:0 0 6px; font-size:26px; }}
h2 {{ margin:28px 0 10px; font-size:18px; }}
.sub {{ color:var(--muted); margin:0 0 18px; }}
.cards {{
  display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr));
  gap:10px; margin:16px 0 8px;
}}
.card {{
  background:var(--card); border:1px solid var(--line); border-radius:10px;
  padding:14px 12px;
}}
.card .n {{ font-size:24px; font-weight:700; }}
.card .l {{ color:var(--muted); font-size:12px; margin-top:4px; }}
.table-wrap {{ overflow-x:auto; background:var(--card); border:1px solid var(--line); border-radius:10px; }}
table {{ border-collapse:collapse; width:100%; font-size:13px; }}
th, td {{ padding:8px 10px; border-bottom:1px solid var(--line); text-align:left; vertical-align:top; }}
th {{ background:#eef2f7; font-weight:600; white-space:nowrap; }}
tr:last-child td {{ border-bottom:none; }}
.badge {{
  display:inline-block; padding:2px 8px; border-radius:999px;
  font-size:12px; font-weight:600;
}}
.badge-covered {{ background:#ecfdf3; color:var(--green); }}
.badge-uncovered {{ background:#fff7ed; color:var(--amber); }}
.empty {{ color:var(--muted); font-style:italic; }}
footer {{ margin-top:28px; color:var(--muted); font-size:12px; }}
a {{ color:var(--blue); }}
code {{ background:#eef0f4; padding:1px 5px; border-radius:4px; font-size:12px; }}
</style>
</head>
<body>
<main>
<header>
  <h1>Campus Hiring Drive — Status Report</h1>
  <p class="sub">Generated {esc(generated)} &middot; Today {esc(today.strftime("%d %b %Y"))} &middot; No email sending</p>
</header>

<section class="cards">
  <div class="card"><div class="n">{esc(len(contacts))}</div><div class="l">Contacts</div></div>
  <div class="card"><div class="n">{esc(with_email)}</div><div class="l">With email</div></div>
  <div class="card"><div class="n">{esc(with_phone)}</div><div class="l">With phone</div></div>
  <div class="card"><div class="n">{esc(len(posts))}</div><div class="l">Posts</div></div>
  <div class="card"><div class="n">{esc(len(covered))}/{esc(len(window))}</div><div class="l">Dates covered</div></div>
  <div class="card"><div class="n">{esc(inbox_n)}</div><div class="l">Inbox HTML</div></div>
  <div class="card"><div class="n">{esc(processed_n)}</div><div class="l">Processed HTML</div></div>
  <div class="card"><div class="n">{esc(scraped_n)}</div><div class="l">Scrape text files</div></div>
</section>

<h2>1. Current 5-day search window</h2>
<p class="sub">Exclusive of today. Uncovered days will be picked up by Script 7.</p>
{rows_to_table(["Date", "Status", "Covered at", "Run ID"], window_rows)}

<h2>2. Recent Script 7 search runs</h2>
{rows_to_table(
    ["Created", "Run ID", "After", "Before", "Dates JSON"],
    run_rows,
    "No search runs yet.",
)}

<h2>3. Contacts by likely type</h2>
<p class="sub">From <code>{esc(contacts_label)}</code></p>
{rows_to_table(["Likely type", "Count"], type_rows, "No contacts CSV yet.")}

<h2>4. Posts by scrape status</h2>
<p class="sub">From <code>{esc(posts_label)}</code></p>
{rows_to_table(["Scrape status", "Count"], scrape_rows, "No posts CSV yet.")}

<h2>5. Recent contacts</h2>
<p class="sub">Newest first, cap 80.</p>
{rows_to_table(
    ["Name", "College", "Email", "Phone", "Likely type", "Extracted", "Link"],
    contact_rows,
    "No contacts yet.",
)}

<h2>6. Recent posts</h2>
<p class="sub">Newest first, cap 40.</p>
{rows_to_table(
    ["Poster / Title", "Scrape status", "Emails", "Phones", "First found", "Link"],
    post_rows,
    "No posts yet.",
)}

<footer>
  Database: <code>data/campus_hiring.db</code> &middot;
  Contacts: <code>{esc(contacts_label)}</code> &middot;
  Posts: <code>{esc(posts_label)}</code> &middot;
  Reports: <code>data/reports/</code>
</footer>
</main>
</body>
</html>
"""


def open_in_edge(path: Path) -> None:
    edge = find_edge_path()
    subprocess.Popen([str(edge), str(path)], close_fds=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate an HTML status report for Campus Hiring Drive."
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="Write the report without opening Edge.",
    )
    parser.add_argument(
        "--out",
        type=str,
        default="",
        help="Optional output path (default: data/reports/status_report_TIMESTAMP.html).",
    )
    args = parser.parse_args()

    conn = connect_db()
    report_html = build_report(conn)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    if args.out:
        out_path = Path(args.out)
        if not out_path.is_absolute():
            out_path = ROOT / out_path
    else:
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        out_path = REPORTS_DIR / f"status_report_{stamp}.html"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report_html, encoding="utf-8")
    latest = REPORTS_DIR / "status_report_latest.html"
    latest.write_text(report_html, encoding="utf-8")

    print(f"Report written: {out_path}")
    print(f"Latest copy:    {latest}")

    if not args.no_open:
        print("Opening in Microsoft Edge...")
        open_in_edge(out_path)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
