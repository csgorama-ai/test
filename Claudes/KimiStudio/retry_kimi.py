#!/usr/bin/env python3
"""Keep asking Kimi (NVIDIA) for CadraThon poster designs until each one answers.

One worker per prompt file runs in parallel. Each worker repeats:
    1. a free check: does NVIDIA still list the Kimi model, and does it accept our key?   (logged)
    2. one run of make_design_poster.py --provider nvidia --ask   (it has its own retries inside)
    3. on failure: log the reason, wait, try again with a fresh random key
and stops when its poster is saved, or when --max-hours has passed.

    python3 retry_kimi.py                       # all prompts in prompts/cadrathon_[ABC]_*.txt, every 20 min, up to 12 hours
    python3 retry_kimi.py --only A              # just variant A
    python3 retry_kimi.py --every 10 --max-hours 3
    python3 retry_kimi.py --list                # show what would run, then exit

Log: logs/retry_kimi.log (one line per step). Results: output/posters/Cadrathon_kimi_<A|B|C>_<HH-MM>_portrait.png
Needs no extra packages beyond requirements.txt (the check uses only the standard library).
"""
import argparse, datetime, glob, json, os, random, re, subprocess, sys, threading, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
NV = CFG.get("nvidia", {})
API = NV.get("api_url", "https://integrate.api.nvidia.com/v1/chat/completions")
MODEL = NV.get("model", "moonshotai/kimi-k3.1-pro")
KEYS_DIR = NV.get("keys_dir", "keys")
KEYS_DIR = KEYS_DIR if os.path.isabs(KEYS_DIR) else os.path.join(HERE, KEYS_DIR)
REFS = ["input/WhatsApp Image 2026-12-18 at 12.46.04.jpeg", "input/cadrathon_designed_here_16-03.png"]
LOG = os.path.join(HERE, "logs", "retry_kimi.log")
LOCK = threading.Lock()
STOP = threading.Event()


def say(tag, msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  [{tag}] {msg}"
    with LOCK:
        print(line, flush=True)
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f: f.write(line + "\n")


def keys():
    return [p for p in glob.glob(os.path.join(KEYS_DIR, "key*.json")) if re.fullmatch(r"key\d+\.json", os.path.basename(p), re.I)]


def check_model():
    """Free test. Returns (kind, text). kind: listed | not_listed | key_rejected | http | unreachable | no_key."""
    ks = keys()
    if not ks: return "no_key", f"no keyN.json in {KEYS_DIR}"
    key = json.load(open(random.choice(ks), encoding="utf-8-sig")).get("api_key", "").strip()
    url = API.replace("/chat/completions", "/models")
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: ids = [m.get("id") for m in json.load(r).get("data", [])]
    except urllib.error.HTTPError as e:
        return ("key_rejected" if e.code in (401, 403) else "http"), f"HTTP {e.code}"
    except Exception as e:
        return "unreachable", str(e)[:120]
    if MODEL not in ids: return "not_listed", f"{MODEL} NOT in the model list ({len(ids)} models)"
    return "listed", f"{MODEL} is listed ({len(ids)} models); tiny chat test with this key: {probe(key)}"


def probe(key):
    """Smallest possible chat call (5 tokens). The model list is public, so only this shows whether the key works and the server answers."""
    body = json.dumps({"model": MODEL, "max_tokens": 5, "messages": [{"role": "user", "content": "ok"}]}).encode()
    req = urllib.request.Request(API, data=body, headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    t = time.time()
    try:
        urllib.request.urlopen(req, timeout=40); return f"answered in {time.time() - t:.0f}s"
    except urllib.error.HTTPError as e:
        return {401: "key rejected (401)", 403: "key rejected (403)", 429: "rate limited (429)"}.get(e.code, f"HTTP {e.code}")
    except Exception:
        return "no answer in 40s (server busy)"


def classify(out):
    if re.search(r"HTTP (401|403)", out): return "key rejected (401/403)"
    if re.search(r"HTTP 404", out): return "model or URL not found (404)"
    m = re.search(r"HTTP (\d{3})", out)
    if m: return f"server answered HTTP {m.group(1)}"
    if re.search(r"busy \((\d+)\)", out): return "server busy (429/5xx)"
    if "timed out" in out: return "read timed out (server accepted the call but did not answer in time)"
    if "Could not reach" in out: return "could not reach NVIDIA (network or DNS)"
    if "did not return JSON" in out or "could not be read" in out: return "Kimi answered but not with usable JSON"
    tail = [l for l in out.strip().splitlines() if l.strip()][-1:] or ["no output"]
    return "other: " + tail[0][:140]


def notify(text):
    try: subprocess.run(["osascript", "-e", f'display notification "{text}" with title "Kimi"'], timeout=10)
    except Exception: pass


def telegram_poster(tag, files):
    """2026-12-21 (Sandeep): Telegram when Kimi has made a poster - the message, then the poster file itself.
    Uses the Mac's shared Telegram bot (/Volumes/Seagate/Claudes/shared/ntfy_gate.py). Never stops the run."""
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram, telegram_photo
        left = [t for t in "ABC" if t != tag and not glob.glob(f"output/posters/Cadrathon_kimi_{t}_*_portrait.png")]
        _telegram(f"Kimi CadraThon poster {tag} is ready",
                  "\n".join(os.path.basename(f) for f in files) + "\nFolder: /Volumes/Seagate/Claudes/KimiStudio/output/posters"
                  + (f"\nStill waiting for: {', '.join(left)}" if left else "\nAll variants done."))
        for f in files:
            telegram_photo(os.path.join(HERE, f), f"CadraThon poster {tag} (Kimi): {os.path.basename(f)}")
        say(tag, "Telegram sent (message + poster)")
    except Exception as e:
        say(tag, f"Telegram not sent: {e}")


def worker(tag, prompt, a, deadline):
    out_base = f"output/posters/Cadrathon_kimi_{tag}"
    cmd = [sys.executable, "make_design_poster.py", "--input", prompt, "--mode", "new", "--format", "portrait",
           "--provider", "nvidia", "--ask", "--out", out_base]
    for r in REFS: cmd += ["--ref", r]
    if a.key_file: cmd += ["--key-file", a.key_file]          # 2026-12-22: e.g. keys/deepinfra.json (paid)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", KIMI_TIMEOUT=str(int(a.call_timeout * 60)), KIMI_ATTEMPTS=str(a.calls))
    n = 0; not_listed = 0
    while not STOP.is_set() and time.time() < deadline:
        n += 1
        kind, text = ("own key", a.key_file) if a.key_file else check_model(); say(tag, f"attempt {n}: model check -> {kind}: {text}")
        not_listed = not_listed + 1 if kind == "not_listed" else 0
        if not_listed >= 5:
            say(tag, "the model has been missing from NVIDIA's list 5 times in a row: it was probably removed or renamed. Stopping this worker.")
            return
        t0 = time.time()
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=a.attempt_limit * 60)
            out = (p.stdout or "") + (p.stderr or ""); ok = p.returncode == 0 and re.search(r"Saved output\S*\.png", out)
        except subprocess.TimeoutExpired:
            out, ok = "timed out (whole attempt limit)", False
        used = (re.search(r"using key file: (\S+)", out) or [None, "?"])[1]
        if ok:
            files = re.findall(r"Saved (output\S*\.png)", out)
            say(tag, f"SUCCESS after {n} attempt(s), {time.time() - t0:.0f}s, key {used}: {', '.join(files)}")
            notify(f"Poster {tag} is ready"); telegram_poster(tag, files); return
        say(tag, f"attempt {n} failed after {time.time() - t0:.0f}s, key {used}: {classify(out)}")
        if "key rejected" in classify(out) and n % 10:       # one bad key: try another at once instead of waiting
            continue
        for _ in range(int(a.every * 60)):
            if STOP.is_set() or time.time() >= deadline: break
            time.sleep(1)
    say(tag, "gave up: time limit reached" if not STOP.is_set() else "stopped")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="run only these variants, e.g. A or AC")
    ap.add_argument("--every", type=float, default=20, help="minutes to wait after a failed attempt (default 20)")
    ap.add_argument("--max-hours", type=float, default=12, help="stop after this many hours (default 12)")
    ap.add_argument("--until-done", action="store_true",
                    help="no time limit: keep trying until Kimi has designed every poster (2026-12-21, Mac)")
    ap.add_argument("--parallel", action="store_true",
                    help="run the variants at the same time (old behaviour). Default on the Mac: one after another, "
                         "so only one request goes to NVIDIA at a time (user rule)")
    ap.add_argument("--call-timeout", type=float, default=10, help="minutes to wait for one reply from Kimi (default 10)")
    ap.add_argument("--calls", type=int, default=3, help="tries inside one attempt (default 3)")
    ap.add_argument("--attempt-limit", type=float, default=45, help="hard limit in minutes for one attempt (default 45)")
    ap.add_argument("--key-file", help="use only this key file (e.g. keys/deepinfra.json); no NVIDIA key check")
    ap.add_argument("--list", action="store_true", help="show what would run and exit")
    a = ap.parse_args()
    files = sorted(glob.glob("prompts/cadrathon_[ABC]_*.txt"))
    jobs = [(os.path.basename(f).split("_")[1], f.replace(os.sep, "/")) for f in files]
    if a.only: jobs = [j for j in jobs if j[0] in a.only.upper()]
    if not jobs: sys.exit("No prompt files found in prompts/")
    for r in REFS:
        if not os.path.exists(r): sys.exit(f"Reference picture missing: {r}")
    if a.list or (not keys() and not a.key_file):
        for t, f in jobs: print(t, f)
        print("keys found:", len(keys()), "in", KEYS_DIR)
        if not keys(): print("-> copy your keyN.json files into that folder first (see README_MAC.md)")
        return
    deadline = float("inf") if a.until_done else time.time() + a.max_hours * 3600
    limit = "no time limit (until done)" if a.until_done else f"up to {a.max_hours} h"
    mode = "at the same time" if a.parallel else "one after another"
    say("main", f"starting {len(jobs)} variant(s) {mode}: {', '.join(t for t, _ in jobs)}; every {a.every} min; {limit}; {len(keys())} key(s)")
    try:
        if a.parallel:
            ths = [threading.Thread(target=worker, args=(t, f, a, deadline), daemon=True) for t, f in jobs]
            for t in ths: t.start(); time.sleep(5)   # small stagger so the workers do not hit NVIDIA in the same second
            while any(t.is_alive() for t in ths): time.sleep(2)
        else:
            for t, f in jobs:                         # one variant at a time: one request to NVIDIA at a time
                if STOP.is_set() or time.time() >= deadline: break
                worker(t, f, a, deadline)
    except KeyboardInterrupt:
        STOP.set(); say("main", "Ctrl-C: stopping after the current step")
    say("main", "all workers finished")


if __name__ == "__main__":
    main()
