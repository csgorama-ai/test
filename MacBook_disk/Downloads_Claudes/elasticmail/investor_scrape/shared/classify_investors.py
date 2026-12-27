"""Sort scraped organisations into investor / incubator-accelerator / not an investor (DeepSeek, from name + website
+ the search it came from). Writes table `classification` in the country DB; never deletes anything.

    python3 classify_investors.py ../India/data/investors_india.db          # classify everything not yet classified
    python3 classify_investors.py ../India/data/investors_india.db --report # counts only

Classes: investor (VC, angel network, seed fund, family office, corporate VC, impact fund, PE that invests in startups),
         incubator (incubator / accelerator / innovation hub that funds or supports startups),
         other (law firm, accountant, article / list page, coworking, real estate, bank, mutual fund, anything else).
Also: based_in (country of the organisation as far as can be told) and confidence.
Uses the DeepSeek key through ATS/shared/llm_answer.py (llm_chat). One call per 25 organisations.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, "/Volumes/Seagate/Claudes/ATS")
from shared.llm_answer import llm_chat  # noqa: E402

SYSTEM = ("You classify organisations found by web search for a founder who wants startup funding. For each item reply "
          "with its class: 'investor' (venture capital, angel investor network, seed fund, family office that invests, "
          "corporate venture capital, impact investor, private equity that invests in startups), 'incubator' (startup "
          "incubator, accelerator, innovation hub / technology business incubator), or 'other' (law firm, accountant, "
          "consultant, article / blog / list page, news site, coworking space, real estate, bank, mutual fund, "
          "government scheme page, anything else). Judge from name and domain; when unsure use 'other'. "
          "Also give based_in (country of the organisation, or 'unknown') and confidence (high/medium/low). "
          'Reply JSON only: {"items": [{"id": <id>, "class": "...", "based_in": "...", "confidence": "..."}]}')


def main() -> int:
    db = Path(sys.argv[1]).resolve()
    con = sqlite3.connect(db)
    con.execute("""create table if not exists classification (company_id integer primary key, class text,
                   based_in text, confidence text, classified_at text)""")
    if "--report" not in sys.argv:
        rows = con.execute("""select c.id, c.name, c.domain, coalesce(c.industry, ''), (select count(*) from emails e where e.company_id = c.id)
                              from companies c where c.id not in (select company_id from classification) order by c.id""").fetchall()
        print(f"{len(rows)} organisations to classify")
        for i in range(0, len(rows), 25):
            batch = rows[i:i + 25]
            user = "\n".join(f'{r[0]} | {r[1][:110]} | {r[2]} | found by search: {r[3]}' for r in batch)
            try:
                raw = llm_chat(SYSTEM, user, critical=True, max_tokens=2500, json_mode=True)
                items = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))["items"]
            except Exception as e:
                print("  batch failed:", str(e)[:120]); time.sleep(10); continue
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            for it in items:
                try:
                    con.execute("insert or replace into classification values (?,?,?,?,?)",
                                (int(it["id"]), str(it.get("class", "other")).lower(), it.get("based_in", ""),
                                 it.get("confidence", ""), now))
                except Exception:
                    pass
            con.commit()
            print(f"  {min(i + 25, len(rows))}/{len(rows)} classified")
            time.sleep(2)
    print("\nclass       orgs  with email  emails")
    for cls, n, ne, em in con.execute("""select k.class, count(*), sum(case when x.n > 0 then 1 else 0 end), sum(x.n)
            from classification k join (select c.id, (select count(*) from emails e where e.company_id = c.id) n from companies c) x
            on x.id = k.company_id group by k.class order by 2 desc"""):
        print(f"{cls:10s} {n:5d} {ne:11d} {em:7d}")
    print("\ninvestor + incubator by country (based_in):")
    for b, n in con.execute("""select based_in, count(*) from classification where class in ('investor','incubator')
                               group by 1 order by 2 desc limit 12"""):
        print(f"  {b or 'unknown':20s} {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
