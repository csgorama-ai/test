"""
WhatsApp poster sender (user 2026-12-21) - WhatsApp Web in Microsoft Edge, own profile
~/Downloads/Claudes/WhatsApp_Posters/edge_profile, port 9244 (linked to Sandeep's WhatsApp by QR).

One message = the poster image with the text from posters/<name>_message.txt as its caption.
Human pace (user rule): scroll the chat list and pause before every message, 4-6 min between messages,
0.6-1.8 s before clicks, 3-7 s after each step, typing key by key (60-140 ms).
Pop-ups: known ones are closed with their own button; an UNKNOWN dialog -> screenshot to Telegram and that
message is NOT sent. Logged out (QR code) -> stop, Telegram ACTION.
Every send is recorded in data/sent.db; a number is never sent the same poster twice.

    python3 send_posters.py --test 9860090620        # one message to this number (on-demand test)
    python3 send_posters.py --max 5                  # (later) colleges from the input CSV
Log: logs/send_<time>.log; screenshots logs/shots/
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, random, re, sqlite3, subprocess, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROFILE = Path.home() / "Downloads" / "Claudes" / "WhatsApp_Posters" / "edge_profile"
PORT = 9244
EDGE = "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
POSTER = HERE / "posters" / "GPT_Guru_light_v5_prizelabel2_hires_08-43_portrait.png"   # 2026-12-22: hi-res source (script uploads get compressed)
MESSAGE = HERE / "posters" / "GPT_Guru_message.txt"              # generic: "Dear Sir/Ma'am,"
MESSAGE_NAMED = HERE / "posters" / "GPT_Guru_message_named.txt"  # 2026-12-25 user: "Dear Professor {name}," when the name is a person's


ORG_WORDS = re.compile(r"\b(training|placement|placements|cell|office|campus|drive|college|university|institute|school|"
                       r"academy|prospects|team|department|dept|admin|hr|tpo|recruit\w*|career\w*|official|group|club|"
                       r"b\.?tech|mba|info|contact|support|students?|i+t|nit|bits|vit|srm|mit|iim|aiims|amity|lpu|govt|pvt|ltd|una)\b", re.I)


def person_name(raw: str) -> str:
    """The contact's name if it is clearly a person's name, else ''. Titles are dropped ("Professor" is added)."""
    n = re.sub(r"\(.*?\)", " ", raw or "")
    n = re.sub(r"^\s*(dr|prof|professor|mr|mrs|ms|miss|er|sir)\b\.?\s*", "", n, flags=re.I)
    n = re.sub(r"\s+", " ", n).strip(" .,-")
    if not n or ORG_WORDS.search(n) or re.search(r"[\d@/&|…]|\.\.\.", n):
        return ""
    words = n.split(" ")
    if not 1 <= len(words) <= 4:
        return ""
    if n.isupper() and all(len(w.strip(".")) >= 3 for w in words if "." not in w):   # "RAJESH CHOPRA" -> "Rajesh Chopra"
        words = [w if "." in w or len(w) <= 2 else w.capitalize() for w in words]
    for w in words:
        if not re.fullmatch(r"[A-Za-z](?:[A-Za-z'.-]*[A-Za-z.])?", w):
            return ""
        if len(w) >= 3 and w.isupper() and "." not in w:   # an acronym (SBS, IIT ...) - not a person
            return ""
    if not any(len(w.strip(".")) >= 3 for w in words):
        return ""
    return " ".join(words)


VIS_BTN_JS = """const re = new RegExp(arguments[0], 'i');
  return [...document.querySelectorAll('button,[role=button],div[tabindex]')].filter(e => (e.offsetWidth || e.offsetHeight))
    .find(e => re.test(((e.innerText || '').trim().split('\\n')[0] || e.getAttribute('aria-label') || e.getAttribute('title') || '').trim())) || null;"""


def contact_name(t: dict) -> tuple[str, str]:
    """(first name, last name) for the saved contact: the college first, then the person's name in brackets."""
    college = re.sub(r"\s+", " ", (t.get("college") or "")).strip(" ,.-")
    college = re.sub(r"^(and|&|of|the)\s+", "", college, flags=re.I).strip(" ,.-")   # "and Internship Cell, ..." fragment
    if not college or college.lower() in ("not clear", "unknown", "-"):
        # 2026-12-29 (user): contacts without a college name were not saved at all. Now: First name = the person /
        # page name from the CSV, Last name = (email domain), e.g. "Vijay Kumar S" "(dsu.edu.in)".
        who = re.sub(r"\s+", " ", (t.get("name") or "")).strip(" ,.-").replace("...", "").strip(" ,.-")
        if not who:
            return "", ""
        mail = (t.get("email") or "").strip().lower()
        dom = mail.split("@", 1)[1] if "@" in mail else ""
        dom = "" if dom in ("gmail.com", "yahoo.com", "yahoo.co.in", "outlook.com", "hotmail.com", "rediffmail.com") else dom
        return who[:60], (f"({dom})" if dom else "")
    person = person_name(t.get("name", ""))
    return college[:60], (f"({person})" if person else "")


SYNC_JS = """const c = document.querySelector('input[type=checkbox][aria-label="Sync contact to phone"]');
  if (!c) return 'missing';
  if (arguments[0] && !c.checked) { (c.closest('label,[role=switch],div[tabindex]') || c).click(); }
  return c.checked ? 'on' : 'off';"""


def sync_to_phone(d) -> bool:
    """Turn the form's 'Sync contact to phone' switch on (contact also goes to the phone's address book)."""
    if d.execute_script(SYNC_JS, False) == "on":
        return True
    for _ in range(2):
        d.execute_script(SYNC_JS, True); time.sleep(1.2)
        st = d.execute_script(SYNC_JS, False)
        if st == "on":
            return True
        box = find(d, ['input[type=checkbox][aria-label="Sync contact to phone"]'], 3)
        if box:
            d.execute_script("arguments[0].click();", box); time.sleep(1.2)
            if d.execute_script(SYNC_JS, False) == "on":
                return True
    return False


def save_contact(d, t: dict) -> str:
    """After a sent message: chat header -> Contact info -> Add -> First name = college, Last name = (person).
    'Sync contact to phone' is left as WhatsApp shows it (off = saved in WhatsApp only). Returns what happened.
    Probe 25 Dec (_probe/_probe_add_contact.py): the form has First name / Last name (contenteditable), the number
    already filled in, the sync switch, and a Save contact button."""
    first, last = contact_name(t)
    if not first:
        return "not saved (no college name)"
    pause(3, 7)
    hdr = find(d, ['#main header [title]', '#main header span[dir=auto]', '#main header'], 10)
    if not hdr:
        return "not saved (no chat header)"
    safe_click(d, hdr); pause(6, 10)
    add = d.execute_script(VIS_BTN_JS, r"^add$")
    if not add:
        d.execute_script("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))")
        return "not saved (already a contact - no Add button)"
    pause(0.6, 1.8); safe_click(d, add); pause(3, 7)

    def fill(label: str, value: str) -> bool:
        box = find(d, [f'div[contenteditable="true"][aria-label="{label}"]', f'[aria-label="{label}"]'], 10)
        if not box:
            return False
        safe_click(d, box); pause(0.6, 1.2)
        # 2026-12-29: the click did not always move the cursor (29 Dec: the last name was typed into the First name
        # box) - focus the box itself and check it has the focus before typing.
        for _ in range(3):
            d.execute_script("arguments[0].focus();", box)
            if d.execute_script("return document.activeElement === arguments[0] || arguments[0].contains(document.activeElement);", box):
                break
            safe_click(d, box); pause(0.6, 1.2)
        else:
            return False
        if norm(box.get_attribute("innerText") or "") and not cdp_clear(d, box):
            # 2026-12-29: WhatsApp pre-fills the person's own profile name (29 Dec: in Telugu) and Backspace is dropped;
            # select the whole box - the first typed character replaces the old text (same fix as the message drafts)
            d.execute_script("""const b = arguments[0]; b.focus();
                const r = document.createRange(); r.selectNodeContents(b);
                const s = window.getSelection(); s.removeAllRanges(); s.addRange(r);""", box)
            time.sleep(0.4)
        for ch in value:                                  # key by key, human speed
            cdp_type_char(d, ch); time.sleep(random.uniform(0.06, 0.14))
        pause(0.8, 1.5)
        return norm(box.get_attribute("innerText") or "") == norm(value)

    if not fill("First name", first):
        shot(d, "contact_first_name")
        return "not saved (first name could not be typed)"
    if last and not fill("Last name", last):
        shot(d, "contact_last_name")
        return "not saved (last name could not be typed)"
    pause(3, 7)
    if not sync_to_phone(d):                              # 2026-12-25 user: also in the phone's address book
        shot(d, "contact_sync_off")
        return "not saved (the 'Sync contact to phone' switch could not be turned on)"
    pause(0.6, 1.8)
    save = d.execute_script(VIS_BTN_JS, r"^save contact$|^save$")
    if not save:
        shot(d, "contact_no_save_button")
        return "not saved (no Save button)"
    pause(0.6, 1.8); safe_click(d, save)
    ok = False
    for _ in range(12):                                   # WhatsApp shows "<name> was added to your contacts"
        time.sleep(1)
        if "added to your contacts" in (d.execute_script("return document.body.innerText") or ""):
            ok = True; break
    shot(d, "contact_saved" if ok else "contact_unconfirmed")
    pause(3, 6)
    close = d.execute_script(VIS_BTN_JS, r"^close$")      # close the Contact info panel
    if close:
        safe_click(d, close)
    full = f"{first} {last}".strip()
    return f"saved as '{full}'" if ok else f"Save pressed for '{full}', but no confirmation seen - check"


def message_for(t: dict) -> tuple[str, str]:
    """(text, template file name) for this recipient: named template when the name is reliable."""
    name = person_name(t.get("name", ""))
    if name and MESSAGE_NAMED.exists():
        return MESSAGE_NAMED.read_text(encoding="utf-8").strip().replace("{name}", name), MESSAGE_NAMED.name
    return MESSAGE.read_text(encoding="utf-8").strip(), MESSAGE.name
# 2026-12-23 (user): the portfolio link goes as its OWN message after the main text, so WhatsApp shows its link preview
# (inside the long text only the LinkedIn preview shows). Empty / missing file = no follow-up message.
FOLLOWUP = HERE / "posters" / "GPT_Guru_followup.txt"
DB = HERE / "data" / "sent.db"
SHOTS = HERE / "logs" / "shots"
LOG = HERE / "logs" / f"send_{time.strftime('%Y%m%d_%H%M%S')}.log"
GAP = (240, 360)
# the commit points: once Send / Enter is pressed a message may exist - then nothing is ever sent again automatically
COMMIT = {"poster": False, "text": False}                 # seconds between two messages (4-6 min)


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def pause(a, b):
    time.sleep(random.uniform(a, b))


def telegram(title, body, shot: Path | None = None):
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram, telegram_photo
        _telegram(title, body)
        if shot and shot.exists():
            telegram_photo(str(shot), title)
    except Exception as e:
        log(f"(Telegram not sent: {e})")


def shot(d, name) -> Path:
    SHOTS.mkdir(parents=True, exist_ok=True)
    p = SHOTS / f"{time.strftime('%Y%m%d_%H%M%S')}_{name}.png"
    try:
        d.save_screenshot(str(p))
    except Exception:
        pass
    return p


def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("create table if not exists sent (id integer primary key, at text, phone text, name text, college text,"
              " poster text, status text, detail text, test integer default 0)")
    have = {r[1] for r in c.execute("pragma table_info(sent)")}
    for col in ("email", "profile_url", "message_file"):          # 2026-12-22: real recipients
        if col not in have:
            c.execute(f"alter table sent add column {col} text")
    c.commit()
    return c


# ---------------------------------------------------------------- browser
def cdp_up() -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=2).read(); return True
    except Exception:
        return False


def edge_running() -> bool:
    return subprocess.run(["pgrep", "-f", "--", f"--user-data-dir={PROFILE}"], capture_output=True).returncode == 0


def wait_edge_gone(limit=40):
    """2026-12-22: a run that starts while the previous Edge is still quitting loses its window (invalid session id).
    Wait until no Edge uses this profile any more; stop it if it hangs."""
    for _ in range(limit):
        if not edge_running():
            return
        time.sleep(1)
    subprocess.run(["pkill", "-f", "--", f"--user-data-dir={PROFILE}"], capture_output=True)
    time.sleep(3)



def edge_diag() -> str:
    """2026-12-25: what is left when the connection drops - is this Edge still running, which tabs does it have?"""
    alive = edge_running()
    try:
        tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=3).read())
        t = "; ".join(f"{x.get('type')}:{(x.get('url') or '')[:40]}" for x in tabs)[:300]
    except Exception as e:
        t = f"no answer on port {PORT} ({str(e)[:60]})"
    return f"Edge running: {alive}; tabs: {t or 'none'}"

def open_edge():
    if not cdp_up():
        wait_edge_gone()
        log("starting the WhatsApp Edge")
        subprocess.Popen([EDGE, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}", "--no-first-run",
                          "--disk-cache-size=52428800", "--media-cache-size=10485760",   # 2026-12-25: fewer disk writes
                          "--no-default-browser-check", "--hide-crash-restore-bubble", "https://web.whatsapp.com/"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            if cdp_up():
                break
            time.sleep(1)
        pause(8, 12)
    from selenium import webdriver
    from selenium.webdriver.edge.options import Options
    o = Options(); o.add_experimental_option("debuggerAddress", f"127.0.0.1:{PORT}")
    d = webdriver.Edge(options=o)
    keep = None
    for h in list(d.window_handles):            # one WhatsApp tab, the others closed
        d.switch_to.window(h)
        if keep is None and "web.whatsapp.com" in (d.current_url or ""):
            keep = h
    for h in list(d.window_handles):
        if h != keep and (keep or h != d.window_handles[0]):
            try:
                d.switch_to.window(h); d.close()
            except Exception:
                pass
    d.switch_to.window(keep or d.window_handles[0])
    try:
        d.execute_cdp_cmd("Page.bringToFront", {})
    except Exception:
        pass
    if "web.whatsapp.com" not in (d.current_url or ""):
        d.get("https://web.whatsapp.com/"); pause(8, 12)
    return d


def close_edge(d):
    try:
        d.execute_cdp_cmd("Browser.close", {})     # a normal close, never a sudden kill right after a send
    except Exception:
        pass
    wait_edge_gone()                      # a normal close first; the profile's processes must be gone before we return


# ---------------------------------------------------------------- page state
STATE_JS = """
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
const qr = document.querySelector('canvas[aria-label*="Scan" i], div[data-ref] canvas, [data-testid="qrcode"]');
const list = document.querySelector('#pane-side, [aria-label="Chat list"], div[role="grid"][aria-label*="chat" i]');
const dlg = [...document.querySelectorAll('[role="dialog"], div[data-animate-modal-popup="true"]')].filter(vis);
const dtext = dlg.map(x => (x.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 300));
const composer = [...document.querySelectorAll('footer div[contenteditable="true"]')].filter(vis).length > 0;
return {qr: vis(qr), list: vis(list), dialogs: dtext, composer: composer, url: location.href,
        body: (document.body ? document.body.innerText : '').slice(0, 1500)};
"""
# known pop-ups: (text in the dialog, button to press). Anything else is "unknown" -> not sent.
KNOWN = [
    (r"what.s new on whatsapp web", r"^(continue|ok|got it)$"),
    (r"now you can make voice and video calls|voice and video calls on whatsapp web", r"^(close|dismiss|ok|got it)$"),
    (r"whatsapp is open in another window|use whatsapp in this window|use here", r"^use here$"),
    (r"turn on (desktop )?notifications|get notified", r"^(not now|close|dismiss)$"),
    (r"update (available|whatsapp)|new version", r"^(not now|later|close|ok)$"),
    (r"keep (me )?signed in|stay logged in", r"^(ok|continue|yes)$"),
    (r"tip|did you know|try the new", r"^(ok|got it|close|not now)$"),
    (r"(try|download) (the )?whatsapp (for|app)|get the (mac|windows) app", r"^(not now|close|no thanks)$"),
]
CLICK_JS = """
const rx = new RegExp(arguments[0], 'i'), drx = new RegExp(arguments[1], 'i');
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
for (const d of [...document.querySelectorAll('[role="dialog"], div[data-animate-modal-popup="true"]')].filter(vis)) {
  if (!drx.test(d.innerText || '')) continue;
  const btns = [...d.querySelectorAll('button, div[role="button"]')].filter(vis);
  const b = btns.find(x => rx.test((x.innerText || x.getAttribute('aria-label') || x.getAttribute('title') || '').trim()));
  if (b) { b.click(); return true; }
  // a KNOWN tip whose only control is an X with no label (2026-12-21: the 'voice and video calls' tip)
  if (btns.length === 1 && !(btns[0].innerText || '').trim()) { btns[0].click(); return true; }
}
return false;"""


def handle_popups(d, step: str) -> str:
    """'' = clear; 'unknown: <text>' = a dialog we do not know (nothing clicked)."""
    for _ in range(12):
        st = d.execute_script(STATE_JS)
        if not st["dialogs"]:
            return ""
        if all(re.search(r"starting chat|loading|connecting", t, re.I) for t in st["dialogs"]):
            time.sleep(3)                             # WhatsApp's own loading notice: wait, do not click
            continue
        handled = False
        for dtext, btn in KNOWN:
            if any(re.search(dtext, t, re.I) for t in st["dialogs"]):
                pause(0.6, 1.8)
                if d.execute_script(CLICK_JS, btn, dtext):
                    log(f"   closed a pop-up ({dtext.split('|')[0]}) at '{step}'")
                    handled = True
                    pause(2, 4)
                    break
        if not handled:
            return "unknown: " + " | ".join(st["dialogs"])[:300]
    return ""


def wait_ready(d, timeout=60) -> str:
    """'ok' / 'logged_out' / 'timeout'"""
    end = time.time() + timeout
    while time.time() < end:
        st = d.execute_script(STATE_JS)
        if st["qr"]:
            return "logged_out"
        if st["list"]:
            return "ok"
        time.sleep(2)
    return "timeout"


def browse_chat_list(d):
    """Like a person: scroll the chat list a little, pause, come back up."""
    for _ in range(random.randint(2, 4)):
        d.execute_script("const p=document.querySelector('#pane-side, [aria-label=\"Chat list\"]');"
                         "if(p) p.scrollBy({top: arguments[0], behavior: 'smooth'});", random.randint(200, 500))
        pause(2.5, 6)
    d.execute_script("const p=document.querySelector('#pane-side, [aria-label=\"Chat list\"]');"
                     "if(p) p.scrollTo({top: 0, behavior: 'smooth'});")
    pause(2, 4)


# ---------------------------------------------------------------- one message
def find(d, css_list, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        for css in css_list:
            for el in d.find_elements("css selector", css):
                try:
                    # 2026-12-22: Selenium's is_displayed() said no for a paperclip that was on screen (3 runs); a plain
                    # size check says yes - accept either
                    if el.is_displayed() or d.execute_script("return !!(arguments[0].offsetWidth || arguments[0].offsetHeight)", el):
                        return el
                except Exception:
                    pass
        time.sleep(1)
    return None


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\u200b", "")).strip()


def wait_stable_chat(d, timeout=120) -> bool:
    """2026-12-22: the page after /send?phone= shows WhatsApp's loading screen for 20-60+ s and may reload once more.
    Wait until the chat list AND the message box are there, twice in a row 5 s apart."""
    end = time.time() + timeout
    good = 0
    while time.time() < end:
        st = d.execute_script(STATE_JS)
        if st["composer"] and st["list"] and not st["qr"]:
            good += 1
            if good >= 2:
                return True
            time.sleep(5)
        else:
            good = 0
            time.sleep(2)
    return False


def upload_as_photo(image: Path) -> str:
    """'' = ok, else the error. Needs the Attach menu to be open."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
            page = None
            for ctx in b.contexts:
                for pg in ctx.pages:
                    if "web.whatsapp.com" in pg.url:
                        page = pg
            if page is None:
                return "no WhatsApp tab found for the upload"
            item = page.get_by_text("Photos & videos", exact=True).first
            with page.expect_file_chooser(timeout=15000) as fc:
                item.click(timeout=10000)
            fc.value.set_files(str(image))
        return ""
    except Exception as e:
        return f"photo upload failed ({str(e).splitlines()[0][:110]})"


def send_one(d, phone: str, text: str | None, image: Path) -> tuple[str, str]:
    """('sent' | 'not_on_whatsapp' | 'failed' | 'unknown_popup' | 'logged_out', detail)"""
    from selenium.webdriver.common.keys import Keys
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 10:
        digits = "91" + digits
    log(f"   opening the chat with {digits[:4]}******{digits[-2:]}")
    d.get(f"https://web.whatsapp.com/send?phone={digits}")
    pause(8, 14)
    r = wait_ready(d, timeout=120)
    if r != "ok":
        return ("logged_out" if r == "logged_out" else "failed"), f"WhatsApp not ready after opening the chat ({r})"
    # 'phone number shared via url is invalid' = not on WhatsApp
    for _ in range(60):
        st = d.execute_script(STATE_JS)
        if any(re.search(r"invalid|not on whatsapp|isn.t on whatsapp", t, re.I) for t in st["dialogs"]):
            d.execute_script(CLICK_JS, r"^(ok|close)$", r"invalid|not on whatsapp|isn.t on whatsapp")
            return "not_on_whatsapp", "WhatsApp says the number is not on WhatsApp"
        if st["composer"]:
            break
        time.sleep(1.5)
    else:
        return "failed", "the chat did not open (no message box)"
    if not wait_stable_chat(d):
        shot(d, "loading_screen")
        return "failed", "the chat page stayed on WhatsApp's loading screen - did not open"
    p = handle_popups(d, "chat opened")
    if p:
        return "unknown_popup", p
    pause(3, 7)
    # attach the poster
    attach = find(d, ['footer button[aria-label="Attach"]', 'button[aria-label="Attach"]', '[aria-label="Attach"]',
                      '[title="Attach"]', 'span[data-icon="plus-rounded"]', 'span[data-icon="attach-menu-plus"]',
                      'span[data-icon="clip"]', 'span[data-icon="attach"]'], 40)   # 2026-12-22: not always inside <footer>
    if not attach:
        return "failed", "no Attach button"
    before = out_count(d)
    pause(0.6, 1.8); safe_click(d, attach); pause(1.5, 3)
    # 2026-12-22 FIX: the only <input type=file> on the page is the STICKER box (accept image/*, one file). The old
    # code used it, so the poster went out as a STICKER (small, no HD). The real "Photos & videos" box exists only
    # after that menu item is clicked: click it with a real click and answer the file chooser with the poster.
    err = upload_as_photo(image)
    if err:
        shot(d, "upload_failed")
        return "failed", err
    pause(4, 7)
    if not find(d, ['[aria-label="Send 1 selected"]', '[aria-label^="Send"][role="button"]'], 20):
        shot(d, "no_preview")
        return "failed", "the photo preview did not open after the upload"
    if text is None:                     # 2026-12-21 (user): poster only first - no caption
        return press_send(d, before)
    cap = find(d, ['div[contenteditable="true"][aria-label*="caption" i]', 'div[contenteditable="true"][data-tab="10"]',
                   'div[role="dialog"] div[contenteditable="true"]', 'span[data-icon="send"] ~ div div[contenteditable="true"]'], 20)
    if not cap:
        shot(d, "no_caption_box")
        return "failed", "the photo preview has no caption box"
    pause(0.6, 1.8); cap.click(); pause(0.6, 1.2)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        for ch in line:
            cap.send_keys(ch)
            time.sleep(random.uniform(0.06, 0.14))
        if i < len(lines) - 1:
            cap.send_keys(Keys.SHIFT, Keys.ENTER)
            time.sleep(random.uniform(0.15, 0.35))
    pause(3, 6)
    typed = norm(cap.get_attribute("innerText") or cap.text)
    if norm(text.replace("*", "")) not in norm(typed.replace("*", "")) and norm(text) != typed:
        s = shot(d, "caption_mismatch")
        return "failed", f"the caption does not match the message ({len(typed)}/{len(norm(text))} chars) - not sent ({s.name})"
    return press_send(d, before)


OUT_JS = """
const st = [...document.querySelectorAll('[aria-label]')].filter(e => /^\\s*(sent|delivered|read|pending)\\s*$/i.test(e.getAttribute('aria-label')));
const icons = [...document.querySelectorAll('span[data-icon^="msg-"]')];
const last = st.length ? st[st.length - 1].getAttribute('aria-label').trim().toLowerCase()
           : (icons.length ? icons[icons.length - 1].getAttribute('data-icon') : '');
return {n: st.length + icons.length, last: last};"""


def out_count(d) -> int:
    try:
        return d.execute_script(OUT_JS)["n"]
    except Exception:
        return 0


def safe_click(d, el):
    try:
        el.click()
    except Exception:
        d.execute_script("arguments[0].click();", el)


HD_JS = """
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
const b = [...document.querySelectorAll('button, div[role="button"], span[role="button"]')].filter(vis)
  .find(x => /\\bhd\\b|quality/i.test((x.getAttribute('aria-label') || '') + ' ' + (x.getAttribute('title') || '')));
if (b) { b.click(); return true; }
return false;"""
HD_PICK_JS = """
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
const opt = [...document.querySelectorAll('[role="radio"], label, div[role="button"], button, li, span')].filter(vis)
  .find(x => /^hd( quality)?\\b/i.test((x.innerText || x.getAttribute('aria-label') || '').trim()));
if (opt) { opt.click(); return (opt.innerText || opt.getAttribute('aria-label') || '').trim().slice(0, 40); }
return '';"""
DONE_JS = """
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
const b = [...document.querySelectorAll('button, div[role="button"]')].filter(vis)
  .find(x => /^(done|ok|save|apply)$/i.test((x.innerText || x.getAttribute('aria-label') || '').trim()));
if (b) { b.click(); return true; }
return false;"""


def choose_hd(d) -> str:
    """Photo preview: switch to HD quality (2026-12-21: the poster arrived small / blurred in standard quality)."""
    pause(0.6, 1.8)
    if not d.execute_script(HD_JS):
        return "no HD button - sent in standard quality"
    pause(1.5, 3)
    picked = d.execute_script(HD_PICK_JS)
    if picked:
        pause(1, 2)
        d.execute_script(DONE_JS)
        pause(1.5, 3)
        return f"HD chosen ({picked})"
    return "HD button pressed (no options shown)"


def press_send(d, before: int) -> tuple[str, str]:
    """HD on, press the photo preview's Send button, then wait for the new message's status."""
    hd = choose_hd(d)
    log(f"   {hd}")
    shot(d, "before_send")
    send = find(d, ['[aria-label="Send 1 selected"]', '[aria-label^="Send"][role="button"]', 'div[aria-label="Send"]',
                    'span[data-icon="send"]', 'span[data-icon="wds-ic-send-filled"]'], 15)
    if not send:
        return "failed", "no Send button in the photo preview"
    pause(0.6, 1.8)
    COMMIT["poster"] = True
    safe_click(d, send)
    for _ in range(60):                  # up to 2 min
        time.sleep(2)
        st = d.execute_script(OUT_JS)
        preview_gone = not d.find_elements("css selector", '[aria-label="Send 1 selected"]')
        # 2026-12-21 test: the poster WAS sent but the mark count did not grow (WhatsApp only keeps the visible
        # messages on the page). Sent = the preview has closed and the newest mark is not the 'pending' clock.
        if preview_gone and st["last"] and not re.search(r"pending|msg-time", st["last"]):
            # 2026-12-22: judge the NEWEST message of the open chat (the chat list's top row may be an older chat)
            last = d.execute_script("""const m=[...document.querySelectorAll('#main [data-id]')].filter(e=>e.offsetWidth);
                const l=m[m.length-1]; if(!l) return null;
                return {photo: !!l.querySelector('[aria-label="Open picture"]'),
                        sticker: !!l.querySelector('img[alt*="ticker" i], [aria-label*="ticker" i]')};""")
            if last and last.get("sticker") and not last.get("photo"):
                return "failed", "WhatsApp sent it as a STICKER, not a photo"
            note = "photo" if (last and last.get("photo")) else "type not confirmed"
            return "sent", f"WhatsApp shows the new message as '{st['last']}' ({hd}); {note}"
    st = d.execute_script(OUT_JS)
    return "failed", f"pressed Send, but no sent/delivered mark within 2 min (last mark '{st['last']}') - check the chat"



# 2026-12-23: WhatsApp's message box is now a Lexical editor; Selenium send_keys characters are dropped there (probe:
# 'probe test' never arrived; 22-23 Dec runs typed 0-1008 of 1171 chars, and Cmd+A/Backspace did not clear drafts).
# Browser-level key events (CDP Input.dispatchKeyEvent) reach it - still one key at a time, 60-140 ms per key.
def cdp_key(d, key: str, code: str, vk: int, modifiers: int = 0, commands=None):
    base = {"key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": modifiers}
    down = dict(base, type="rawKeyDown")
    if commands:
        down["commands"] = commands
    d.execute_cdp_cmd("Input.dispatchKeyEvent", down)
    d.execute_cdp_cmd("Input.dispatchKeyEvent", dict(base, type="keyUp"))


def edge_to_front(d):
    """Key events (clear / send) reach WhatsApp only when Edge is the active app (23 Dec probe)."""
    subprocess.run(["osascript", "-e", 'tell application "Microsoft Edge" to activate'], capture_output=True)
    try:
        d.execute_cdp_cmd("Page.bringToFront", {})
    except Exception:
        pass
    time.sleep(0.8)


def cdp_type_char(d, ch: str):
    """One character via the browser's text input (works even when Edge is not the front app; probe 23 Dec)."""
    d.execute_cdp_cmd("Input.insertText", {"text": ch})


def cdp_newline(d):                     # a line break inside the message (does NOT send; probe 23 Dec)
    d.execute_cdp_cmd("Input.insertText", {"text": "\n"})


def cdp_clear(d, box):
    """Select all + Backspace with browser key events; returns True when the box is empty."""
    for _ in range(3):
        edge_to_front(d)
        safe_click(d, box); time.sleep(0.5)
        cdp_key(d, "a", "KeyA", 65, modifiers=4, commands=["selectAll"])      # Cmd+A
        time.sleep(0.3)
        cdp_key(d, "Backspace", "Backspace", 8, commands=["deleteBackward"])   # 2026-12-25: the edit command is needed
        time.sleep(0.8)
        if not norm(box.get_attribute("innerText") or ""):
            return True
        # 2026-12-25: a long multi-line draft (left by an interrupted run) stayed after Cmd+A - select the whole box
        # with the page's own selection, then delete through the editor.
        # Probe 25 Dec (_probe_focus.py): caret to the end + one typed character first (the editor then follows the
        # page selection), then select the whole box and Backspace -> 798 chars to 0.
        try:
            d.execute_script("""const b = arguments[0]; b.focus();
                const r = document.createRange(); r.selectNodeContents(b); r.collapse(false);
                const s = window.getSelection(); s.removeAllRanges(); s.addRange(r);""", box)
            time.sleep(0.4)
            d.execute_cdp_cmd("Input.insertText", {"text": " "})
            time.sleep(0.4)
            d.execute_script("""const b = arguments[0]; b.focus();
                const r = document.createRange(); r.selectNodeContents(b);
                const s = window.getSelection(); s.removeAllRanges(); s.addRange(r);""", box)
            time.sleep(0.4)
            cdp_key(d, "Backspace", "Backspace", 8, commands=["deleteBackward"])
            time.sleep(0.8)
            if not norm(box.get_attribute("innerText") or ""):
                return True
            d.execute_script("document.execCommand('selectAll'); document.execCommand('delete');")
            time.sleep(0.8)
            if not norm(box.get_attribute("innerText") or ""):
                return True
        except Exception:
            pass
    return False

def send_text(d, text: str, preview: bool = False) -> tuple[str, str]:
    """Type the message key by key into the chat's message box (Shift+Enter between lines), check it, press Enter."""
    from selenium.webdriver.common.keys import Keys
    box = find(d, ['footer div[contenteditable="true"][data-testid="conversation-compose-box-input"]',
                   'footer div[contenteditable="true"][data-tab="10"]', 'footer div[contenteditable="true"]'], 20)
    if not box:
        return "failed", "no message box for the text"
    pause(0.6, 1.8); safe_click(d, box); pause(0.6, 1.2)
    overwrite = False
    if norm(box.get_attribute("innerText") or "") and not cdp_clear(d, box):
        # 2026-12-27: the old draft is selected but Backspace (a key event) is dropped when Edge is not in front
        # (27 Dec, Arpit: whole draft highlighted, still there). Input.insertText does arrive: with the whole box
        # selected, the first typed character replaces the old draft. The typed-text check below still decides.
        shot(d, "draft_not_cleared")
        try:
            d.execute_script("""const b = arguments[0]; b.focus();
                const r = document.createRange(); r.selectNodeContents(b);
                const s = window.getSelection(); s.removeAllRanges(); s.addRange(r);""", box)
            time.sleep(0.4)
            overwrite = True
            log("   old draft could not be cleared - typing over it (selected)")
        except Exception:
            return "failed", "an old draft in the message box could not be cleared - not sent"
    # 2026-12-23: at 18:00 other jobs open Chrome windows; keys sent to an Edge tab that is not in front are dropped
    # (22 Dec: 9 of 12 failed with 0-1008 of 1171 chars). Tab to the front + focus before every line, one retry.
    def front():
        try:
            d.execute_cdp_cmd("Page.bringToFront", {})
            d.execute_script("arguments[0].focus();", box)
        except Exception:
            pass
    squash = lambda x: re.sub(r"[\s\u200b\u200c\u200d\ufeff\u00a0]+", "", x or "")
    lines = text.split("\n")
    for attempt in (1, 2):
        for i, line in enumerate(lines):
            if not (overwrite and attempt == 1 and i == 0):   # keep the selection: the first character replaces it
                front()
            for ch in line:
                cdp_type_char(d, ch)
                time.sleep(random.uniform(0.06, 0.14))
            if i < len(lines) - 1:
                cdp_newline(d)
                time.sleep(random.uniform(0.15, 0.35))
        pause(3, 6)
        typed = norm(box.get_attribute("innerText") or box.text)
        if squash(text) == squash(typed) or attempt == 2:
            break
        log(f"   typed text incomplete ({len(typed)}/{len(norm(text))} chars) - clearing and typing it once more")
        front()
        cdp_clear(d, box); pause(1, 2)
    if squash(text) != squash(typed):
        s = shot(d, "text_mismatch")
        # 2026-12-27 user: the draft is cleared by the caller and the number is retried in a later cycle (no 'draft_left')
        return "failed", f"the typed text does not match the message ({len(typed)}/{len(norm(text))} chars) - not sent ({s.name})"
    if preview:              # give WhatsApp time to build the link preview card (an image appears above the box)
        for i in range(15):
            if i >= 8 and d.execute_script("const f = document.querySelector('#main footer'); return !!(f && f.querySelector('img'));"):
                break
            time.sleep(1)
    shot(d, "text_before_send")
    before = out_count(d)
    pause(0.6, 1.8)
    COMMIT["text"] = True
    edge_to_front(d)
    d.execute_script("arguments[0].focus();", box)
    d.execute_cdp_cmd("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter",
                                                 "windowsVirtualKeyCode": 13, "text": "\r"})
    d.execute_cdp_cmd("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter",
                                                 "windowsVirtualKeyCode": 13})
    for _ in range(45):
        time.sleep(2)
        st = d.execute_script(OUT_JS)
        left = norm(box.get_attribute("innerText") or "")
        if not left and st["last"] and not re.search(r"pending|msg-time", st["last"]):
            return "sent", f"text shows as '{st['last']}'"
    return "failed", "pressed Enter, but the text shows no sent mark within 90 s - check the chat"


FWD_DIALOG_JS = """
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
const d = [...document.querySelectorAll('[role="dialog"], div[data-animate-modal-popup="true"]')].filter(vis)
  .find(x => /forward/i.test(x.innerText || x.getAttribute('aria-label') || ''));
return d || null;"""


def forward_poster(d, source: str, target: str) -> tuple[str, str]:
    """2026-12-22 (user): forward the newest photo of the source chat (Sandeep's own chat, HD poster) to target.
    Stops before the final Send unless exactly one chat is selected in the forward dialog."""
    from selenium.webdriver.common.action_chains import ActionChains
    src = re.sub(r"\D", "", source); src = "91" + src if len(src) == 10 else src
    tgt = re.sub(r"\D", "", target)[-10:]
    log(f"   opening the source chat {src[:4]}******{src[-2:]}")
    d.get(f"https://web.whatsapp.com/send?phone={src}")
    pause(8, 14)
    if wait_ready(d) != "ok":
        return "failed", "WhatsApp not ready (source chat)"
    for _ in range(20):
        if d.execute_script(STATE_JS)["composer"]:
            break
        time.sleep(1.5)
    p = handle_popups(d, "source chat")
    if p:
        return "unknown_popup", p
    pause(3, 6)
    PHOTO_JS = """
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
const imgs = [...document.querySelectorAll('img')].filter(vis)
  .filter(i => i.getBoundingClientRect().x > window.innerWidth * 0.35 && i.getBoundingClientRect().width > 120);
return imgs.length ? imgs[imgs.length - 1] : null;"""
    FWD_JS = """
const vis = e => !!(e && (e.offsetWidth || e.offsetHeight));
const f = [...document.querySelectorAll('[aria-label="Forward media"], [aria-label="Forward"]')].filter(vis);
return f.length ? f[f.length - 1] : null;"""
    img = btn = None
    for _ in range(25):                               # the photo is drawn a few seconds after the chat opens
        btn = d.execute_script(FWD_JS)
        img = img or d.execute_script(PHOTO_JS)
        if btn:
            break
        if img:
            try:
                d.execute_script("arguments[0].scrollIntoView({block:'center'});", img)
                ActionChains(d).move_to_element(img).perform()
            except Exception:
                pass
        time.sleep(1)
    if not img and not btn:
        shot(d, "fwd_no_photo")
        return "failed", "no photo in the source chat"
    if btn is None:
        shot(d, "fwd_no_button")
        return "failed", "no Forward button next to the photo"
    dlg = None
    for attempt in range(2):                          # a real mouse click (a script click is ignored here)
        pause(0.6, 1.8)
        if img is not None:
            try:
                ActionChains(d).move_to_element(img).perform(); pause(1, 2)
            except Exception:
                pass
        cand = None                                   # as in the 08:02 run that opened the dialog: last visible match
        for el in d.find_elements("css selector", '[aria-label="Forward media"], [aria-label="Forward"], [aria-label^="Forward"]'):
            try:
                if el.is_displayed():
                    cand = el
            except Exception:
                pass
        safe_click(d, cand or btn)
        for _ in range(6):
            time.sleep(1)
            dlg = d.execute_script(FWD_DIALOG_JS)
            if dlg:
                break
        if dlg:
            break
        btn = d.execute_script(FWD_JS) or btn
    if not dlg:
        shot(d, "fwd_no_dialog")
        return "failed", "the Forward dialog did not open"
    box = None     # the SEARCH box at the top (the box at the bottom is the caption - never type there)
    for el in dlg.find_elements("css selector", '[contenteditable="true"], input'):
        try:
            lab = " ".join(filter(None, [el.get_attribute(x) for x in ("aria-label", "aria-placeholder", "placeholder", "title")]))
            if el.is_displayed() and re.search(r"search", lab, re.I):
                box = el; break
        except Exception:
            pass
    if not box:
        shot(d, "fwd_no_search")
        return "failed", "no search box in the Forward dialog"
    pause(0.6, 1.8); safe_click(d, box)
    for ch in tgt:
        box.send_keys(ch); time.sleep(random.uniform(0.06, 0.14))
    pause(3, 5)
    rows = []      # one entry per chat: its checkbox, then the text of its row
    seen_rows = set()
    for cb in dlg.find_elements("css selector", '[role="checkbox"], input[type="checkbox"]'):
        try:
            if not cb.is_displayed():
                continue
            row = d.execute_script("let a=arguments[0]; for(let k=0;k<6&&a;k++){a=a.parentElement; if(a && (a.innerText||'').trim().length>2) return a;} return arguments[0];", cb)
            txt = re.sub(r"\s+", " ", row.text or "").strip()
            rid = d.execute_script("const r=arguments[0].getBoundingClientRect(); return Math.round(r.y/20);", cb)
            if txt and not re.match(r"my status", txt, re.I) and rid not in seen_rows:
                seen_rows.add(rid)                    # one chat row can hold two checkbox elements
                rows.append(cb)
        except Exception:
            pass
    names = [re.sub(r"\s+", " ", d.execute_script("let a=arguments[0]; for(let k=0;k<6&&a;k++){a=a.parentElement; if(a && (a.innerText||'').trim().length>2) return a.innerText;} return '';", r) or "").strip()[:50] for r in rows]
    log(f"   forward search for the number gives: {names}")
    if len(rows) != 1:
        s1 = shot(d, "fwd_not_one_result")
        return "failed", f"the Forward search did not give exactly one chat ({len(rows)}) - nothing sent ({s1.name})"
    pause(0.6, 1.8); safe_click(d, rows[0]); pause(2, 3)
    send = None
    for el in d.find_elements("css selector", '[aria-label="Send"], span[data-icon="send"], [aria-label^="Send"]'):
        try:
            if el.is_displayed():
                send = el
        except Exception:
            pass
    if not send:
        s1 = shot(d, "fwd_no_send")
        return "failed", f"no Send button in the Forward dialog - nothing sent ({s1.name})"
    shot(d, "fwd_before_send")
    pause(0.6, 1.8); safe_click(d, send)
    for _ in range(20):
        time.sleep(1.5)
        if not d.execute_script(FWD_DIALOG_JS):
            return "sent", f"poster forwarded to {names[0]}"
    return "failed", "pressed Send in the Forward dialog, but it did not close - check the chat"


CONN_ERR = re.compile(r"invalid session id|disconnected|not connected to devtools|session deleted|"
                      r"target window already closed|no such window|web view not found", re.I)


def open_chat(d, phone: str) -> str:
    """Open the chat of this number and wait for its message box; '' = ready, else the problem."""
    digits = re.sub(r"\D", "", phone)
    digits = "91" + digits if len(digits) == 10 else digits
    d.get(f"https://web.whatsapp.com/send?phone={digits}")
    pause(8, 14)
    for _ in range(60):
        st = d.execute_script(STATE_JS)
        if any(re.search(r"invalid|not on whatsapp|isn.t on whatsapp", x, re.I) for x in st["dialogs"]):
            d.execute_script(CLICK_JS, r"^(ok|close)$", r"invalid|not on whatsapp|isn.t on whatsapp")
            return "NOT_ON_WHATSAPP"
        if st["composer"]:
            break
        time.sleep(1.5)
    else:
        return "the chat did not open"
    if not wait_stable_chat(d):
        return "the chat page stayed on WhatsApp's loading screen"
    return handle_popups(d, "chat opened")


def chat_matches(d, phone: str) -> tuple[bool, str]:
    """Is the chat that is open the one of this number? An unsaved number shows as the number in the header; a saved
    contact shows a name (WhatsApp matched it from the number in the address)."""
    hdr = d.execute_script("const h=document.querySelector('#main header'); "
                           "return h ? (h.innerText||'').replace(/\\s+/g,' ').trim().slice(0,120) : '';") or ""
    digits = re.sub(r"\D", "", hdr)
    want = re.sub(r"\D", "", phone)[-10:]
    if len(digits) >= 10:
        return want in digits, hdr
    return bool(hdr), hdr


def deliver(d, t: dict, text: str, a) -> tuple[str, str, object]:
    """The poster as a photo, then the text as a separate message (user 2026-12-22).
    2026-12-22: if Selenium's connection to Edge drops (seen 3 times: 'invalid session id'), attach again to the same
    window and redo the step - but only while that step's Send / Enter has NOT been pressed (COMMIT)."""
    st = {"poster": bool(a.text_only), "text": bool(a.no_text or a.with_text)}
    need_open = bool(a.text_only)
    detail = ""
    for attempt in range(1, 4):
        try:
            if not st["poster"]:
                COMMIT["poster"] = False
                status, detail = send_one(d, t["phone"], text if a.with_text else None, POSTER)
                if status == "failed" and attempt < 3 and not COMMIT["poster"] and re.search(
                        r"no Attach|upload|preview|did not open|no message box|not ready", detail, re.I):
                    # a failure BEFORE Send: nothing was sent - try again with a fresh connection (always re-opens the chat)
                    log(f"   {detail} - trying again (try {attempt + 1} of 3)")
                    time.sleep(random.uniform(15, 30))
                    d = open_edge()
                    continue
                if status != "sent":
                    return status, detail, d
                st["poster"] = True
                log(f"   poster {detail}")
            if st["text"]:
                return "sent", detail, d
            if need_open:
                problem = open_chat(d, t["phone"])
                if problem == "NOT_ON_WHATSAPP":
                    return "not_on_whatsapp", "WhatsApp says this number is not on WhatsApp", d
                if problem and a.text_only:
                    if attempt < 3:
                        log(f"   {problem} - trying again (try {attempt + 1} of 3)")
                        time.sleep(random.uniform(15, 30))
                        continue
                    return "failed", f"chat not ready: {problem}", d
                if problem:
                    return "poster_only", f"poster sent; text not sent: {problem}", d
                need_open = False
            else:
                pause(5, 12)                          # a person pauses before typing the follow-up text
            ok_chat, hdr = chat_matches(d, t["phone"])
            if not ok_chat:
                shot(d, "wrong_chat")
                return "failed", f"the open chat ({hdr[:40]!r}) is not the chat of this number - nothing sent", d
            COMMIT["text"] = False
            t_status, t_detail = send_text(d, text)
            st["text"] = True
            follow = FOLLOWUP.read_text(encoding="utf-8").strip() if FOLLOWUP.exists() else ""
            if t_status == "sent" and follow:
                try:
                    pause(20, 45)                     # a short human gap, then the link on its own
                    COMMIT["text"] = False
                    f_status, f_detail = send_text(d, follow, preview=True)
                    t_detail += f"; portfolio link: {f_detail if f_status == 'sent' else 'NOT sent - ' + f_detail}"
                except Exception as e:                # the main message is out; never resend it because of this
                    t_detail += f"; portfolio link: NOT sent - {str(e).splitlines()[0][:80]}"
            if a.text_only:
                return ("sent" if t_status == "sent" else "failed"), f"text only; text: {t_detail}", d
            return ("sent" if t_status == "sent" else "poster_only"), f"poster sent; text: {t_detail}", d
        except Exception as e:
            msg = str(e).splitlines()[0][:150]
            if (COMMIT["poster"] and not st["poster"]) or (COMMIT["text"] and not st["text"]):
                what = "the poster" if not st["poster"] else "the text"
                return ("unsure" if not st["poster"] else "poster_only"), \
                    f"connection lost right after Send for {what} ({msg}) - check the chat before sending again", d
            if CONN_ERR.search(str(e)) and attempt < 3:
                log(f"   connection to Edge lost ({msg}) - attaching again (try {attempt + 1} of 3)")
                log("   diag: " + edge_diag())
                time.sleep(random.uniform(8, 15))
                try:
                    d = open_edge()
                except Exception as e2:
                    return "failed", f"could not attach again: {str(e2).splitlines()[0][:100]}", d
                need_open = st["poster"]
                continue
            return ("poster_only" if st["poster"] else "failed"), f"script error: {msg}", d
    return "failed", "gave up after 3 tries", d


# ---------------------------------------------------------------- main
CSV_DIR = Path("/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn/csv")


# Fixed input name: written by Campus_Hiring_Drive_LinkedIn script 10 (clean_contacts.py) after every run.
CLEAN_CSV = CSV_DIR / "campus_contacts_clean.csv"
OWN_NUMBERS = {"9860090620", "7249072620"}      # Sandeep's own phones: never real recipients


def mobile_of(row: dict) -> str:
    for k in [k for k in row if k and re.fullmatch(r"Phone \d+", k.strip())]:      # Phone 1..n, whatever the layout
        d = re.sub(r"\D", "", row.get(k) or "")
        if len(d) == 10 and d[0] in "6789":
            return d
    return ""


def real_candidates(con) -> list[dict]:
    """College records of the cleaned CSV with a mobile number that we have not messaged yet (database), best
    contacts first (placement cell / staff with a clear college name), then the CSV order."""
    import csv
    if not CLEAN_CSV.exists():
        return []
    blocked = {r[0] for r in con.execute(
        "select phone from sent where test=0 and status in ('sent','poster_only','unsure','not_on_whatsapp','draft_left')")}
    tried = {r[0]: r[1] for r in con.execute("select phone, count(*) from sent where test=0 and status='failed' group by phone")}
    out, seen = [], set()
    with CLEAN_CSV.open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if (r.get("Record Type") or "").strip() != "College" or not (r.get("Phone Status") or "").startswith("available-mobile"):
                continue
            ph = mobile_of(r)
            if not ph or ph in OWN_NUMBERS or ph in blocked or ph in seen or tried.get(ph, 0) >= 3:
                continue
            seen.add(ph)
            college = (r.get("College") or "").strip()
            good = bool(college) and college.lower() != "not clear"
            kind = (r.get("Original likely type") or "").lower()
            prio = 0 if good and kind.startswith(("college - placement", "college - staff")) else (1 if good else 2)
            out.append({"phone": ph, "name": (r.get("Name") or "").strip(), "college": college,
                        "email": (r.get("Email 1") or r.get("Email") or "").strip(), "profile": (r.get("Profile URL") or "").strip(),
                        "type": kind, "prio": prio})
    out.sort(key=lambda x: x["prio"])
    return out


def report(con) -> None:
    """To whom did we send? (real recipients, not tests) - printed, and written to data/real_recipients.csv"""
    import csv
    rows = con.execute("select at, phone, name, college, status, detail, email, profile_url from sent where test=0 order by id").fetchall()
    ok = sum(1 for r in rows if r[4] in ("sent", "poster_only"))
    print(f"{len(rows)} real attempts, {ok} sent:")
    for at, ph, nm, col, st, det, em, pu in rows:
        print(f"  {at[:16]}  {ph[:2]}*****{ph[-3:]}  {st:16s} {nm[:24]:24s} {col[:38]}")
    out = HERE / "data" / "real_recipients.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["at", "phone", "name", "college", "status", "detail", "email", "profile_url"])
        w.writerows(rows)
    print("full list with the numbers:", out)


def main() -> int:
    ap = argparse.ArgumentParser(description="WhatsApp message sender (the text only; the poster is sent by Sandeep)")
    ap.add_argument("--real", type=int, metavar="N",
                    help="send to the next N real recipients of the cleaned campus CSV (N is set in the LAUNCHER)")
    ap.add_argument("--day-limit", type=int, default=10,
                    help="safety: never more than this many real messages in one day, whatever --real says (default 10)")
    ap.add_argument("--list-real", action="store_true", help="show the next recipients, send nothing")
    ap.add_argument("--report", action="store_true", help="show to whom we have already sent")
    ap.add_argument("--csv", help="use this contacts file instead of the project output csv/campus_contacts_clean.csv (testing only)")
    ap.add_argument("--test", help="send ONE test message to this number")
    ap.add_argument("--with-text", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--no-text", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--text-only", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    global CLEAN_CSV
    if a.csv:
        CLEAN_CSV = Path(a.csv)
    con = db()
    if a.report:
        report(con)
        return 0
    if a.list_real:
        c = real_candidates(con)
        print(f"{len(c)} eligible recipients (College, mobile, not yet messaged); next:")
        for x in c[:8]:
            print(f"  {x['phone'][:2]}*****{x['phone'][-3:]}  {x['name'][:26]:26s} | {x['college'][:42]:42s} | {x['type'][:30]}")
        return 0
    text = MESSAGE.read_text(encoding="utf-8").strip()
    if any(ord(ch) > 0xFFFF for ch in text):
        log("the message has characters outside the basic range (some emoji) - the browser cannot type them"); return 1
    a.text_only = True                                   # the poster is sent by Sandeep, not by the script
    if a.real:
        done_today = con.execute("select count(*) from sent where test=0 and status in ('sent','poster_only') "
                                 "and substr(at,1,10)=date('now','localtime')").fetchone()[0]
        want = min(a.real, a.day_limit - done_today)
        if want <= 0:
            log(f"day limit reached ({done_today} real messages today, limit {a.day_limit}) - nothing to send"); return 0
        targets = real_candidates(con)[:max(want * 4, 4)]
        if not targets:
            log("no eligible recipients left in the cleaned CSV"); return 0
        log(f"sending to {want} real recipient(s) (launcher: {a.real}; already today: {done_today}; day limit {a.day_limit})")
    elif a.test:
        targets = [{"phone": a.test, "name": "TEST", "college": "TEST", "email": "", "profile": "", "type": ""}]
        want = 1
    else:
        log("give --real N, --test NUMBER, --list-real or --report"); return 1
    msg_file = f"{MESSAGE.name} ({len(text)} chars)"
    d = open_edge()
    sent = failed = 0
    s = None
    lines = []
    try:
        r = wait_ready(d)
        if r == "logged_out":
            s = shot(d, "logged_out")
            log("[STOP] WhatsApp is logged out (QR code shown)")
            telegram("WhatsApp posters: logged out", "ACTION - open the WhatsApp Edge and scan the QR code again.", s)
            return 1
        if r != "ok":
            s = shot(d, "not_ready"); log("[STOP] WhatsApp Web did not load"); return 1
        p = handle_popups(d, "start")
        if p:
            s = shot(d, "unknown_popup")
            log(f"[STOP] unknown pop-up: {p}")
            telegram("WhatsApp posters: unknown pop-up - nothing sent", f"{p}\nACTION - see the screenshot.", s)
            return 1
        for n, t in enumerate(targets, 1):
            if sent >= want:
                break
            mask = f"{t['phone'][:2]}*****{t['phone'][-3:]}"
            log(f"[{n}/{len(targets)}] {t['name'] or '-'} | {t['college'] or '-'} | {mask}")
            try:
                browse_chat_list(d)
            except Exception as e:                   # 2026-12-24: connection to Edge lost BETWEEN messages ended the run
                if not CONN_ERR.search(str(e)):
                    raise
                log(f"   connection to Edge lost before this message ({str(e).splitlines()[0][:80]}) - attaching again")
                time.sleep(random.uniform(8, 15))
                d = open_edge()
            COMMIT["poster"] = COMMIT["text"] = False
            if a.real:                                    # 2026-12-25: two templates (with / without the name)
                text, tpl = message_for(t)
                try:                                      # 2026-12-26 user: trivial wording changes per message (DeepSeek)
                    import vary_message as VM
                    base = text
                    text, how = VM.vary(base)
                    log(f"   wording: {how}" + (f" - {'; '.join(VM.changes(base, text))[:200]}" if text != base else ""))
                    if text != base:
                        tpl += " varied"
                except Exception as e:                   # never stop a send because of the variation step
                    log(f"   wording: original text (variation step failed: {str(e)[:80]})")
                msg_file = f"{tpl} ({len(text)} chars)"
                log("   greeting: " + next((ln for ln in text.splitlines() if ln.startswith("Dear")), "-"))
            try:
                status, detail, d = deliver(d, t, text, a)
            except Exception as e:                   # never crash with a half-made message on screen
                status, detail = "failed", f"script error: {str(e).splitlines()[0][:160]}"
            if status == "failed":
                # 2026-12-27 user: a draft left in the chat does not help (it cannot be sent from the phone and the
                # Edge is closed when Sandeep is back) - clear it if possible and RETRY the number in a later cycle
                # (status stays 'failed'; at most 3 tries per number). Was 'draft_left' (never retried) since 25 Dec.
                try:
                    b = d.find_element("css selector", 'footer div[contenteditable="true"]')
                    if norm(b.get_attribute("innerText") or ""):
                        cleared = cdp_clear(d, b)
                        detail += " - draft in the chat " + ("cleared" if cleared else "NOT cleared (the next try types over it)")
                except Exception:
                    pass
                detail += " - will be retried in a later cycle"
            s = shot(d, f"after_{status}")
            con.execute("insert into sent (at, phone, name, college, poster, status, detail, test, email, profile_url, message_file)"
                        " values (?,?,?,?,?,?,?,?,?,?,?)",
                        (dt.datetime.now().isoformat(timespec="seconds"), re.sub(r"\D", "", t["phone"])[-10:], t["name"],
                         t["college"], "text only", status, detail, 1 if a.test else 0, t.get("email", ""),
                         t.get("profile", ""), msg_file))
            con.commit()
            log(f"   {status.upper()}: {detail}")
            lines.append(f"{status}: {t['name'] or '-'} ({t['college'] or '-'}) {mask}")
            if status in ("sent", "poster_only"):
                sent += 1
                if a.real:                                # 2026-12-25 user: save the number under the college name
                    try:
                        log("   contact: " + save_contact(d, t))
                    except Exception as e:
                        log(f"   contact: NOT saved (script error: {str(e).splitlines()[0][:120]})")
            else:
                failed += 1
                if status in ("logged_out", "unknown_popup", "unsure"):
                    telegram(f"WhatsApp: {status}", f"{detail}\nACTION - see the screenshot.", s)
                    break
            if sent < want and n < len(targets):
                w = random.uniform(*GAP) if status == "sent" else random.uniform(30, 60)
                log(f"   waiting {w:.0f} s"); time.sleep(w)
        pause(30, 60)                               # leave the screen still after the last send
        telegram(f"WhatsApp {'TEST ' if a.test else ''}message: {sent} sent, {failed} failed",
                 "\n".join(lines) + (f"\nACTION - see {LOG.name}" if failed else ""), s)
    finally:
        close_edge(d)
    log(f"DONE: {sent} sent, {failed} failed")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
