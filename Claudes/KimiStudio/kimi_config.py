"""Shared settings for the Kimi scripts. Reads config.json (next to this file).

    import kimi_config as cfg
    cfg.logo("placementhub")      -> full path to a saved logo
    cfg.folder("output_decks")    -> full path to a folder (created if missing for output/data folders)
    cfg.asset("fonts_dir")        -> full path to an asset
    cfg.key_file(None)            -> the key file to use when --key-file is not given
"""
import json, os, sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(TOOLS_DIR, "config.json")

try:
    with open(CONFIG_PATH, encoding="utf8") as _f:
        CFG = json.load(_f)
except (OSError, json.JSONDecodeError) as _e:
    sys.exit(f"Cannot read {CONFIG_PATH}: {_e}")


# ---------------------------------------------------------------- run log
# Every script imports this module, so each run gets its own log file in logs\ (config.json -> folders -> logs_dir)
# with the command, everything printed, any error, the exit status and how long it took.
# One line per run is also added to logs\runs.csv, so past runs can be found quickly.
def _start_run_log():
    import atexit, csv, datetime, re, time
    script = os.path.basename(sys.argv[0] or "")
    if not script.lower().endswith(".py"): return          # imported from a REPL or another tool: no log
    log_dir = CFG.get("folders", {}).get("logs_dir", "logs")
    log_dir = log_dir if os.path.isabs(log_dir) else os.path.join(TOOLS_DIR, log_dir)
    os.makedirs(log_dir, exist_ok=True)
    started = datetime.datetime.now(); t0 = time.time()
    log_path = os.path.join(log_dir, f"{started:%Y-%m-%d_%H-%M-%S}_{os.path.splitext(script)[0]}.log")
    log = open(log_path, "a", encoding="utf8", buffering=1)
    secret = re.compile(r"(nvapi-|sk-)[A-Za-z0-9_\-]{8,}")      # never write an API key to the log
    command = " ".join(f'"{a}"' if " " in a else a for a in sys.argv)

    class _Tee:
        def __init__(self, stream): self.stream = stream
        def write(self, s):
            try: log.write(secret.sub(r"\1***", s))
            except Exception: pass
            return self.stream.write(s)
        def flush(self):
            try: log.flush()
            except Exception: pass
            self.stream.flush()
        def __getattr__(self, name): return getattr(self.stream, name)

    log.write(f"# started : {started:%Y-%m-%d %H:%M:%S}\n# script  : {script}\n# folder  : {os.getcwd()}\n"
              f"# command : python {command}\n# python  : {sys.version.split()[0]}\n\n")
    sys.stdout, sys.stderr = _Tee(sys.stdout), _Tee(sys.stderr)
    state = {"status": "ok"}

    real_exit = sys.exit
    def _exit(code=0):
        if code not in (0, None): state["status"] = "error" if isinstance(code, str) else f"exit {code}"
        real_exit(code)
    sys.exit = _exit

    real_hook = sys.excepthook
    def _hook(kind, value, tb):
        state["status"] = "stopped" if kind is KeyboardInterrupt else f"crashed ({kind.__name__})"
        real_hook(kind, value, tb)       # prints the traceback to stderr, which the tee copies into the log
    sys.excepthook = _hook

    def _finish():
        secs = round(time.time() - t0, 1)
        try:
            log.write(f"\n# finished: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}  status: {state['status']}  took: {secs}s\n")
            log.close()
        except Exception: pass
        index = os.path.join(log_dir, "runs.csv"); new = not os.path.exists(index)
        try:
            with open(index, "a", newline="", encoding="utf8") as f:
                w = csv.writer(f)
                if new: w.writerow(["started", "script", "status", "seconds", "log_file", "command"])
                w.writerow([f"{started:%Y-%m-%d %H:%M:%S}", script, state["status"], secs,
                            os.path.basename(log_path), secret.sub(r"\1***", "python " + command)])
        except OSError: pass
    atexit.register(_finish)
    print(f"  log: {os.path.relpath(log_path, TOOLS_DIR)}")


_start_run_log()


def _abs(p):
    """Absolute paths stay as they are; relative ones are resolved against the Kimi_Tools folder."""
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(TOOLS_DIR, p))


def _get(section, name):
    try:
        return _abs(CFG[section][name])
    except KeyError:
        sys.exit(f"config.json has no '{section}' -> '{name}' entry")


def folder(name, create=True):
    p = _get("folders", name)
    if create and (name.startswith("output_") or name == "saved_json_dir"):
        os.makedirs(p, exist_ok=True)
    return p


def logo(name="placementhub"):
    p = _get("logos", name)
    if not os.path.exists(p):
        sys.exit(f"Logo '{name}' not found at {p}. Update config.json -> logos -> {name}")
    return p


def asset(name):
    return _get("assets", name)


def saved_json(filename):
    return os.path.join(folder("saved_json_dir"), filename)


def key_file(given=None):
    """Return the key file path: the one given on the command line, otherwise a random keyN.json from keys_dir
    (so the load is spread across keys), otherwise the default from config.json."""
    if not given and PROVIDER == "deepseek": return DEEPSEEK_FILE
    if given:
        if not os.path.exists(given): sys.exit(f"Key file not found: {given}")
        return given
    import random, re
    keys_dir = CFG.get("nvidia", {}).get("keys_dir") or ""
    if keys_dir and not os.path.isabs(keys_dir): keys_dir = os.path.normpath(os.path.join(TOOLS_DIR, keys_dir))
    if keys_dir and os.path.isdir(keys_dir):
        found = [os.path.join(keys_dir, n) for n in os.listdir(keys_dir) if re.fullmatch(r"key\d+\.json", n, re.I)]
        if found:
            p = random.choice(found); print(f"  using key file: {os.path.basename(p)} (random)"); return p
    p = _get("nvidia", "default_key_file")
    if not os.path.exists(p): sys.exit(f"Key file not found: {p}")
    print(f"  using key file: {os.path.basename(p)} (default)"); return p


NIM_URL = CFG.get("nvidia", {}).get("api_url", "https://integrate.api.nvidia.com/v1/chat/completions")
MODEL = CFG.get("nvidia", {}).get("model", "moonshotai/kimi-k3.1-pro")
BRAND = CFG.get("brand", {})


def brand(name=None):
    """Brand settings from config.json -> brands. Adds 'logo_path' (full path, or None if the file is missing)."""
    name = (name or CFG.get("default_brand", "placementhub")).lower()
    brands = CFG.get("brands", {})
    if name not in brands:
        sys.exit(f"Unknown brand '{name}'. Brands in config.json: {', '.join(brands) or 'none'}")
    b = dict(brands[name]); b["id"] = name
    lp = CFG.get("logos", {}).get(b.get("logo", ""), "")
    b["logo_path"] = _abs(lp) if lp and os.path.exists(_abs(lp)) else None
    return b



# ---------------------------------------------------------------- provider: --provider nvidia|deepseek
# Read from the command line here (and removed from sys.argv) so every script supports it without changes.
PROVIDER = "nvidia"
PROVIDER_FORCED = False      # True when --provider was typed, so scripts can tell "--provider nvidia" from the default
for _i, _a in enumerate(list(sys.argv)):
    if _a.lower().startswith("--provider"):
        _v = _a.split("=", 1)[1] if "=" in _a else (sys.argv[_i + 1] if _i + 1 < len(sys.argv) else "")
        PROVIDER = _v.strip().lower(); PROVIDER_FORCED = True
        del sys.argv[_i:_i + (1 if "=" in _a else 2)]
        break
if PROVIDER not in ("nvidia", "deepseek"):
    sys.exit(f"--provider must be nvidia or deepseek (got '{PROVIDER}')")
_kd = CFG.get("nvidia", {}).get("keys_dir") or ""
if _kd and not os.path.isabs(_kd): _kd = os.path.normpath(os.path.join(TOOLS_DIR, _kd))
DEEPSEEK_FILE = CFG.get("deepseek", {}).get("key_file") or os.path.join(_kd, "deepseek.json")
if PROVIDER == "deepseek":
    if not os.path.exists(DEEPSEEK_FILE): sys.exit(f"DeepSeek key file not found: {DEEPSEEK_FILE}")
    _d = json.load(open(DEEPSEEK_FILE, encoding="utf-8-sig"))
    NIM_URL = _d.get("base_url", "https://api.deepseek.com").rstrip("/") + "/chat/completions"
    MODEL = CFG.get("deepseek", {}).get("model") or _d.get("model") or "deepseek-flash"
    print(f"  provider: DeepSeek ({MODEL})")
