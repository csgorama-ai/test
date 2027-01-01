# GPT Guru Instagram campaign on a Linux VPS

This package moves the **GPT Guru college-comment campaign** from the MacBook to a Linux VPS. It was built on 31 Dec 2026, and the move happens on Monday.

- **Accounts:** **@placementhubofficial** and **@internsafar2026**, each in its own Firefox profile. **@jain35 is not used here.** It stays on the Mac.
- **Notifications:** **email only**, sent to **placementhubsupport@gmail.com** (no Telegram).
- **Other Instagram jobs:** all of them stay on the Mac: Suneel, @soul__n__souk, @suneelcoach and the Sunday weekly comments.

## What is in the zip
```
Claudes/                         keep this folder name - the code looks for a parent folder called "Claudes"
  README.md                      this file
  Instagram_College_Comments/    the project
    src/                         the comment suite (Mac code + Linux changes)
      college_suite.py             PlacementHub lane ("brave")
      college_suite_internsafar.py internsafar2026 lane ("edge")
    campaigns/gpt_guru_2027/     campaign.json (comment text and settings) + data/college_comments.db
    college_instagram_handles.csv  the college list (4,862 rows; primary handles only are used)
    data/blocked_handles.txt     student-run handles that are never commented on
    config/                      run_settings*.json (both point to campaigns/gpt_guru_2027)
    linux/                       setup.sh, run_gptguru.sh, login.sh, check_login.sh, vps.env, crontab.txt
  shared/                        everything that was OUTSIDE the project on the Mac
    scripts/                     ig_human_pace.py (human pace + block guard), nvidia_llm.py, ig_linux_firefox.py
    ntfy_notifier.py             notifications -> EMAIL (Gmail app password)
    secrets/email_config.json    EMPTY - fill in the sender Gmail and its app password (step 3)
    keysai/deepseek_key.json     DeepSeek key (writes the comments)
    nvidia_keys/heyroute.json    HeyRoute key (fallback)
    nvidia keys2/key-*.json      NVIDIA keys (last fallback)
  scripts, keysai, nvidia_keys, ntfy_notifier.py   links into shared/ (the code expects these names)
```
**Not included:**
- Browser profiles. You log in once per account on the VPS (step 5).
- Instagram passwords.
- The Google app password.
- Anything for Telegram.
- Old logs.

**Secrets:** the AI keys are in `shared/`. Keep the zip and the VPS folder private, and never put them on GitHub.

## How a run works
**Rule: at most 5 comments per account per cycle**, so at most **10 comments per cycle** in total. The two accounts run **one after the other**, never at the same time.

`linux/run_gptguru.sh <comments per account> <end HH:MM>` does the following:
1. It starts a virtual screen (Xvfb) for Firefox.
2. **@placementhubofficial** comments for the **first half** of the time. For each college it opens the latest post, likes it, follows the profile, and posts the AI-written GPT Guru comment, which tags @placementhubofficial and the college.
3. It pauses 90 s.
4. **@internsafar2026** comments until the end time.
5. It sends **one summary email**. Errors (for example an Instagram block, a wrong account or a lost login) are emailed straight away.

**Rules for every run:**
- **No college twice:** both accounts share `college_comments.db`, so no college is commented on twice. The database already holds everything the Mac has posted.
- **Human pace:** it waits 60–150 s between colleges and 6–15 s between page loads, and types key by key.
- **Instagram block:** the run stops, and **no Instagram activity happens for 45 minutes** (`shared/ig_block_state.json`). After that, the next scheduled run tries once.
- **Wrong account:** a profile that is logged in as a different account posts nothing.
- **One run at a time:** an overlapping cron run is skipped.

## Monday: the move, step by step

### 0. On the Mac first (in this order)
1. **Stop the Mac's GPT Guru runs**, so the two machines don't both comment. Unload these 6 launchd jobs (`launchctl unload ~/Library/LaunchAgents/<name>.plist`):
   `com.sandeep.instagram.college.daily0912`, `…daily1655`, `…daily1915`, `…daily2005`, `…daily2210`, `…daily2230`.
   **Keep** `instagram.suneel.daily2030`, `instagram.designer.daily1200`, `instagram.suneelcoach.daily1050` and `instagram.weekly.sun1220`. They use @jain35 and stay on the Mac.
2. When no GPT Guru run is going, **build a fresh zip** with the latest database:
   `python3 /Volumes/Seagate/Launchers/vps_gptguru/build_zip.py` creates `~/Downloads/GPTGuru_Instagram_VPS_<date>.zip`.
   Use this new zip, not an older one. An older zip would comment again on colleges done since it was built.

### 1. Copy and unpack on the VPS
```
scp ~/Downloads/GPTGuru_Instagram_VPS_<date>.zip  <user>@<vps>:~
ssh <user>@<vps>
sudo apt-get install -y unzip && unzip GPTGuru_Instagram_VPS_<date>.zip -d ~      # -> ~/Claudes
```

### 2. Setup (once)
```
bash ~/Claudes/Instagram_College_Comments/linux/setup.sh
```
Setup installs the following:
- Python 3 and a venv (`~/Claudes/venv`) with selenium, openai, httpx and webdriver-manager.
- **Firefox**. On Debian that is firefox-esr. On Ubuntu it is Mozilla's apt package, because the Snap Firefox breaks `-profile`.
- geckodriver, Xvfb, x11vnc (for the login), sqlite3 and emoji fonts.

It then sets the links and permissions, checks the imports and prints how many comments the database holds. Debian 12 or Ubuntu 22.04+ is tested by design, with 2 GB RAM or more (one Firefox at a time).

### 3. Email (fill in the empty file)
In `~/Claudes/shared/secrets/email_config.json`:
- **sender_email:** a Gmail address with 2-step verification turned on.
- **app_password:** that account's **app password** (Google Account > Security > App passwords; 16 letters, spaces are fine).
- **to:** already `placementhubsupport@gmail.com`. Several addresses can be separated by commas.

Test it with: `~/Claudes/venv/bin/python ~/Claudes/shared/ntfy_notifier.py`, which should print "sent".

### 4. Clock
The schedule is in Indian time: `sudo timedatectl set-timezone Asia/Kolkata`.

### 5. Log in once per account (by hand)
```
bash ~/Claudes/Instagram_College_Comments/linux/login.sh placementhub
```
1. On **your own computer**, run `ssh -L 5900:127.0.0.1:5900 <user>@<vps>`.
2. Open a VNC viewer on `localhost:5900`. The VNC screen is only reachable through the SSH tunnel.
3. Log in as **@placementhubofficial** and click **Save** on "Save your login info?".
4. Press Enter in the VPS terminal.

Then do the same with `login.sh internsafar` for **@internsafar2026**.

Check both logins (one page load each, no likes or comments):
```
bash ~/Claudes/Instagram_College_Comments/linux/check_login.sh placementhub
bash ~/Claudes/Instagram_College_Comments/linux/check_login.sh internsafar
```
- **Sign-in limit:** at most **4 sign-ins per site per hour**, failed tries included.
- **Security checks:** if Instagram asks for a security code because the VPS is a new place, answer it in the VNC window.
- **Re-login:** the scripts never log in by themselves. When a login expires you get an error email; run `login.sh` again.

### 6. First test (1 comment per account)
```
bash ~/Claudes/Instagram_College_Comments/linux/run_gptguru.sh 1 $(date -d '+50 min' +%H:%M)
```
1. Check the log in `Instagram_College_Comments/logs_and_reports/linux/`.
2. Check the summary email.
3. Check the two comments on Instagram.

### 7. Schedule (cron)
1. Edit `linux/crontab.txt` and set `CLAUDES=/home/<user>/Claudes`.
2. Install it: `crontab -l 2>/dev/null | cat - ~/Claudes/Instagram_College_Comments/linux/crontab.txt | crontab -`

The VPS uses the same time windows as the Mac. Every cycle is **5 comments per account (10 in total)**: @placementhubofficial first, then @internsafar2026.

| Start | Ends | @placementhubofficial | @internsafar2026 | Total | Days |
|---|---|---|---|---|---|
| 00:50 | 03:05 | 5 | 5 | 10 | daily |
| 03:55 | 08:25 | 5 | 5 | 10 | daily |
| 09:12 | 10:00 | 5 | 5 | 10 | daily |
| 16:55 | 17:42 | 5 | 5 | 10 | daily |
| 19:10 | 20:00 | 5 | 5 | 10 | daily |
| 20:05 | 21:25 | 5 | 5 | 10 | Mon-Sat |

That's at most 60 comments a day (30 per account), or 50 on Sunday. A short window can end before an account reaches 5. The Mac used 8 and 14 in the two night cycles and 6 at 20:05. On the VPS no cycle goes above 5 per account.

The Mac's "Sunday: @jain35 does no GPT Guru comments" rule is dropped, because @jain35 isn't on the VPS. @placementhubofficial runs on Sundays too.

## Everyday commands
| What | Command |
|---|---|
| One run by hand | `bash linux/run_gptguru.sh 5 21:00` |
| Preview comments (nothing posted, no browser) | `cd src && ../../venv/bin/python college_suite.py --preview` |
| Comments so far | `sqlite3 campaigns/gpt_guru_2027/data/college_comments.db "select count(*) from college_comments"` |
| Last run log | `ls -t logs_and_reports/linux/ \| head -1` |
| Detailed suite logs | `campaigns/gpt_guru_2027/logs_and_reports/` |
| Test email | `../venv/bin/python ../shared/ntfy_notifier.py` |
| Change handles / ports / headless | `linux/vps.env` |
| Change the comment text | `campaigns/gpt_guru_2027/campaign.json` (body, footer, second_comment) |

## Differences from the Mac version
- **Browser:** both accounts run in **Firefox** (the Mac used Brave for @internsafar2026). Each has its own profile in `Instagram_College_Comments/firefox_profiles/<handle>` and its own Marionette port: 2832 for PlacementHub and 2833 for Internsafar.
- **Code changes:** in `college_config.py`, `college_utils.py` and `college_suite.py`, look for `IS_LINUX`. There's also the new `shared/scripts/ig_linux_firefox.py`. The Mac behaviour is unchanged.
- **Wrong-account guard:** `IG_EXPECT_HANDLE`, set by the run script.
- **Display:** Firefox runs as a real browser on a virtual screen (Xvfb). Set `IG_HEADLESS=1` in `vps.env` to use Firefox headless mode instead; that hasn't been tried with Instagram.
- **Notifications:** `shared/ntfy_notifier.py` sends **email**. By default it sends one summary per run plus errors. `IG_MAIL_VERBOSE=1` sends everything.
- **Not ported:**
  - The DM step (`college_suite_dm.py`), which was off for this campaign anyway.
  - The Mac's "wait for other automations" checks.
  - The Campus Script rescheduling.
  - Voice and beep alerts.

## Not tested yet
This package was built and checked on the Mac (Python and shell syntax, Linux code paths). It was **not** run on a Linux machine or against Instagram from a VPS. The first real checks are steps 5 and 6.

Instagram may treat a datacenter IP more strictly than a home connection, with more login checks and earlier blocks. If blocks come quickly, lower the comment counts in `crontab.txt`.

Rebuilding the package (Mac): `python3 /Volumes/Seagate/Launchers/vps_gptguru/build_zip.py`. The build only reads the Mac files.
