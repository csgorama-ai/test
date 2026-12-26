"""One-off 2026-12-25: save every earlier real recipient (status 'sent') as a contact (college + person, synced to
the phone). Sends nothing. Skips numbers given with --skip. Stops before --stop-at (HH:MM) so it never meets a
WhatsApp run. Human pace: 45-90 s between contacts.
python3 _probe/backfill_contacts.py --skip 7909053541,7893050101 --stop-at 14:08"""
import argparse, random, sys, time
sys.path.insert(0, ".")
import send_posters as S

ap = argparse.ArgumentParser()
ap.add_argument("--skip", default="")
ap.add_argument("--stop-at", default="14:08")
a = ap.parse_args()
skip = {x.strip() for x in a.skip.split(",") if x.strip()}
con = S.db()
rows = [r for r in con.execute("select phone, name, college from sent where test=0 and status='sent' "
                               "group by phone order by max(at)").fetchall() if r[0] not in skip]
print(len(rows), "to save")
d = S.open_edge()
try:
    S.wait_ready(d)
    for i, (ph, name, college) in enumerate(rows, 1):
        if time.strftime("%H:%M") >= a.stop_at:
            print(f"stop time {a.stop_at} reached - {len(rows) - i + 1} left"); break
        t = {"phone": ph, "name": name, "college": college}
        r = S.open_chat(d, ph)
        if r:
            print(f"[{i}] {ph[:2]}*****{ph[-3:]}: chat did not open ({r})")
        else:
            S.pause(4, 8)
            print(f"[{i}] {ph[:2]}*****{ph[-3:]}: {S.save_contact(d, t)}")
        if i < len(rows):
            time.sleep(random.uniform(45, 90))
finally:
    S.close_edge(d)
