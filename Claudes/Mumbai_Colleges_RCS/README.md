# Mumbai_Colleges_RCS: PlacementHub RCS messages to India colleges (Mac)

Sends PlacementHub campaign messages to college TPO phone numbers as RCS messages through Google Messages for Web
(Chrome, paired with the phone that owns 7249072620). Ported from the Windows project on 2026-12-14
(`/Volumes/Seagate/Mumbai_Colleges_RCS_Mac.zip`). Scheduled 3 times a day (08:00, 13:00, 18:00), 100 per run, 300 a day (user 2026-12-14).

Last updated: 2026-12-14.

## What it does

| Step | What the script does |
|---|---|
| Pair | `open_messages_ui.py` opens messages.google.com/web in the Chrome profile `user_data_sms/`; Sandeep scans the QR with the 7249072620 phone (one time; "Remember this computer") |
| Test | `--test`: sends only to the test number in `sms_config.json` (9860090620) and leaves the browser open |
| Live | `--live [--limit N] [--hard-stop-minutes M]`: sends to the imported college contacts, at most N this run and 300 a day |
| Per contact | new chat -> types the campaign text -> Send -> waits for the compose box -> attaches the poster -> Send (poster is the **next message**, user 2026-12-14) -> checks the UI for a send failure -> tracker updated |
| Report | end-of-run summary email to jainsandeep729@gmail.com (`/Volumes/Seagate/Claudes/json/email1001.json`) + `logs_and_reports/` |
| Delete campaign chats | `delete_campaign_messages.py` (on demand): deletes ONLY conversations whose number is a campaign contact attempted on or after 2026-12-14 (hardcoded `START_DATE`); saved contacts, personal chats and the test number are never touched. `--dry-run` lists only. The old `delete_sent_messages.py` deletes EVERYTHING and has no launcher any more |

Current campaign: `bizathon_jan27` (PlacementHub BIZATHON, Jan 2027), poster `shared/assets/Bizathon_Poster.jpg`.
Message (shortened 2026-12-14, user):
```
🏆 PlacementHub BIZATHON: free online business plan competition for UG/PG teams, Jan 2027. Cash prizes.
Register: https://placementhub.online/competition/
```
The campaign name was kept when the text was shortened, so colleges already sent this campaign are not messaged twice.

## Rules (user 2026-12-14)
- **RCS only**: a chat that opens as "Text message" (no RCS on that phone, e.g. Truecaller as SMS app) is skipped
  and recorded as `no_rcs`; nothing is sent as SMS. Skips do not count toward the 300.
- **Failed numbers are never tried again**: every failure or no-RCS goes into table `failed_numbers` (phone, first /
  last failed, campaign, reason, count); live runs of every campaign exclude those numbers. At each start the table
  is also filled from all failures already in `campaign_deliveries` (Nov 26: 511, Bizathon: 3 on 2026-12-14).
- Failures (about 25 %) are expected and accepted.

## Pace (AGENTS.md section 3)
45-90 s between messages (user 2026-12-14, so a run of 100 fits its slot; 60-150 s was tried on day 1), a long break of 5-10 min after every 50, at most 300 per cycle.
One browser on the profile at a time (each launcher refuses to start while another RCS script runs).

## Schedule
`/Volumes/Seagate/Launchers/scheduled_rcs.sh` via `~/Library/LaunchAgents/com.sandeep.rcs.bizathon.4xdaily.plist`
(helper `~/Downloads/Claudes/helper_scripts/rcs_scheduled_4xdaily.command`, closes its own window):
08:00, 13:00, 18:00 -> `--live --limit 100 --hard-stop-minutes 210`; daily limit 300 (`sms_config.json`).
A slot is skipped when another RCS run still uses the profile, or while an Instagram event campaign runs.
Telegram after each run: sent this run, today, colleges left. Log: `Launchers/logs/scheduled_rcs.log`.
First day (2026-12-14, one long manual run): 100 sent, 105 no RCS, 24 failed.

Cleanup: `/Volumes/Seagate/Launchers/scheduled_rcs_cleanup.sh` via `com.sandeep.rcs.cleanup.daily0630.plist`
(helper `rcs_cleanup_scheduled_daily0630.command`): daily 06:30, but ONLY when the campaign sent anything the day
before (user 2026-12-14: poster images fill the phone). Runs `delete_campaign_messages.py --before-today
--hard-stop-minutes 75` (campaign chats from before today only), Telegram with the count. Log:
`Launchers/logs/scheduled_rcs_cleanup.log`.

## Files

| Path | What |
|---|---|
| `rcs_sender_mumbai_colleges.py` | the sender (campaign text, poster, tracker, report email) |
| `open_messages_ui.py` | opens Google Messages in the paired profile (pairing / manual look) |
| `delete_campaign_messages.py` | deletes campaign conversations only (since 2026-12-14); log `logs_and_reports/delete_campaign_*.log` |
| `delete_sent_messages.py` | old Windows script: deletes ALL conversations (no launcher; do not use) |
| `import_india_colleges.py`, `import_contacts.py` | import contact CSVs into the tracker |
| `apply_fails_from_report_emails.py` | marks failures from earlier report emails in the tracker |
| `sms_config.json` | pace, batch, sender (7249072620, daily limit 300, profile folder), test number |
| `mumbai_colleges_tracker.db` | SQLite: candidates + campaign delivery per contact |
| `india_college_phones_all_2026-10-15.csv` | source contact list |
| `user_data_sms/` | the paired Chrome profile (keep; deleting it means pairing again) |
| `launchers/*.command` | Mac launchers (below); each closes its own Terminal window |
| `logs_and_reports/` | run logs, reports, `poster_step.png` (test runs only) |
| `shared/` | Mac setup notes (`README_MAC.md`), poster, offline wheels |
| `Launchers_Windows/` | the old Windows `.bat` launchers (reference only) |

## Usage
```
launchers/1_Pair_Google_Messages.command     # one time: scan the QR with the 7249072620 phone
launchers/2_Test_Bizathon_RCS.command        # text + poster to 9860090620 only
launchers/3_Send_Bizathon_RCS_LIVE.command   # LIVE to colleges (only when Sandeep asks)
launchers/4_Delete_Campaign_Messages.command   # campaign chats only (poster images fill the phone)
cd /Volumes/Seagate/Claudes/Mumbai_Colleges_RCS
python3 rcs_sender_mumbai_colleges.py --test   # or --live; no flag = interactive menus
RCS_POSTER_ONLY=1 python3 rcs_sender_mumbai_colleges.py --test   # debug: poster step only (test mode)
```
System Python 3.13 (Playwright already installed) and Google Chrome are used; no venv.

## History
- 2026-10 / 2026-11 (Windows): Mumbai, then all-India college RCS campaigns (ExpertHire intro, Business Case Nov 26).
- 2026-12-14: Mac port: Mac paths, `say` instead of PowerShell voice, pace 60-150 s, `.command` launchers, paired
  with 7249072620. Message shortened; poster now sent as a separate message after the text (fixes on the Mac: the
  visible "Select attachments" button is used, no Escape key that closed the chat). Test to 9860090620: text + poster
  delivered.

## Open
- First live cleanup 2026-12-15 06:30 (dry run 2026-12-14: 231 campaign chats found, nothing else touched).
- Do not restart / quit Chrome while a run is going: the campaign uses the same Chrome app (it now stops cleanly).
- Live send not run on the Mac yet (waiting for Sandeep).

## Second phone 8275472153 (user 2026-12-16) - being set up
- Phone 8275472153 (Google account jain1001sandeep@gmail.com), used for RCS before; it is SLOW (longer waits needed).
- Browser: Microsoft Edge with its own profile `~/Downloads/Claudes/RCS_8275472153/edge_profile` (internal disk; cache
  cleaned daily 04:00). Phone 1 (7249072620) stays on Chrome `user_data_sms/`.
- Pair once: `launchers/1b_Pair_Google_Messages_8275472153_Edge.command` (refuses while another RCS window runs).
  `open_messages_ui.py` takes an optional 2nd argument, the browser channel (`chrome` default, `msedge`).
- Paired 16 Dec. In `sms_config.json` as sender 2 (`"channel": "msedge"`, daily limit 100).
- Sender options (defaults unchanged, so phone 1's schedule is as before): `--sender 2` (phone 2), `--campaign
  gpt_guru_2027` (poster `shared/assets/GPT_Guru_light_v5_footer_portrait.png`, campaign name, DRAFT text in
  `CAMPAIGNS`). A non-Chrome sender never falls back to Chromium (that could wipe the pairing).
- 16 Dec 20:06 TEST OK: `RCS_POSTER_ONLY=1 python3 rcs_sender_mumbai_colleges.py --test --sender 2 --campaign
  gpt_guru_2027` -> poster sent to 9860090620 as RCS from 8275472153.
- SCHEDULED 16 Dec (user): campaign `gpt_guru_2027`, IMAGE ONLY (`"poster_only": True` in `CAMPAIGNS`), same college
  list as Bizathon from the beginning (source india_college_phones_all_2026-10-15, by id). Skips every number in
  `failed_numbers` (failed / no RCS in ANY campaign: 1060 at the start) and numbers already done for this campaign.
  1740 eligible at the start. `/Volumes/Seagate/Launchers/scheduled_rcs_phone2.sh` via launchd
  `com.sandeep.rcs.gptguru.phone2.3xdaily`: 11:35, 16:35, 21:35, up to 40 per run, hard stop 80 min, daily limit 100,
  pace 60-120 s (sender 2 "delay"). Never at the same time as phone 1: phone 1 runs 08:00 / 13:00 / 18:00 with a 210 min
  hard stop (latest 11:30 / 16:30 / 21:30); phone 2 waits up to 10 min if an RCS window is still open, else skips.
  Telegram after each run (sent, today of 100, colleges left). Log `Launchers/logs/scheduled_rcs_phone2.log`.
- Open: phone 2's poster images are not deleted by the 06:30 cleanup (that is phone 1's profile); the "replies" email
  also lists phone-network messages (BZ-BSNLWZ-S, BZ-VOWIFI-S).
  Both phones use messages.google.com, so they never send at the same time (one browser per site at a time).

## 2026-12-16: phone unreachable, unblocked numbers, slower pace
- 16 Dec 13:00 phone 1 sent normally until 13:17, then 85 of the rest failed "Could not find message input text box";
  18:00 hung with nothing sent (stopped by the agent at 19:57). Likely cause: the phone was asleep / not reachable
  (Google Messages for Web relays every message through the phone; "Stay awake" only works while charging).
  Keep both phones on the charger during their run times; Messages app battery setting "Unrestricted".
- Technical errors (message box not found, click / type timeouts, page glitches) are no longer the number's fault:
  status `failed_technical` (retried later), never on the `failed_numbers` block list. 3 in a row, or Google Messages
  saying it cannot reach the phone -> the run stops, screenshot `logs_and_reports/phone_unreachable_*.png`.
- Data fix (backup `mumbai_colleges_tracker.db.bak_20261216_before_unblock`): 773 numbers blocked since 14 Dec by
  technical errors removed from `failed_numbers`, their deliveries relabelled `failed_technical`, 497 colleges back to
  `pending`. Block list now 287 (no RCS / "Failed to send"). GPT GURU eligible: 2513 (was 1740).
- Pace (user, 16 Dec): 80-100 s (random) between messages on both phones; long break 5-10 min after every 50.
  At this pace a run fits about 95 (phone 1, 210 min) / about 32 (phone 2, 80 min) before its hard stop.
- 16 Dec 20:20 test, phone 1, 10 live messages: sending again (text + poster), no technical errors.

## 2026-12-16 (later): both phones TOGETHER - trial
- User: RCS is the longest process, so both phones send at the same time; phone 2 starts 15 minutes after phone 1
  (08:00 / 13:00 / 18:00 and 08:15 / 13:15 / 18:15), so trouble that starts only once both run is easy to see.
- Phone 2: up to 100 per run, hard stop 195 min, daily limit 300. Each wrapper now waits only for ITS OWN phone's
  previous run (phone 1 skips its slot if a phone 1 run is still going; phone 2 waits up to 10 min for its own).
- Pace 80-100 s (random), both phones. Exception to the one-activity-at-a-time rule, for RCS only: that rule
  protects against clashes on the same browser / profile / phone; here each phone has its own browser, profile
  and phone (only the tracker DB and the network are shared). Risk accepted because RCS is the longest process.
- Decide after the first co-scheduled runs (17 Dec): compare sent / no RCS / technical errors per phone and per
  quarter hour (logs `Launchers/logs/scheduled_rcs.log`, `scheduled_rcs_phone2.log`, `logs_and_reports/*_LIVE_*.log`).
  The earlier phone 2 times 11:35 / 16:35 / 21:35 are replaced.
- Send timing between the phones (user 2026-12-16, experimental): each phone writes its last send start and next
  planned send to `logs_and_reports/rcs_send_clock.json`; before a send it waits (max 60 s) so its send starts at
  least 40 s away from the other phone's sends, i.e. in the other phone's gap. Only while the other phone is active
  (clock updated in the last 5 min); test mode ignores it; off with `RCS_NO_SYNC=1`. Log lines: `[Sync] ...`.

## 2026-12-17: no emails, Telegram only (user)
- The end-of-run report email and the "replies" email are OFF (`send_report_email` returns at once). Run status:
  the wrapper's Telegram ("RCS ... : N sent. OK / FAILED"). Record-level detail stays in `logs_and_reports/`.
- College replies = an action for Sandeep -> ONE Telegram: "RCS: N new replies on phone <number>. ACTION: open
  Google Messages on that phone and answer them." Network / service senders (BZ-BSNLWZ-S, BZ-VOWIFI-S, VM-AIRTEL,
  JD-HDFCBK ...) are not counted.

## 2026-12-17: slow-phone RCS check, end-of-run poster check, no typed text in image-only runs
- RCS label wait: a new chat can show "Text message" for a while before Google Messages confirms RCS. The sender waits
  up to `rcs_label_wait` s (sms_config.json; phone 2: 30 s, default 12 s) before a chat counts as no RCS. On 17 Dec
  phone 2 had wrongly skipped 91 of 100 as "no RCS" (phone 1 had reached all of them); they are retryable again
  (backup mumbai_colleges_tracker.db.bak_20261217_phone2_norcs).
- End-of-run poster check (user): after a live run the sender opens the chats of the LAST 10 numbers of that run;
  where the chat has neither an image nor a failure, it sends the poster again (no text again, normal gap). Delivery
  records are never changed by this pass. Counts in the run log: `[Recheck] {checked, has_image, failed_chat,
  poster_sent, poster_failed}`. By hand: `--recheck-only` (today's last 10 of that phone and campaign).
- Image-only campaigns (GPT GURU) no longer type and erase the text before the poster (user saw it on screen).
- 2026-12-17 (user): GPT GURU now sends the TEXT and then the poster (`"poster_only": False`); the text is the one
  Sandeep saw on screen ("PlacementHub invites your students to GPT GURU ..."). The recheck still sends only a missing poster.
- 2026-12-17 (user): GPT GURU text adds "Registration and participation are completely free. To register, send an email to
  support@placementhub.online by 2 January 2027." (318 characters, one RCS message).

## On-demand RERUN of the last 10 numbers (user 2026-12-17)
- Launchers (double-click, by hand; no schedule yet): `launchers/5_Rerun_Last20_Bizathon_phone1.command`,
  `launchers/6_Rerun_Last20_GPT_GURU_phone2.command`. Each refuses to start while that phone's campaign run is going.
- What it does (`rcs_sender_mumbai_colleges.py --live --sender N [--campaign ...] --rerun`): the last 20 numbers that
  phone attempted TODAY for the campaign (sent, "no RCS", technical), oldest first. Per chat: waits up to 30 s for
  RCS; still "Text message" -> left (RCS only). Otherwise checks the chat: message text there? image there? Sends only
  what is missing (message and / or poster), normal gap between chats. A number that now gets through is marked sent
  and taken off the block list. Counts in the run log: `[Rerun] {checked, complete, still_no_rcs, text_sent,
  poster_sent, now_delivered}`. The browser is closed at the end.
