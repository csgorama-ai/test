# 2026-12-29 one-off (user): save the 5 contacts messaged 28-29 Dec that were not saved (no college name).
# Uses the fixed contact_name() (person / page name + (email domain)). Opens each chat, saves the contact, human pace
# (6-15 s per page load, 60-150 s between contacts). Sends nothing. Stops before the 13:08 WhatsApp run.
import re, sqlite3, sys, time, random
sys.argv = ["x"]
import importlib.util
spec = importlib.util.spec_from_file_location("sp", "/Volumes/Seagate/Claudes/WhatsApp_Posters/send_posters.py")
sp = importlib.util.module_from_spec(spec); spec.loader.exec_module(sp)

con = sqlite3.connect(sp.DB)
rows = con.execute("select phone, name, college, email from sent where test=0 and status='sent' and id in (86,87,88,89,90) order by id").fetchall()
d = sp.open_edge()
try:
    for i, (phone, name, college, email) in enumerate(rows):
        if time.strftime("%H:%M") >= "13:00":
            sp.log("backfill: stopped at 13:00 (WhatsApp run at 13:08)"); break
        if i:
            time.sleep(random.uniform(60, 150))
        t = {"phone": phone, "name": name, "college": college or "", "email": email or ""}
        try:
            d.title
        except Exception:                           # Edge connection lost - attach again (WhatsApp stays open)
            sp.log("backfill: Edge connection lost - attaching again"); time.sleep(random.uniform(6, 15)); d = sp.open_edge()
        r = sp.open_chat(d, phone)
        if r:
            sp.log(f"backfill {phone[:2]}*****{phone[-3:]} {name[:30]}: chat not ready ({r})"); continue
        ok, hdr = sp.chat_matches(d, phone)
        if not ok:
            sp.log(f"backfill {phone[:2]}*****{phone[-3:]}: wrong chat open ({hdr[:40]}) - skipped"); continue
        try:
            sp.log(f"backfill {phone[:2]}*****{phone[-3:]} {name[:30]}: contact " + sp.save_contact(d, t))
        except Exception as e:  # noqa: BLE001
            sp.log(f"backfill {phone[:2]}*****{phone[-3:]}: script error {str(e).splitlines()[0][:80]}")
finally:
    time.sleep(random.uniform(20, 40))
    sp.close_edge(d)
