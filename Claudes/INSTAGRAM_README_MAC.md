# Instagram automations on the MacBook

Three projects, all Selenium + Firefox (Marionette), run from `/Volumes/Seagate/Claudes`. Nothing here was run against Instagram during the port: only offline checks were done.

## Layout

```
Claudes/
  Excis/                          comments on @excis_compliance (jain35)
  Instagram_Automation/           like + comment suite (jain35)
  Instagram_College_Comments/     college campaign (PlacementHub + Internsafar accounts)
  shared/                         keys, scripts, firefox_profile_jain35, ig_block_state.json (created on a block)
    scripts/ig_human_pace.py      human-speed pacing + Instagram block guard (new)
    scripts/ig_mac_firefox.py     Mac Firefox/Marionette helpers (new)
    scripts/nvidia_llm.py         LLM key pool (E:\ paths made relative)
  INSTAGRAM_README_MAC.md         this file
  (symlinks nvidia_keys, 'nvidia keys2', keysai, scripts, json, Brevo -> shared/...)
```

Each project has `launchers/*.command`, `logs_and_reports/` and its own `config/`, `data/`.

## Accounts, browsers, ports

| Lane | Account | Browser / profile folder | Marionette port |
|---|---|---|---|
| Excis, Instagram_Automation | jain35 | Firefox, `shared/firefox_profile_jain35` (one login for both) | 2831 |
| College PlacementHub (+ DM suite) | PlacementHub account | Firefox, `Instagram_College_Comments/firefox_profile_placementhub` | 2832 |
| College Internsafar (+ competition) | internsafar2026 | Firefox, `Instagram_College_Comments/firefox_profile_internsafar` | 2833 |

In use elsewhere: 2829 Naukri Gomathy, 2830 Twitter. Windows used Brave (PlacementHub), Edge (Internsafar) and Avast (DM suite). All three become Firefox on the Mac. Windows browser profiles were not copied, so every account needs one manual login.

## One-time login (do this by hand, once per account)

Double-click the matching launcher in the project's `launchers/` folder. It only opens Firefox on that profile at the Instagram login page. Log in yourself (finish any 2FA / "confirm it's you"), see the home feed, then quit Firefox (Cmd+Q).

| Account | Launcher |
|---|---|
| jain35 | `Excis/launchers/00_FIRST_TIME_LOGIN_jain35.command` (the Instagram_Automation copy opens the same profile) |
| PlacementHub | `Instagram_College_Comments/launchers/00_FIRST_TIME_LOGIN_PlacementHub.command` |
| Internsafar | `Instagram_College_Comments/launchers/00_FIRST_TIME_LOGIN_Internsafar.command` |

Keep sign-ins to 4 per site per hour (AGENTS.md section 3). The run scripts never sign in on their own. If the session is missing they stop (Excis, Instagram_Automation) or wait up to 5 minutes for you to log in by hand (college suites).

## Running

Double-click, or run in Terminal. Extra arguments are passed to the script.

| Project | Launcher | Script | Settings |
|---|---|---|---|
| Excis | `launchers/01_Excis_Instagram_Comments_jain35_Firefox.command` | `src/excis_suite.py` | `config/run_settings.json` (`comments_per_run`, currently 1), DB `data/excis_comments.db` |
| Instagram_Automation | `launchers/01_Instagram_LikeAndComment_jain35_Firefox.command` | `src/Zinstagram_suite.py` | `src/Zinstagram_config.py` (`IG_TARGET_PROFILES`, `IG_TARGET_LIKES_PER_RUN`=10), DB `data/instagram_comments.db` (created on first run) |
| College | `01_College_Comments_PlacementHub.command` | `college_suite.py` | `config/run_settings.json` -> `campaigns/placementhub_bcc_2026/campaign.json` |
| College | `02_College_Comments_Internsafar.command` | `college_suite_edge.py` | `config/run_settings_edge.json`, DB `data/college_comments.db` |
| College | `03_College_Competition_Internsafar.command` | `college_suite_edge_competition.py` | `config/run_settings_edge_competition.json` -> same campaign as PlacementHub |
| College | `04_College_DM_PlacementHub.command` | `college_suite_dm.py` | `config/run_settings_dm.json` (`messages_per_run`), campaign DB `college_messages` |
| College | `05_TEST_Login_PlacementHub.command`, `06_TEST_Login_Internsafar.command` | `college_test_brave.py` / `college_test_edge.py` | opens the own profile, never likes or comments |

Each run launcher: takes a lock (`shared/ig_run.lock`, so only one Instagram run at a time), closes a leftover login window on that profile, refuses to start if something else owns the port, runs `python3 -X utf8` under `caffeinate`, logs to `<project>/logs_and_reports/launcher_*.log`, then closes its own Firefox. Exit codes: 0 ok, 1 error, 2 stopped by an Instagram block, 3 block cool-down still active.

Campaign data and logs for the college suites live in `Instagram_College_Comments/campaigns/placementhub_bcc_2026/` (DB, logs). Internsafar-only runs use `data/` and `logs_and_reports/`.

## Credentials and keys (file names only)

- Instagram: no credentials file was in the zip. Logins live in the Firefox profile folders above (manual login).
- LLM: `keysai/deepseek_key.json` (api_key, base_url, model), `nvidia_keys/heyroute.json`, `nvidia keys2/key-NN.json`; optional env `DEEPSEEK_API_KEY`, `NVIDIA_KEYS_DIR`.
- Email: Excis report uses `json/email1001.json` (profiles). Instagram_Automation and college email functions are no-ops (ntfy only, via the root `ntfy_notifier.py` symlink). `Brevo/Brevo/quizsandeep@gmail.com/mail_config.json` is referenced but not used by live code.

## Pacing (AGENTS.md section 3)

| What | Before | After |
|---|---|---|
| Between likes / comments / follows / DMs | none (only 4-6 s between the emoji and AI comment, 2-4 s after a like) | 60-150 s start to start (`pace_action`, all projects) |
| Excis `BETWEEN_POSTS_DELAY` | 20-45 s | 60-150 s |
| College `BETWEEN_COLLEGES_DELAY` | 45-120 s | 60-150 s |
| College `SKIPPED_COLLEGE_DELAY` | 5-12 s | 6-15 s |
| Page loads (`driver.get`) | 3.5-8 s fixed waits, no minimum gap | at least 6-15 s since the previous load (`open_page`) |
| Profile-grid scrolls (API reads) | 1.8-3.5 s | 6-15 s (`scroll_pause`) |
| Comment-reading scroll | 1.5 s | 6-15 s |
| Pause before clicks | 0-0.6 s on some, 0.8-1.5 s on others | 0.6-1.8 s everywhere (`click_pause`, `HUMAN_DELAY_MIN/MAX` 0.5-2.0 -> 0.6-1.8) |
| Typing | whole text at once (or CDP insertText) | key by key, 60-140 ms per key (`type_human`) |
| After typing, before Post/Send | 2-3.5 s | 3-7 s |
| Block handling | none | stops on "try again later", "action blocked", "we restrict certain activity", "too many requests", 429 pages; writes `shared/ig_block_state.json`; every Instagram run then refuses to start for 45 min; one retry after that |

No parallel work: one browser, one tab of activity, one run at a time (lock file). Counts were not changed. At 60-150 s per action, expect roughly 5 minutes per Instagram_Automation post (like + 2 comments) and per college (follow + like + comment). A 20-comment college run is about 1.5-2 hours; 60 comments (competition campaign) is 5 hours or more. Lower `comments_per_run` / `IG_TARGET_LIKES_PER_RUN` if that is too long.

## What changed from Windows

- `winsound`, `ctypes.windll`, PowerShell (speech, process lookup, netstat), `taskkill`, `pygetwindow`, UI Automation "Save password" clicker: guarded with `sys.platform`, Mac uses `say`, `afplay`, `osascript`, `pkill` on the project's own profile only.
- Firefox launch/attach: `/Applications/Firefox.app`, `-marionette -no-remote -profile <dir>`, `user.js` pins the port, geckodriver `--connect-existing` (geckodriver from PATH or `~/.wdm`, `webdriver_manager` only as last resort).
- College suites: Chromium (Brave/Edge/Avast, remote debugging, CDP `Input.insertText`) replaced by Firefox lanes; comments and DMs are typed with `send_keys` (Firefox handles emoji).
- Instagram_Automation: the pyautogui/OpenCV heart-image click fallback is off on Mac (screen coordinates and Retina scaling); the DOM like button is used.
- `E:\Claudes` paths in `shared/scripts/nvidia_llm.py` and the college docstring made relative.
- Mojibake from the transfer ("â€”", "ðŸ“¸", "âœ¨") repaired in the Python files. This matters: the sparkle comment, the college comment footer and the Excis fallback comments are posted as text. Also CRLF -> LF.
- Original files kept as `*.bak_20261209` next to each changed file.

## Known gaps

- Nothing was run against Instagram or the LLM APIs. Selectors, typing into the Firefox comment box, emoji in Firefox, and the block detector are untested live. Try Excis with `comments_per_run` 1 first, and the TEST launchers for the college accounts.
- `--preview` in the college suites calls the LLM API, so it was not run (import and py_compile only).
- PlacementHub in the old config was `ig_username` jain35 for the Brave lane (replaced at runtime by the logged-in handle). The DM suite used the Avast lane; I assumed that is the PlacementHub account.
- `Instagram_College_Comments/src/=` is a UTF-16 PowerShell error dump (a `python -X utf8 -c` call that failed). Junk, left in place.
- Windows `.bat` launchers in `bin/` are untouched and unused.
- The block detector reads dialogs and short pages only, so a comment containing "try again later" inside a dialog could stop a run (safe direction).
