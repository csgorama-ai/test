"""Save ONE already-messaged contact with save_contact() (real save, sends nothing).
python3 _probe/_test_save_contact.py 7909053541"""
import sys; sys.path.insert(0, ".")
import send_posters as S
con = S.db()
ph = sys.argv[1]
row = con.execute("select name, college from sent where phone=? and status='sent' order by id desc limit 1", (ph,)).fetchone()
t = {"phone": ph, "name": row[0], "college": row[1]}
print("will save as:", S.contact_name(t))
d = S.open_edge()
try:
    S.wait_ready(d); print("open:", S.open_chat(d, ph) or "ok"); S.pause(6, 10)
    print("result:", S.save_contact(d, t))
finally:
    S.close_edge(d)
