#!/usr/bin/env python3
"""Build the GPT Guru Instagram VPS package (user 2026-12-31). Re-run it on the day of the move (Monday) so the zip
carries the LATEST campaign database - the Mac keeps commenting until then.

    python3 /Volumes/Seagate/Launchers/vps_gptguru/build_zip.py        -> ~/Downloads/GPTGuru_Instagram_VPS_<date>.zip

Inside the zip (top folder "Claudes", the code looks for that name):
  Instagram_College_Comments/   the project: src (Linux changes applied), campaign gpt_guru_2027 (DB snapshot),
                                college list, config, linux/ (setup, run, login, cron)
  shared/                       everything that lived OUTSIDE the project on the Mac: helper scripts, AI keys,
                                the notifier (email), secrets/email_config.json (EMPTY - fill in on the VPS)
  scripts, keysai, nvidia_keys, ntfy_notifier.py   links into shared/ (same layout as the Mac)
Nothing for Telegram, no browser profile, no Instagram password, no Google app password.
The Mac project files are only READ - nothing on the Mac is changed.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "template"
MAC = Path("/Volumes/Seagate/Claudes")
PROJ = MAC / "Instagram_College_Comments"
OUT = Path.home() / "Downloads" / f"GPTGuru_Instagram_VPS_{time.strftime('%Y%m%d_%H%M')}.zip"

SRC_FILES = ["college_suite.py", "college_config.py", "college_utils.py", "college_db.py", "college_prompts.py"]

PATCHES = {
    "college_config.py": [
        ('IS_MAC = sys.platform == "darwin"\n',
         'IS_MAC = sys.platform == "darwin"\nIS_LINUX = sys.platform.startswith("linux")   # VPS package (2026-12-31)\n'),
        ("BROWSER                = BROWSERS[BROWSER_KEY]\n",
         '''if IS_LINUX:
    # VPS (user 2026-12-31): both GPT Guru accounts in Firefox, each with its own profile and Marionette port.
    #   "brave" lane = PlacementHub official account, "edge" lane = internsafar2026. jain35 is not used here.
    # Override with the environment (linux/vps.env): IG_HANDLE_*, IG_PORT_*.
    _FF_DIR = os.path.join(SCRIPT_DIR, "firefox_profiles")
    for _key, _env, _handle, _port in (("brave", "PLACEMENTHUB", "placementhubofficial", 2832),
                                       ("edge", "INTERNSAFAR", "internsafar2026", 2833)):
        _h = (os.environ.get(f"IG_HANDLE_{_env}") or _handle).lstrip("@").lower()
        BROWSERS[_key].update({
            "name": f"Firefox (@{_h})",
            "process": "firefox",
            "exe_candidates": [],
            "debug_port": int(os.environ.get(f"IG_PORT_{_env}") or _port),
            "profile_dir": os.path.join(_FF_DIR, _h),
            "engine": "firefox",
            "ig_username": _h,
        })
    BROWSERS["avast"].update(BROWSERS["edge"])
BROWSER                = BROWSERS[BROWSER_KEY]
'''),
        ('USE_FIREFOX            = IS_MAC and BROWSER.get("engine") == "firefox"',
         'USE_FIREFOX            = (IS_MAC or IS_LINUX) and BROWSER.get("engine") == "firefox"'),
    ],
    "college_utils.py": [
        ('IS_MAC = sys.platform == "darwin"\nif IS_MAC:\n    import ig_mac_firefox as mac_ff',
         'IS_MAC = sys.platform == "darwin"\nIS_LINUX = sys.platform.startswith("linux")\nif IS_MAC:\n'
         '    import ig_mac_firefox as mac_ff\nelif IS_LINUX:\n'
         '    import ig_linux_firefox as mac_ff   # VPS: same functions, Linux Firefox (Xvfb or -headless)'),
        ("    if IS_MAC:\n        mac_ff.speak(text)\n        return",
         "    if IS_MAC or IS_LINUX:\n        mac_ff.speak(text)\n        return"),
        ("    if IS_MAC:\n        return []   # Windows-only",
         "    if IS_MAC or IS_LINUX:\n        return []   # Windows-only"),
    ],
    "college_suite.py": [
        ("    if IS_MAC:\n        # Firefox: geckodriver send_keys handles emoji",
         "    if IS_MAC or college_config.USE_FIREFOX:\n        # Firefox: geckodriver send_keys handles emoji"),
        ("    my_handle = get_logged_in_username(driver)\n",
         '''    my_handle = get_logged_in_username(driver)
    _expect = (os.environ.get("IG_EXPECT_HANDLE") or "").lstrip("@").lower()   # VPS: never post from the wrong account
    if _expect and my_handle and my_handle != _expect:
        logger.error(f"❌ This profile is logged in as @{my_handle}, expected @{_expect} — nothing posted.")
        notify_error(f"Instagram college comments NOT run (@{_expect})",
                     f"The Firefox profile for @{_expect} is logged in as @{my_handle}. Log in again with linux/login.sh.")
        close_browser(driver)
        conn.close()
        return 1
'''),
    ],
}


def patch(path: Path, pairs) -> None:
    s = path.read_text(encoding="utf-8")
    for a, b in pairs:
        n = s.count(a)
        if n != 1:
            raise SystemExit(f"PATCH FAILED in {path.name}: expected 1 match, found {n}: {a[:70]!r}\n"
                             "The Mac code changed - update PATCHES in build_zip.py.")
        s = s.replace(a, b)
    path.write_text(s, encoding="utf-8")


def main() -> int:
    stage = Path(tempfile.mkdtemp(prefix="gptguru_vps_"))
    C = stage / "Claudes"
    P = C / "Instagram_College_Comments"
    sh = C / "shared"
    for d in (P / "src", P / "config", P / "data", P / "campaigns/gpt_guru_2027/data", sh / "scripts",
              sh / "keysai", sh / "nvidia_keys", sh / "nvidia keys2", sh / "secrets"):
        d.mkdir(parents=True, exist_ok=True)

    # --- the project
    for f in SRC_FILES:
        shutil.copy2(PROJ / "src" / f, P / "src" / f)
    for f, pairs in PATCHES.items():
        patch(P / "src" / f, pairs)
    shutil.copy2(PROJ / "college_instagram_handles.csv", P)
    shutil.copy2(PROJ / "data" / "blocked_handles.txt", P / "data")
    for f in ("run_settings.json", "run_settings_edge_competition.json"):
        shutil.copy2(PROJ / "config" / f, P / "config")
    camp = PROJ / "campaigns" / "gpt_guru_2027"
    shutil.copy2(camp / "campaign.json", P / "campaigns/gpt_guru_2027")
    shutil.copy2(camp / "data" / "sent_links.jsonl", P / "campaigns/gpt_guru_2027/data")
    src_db = sqlite3.connect(f"file:{camp / 'data' / 'college_comments.db'}?mode=ro", uri=True)
    dst_db = sqlite3.connect(P / "campaigns/gpt_guru_2027/data/college_comments.db")
    src_db.backup(dst_db)                                   # consistent snapshot even while the Mac writes
    n_comments, last = dst_db.execute("select count(*), max(commented_at) from college_comments").fetchone()
    dst_db.close(); src_db.close()

    # --- everything that was outside the project -> shared/
    shutil.copy2(MAC / "shared/scripts/ig_human_pace.py", sh / "scripts")
    shutil.copy2(MAC / "shared/scripts/nvidia_llm.py", sh / "scripts")
    shutil.copy2(MAC / "keysai/deepseek_key.json", sh / "keysai")
    shutil.copy2(MAC / "nvidia_keys/heyroute.json", sh / "nvidia_keys")
    for k in sorted((MAC / "shared/nvidia keys2").glob("key-*.json")):
        shutil.copy2(k, sh / "nvidia keys2")

    # --- Linux files (setup / run / login / cron / Firefox helper / email notifier / empty email config / README)
    shutil.copytree(TEMPLATE, C, dirs_exist_ok=True)
    for l in ("scripts", "keysai", "nvidia_keys", "ntfy_notifier.py"):
        os.symlink(f"shared/{l}", C / l)
    for p in C.rglob("._*"):
        p.unlink()
    for p in (P / "linux").glob("*.sh"):
        p.chmod(0o755)

    # --- safety checks before zipping
    names = [str(p.relative_to(C)) for p in C.rglob("*")]
    bad = [n for n in names if "telegram" in n.lower() or "cookies" in n.lower() or "profile" in n.lower().split("/")[-1]]
    if bad:
        raise SystemExit(f"STOP: unexpected files in the package: {bad}")
    cfg = (sh / "secrets/email_config.json").read_text()
    if '"app_password": ""' not in cfg or '"sender_email": ""' not in cfg:
        raise SystemExit("STOP: email_config.json is not empty")
    r = subprocess.run(["python3", "-m", "py_compile", *[str(p) for p in C.rglob("*.py") if not p.is_symlink()]],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("STOP: Python syntax error\n" + r.stderr)
    for p in (P / "linux").glob("*.sh"):
        r = subprocess.run(["bash", "-n", str(p)], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"STOP: shell syntax error in {p.name}\n{r.stderr}")
    shutil.rmtree(C / "__pycache__", ignore_errors=True)
    for d in C.rglob("__pycache__"):
        shutil.rmtree(d, ignore_errors=True)

    # --- zip (symlinks kept as links: -y)
    if OUT.exists():
        OUT.unlink()
    subprocess.run(["zip", "-q", "-r", "-y", "-X", str(OUT), "Claudes"], cwd=stage, check=True)
    os.chmod(OUT, 0o600)
    shutil.rmtree(stage, ignore_errors=True)
    print(f"OK: {OUT}  ({OUT.stat().st_size // 1024} KB)")
    print(f"Campaign DB snapshot: {n_comments} comments, last {last}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
