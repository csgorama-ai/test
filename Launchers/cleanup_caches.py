"""Cleanup of cache and temporary files in every project folder, on the Seagate disk and the Mac's internal disk.
User 2026-12-16: "for every folder there should be a cleanup script for cleaning the cache and the temporary files ...
for the external Seagate disk as well"; daily.

One engine (this file); every project folder has a small `Cleanup_Cache_Temp.command` that runs it for that folder
only; a folder may add its own rules in `cleanup.json` ({"extra": ["relative/glob", ...], "keep": ["relative/glob"]}).
launchd daily 04:00 runs it for all folders (Launchers/cleanup_caches_daily.sh).

DELETED (only these):
  - Python caches: __pycache__/, .pytest_cache/, .mypy_cache/, .ruff_cache/
  - macOS junk: ._* (AppleDouble files on the exFAT disk), .DS_Store
  - inside BROWSER PROFILES (a folder with "Local State" = Chromium/Brave/Chrome/Edge, or "prefs.js" = Firefox):
    the cache folders only (CACHE_DIRS below). A profile whose browser is open is skipped.
  - temporary files: *.tmp, *.temp, *.crdownload, *.part, ~$* (Office lock files) older than 1 day
NEVER deleted: logins and settings (Cookies, Login Data, Local Storage, IndexedDB, Session Storage, Preferences,
  Local State, key4.db, logins.json, cookies.sqlite, places.sqlite), databases, logs, screenshots, code, data,
  .venv / node_modules / .git, anything matching a folder's "keep".
Usage: python3 cleanup_caches.py [--dry-run] [--folder PATH] [--root PATH]   (default roots: both disks)
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOTS = [Path("/Volumes/Seagate/Claudes"), Path.home() / "Downloads" / "Claudes", Path("/Volumes/Seagate/Launchers")]
LOG = Path("/Volumes/Seagate/Launchers/logs/cleanup_caches.log")
SKIP_DIRS = {".venv", "venv", "env", "node_modules", ".git", "site-packages", "dist-packages", ".Trash",
             ".Spotlight-V100", ".fseventsd", ".TemporaryItems", ".DocumentRevisions-V100"}
PY_CACHE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
JUNK_FILES = {".DS_Store"}
TEMP_GLOBS = ["*.tmp", "*.temp", "*.crdownload", "*.part", "~$*"]
TEMP_MIN_AGE = 24 * 3600
# cache folders inside a browser profile ("*" = Default, Profile 1 ...)
CACHE_DIRS = {
    "chromium": ["*/Cache", "*/Code Cache", "*/GPUCache", "*/DawnGraphiteCache", "*/DawnWebGPUCache", "*/blob_storage",
                 "*/Service Worker/CacheStorage", "*/Service Worker/ScriptCache",
                 "*/optimization_guide_hint_cache_store", "GrShaderCache", "ShaderCache", "GraphiteDawnCache",
                 "component_crx_cache", "extensions_crx_cache", "Crashpad/completed", "Crashpad/pending",
                 "BrowserMetrics", "BrowserMetrics-spare.pma"],
    "firefox": ["cache2", "startupCache", "thumbnails", "shader-cache", "crashes", "minidumps",
                "saved-telemetry-pings", "datareporting/archived", "OfflineCache", "jumpListCache"],
}
NEVER = ["Cookies", "Cookies-journal", "Login Data", "Local Storage", "IndexedDB", "Session Storage", "Preferences",
         "Secure Preferences", "Local State", "Web Data", "key4.db", "logins.json", "cookies.sqlite", "places.sqlite",
         "cert9.db", "prefs.js", "user.js", "sessionstore.jsonlz4"]


def log(line: str, quiet: bool = False):
    msg = time.strftime("%H:%M:%S ") + line
    if not quiet:
        print(msg, flush=True)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except OSError:
        pass


def size_of(p: Path) -> int:
    try:
        if p.is_symlink() or p.is_file():
            return p.lstat().st_size
        total = 0
        for dp, dns, fns in os.walk(p):
            for fn in fns:
                try:
                    total += os.lstat(os.path.join(dp, fn)).st_size
                except OSError:
                    pass
        return total
    except OSError:
        return 0


def browser_open(profile: Path) -> bool:
    r = subprocess.run(["pgrep", "-f", "--", str(profile)], capture_output=True, text=True)
    return bool(r.stdout.strip())


def profile_kind(d: Path) -> str:
    if (d / "Local State").is_file():
        return "chromium"
    if (d / "prefs.js").is_file() and any((d / x).exists() for x in ("times.json", "cookies.sqlite", "places.sqlite")):
        return "firefox"
    return ""


def protected(p: Path, keep: list[str], base: Path) -> bool:
    if p.name in NEVER:
        return True
    rel = str(p.relative_to(base)) if p.is_relative_to(base) else str(p)
    return any(fnmatch.fnmatch(rel, k) for k in keep)


class Cleaner:
    def __init__(self, dry: bool):
        self.dry = dry
        self.freed = 0
        self.items = 0
        self.by_kind: dict[str, int] = {}

    def remove(self, p: Path, kind: str, base: Path, keep: list[str]):
        if protected(p, keep, base) or not os.path.lexists(p):
            return
        n = size_of(p)
        if self.dry:
            if n >= 1024 * 1024:
                log(f"    would delete {n / 1048576:7.1f} MB  {p}", quiet=True)
        else:
            try:
                if p.is_dir() and not p.is_symlink():
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    p.unlink(missing_ok=True)
            except OSError as e:
                log(f"    could not delete {p}: {e}")
                return
        self.freed += n
        self.items += 1
        self.by_kind[kind] = self.by_kind.get(kind, 0) + n

    def clean_profile(self, d: Path, kind: str, base: Path, keep: list[str]):
        if browser_open(d):
            log(f"  SKIPPED (browser open): {d}")
            return
        for pat in CACHE_DIRS[kind]:
            for t in d.glob(pat):
                self.remove(t, "browser cache", base, keep)

    def clean_folder(self, base: Path):
        cfg = {}
        try:
            cfg = json.loads((base / "cleanup.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        keep = list(cfg.get("keep", []))
        for pat in cfg.get("extra", []):
            for t in base.glob(pat):
                self.remove(t, "folder rule", base, keep)
        now = time.time()
        for dp, dns, fns in os.walk(base):
            d = Path(dp)
            kind = profile_kind(d)
            if kind:
                self.clean_profile(d, kind, base, keep)
                dns[:] = []                      # nothing else inside a profile is touched
                continue
            for dn in list(dns):
                if dn in SKIP_DIRS:
                    dns.remove(dn)
                elif dn in PY_CACHE_DIRS:
                    self.remove(d / dn, "python cache", base, keep)
                    dns.remove(dn)
            for fn in fns:
                p = d / fn
                if fn.startswith("._") or fn in JUNK_FILES:
                    self.remove(p, "macOS junk", base, keep)
                elif any(fnmatch.fnmatch(fn, g) for g in TEMP_GLOBS):
                    try:
                        if now - p.stat().st_mtime > TEMP_MIN_AGE:
                            self.remove(p, "temporary files", base, keep)
                    except OSError:
                        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="list only, delete nothing")
    ap.add_argument("--folder", help="clean only this project folder")
    ap.add_argument("--root", action="append", help="clean every folder under this root (default: both disks)")
    a = ap.parse_args()
    roots: set[Path] = set()
    if a.folder:
        folders = [Path(a.folder).expanduser().resolve()]
    else:
        folders = []
        for r in ([Path(x).expanduser() for x in a.root] if a.root else ROOTS):
            if not r.is_dir():
                log(f"(not found, skipped) {r}")
                continue
            roots.add(r)
            folders += [r / x for x in sorted(os.listdir(r)) if (r / x).is_dir() and x not in SKIP_DIRS]
            folders.append(r)                            # the root itself: only its loose files (folders done above)
    log(f"================ {time.strftime('%Y-%m-%d')} cache / temp cleanup{' (DRY RUN)' if a.dry_run else ''}: "
        f"{len(folders)} folder(s)")
    total = Cleaner(a.dry_run)
    for f in folders:
        c = Cleaner(a.dry_run)
        if f not in roots:
            c.clean_folder(f)
        else:                                            # a root: only its loose ._* / .DS_Store files
            for x in os.listdir(f):
                p = f / x
                if p.is_file() and (x.startswith("._") or x in JUNK_FILES):
                    c.remove(p, "macOS junk", f, [])
        if c.freed >= 1024 * 1024 or (a.folder and c.items):
            parts = ", ".join(f"{k} {v / 1048576:.0f} MB" for k, v in sorted(c.by_kind.items(), key=lambda kv: -kv[1]))
            log(f"  {f}: {c.freed / 1048576:.0f} MB in {c.items} item(s) ({parts})")
        total.freed += c.freed
        total.items += c.items
        for k, v in c.by_kind.items():
            total.by_kind[k] = total.by_kind.get(k, 0) + v
    parts = ", ".join(f"{k} {v / 1048576:.0f} MB" for k, v in sorted(total.by_kind.items(), key=lambda kv: -kv[1]))
    log(f"{'WOULD FREE' if a.dry_run else 'FREED'} {total.freed / 1048576:.0f} MB in {total.items} item(s): {parts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
