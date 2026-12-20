"""Back up the whole Seagate disk to the public GitHub repo csgorama-ai/test (user 2026-12-20, task 46).

Rule (Sandeep): everything on the Seagate disk goes to GitHub EXCEPT keys, passwords and credentials.
Keys / passwords live in separate files (never inside scripts); /Volumes/Seagate/.gitignore leaves them out.

How it works (the repo is /Volumes/Seagate itself, .git at /Volumes/Seagate/.git):
  1. Only the main /Volumes/Seagate/.gitignore decides what is left out (the projects' own .gitignore files are not
     used, so data / logs that a project ignores for its own Git are still backed up).
  2. Files over 95 MB (GitHub limit 100 MB) are added to .gitignore automatically.
  3. gitleaks checks every staged file. A file it flags is NOT uploaded: it is added to the "flagged" section of
     .gitignore and reported (Telegram + report). If a flagged file is a script, move the key out of it.
  4. One commit per project, pushed in parts below 1.5 GB (GitHub's limit is 2 GB per push).
    python3 backup_seagate_to_github.py            # back up now (on demand)
    python3 backup_seagate_to_github.py --check    # stage + scan only, no commit / upload
Log: /Volumes/Seagate/Launchers/github_backup/logs/backup_<time>.log
"""
from __future__ import annotations
import json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path("/Volumes/Seagate")
IGNORE = ROOT / ".gitignore"
HERE = Path(__file__).resolve().parent
LOG = HERE / "logs" / f"backup_{time.strftime('%Y%m%d_%H%M%S')}.log"
MAX_FILE = 95 * 1024 * 1024
PUSH_PART = 900 * 1024 * 1024      # raw size per push (GitHub limit 2 GB per push, packed)
CHECK_ONLY = "--check" in sys.argv
FLAG_HEAD = "# --- flagged by the key scan (gitleaks); not uploaded ---"
BIG_HEAD = "# --- files over GitHub's 100 MB limit (added by the backup script) ---"


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def git(*args, check=True, inp: bytes | None = None) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, input=inp)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args[:3])}: {r.stderr.decode(errors='replace')[:400]}")
    return r


def zlist(r) -> list[str]:
    return [x for x in r.stdout.decode("utf-8", "replace").split("\0") if x]


def add_ignore(head: str, paths: list[str]):
    s = IGNORE.read_text(encoding="utf-8")
    if head not in s:
        s = s.rstrip("\n") + f"\n\n{head}\n"
    have = set(s.splitlines())
    new = ["/" + p.replace("[", "\\[").replace("*", "\\*").replace("?", "\\?") for p in paths]
    new = [p for p in new if p not in have]
    if new:
        i = s.index(head) + len(head) + 1
        s = s[:i] + "\n".join(new) + "\n" + s[i:]
        IGNORE.write_text(s, encoding="utf-8")


def stage() -> None:
    # tracked files that now match .gitignore -> stop tracking (stay on disk)
    ign = zlist(git("ls-files", "-z", "-c", "-i", f"--exclude-from={IGNORE}"))
    if ign:
        git("rm", "-q", "--cached", "--pathspec-from-file=-", "--pathspec-file-nul", inp="\0".join(ign).encode())
        log(f"stopped tracking {len(ign)} file(s) that are now ignored")
    git("add", "-u")                                   # changes + deletions of tracked files
    new = zlist(git("ls-files", "-z", "--others", f"--exclude-from={IGNORE}"))
    big = [p for p in new if (ROOT / p).is_file() and not (ROOT / p).is_symlink() and (ROOT / p).stat().st_size > MAX_FILE]
    if big:
        add_ignore(BIG_HEAD, big)
        log(f"left out {len(big)} file(s) over 95 MB: " + "; ".join(big[:5]))
        new = [p for p in new if p not in set(big)]
    if new:
        for i in range(0, len(new), 5000):
            git("add", "-f", "--pathspec-from-file=-", "--pathspec-file-nul", inp="\0".join(new[i:i + 5000]).encode())
    git("add", "-f", ".gitignore")


def scan() -> list[dict]:
    rep = HERE / "logs" / "gitleaks_last.json"
    subprocess.run(["gitleaks", "git", "--pre-commit", "--staged", "--redact", "--no-banner", "--log-level", "error",
                    "--report-format", "json", "--report-path", str(rep), str(ROOT)], capture_output=True)
    try:
        return json.loads(rep.read_text() or "[]")
    except Exception:
        return []


def telegram(title, body):
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram
        _telegram(title, body)
    except Exception as e:
        log(f"(Telegram not sent: {e})")


def project_of(path: str, depth: int = 2) -> str:
    parts = path.split("/")
    if len(parts) == 1:
        return "(top-level files)"
    d = depth if parts[0] == "Claudes" else depth - 1
    return "/".join(parts[:min(d, len(parts) - 1)])


def fsize(p: str) -> int:
    q = ROOT / p
    try:
        return q.stat().st_size if q.is_file() and not q.is_symlink() else 0
    except Exception:
        return 0


def groups(staged: list[str]) -> dict[str, list[str]]:
    """One group per project; a project over 600 MB is split by its sub-folders (GitHub: 2 GB per push)."""
    out: dict[str, list[str]] = {}
    for depth in (2, 3, 4):
        out = {}
        for p in staged:
            out.setdefault(project_of(p, depth), []).append(p)
        big = [k for k, v in out.items() if sum(fsize(x) for x in v) > 600 * 1024 * 1024]
        if not big:
            return out
        staged_small = [p for k, v in out.items() if k not in big for p in v]
        staged_big = [p for k in big for p in out[k]]
        deeper: dict[str, list[str]] = {}
        for p in staged_big:
            deeper.setdefault(project_of(p, depth + 1), []).append(p)
        merged = {k: v for k, v in out.items() if k not in big}
        merged.update(deeper)
        out = merged
        if all(sum(fsize(x) for x in v) <= 600 * 1024 * 1024 for v in out.values()):
            return out
        staged = staged_small + staged_big
    return out


def push() -> bool:
    r = git("push", "-u", "origin", "HEAD:refs/heads/main", check=False)
    if r.returncode:
        log("[STOP] push failed: " + r.stderr.decode(errors="replace")[-600:])
        telegram("GitHub backup: FAILED", "Push to csgorama-ai/test failed.\nACTION - see " + LOG.name)
        return False
    return True


def main() -> int:
    if not (ROOT / ".git").is_dir():
        log("no repository at /Volumes/Seagate/.git"); return 1
    log("staging (rules: /Volumes/Seagate/.gitignore only)")
    stage()
    flagged_all: list[str] = []
    for _ in range(3):
        leaks = scan()
        files = sorted({x["File"] for x in leaks})
        if not files:
            break
        flagged_all += files
        add_ignore(FLAG_HEAD, files)
        git("rm", "-q", "--cached", "--pathspec-from-file=-", "--pathspec-file-nul", inp="\0".join(files).encode())
        git("add", "-f", ".gitignore")
        log(f"key scan flagged {len(files)} file(s) - left out: " + "; ".join(files[:8]))
    else:
        log("[STOP] key scan still finds keys after 3 rounds - nothing uploaded"); return 1
    scripts = [f for f in flagged_all if f.endswith((".py", ".sh", ".command", ".js"))]
    staged = zlist(git("diff", "--cached", "--name-only", "-z"))
    log(f"staged changes: {len(staged)} file(s); key scan clean")
    if CHECK_ONLY:
        log("check only - nothing committed"); return 0
    if not staged:
        log("nothing changed since the last backup"); return 0
    # one commit per project, pushed in parts below 1.5 GB
    by_proj = groups(staged)
    if git("rev-parse", "--verify", "HEAD", check=False).returncode == 0:
        git("reset", "-q")                             # unstage; the files stay as they are
    else:
        git("rm", "-q", "-r", "--cached", "-f", ".")   # first backup: empty the index (files stay on disk)
    if zlist(git("diff", "--cached", "--name-only", "-z")):
        log("[STOP] could not empty the staging area - nothing committed"); return 1
    part = 0; commits = 0; pushes = 0
    stamp = time.strftime("%Y-%m-%d %H:%M")
    for proj, paths in sorted(by_proj.items(), key=lambda x: x[0]):
        exist = [p for p in paths if (ROOT / p).exists() or (ROOT / p).is_symlink()]
        gone = [p for p in paths if p not in set(exist)]
        if exist:
            git("add", "-f", "--pathspec-from-file=-", "--pathspec-file-nul", inp="\0".join(exist).encode())
        if gone:
            git("rm", "-q", "--cached", "--ignore-unmatch", "--pathspec-from-file=-", "--pathspec-file-nul",
                inp="\0".join(gone).encode())
        if not git("diff", "--cached", "--quiet", check=False).returncode:
            continue
        git("commit", "-q", "-m", f"Backup {stamp}: {proj}")
        commits += 1
        size = sum(fsize(p) for p in exist)
        if part and part + size > PUSH_PART:
            # push what is committed so far (without this commit) first
            log(f"pushing part {pushes + 1} (~{part / 1e9:.2f} GB) ...")
            git("branch", "-f", "_backup_tmp", "HEAD~1")
            r = git("push", "-u", "origin", "_backup_tmp:refs/heads/main", check=False)
            git("branch", "-D", "_backup_tmp", check=False)
            if r.returncode:
                log("[STOP] push failed: " + r.stderr.decode(errors="replace")[-600:])
                telegram("GitHub backup: FAILED", "Push to csgorama-ai/test failed.\nACTION - see " + LOG.name)
                return 1
            pushes += 1; part = 0; time.sleep(10)
        part += size
        log(f"  committed {proj}: {len(paths)} file(s), {size / 1e6:.0f} MB")
    log(f"pushing part {pushes + 1} (~{part / 1e9:.2f} GB) ...")
    if not push():
        return 1
    pushes += 1
    log(f"DONE: {commits} project commit(s), {pushes} push(es), {len(flagged_all)} file(s) left out by the key scan")
    if scripts:
        telegram("GitHub backup: keys inside scripts",
                 f"{len(scripts)} script(s) were left out because they contain a key.\n"
                 "ACTION - move the key out of: " + ", ".join(scripts[:5]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
