"""Write the digest as Markdown, HTML, JSON and an action-items CSV."""
from __future__ import annotations

import csv
import html
import json
from collections import defaultdict
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

from .models import ACTIVE, STATUSES, ActionItem, Digest, Message

LABEL = {"blocked": "Blocked", "open": "Open", "in_progress": "In progress", "unclear": "Unclear",
         "done": "Done", "cancelled": "Cancelled"}


def _iso(s: str) -> date | None:
    try:
        return date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


def fmt_day(s: str, year: bool = False) -> str:
    """'2026-12-01' -> 'Tue 1 Dec' (or 'Tue 1 Dec 2026'). Non-ISO text is returned unchanged; '' -> '-'."""
    d = _iso(s)
    if not d:
        return s or "-"
    return f"{d:%a} {d.day} {d:%b}" + (f" {d.year}" if year else "")


def fmt_stamp(s: str) -> str:
    """'2026-12-09 18:10 IST' -> 'Wed 9 Dec 2026, 18:10 IST'."""
    try:
        dt = datetime.strptime(s[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return s
    return f"{fmt_day(s[:10], year=True)}, {dt:%H:%M}{s[16:]}"


def _period(p: str) -> str:
    a, sep, b = p.partition(" to ")
    return f"{fmt_stamp(a + ' IST')[:-4]} to {fmt_stamp(b)}" if sep else p


def _range(r: str) -> str:
    a, sep, rest = r.partition(" to ")
    if not sep:
        return r
    b, _, tz = rest.partition(" ")
    return f"{fmt_day(a, True) if _iso(a) else a} to {fmt_day(b, True) if _iso(b) else b} {tz}".strip()


def annotate(d: Digest) -> list[tuple[str, ActionItem]]:
    """Normalise statuses, fill age / overdue days, and return (ref, item) pairs in display order."""
    as_of = _iso(d.as_of) or max((x for a in d.action_items for x in (_iso(a.raised_on), _iso(a.status_updated_on)) if x),
                                 default=date.today())
    d.as_of = as_of.isoformat()
    for a in d.action_items:
        a.status = "done" if a.status == "closed" else (a.status if a.status in STATUSES else "unclear")
        raised, due = _iso(a.raised_on), _iso(a.due)
        active = a.status in ACTIVE
        a.days_open = (as_of - raised).days if active and raised else None
        a.days_overdue = (as_of - due).days if active and due and due < as_of else None
    refs = [(f"A{i}", a) for i, a in enumerate(d.action_items, 1)]
    return sorted(refs, key=lambda r: (STATUSES.index(r[1].status), -(r[1].days_overdue or 0),
                                       _iso(r[1].due) or date.max, r[1].raised_on))


def _counts(items: list[ActionItem]) -> dict[str, int]:
    return {s: sum(1 for a in items if a.status == s) for s in STATUSES}


def _status_text(a: ActionItem) -> str:
    s = LABEL[a.status].upper()
    return s + (f", {a.days_overdue}d overdue" if a.days_overdue else "")


def _update_text(a: ActionItem) -> str:
    note = a.status_note or "-"
    return f"{fmt_day(a.status_updated_on)}: {note}" if a.status_updated_on else note


def _context(a: ActionItem) -> str:
    return " · ".join(x for x in (a.channel, a.topic) if x)


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) if items else "_None found._"


def to_markdown(d: Digest) -> str:
    refs = annotate(d)
    esc = lambda s: (s or "").replace("|", "/").replace("\n", " ")
    c = _counts(d.action_items)
    overdue = sum(1 for _, a in refs if a.days_overdue)
    glance = "\n".join(f"| {LABEL[s]} | {c[s]}{f' ({overdue} overdue)' if s == 'open' and overdue else ''} |"
                       for s in STATUSES if c[s])
    attention = [
        f"- **{_status_text(a)}** - {esc(a.task)} ({a.owner}"
        + (f", due {fmt_day(a.due)}" if a.due else "") + f") `{r}`"
        for r, a in refs if a.days_overdue or a.status in ("blocked", "unclear")
    ]

    by_owner: dict[str, list] = defaultdict(list)
    for r, a in refs:
        if a.status in ACTIVE:
            by_owner[a.owner].append((r, a))
    open_md = []
    for owner in sorted(by_owner, key=lambda o: (o == "Unassigned", -len(by_owner[o]), o)):
        rows = "\n".join(
            f"| {r} | **{esc(a.task)}**" + (f"<br>_{esc(_context(a))}_" if _context(a) else "")
            + f" | {_status_text(a)} | {fmt_day(a.raised_on)} | {fmt_day(a.due)} | "
            f"{a.days_open if a.days_open is not None else '-'} | {esc(_update_text(a))} |"
            for r, a in by_owner[owner]
        )
        open_md.append(f"### {owner} ({len(by_owner[owner])})\n"
                       "| # | Action | Status | Raised | Due | Days open | Latest update |\n"
                       f"|---|---|---|---|---|---|---|\n{rows}")

    closed = [(r, a) for r, a in refs if a.status not in ACTIVE]
    closed_md = ("| # | Action | Owner | Status | Raised | Closed on | Evidence |\n|---|---|---|---|---|---|---|\n" + "\n".join(
        f"| {r} | {esc(a.task)}" + (f"<br>_{esc(a.channel)}_" if a.channel else "")
        + f" | {a.owner} | {LABEL[a.status]} | {fmt_day(a.raised_on)} | "
        f"{fmt_day(a.status_updated_on)} | {esc(a.status_note) or '-'} |"
        for r, a in closed
    )) if closed else "_None._"
    attention_md = "\n".join(attention) if attention else "_Nothing overdue, blocked or unclear._"
    open_section = "\n\n".join(open_md) if open_md else "_No open actions._"
    notes = "\n".join(f"> {n}" for n in d.notes)
    return f"""# {d.title}

**Report generated:** {fmt_stamp(d.generated_at) if d.generated_at else '-'}  
**Date range requested:** {_range(d.requested_range) if d.requested_range else 'all available messages'}  
**Messages found:** {d.message_count}, from {_period(d.period)}  
**Status as of:** {fmt_day(d.as_of, year=True)} (days open and overdue are counted to this date)  
**Participants:** {', '.join(d.participants)}  
**Method:** {d.method}

{notes}

## Summary
{d.summary}

## Actions at a glance ({len(d.action_items)} total)
| Status | Count |
|---|---|
{glance or '| _No actions found_ | |'}

## Needs attention
{attention_md}

## Open actions by owner
{open_section}

## Done and cancelled
{closed_md}

## Key points
{_bullets(d.key_points)}

## Decisions
{_bullets(d.decisions)}

## Open questions
{_bullets(d.open_questions)}
"""


HTML_STYLE = """
body{font:14px/1.5 system-ui,Segoe UI,sans-serif;margin:0;background:#f6f7f9;color:#1d2330}
main{max-width:1200px;margin:0 auto;padding:24px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 10px}
.meta{color:#5b6475;font-size:13px}.meta b{color:#1d2330;font-weight:600}
.card{background:#fff;border:1px solid #e3e6eb;border-radius:8px;padding:14px 16px}
.tiles{display:flex;gap:10px;flex-wrap:wrap}
.tile{background:#fff;border:1px solid #e3e6eb;border-radius:8px;padding:10px 14px;min-width:110px;cursor:pointer}
.tile.on{outline:2px solid #3b6ef5}.tile .n{font-size:22px;font-weight:600}
table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #e3e6eb;border-radius:8px;overflow:hidden}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid #eef0f3;vertical-align:top}
th{background:#f0f2f5;font-weight:600;font-size:12px;color:#5b6475}
#actions{table-layout:fixed}#actions td{overflow-wrap:break-word}#actions td.ref{padding-right:0;overflow-wrap:normal}
.ctx{color:#6b7385;font-size:12px}.ref{color:#8a91a0;font-size:12px}
.pill{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;white-space:nowrap}
.pill.blocked{background:#fde2e1;color:#b42318}.pill.open{background:#fff1d6;color:#9a5b00}
.pill.in_progress{background:#dde9ff;color:#1d4ed8}.pill.unclear{background:#eceef2;color:#4b5263}
.pill.done{background:#dcf5e3;color:#16703a}.pill.cancelled{background:#eceef2;color:#6b7385;text-decoration:line-through}
.pill.late{background:#b42318;color:#fff}
tr.done td,tr.cancelled td{color:#6b7385}
.bar{display:flex;gap:10px;margin:0 0 10px}.bar input,.bar select{padding:6px 8px;border:1px solid #cfd4dc;border-radius:6px}
ul{margin:0;padding-left:20px}
"""

HTML_SCRIPT = """
const rows=[...document.querySelectorAll('#actions tbody tr')];let st='';
function apply(){const q=document.getElementById('q').value.toLowerCase(),o=document.getElementById('owner').value;
rows.forEach(r=>{r.style.display=(!st||r.dataset.s===st)&&(!o||r.dataset.o===o)&&r.textContent.toLowerCase().includes(q)?'':'none'});}
document.querySelectorAll('.tile').forEach(t=>t.onclick=()=>{st=st===t.dataset.s?'':t.dataset.s;
document.querySelectorAll('.tile').forEach(x=>x.classList.toggle('on',x.dataset.s===st&&!!st));apply();});
document.getElementById('q').oninput=apply;document.getElementById('owner').onchange=apply;
"""


def to_html(d: Digest) -> str:
    refs = annotate(d)
    e = lambda s: html.escape(str(s or ""))
    c = _counts(d.action_items)
    overdue = sum(1 for _, a in refs if a.days_overdue)
    tiles = "".join(f'<div class="tile" data-s="{s}"><div class="n">{c[s]}</div><span class="pill {s}">{LABEL[s]}</span>'
                    + (f' <span class="pill late">{overdue} overdue</span>' if s == "open" and overdue else "")
                    + "</div>" for s in STATUSES if c[s])
    owners = sorted({a.owner for a in d.action_items})
    rows = "".join(
        f'<tr class="{a.status}" data-s="{a.status}" data-o="{e(a.owner)}">'
        f'<td class="ref">{r}</td>'
        f'<td><b>{e(a.task)}</b>' + (f'<div class="ctx">{e(_context(a))}</div>' if _context(a) else "") + "</td>"
        f"<td>{e(a.owner)}</td>"
        f'<td><span class="pill {a.status}">{LABEL[a.status]}</span>'
        + (f' <span class="pill late">{a.days_overdue}d overdue</span>' if a.days_overdue else "") + "</td>"
        f"<td>{e(fmt_day(a.raised_on))}</td><td>{e(fmt_day(a.due))}</td>"
        f'<td>{a.days_open if a.days_open is not None else "-"}</td>'
        f'<td><span class="ref">{e(fmt_day(a.status_updated_on))}</span> {e(a.status_note)}</td></tr>'
        for r, a in refs
    )
    lst = lambda xs: "<ul>" + "".join(f"<li>{e(x)}</li>" for x in xs) + "</ul>" if xs else "<p><i>None found.</i></p>"
    notes = "".join(f"<p class='meta'>{e(n)}</p>" for n in d.notes)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(d.title)}</title>
<style>{HTML_STYLE}</style></head><body><main>
<h1>{e(d.title)}</h1>
<div class="meta"><b>Generated</b> {e(fmt_stamp(d.generated_at) if d.generated_at else '-')} &middot;
<b>Range</b> {e(_range(d.requested_range) if d.requested_range else 'all messages')} &middot;
<b>Messages</b> {d.message_count}, {e(_period(d.period))} &middot;
<b>Status as of</b> {e(fmt_day(d.as_of, year=True))}<br>
<b>Participants</b> {e(', '.join(d.participants))} &middot; <b>Method</b> {e(d.method)}</div>
{notes}
<h2>Summary</h2><div class="card">{e(d.summary)}</div>
<h2>Actions ({len(d.action_items)})</h2>
<div class="tiles">{tiles}</div><br>
<div class="bar"><input id="q" placeholder="Search actions" size="30">
<select id="owner"><option value="">All owners</option>{''.join(f'<option>{e(o)}</option>' for o in owners)}</select></div>
<table id="actions"><colgroup><col style="width:5%"><col style="width:26%"><col style="width:12%">
<col style="width:11%"><col style="width:8%"><col style="width:8%"><col style="width:6%"><col style="width:24%"></colgroup><thead><tr><th>#</th><th>Action</th><th>Owner</th><th>Status</th><th>Raised</th><th>Due</th>
<th>Days open</th><th>Latest update</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Key points</h2><div class="card">{lst(d.key_points)}</div>
<h2>Decisions</h2><div class="card">{lst(d.decisions)}</div>
<h2>Open questions</h2><div class="card">{lst(d.open_questions)}</div>
</main><script>{HTML_SCRIPT}</script></body></html>
"""


def write_all(d: Digest, msgs: list[Message], out_dir: Path, stem: str = "") -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sfx = f"_{stem}" if stem else ""
    paths = []
    refs = annotate(d)

    p = out_dir / f"digest{sfx}.md"
    p.write_text(to_markdown(d), encoding="utf-8")
    paths.append(p)

    p = out_dir / f"digest{sfx}.html"
    p.write_text(to_html(d), encoding="utf-8")
    paths.append(p)

    p = out_dir / f"digest{sfx}.json"
    p.write_text(json.dumps(asdict(d), indent=2, ensure_ascii=False), encoding="utf-8")
    paths.append(p)

    p = out_dir / f"action_items{sfx}.csv"
    with p.open("w", newline="", encoding="utf-8-sig") as f:  # BOM so Excel reads UTF-8
        w = csv.writer(f)
        w.writerow(["#", "Status", "Days overdue", "Owner", "Action", "Chat", "Discussion", "Raised on", "Due", "Days open",
                    "Status updated on", "Status note", "Confidence", "Raised by", "Source time (IST)",
                    "Source message ID", "Status message ID"])
        for r, a in refs:
            w.writerow([r, LABEL[a.status], a.days_overdue or "", a.owner, a.task, a.channel, a.topic, a.raised_on, a.due,
                        "" if a.days_open is None else a.days_open, a.status_updated_on, a.status_note,
                        a.confidence, a.source_sender, a.source_time, a.source_message_id, a.status_message_id])
    paths.append(p)

    p = out_dir / f"transcript{sfx}.csv"
    with p.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Timestamp (original)", "Timestamp (IST)", "Sender", "Sender ID", "Message", "Message ID",
                    "Channel ID", "Thread root ID", "Edited", "Deleted", "Has files"])
        for m in msgs:
            w.writerow([m.timestamp_raw, m.local().strftime("%Y-%m-%d %H:%M:%S"), m.sender, m.sender_id, m.text,
                        m.id, m.channel_id, m.thread_root_id, m.edited, m.deleted, m.has_files])
    paths.append(p)
    return paths
