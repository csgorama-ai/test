#!/usr/bin/env python3
"""One-off (2027-01-01): create the 6 launchd schedules for x_add_to_list.py (10 investors per cycle)."""
import os, plistlib, re, subprocess
H = "/Users/sandeepjain/Downloads/Claudes/helper_scripts"
LA = os.path.expanduser("~/Library/LaunchAgents")
TPL_CMD = open(f"{H}/bangles_unfollow_daily1600.command").read()
TPL_PLIST = plistlib.load(open(f"{LA}/_disabled/com.sandeep.twitter.bangles.unfollow.daily1600.plist", "rb"))
SLOTS = [("0720", 7, 20, "07:55"), ("1000", 10, 0, "10:35"), ("1250", 12, 50, "13:25"),
         ("1620", 16, 20, "16:55"), ("1855", 18, 55, "19:30"), ("2220", 22, 20, "22:55")]
for sid, h, m, end in SLOTS:
    cmd = f"{H}/bangles_list_{sid}.command"
    lines = [l for l in TPL_CMD.splitlines() if "TODAY ONLY" not in l and '"20270101" ] && exit 0' not in l]
    lines = [re.sub(r"^/bin/zsh /Volumes/Seagate/Launchers/scheduled_bangles_unfollow\.sh .*",
                    f'/bin/zsh /Volumes/Seagate/Launchers/scheduled_bangles_list.sh {h:02d}:{m:02d} {end} 10   '
                    f'# 2027-01-01 user: add 10 investors to the X List "Investors"', l) for l in lines]
    open(cmd, "w").write("\n".join(lines) + "\n")
    os.chmod(cmd, 0o755)
    d = dict(TPL_PLIST)
    d["Label"] = f"com.sandeep.twitter.bangles.list.{sid}"
    d["ProgramArguments"] = ["/usr/bin/open", "-a", "Terminal", cmd]
    d["StandardErrorPath"] = f"/tmp/bangles_list_{sid}_launchd.err.log"
    d["StandardOutPath"] = f"/tmp/bangles_list_{sid}_launchd.out.log"
    d["StartCalendarInterval"] = {"Hour": h, "Minute": m}
    p = f"{LA}/com.sandeep.twitter.bangles.list.{sid}.plist"
    plistlib.dump(d, open(p, "wb"))
    subprocess.run(["launchctl", "unload", p], capture_output=True)
    r = subprocess.run(["launchctl", "load", p], capture_output=True, text=True)
    call = next(l for l in open(cmd) if "scheduled_bangles_list.sh" in l).split("#")[0].strip()
    print(f"{h:02d}:{m:02d}  file {'OK' if os.access(cmd, os.X_OK) else 'MISSING'}  load {'OK' if r.returncode == 0 else r.stderr}  | {call}")
