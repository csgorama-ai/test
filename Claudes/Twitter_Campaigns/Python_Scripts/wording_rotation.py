"""Fixed rotation of clearly different tweet wordings per campaign (user 2026-12-16).

User: "two consecutive posts having the same content doesn't look good ... generate 30-50 variants using the NVIDIA
keys and rotate them; once all are used, start from the beginning again."

- `build(campaign_id, n=50)`: picks n wordings from the campaign's prepared pool that were made with the NVIDIA keys,
  no two more than MAX_SIMILAR alike (difflib on the text without @handles) and no two with the same first 4
  words, and orders them so that each one is as
  different as possible from the one before. Stored in table `wording_rotation` (Database/campaigns.db).
- `next_wording(campaign_id)`: the wording at the current position; `advance(campaign_id)` after a POSTED tweet moves
  to the next one and wraps to position 1 after the last. A failed tweet keeps the position (same wording next time).
- New NVIDIA wordings: when the keys work again, `prepare_wordings.py` refills the pool and `build()` can be re-run.
Usage: python3 wording_rotation.py --build internsafar_cascade_to_colleges [--n 50]   |   --show <campaign_id>
"""
from __future__ import annotations

import argparse
import difflib
import re
import sqlite3
import sys
from datetime import datetime

from campaign_paths import DB_PATH

MAX_SIMILAR = 0.55
NVIDIA_SOURCE = re.compile(r"key\d+\.json|nvidia", re.I)


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.execute("""create table if not exists wording_rotation (campaign_id text, position integer, prepared_id integer,
                   body_template text, llm_source text, built_at text, primary key (campaign_id, position))""")
    con.execute("""create table if not exists wording_rotation_state (campaign_id text primary key, next_position
                   integer, laps integer default 0)""")
    return con


def _norm(s: str) -> str:
    return re.sub(r"@\w+|\{HANDLE\}|\s+", " ", (s or "").lower()).strip()


def _opening(s: str, words: int = 4) -> str:
    """First words, e.g. 'a crucial link is' - two tweets starting the same way look repeated (16 Dec #656 / #657)."""
    return " ".join(re.findall(r"[a-z']+", _norm(s))[:words])


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


def build(campaign_id: str, n: int = 50) -> int:
    con = _db()
    rows = con.execute("select id, body_template, llm_source from prepared_wordings where campaign_id = ? order by id",
                       (campaign_id,)).fetchall()
    picked = []
    for i, body, src in rows:
        if not NVIDIA_SOURCE.search(src or "") or not (body or "").strip():
            continue
        if _opening(body) in {_opening(x) for _, x, _ in picked}:
            continue                                         # same first words as one already picked
        if all(_ratio(body, b) < MAX_SIMILAR for _, b, _ in picked):
            picked.append((i, body, src))
        if len(picked) >= n:
            break
    if not picked:
        return 0
    order = [picked.pop(0)]                                  # each next one = least like the one before
    while picked:
        j = min(range(len(picked)), key=lambda k: _ratio(order[-1][1], picked[k][1]))
        order.append(picked.pop(j))
    now = datetime.now().isoformat(timespec="seconds")
    con.execute("delete from wording_rotation where campaign_id = ?", (campaign_id,))
    con.executemany("insert into wording_rotation values (?,?,?,?,?,?)",
                    [(campaign_id, pos, i, body, src, now) for pos, (i, body, src) in enumerate(order, 1)])
    con.execute("insert or replace into wording_rotation_state values (?, 1, 0)", (campaign_id,))
    con.commit()
    return len(order)


def next_wording(campaign_id: str):
    """(position, prepared_id, body_template, llm_source) or None when the campaign has no rotation."""
    con = _db()
    st = con.execute("select next_position from wording_rotation_state where campaign_id = ?", (campaign_id,)).fetchone()
    if not st:
        return None
    row = con.execute("select position, prepared_id, body_template, llm_source from wording_rotation "
                      "where campaign_id = ? and position = ?", (campaign_id, st[0])).fetchone()
    if row is None:                                          # rotation shorter than the pointer: wrap
        row = con.execute("select position, prepared_id, body_template, llm_source from wording_rotation "
                          "where campaign_id = ? order by position limit 1", (campaign_id,)).fetchone()
    return row


def advance(campaign_id: str) -> None:
    con = _db()
    total = con.execute("select count(*) from wording_rotation where campaign_id = ?", (campaign_id,)).fetchone()[0]
    st = con.execute("select next_position, laps from wording_rotation_state where campaign_id = ?",
                     (campaign_id,)).fetchone()
    if not st or not total:
        return
    pos, laps = st[0] + 1, st[1]
    if pos > total:
        pos, laps = 1, laps + 1                              # all used: start again from the beginning
    con.execute("update wording_rotation_state set next_position = ?, laps = ? where campaign_id = ?",
                (pos, laps, campaign_id))
    con.commit()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", metavar="CAMPAIGN_ID")
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--show", metavar="CAMPAIGN_ID")
    a = ap.parse_args()
    if a.build:
        print(f"rotation for {a.build}: {build(a.build, a.n)} wordings")
    cid = a.build or a.show
    if cid:
        con = _db()
        st = con.execute("select next_position, laps from wording_rotation_state where campaign_id = ?", (cid,)).fetchone()
        print(f"next position: {st[0] if st else '-'}  laps completed: {st[1] if st else '-'}")
        for pos, body in con.execute("select position, body_template from wording_rotation where campaign_id = ? "
                                     "order by position", (cid,)):
            print(f"{pos:3d}. {_norm(body)[:110]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
