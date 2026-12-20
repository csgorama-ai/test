"""Backup of all Mac projects to the public GitHub repo csgorama-ai/test (user 2026-12-20, task 46).

User rules: public repo; personal details may be uploaded; NEVER keys, passwords, credentials.
One folder per project. Live project folders are only READ; the copy is built in /Volumes/Seagate/GitHub_Backup.

What is left out:
  - browser profiles (logged-in sessions = credentials), detected by their files (cookies, Local State, prefs.js)
  - key / password / credential files by name (.env, *token*.json, *credential*, *secret*, *password*, keys folders)
  - SQLite databases with password / token / cookie columns
  - .git history (old commits may hold keys), virtualenvs, node_modules, caches, __pycache__, macOS ._ files
  - files over 50 MB (GitHub limit 100 MB)
What is changed in the copy (live files untouched): API keys, bot tokens and quoted password / key values in text
files are replaced with REDACTED.

    python3 backup_to_github.py --plan     # sizes and counts only, nothing copied
    python3 backup_to_github.py --build    # build / refresh the copy + report (no upload)
    python3 backup_to_github.py --push     # build, check with gitleaks, commit per project, upload
Report: /Volumes/Seagate/GitHub_Backup/_backup_report.txt (also logs/ next to this script)
"""
from __future__ import annotations
import os, re, shutil, sqlite3, subprocess, sys, time
from pathlib import Path

HOME = Path.home()
DEST = Path("/Volumes/Seagate/GitHub_Backup")
HERE = Path(__file__).resolve().parent
SOURCES = [  # (source folder, folder name in the repo, one sub-folder per project?)
    (Path("/Volumes/Seagate/Claudes"), "Seagate_Claudes", True),
    (HOME / "Downloads" / "Claudes", "Mac_Downloads_Claudes", True),
    (Path("/Volumes/Seagate/Launchers"), "Launchers", False),
]
EXTRA_FILES = [(Path("/Volumes/Seagate/TASKS.md"), "TASKS.md")]
LAUNCH_AGENTS = HOME / "Library" / "LaunchAgents"
MAX_BYTES = 50 * 1024 * 1024

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".cache",
             "Cache", "Code Cache", "GPUCache", "cache2", "site-packages", ".Trash", ".idea", ".vscode",
             "keysai", "nvidia_keys", "nvidia keys2", "ntfy", "GitHub_Backup", "wheels"}
# log / screenshot folders: bulk (3.3 GB) and they can show one-time codes or signed-in pages (user rule: no credentials)
LOG_DIR = re.compile(r"^(logs?|logs?_.*|.*_logs?|logs_and_reports|screenshots?|.*_screenshots?|debug|traces?)$", re.I)
PROFILE_DIR = re.compile(r"profile|user_data|user data|^\.chrome|^\.mozilla", re.I)
SKIP_EXT = {".log", ".whl", ".exe", ".dmg", ".pkg", ".zip"}
PROFILE_MARKERS = {"cookies.sqlite", "Cookies", "Local State", "prefs.js", "key4.db", "logins.json", "Login Data",
                   "places.sqlite", "Preferences", "Web Data", "times.json", "compatibility.ini"}
SECRET_NAME = re.compile(r"(^\.env)|email_config|smtp|app_?pw|credential|secret|password|passwd|token|cookie|\.pem$|\.key$|\.p12$|\.pfx$|"
                         r"keychain|apikey|api_key|app_pass|client_secret|service_account|\.netrc$|id_rsa|id_ed25519",
                         re.I)
TEXT_EXT = {".py", ".sh", ".command", ".bat", ".ps1", ".js", ".ts", ".json", ".txt", ".md", ".html", ".htm", ".css",
            ".yml", ".yaml", ".toml", ".ini", ".cfg", ".conf", ".csv", ".tsv", ".jsonl", ".xml", ".plist", ".env",
            ".log", ".sql", ".bak", ".old", ".tmpl", ".j2", ".rst", ".zsh", ".vbs", ".ahk", ""}
KEY_PATTERNS = [
    re.compile(r"sk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,}"),           # OpenAI / DeepSeek / Anthropic style
    re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),                        # GitHub
    re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_\-]{30,}"),                  # Telegram bot token
    re.compile(r"AIza[0-9A-Za-z_\-]{35}"),                            # Google API key
    re.compile(r"xkeysib-[A-Za-z0-9\-]{40,}|xsmtpsib-[A-Za-z0-9\-]{40,}"),   # Brevo
    re.compile(r"nvapi-[A-Za-z0-9_\-]{30,}"),                         # NVIDIA
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),                              # AWS
    re.compile(r"\bgsk_[A-Za-z0-9]{30,}"),                            # Groq
    re.compile(r"\bhf_[A-Za-z0-9]{30,}"),                             # Hugging Face
    re.compile(r"\bya29\.[A-Za-z0-9_\-]{20,}"),                       # Google OAuth access token
    re.compile(r"\b1//0[A-Za-z0-9_\-]{30,}"),                         # Google refresh token
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z ]*PRIVATE KEY-----"),
]
WORD = (r"(?:password|passwd|pwd|pass|app_?password|api_?key|apikey|secret|client_secret|token|auth_?token|"
        r"access_?token|refresh_?token|bot_?token|private_?key|smtp_?pass|imap_?pass)")
ASSIGN = [  # quoted value after a key-like name:  PASSWORD = "xyz" / "api_key": "xyz" / --password 'xyz'
    re.compile(r"(?i)(\b[\w\-]*" + WORD + r"[\w\-]*[\"']?\s*[:=]\s*[\"'])([^\"'\n]{6,})([\"'])"),
    re.compile(r"(?i)(\bexport\s+[\w]*" + WORD + r"[\w]*=)([^\s\"'#]{6,})"),
    re.compile(r"(?i)(\b[A-Z_]*" + WORD + r"[A-Z_]*=)([^\s\"'#]{8,})"),   # KEY=value in .env-style lines
]
APP_PW_QUOTED = re.compile(r"([\"'])[a-z]{4} [a-z]{4} [a-z]{4} [a-z]{4}\1")   # Gmail app password anywhere
APP_PW = re.compile(r"\b[a-z]{4} [a-z]{4} [a-z]{4} [a-z]{4}\b|\b[a-z]{16}\b")   # Gmail app password (only on pass lines)
SECRET_DB_COL = re.compile(r"password|passwd|token|cookie|secret|credential|api_?key|otp_code|session", re.I)


class Report:
    def __init__(self):
        self.lines: list[str] = []
        self.size = 0; self.files = 0
        self.skipped: dict[str, list[str]] = {}
        self.redacted: list[str] = []
        self.per_project: dict[str, list[int]] = {}

    def skip(self, why: str, path: Path):
        self.skipped.setdefault(why, []).append(str(path))


def is_profile(d: Path) -> bool:
    try:
        names = set(os.listdir(d))
    except Exception:
        return False
    hits = names & PROFILE_MARKERS
    return len(hits) >= 2 or "cookies.sqlite" in hits or "Local State" in hits or "key4.db" in hits


def db_has_secrets(p: Path) -> str:
    try:
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=2)
        rows = con.execute("select name, sql from sqlite_master where type='table'").fetchall()
        con.close()
    except Exception as e:
        return f"unreadable ({str(e)[:40]})"
    for name, sql in rows:
        if SECRET_DB_COL.search(name or "") or SECRET_DB_COL.search(sql or ""):
            return f"table {name}"
    return ""


def db_has_key_text(p: Path) -> str:
    try:
        raw = p.read_bytes().decode("latin-1")
    except Exception:
        return ""
    for rx in KEY_PATTERNS + [APP_PW_QUOTED]:
        if rx.search(raw):
            return "key text inside"
    return ""


def redact(text: str) -> tuple[str, int]:
    n = 0
    for rx in KEY_PATTERNS:
        text, k = rx.subn("REDACTED", text); n += k
    text, k = APP_PW_QUOTED.subn(lambda m: m.group(1) + "REDACTED" + m.group(1), text); n += k
    for rx in ASSIGN:
        def rep(m):
            val = m.group(2)
            if val.startswith(("os.", "{", "$", "<", "REDACTED", "http", "/", "~")) or " " in val.strip() and len(val) > 40:
                return m.group(0)
            return m.group(1) + "REDACTED" + (m.group(3) if m.lastindex and m.lastindex >= 3 else "")
        text, k = rx.subn(rep, text); n += k
    out = []
    for line in text.split("\n"):
        if re.search(r"(?i)pass|app.?pw", line) and APP_PW.search(line):
            line2 = APP_PW.sub("REDACTED", line)
            if line2 != line:
                n += 1; line = line2
        out.append(line)
    return "\n".join(out), n


def walk_copy(src: Path, dst: Path, rep: Report, project: str, do_copy: bool):
    for root, dirs, files in os.walk(src, followlinks=False):
        r = Path(root)
        keep = []
        for d in dirs:
            dp = r / d
            if d in SKIP_DIRS or d.startswith("._"):
                rep.skip("cache / venv / git / keys folder", dp); continue
            if dp.is_symlink():
                rep.skip("symlink (target backed up from its own place)", dp); continue
            if is_profile(dp) or PROFILE_DIR.search(d) or os.path.isdir(dp / "Default"):
                rep.skip("browser profile (logged-in session)", dp); continue
            if LOG_DIR.match(d):
                rep.skip("log / screenshot folder", dp); continue
            if re.search(r"(^|_)(brave|chrome|firefox|edge)_?profile|user.?data$|profiles?$", d, re.I):
                rep.skip("browser profile (logged-in session)", dp); continue
            keep.append(d)
        dirs[:] = keep
        if is_profile(r):
            dirs[:] = []; rep.skip("browser profile (logged-in session)", r); continue
        for f in files:
            sp = r / f
            if f.startswith("._") or f == ".DS_Store" or sp.is_symlink():
                continue
            if SECRET_NAME.search(f):
                rep.skip("key / password / credential file", sp); continue
            try:
                size = sp.stat().st_size
            except Exception:
                continue
            if size > MAX_BYTES:
                rep.skip("over 50 MB", sp); continue
            ext = sp.suffix.lower()
            if ext in SKIP_EXT:
                rep.skip("log / installer / zip file", sp); continue
            if ext in (".db", ".sqlite", ".sqlite3"):
                why = db_has_secrets(sp) or db_has_key_text(sp)
                if why:
                    rep.skip(f"database with password / token / cookie data", sp); continue
            dp = dst / sp.relative_to(src)
            rep.files += 1; rep.size += size
            st = rep.per_project.setdefault(project, [0, 0]); st[0] += 1; st[1] += size
            if not do_copy:
                continue
            dp.parent.mkdir(parents=True, exist_ok=True)
            if ext in TEXT_EXT or ext.startswith(".bak"):
                try:
                    raw = sp.read_bytes()
                    if b"\x00" not in raw[:4096]:
                        txt = raw.decode("utf-8")
                        new, n = redact(txt)
                        if n:
                            rep.redacted.append(f"{n:4d}  {sp}")
                        if not (dp.exists() and dp.read_text("utf-8", errors="replace") == new):
                            dp.write_text(new, "utf-8")
                        continue
                except UnicodeDecodeError:
                    pass
                except Exception:
                    pass
            if not (dp.exists() and dp.stat().st_size == size and dp.stat().st_mtime >= sp.stat().st_mtime):
                shutil.copy2(sp, dp)


def build(do_copy: bool) -> Report:
    rep = Report()
    for src, name, per_project in SOURCES:
        if per_project:
            for child in sorted(src.iterdir()):
                if child.name.startswith("._") or child.name in SKIP_DIRS or child.name == ".DS_Store":
                    continue
                if child.is_symlink():
                    rep.skip("symlink (target backed up from its own place)", child); continue
                if child.is_dir():
                    if is_profile(child):
                        rep.skip("browser profile (logged-in session)", child); continue
                    walk_copy(child, DEST / name / child.name, rep, f"{name}/{child.name}", do_copy)
            # loose files at the top of the folder
            tmp = DEST / name / "_top_level_files"
            for f in sorted(src.iterdir()):
                if f.is_file() and not f.is_symlink() and not f.name.startswith("._") and f.name != ".DS_Store":
                    if SECRET_NAME.search(f.name):
                        rep.skip("key / password / credential file", f); continue
                    if f.stat().st_size > MAX_BYTES:
                        rep.skip("over 50 MB", f); continue
                    rep.files += 1; rep.size += f.stat().st_size
                    st = rep.per_project.setdefault(f"{name}/_top_level_files", [0, 0]); st[0] += 1; st[1] += f.stat().st_size
                    if do_copy:
                        tmp.mkdir(parents=True, exist_ok=True)
                        _copy_one(f, tmp / f.name, rep)
        else:
            walk_copy(src, DEST / name, rep, name, do_copy)
    for f, rel in EXTRA_FILES:
        if f.exists():
            rep.files += 1; rep.size += f.stat().st_size
            if do_copy:
                _copy_one(f, DEST / rel, rep)
    for f in sorted(LAUNCH_AGENTS.glob("com.sandeep.*.plist")):
        rep.files += 1; rep.size += f.stat().st_size
        if do_copy:
            (DEST / "LaunchAgents").mkdir(parents=True, exist_ok=True)
            _copy_one(f, DEST / "LaunchAgents" / f.name, rep)
    return rep


def _copy_one(sp: Path, dp: Path, rep: Report):
    try:
        txt = sp.read_text("utf-8")
        new, n = redact(txt)
        if n:
            rep.redacted.append(f"{n:4d}  {sp}")
        dp.write_text(new, "utf-8")
    except Exception:
        shutil.copy2(sp, dp)


def human(n: float) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} TB"


def write_report(rep: Report, mode: str) -> Path:
    L = [f"GitHub backup {mode} {time.strftime('%Y-%m-%d %H:%M')}",
         f"to upload: {rep.files} files, {human(rep.size)}", "", "== per project (files, size)"]
    for k, (n, s) in sorted(rep.per_project.items(), key=lambda x: -x[1][1]):
        L.append(f"{human(s):>10}  {n:7d}  {k}")
    L += ["", "== left out (count)"]
    for why, items in rep.skipped.items():
        L.append(f"{len(items):6d}  {why}")
    for why, items in rep.skipped.items():
        L += ["", f"== left out: {why}"] + items[:400] + ([f"... {len(items) - 400} more"] if len(items) > 400 else [])
    L += ["", f"== redacted in the copy ({len(rep.redacted)} files; count = values replaced)"] + rep.redacted
    out = HERE / "logs" / f"report_{mode}_{time.strftime('%Y%m%d_%H%M%S')}.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(L), "utf-8")
    if mode != "plan":
        (DEST / "_backup_report.txt").write_text("\n".join(L), "utf-8")
    return out


def main() -> int:
    mode = "plan" if "--plan" in sys.argv else "push" if "--push" in sys.argv else "build"
    rep = build(do_copy=mode != "plan")
    out = write_report(rep, mode)
    print(f"{mode}: {rep.files} files, {human(rep.size)}; report {out}")
    for why, items in rep.skipped.items():
        print(f"  left out {len(items):6d}  {why}")
    print(f"  redacted values in {len(rep.redacted)} files")
    if mode == "push":
        print("push: not enabled yet - run gitleaks and review the report first")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
