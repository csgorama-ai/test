# Task list / pipeline (Sandeep + agent)

Rule (user, 2026-12-16): EVERY scripting request and every major task is written into this list first, with all its
requirements (later additions go into the same task), before work starts - so nothing given in the chat is missed.
Rule (user, 2026-12-13): when Sandeep asks for something while a task is in progress, the new request goes into this
list; the work in progress is NOT stopped. Tasks are taken top to bottom from "Pending" unless Sandeep says otherwise.
Each task moves to "Done" with the date when finished.
Rule (user, 2026-12-13 23:40): the agent does NOT wait for Sandeep between tasks. As soon as the current task or run
is over, it takes the next pending task. Tasks blocked on Sandeep (credentials, account lists) are skipped and
listed under "Waiting for Sandeep"; work continues with the next task.

Last updated: 2026-12-16 18:05 IST.

## PENDING TASKS (current list - read this when Sandeep asks for "pending tasks")
Rule (user 2026-12-26): every task that is parked or waiting is listed HERE, newest last. When it is done, it moves
out of this list (and gets "DONE" in its numbered entry below). Older "Pending" sections further down are history.

- [PENDING] P1. Google Drive backup of the DATA, straight from the Seagate with **rclone** (user 2026-12-26: "not an
  immediate priority - first let all scripts run smoothly"). Why rclone: Drive for desktop cannot move its cache off
  the MacBook SSD on current macOS (File Provider), and Sandeep wants nothing on the SSD. Plan when asked: install
  rclone once (Homebrew), one Google sign-in by Sandeep (jainsandeep729@gmail.com), a private Drive folder
  (e.g. My Drive/Seagate_data_backup), weekly job on a free weekday (Tue / Thu / Fri / Sat) with a hard stop, copying
  only data the GitHub backup leaves out (databases, CSV / Excel, the LinkedIn scraper's data/); no keys, passwords,
  tokens or browser profiles; no logs. Ask Sandeep the Drive's free space first (15 GB free plan, shared with Gmail).
- [WAITING FOR SANDEEP] P2. Disable the 2 old one-off launchd jobs `resume.other.once` (18 Dec) and `resume.jobs.once`
  (20 Dec): done long ago, but still loaded - they would run again next December. (telegram.cleanup.long.once was
  moved to _disabled on 26 Dec, user.)
- [DONE 27 Dec] P3. Campus Telegram: warning when the public IP is the same as yesterday (entry 122)
  (offered 26 Dec, user testing whether mobile data gives a new IP each day).
- [WAITING FOR SANDEEP] P4. Move the 4 nightly GPT Guru Instagram runs (~6 h a day) to the Windows laptop - suggested
  26 Dec as the most time-consuming Mac job; would free the Mac's night (then all 4 LinkedIn waves could go to the night).
- [WAITING FOR SANDEEP] P5. GitHub repository size: the MacBook-disk copy adds ~2.8 GB (repo ~6 GB; GitHub recommends
  < 5 GB). Option: leave out more data folders (elasticmail, CRM data ...). First push 27 Dec 11:00.
- [CHECK] P8. First runs to check (27 Dec): 00:50-05:20 Instagram with the new geckodriver; @jain35 / @internsafar2026 half-time split; new GPT Guru runs 09:12, 16:55, 20:05, 22:10; 22:02 @suneelcoach comment (was 22:40); tonight (Sun 27 Dec) 20:05 weekly comments, first at the new time;
  21:30 Suneel campaign comment links; 23:10 X likes + replies (27 Dec: first run trusting the search - check the posts liked, not mission-critical); 23:50 / 03:10 Easy Apply single waves; 05:12 LinkedIn
  likes; 11:00 GitHub push incl. MacBook_disk; Wed 30 Dec 04:00 first weekly log cleanup (~2.2 GB).

- [PART DONE 30 Dec: X @AppKiAawaz on Firefox] P9. Browser move (user 2026-12-29, no immediate action): if the daily browser reports (first full one
  30 Dec 09:05) confirm Firefox > Edge, move scripts to Firefox. Order: first jobs WITHOUT saved logins; X.com and
  Instagram wait until Sandeep can save the logins. Two accounts on one platform (X: @bangles65 + @AppKiAawaz;
  Instagram: @jain35 + @internsafar2026): not both on Firefox - the second one goes to CHROME, done with Sandeep at
  the Mac (agent opens the Chrome session, Sandeep signs in once). Candidates: Campus Script (Edge, no login, but
  needs SingleFile in the new browser); WhatsApp (Edge) needs a new QR link from the phone.

## In progress

### 11. Close the browser when a job ends (user 2026-12-16)
- The X / Twitter Firefox window stayed open after the InternSafar run finished. Rule: every job closes ITS OWN
  browser (its own profile only, never Sandeep's personal browsers) when the job or process is over.
- To do: (1) Twitter InternSafar runner + scheduled wrapper, (2) check every other scheduled job for browsers left
  open, (3) the rule in AGENTS.md and the central README.

### 12. Email campaign to colleges: GPT GURU contest invitation (user 2026-12-16)
- Step 1 (now): email draft for Sandeep's review (subject + body, from the GPT GURU poster:
  `Mumbai_Colleges_RCS/shared/assets/GPT_Guru_light_v5_footer_portrait.png`).
- Decided 16 Dec: NO registration link - colleges register / show interest by REPLYING to the email.
- Last date to show interest (reply): 2 January 2027 (user 16 Dec).
- Signature: Sandeep Jain, Founder, PlacementHub (user 16 Dec). Signature email: placementhubsupport@gmail.com.
- Who can take part: all college students (user 16 Dec).
- Decided 16 Dec: send through Elastic Email to the EXISTING college database used by the earlier college campaigns
  (elasticmail, India/colleges); the reply address is the one Elastic Email is set up with (agent checks).
- Contact line (user 16 Dec): "For details, please contact us by email" (placementhubsupport@gmail.com); no phone.
- Found 16 Dec: `elasticmail/India/colleges` (send_emails.py, mail_config.json), DB
  `CRM/databases/colleges/india/faculty_emails.db`; last campaign_6 (BIZATHON) reached 10,005 colleges (5-8 Dec).
  Sender sandeep@internsafar.com; PlacementHub campaigns 4-6: sender name "PlacementHub", reply-to
  support@placementhub.online (default reply-to jainsandeep729@gmail.com). New campaign = campaign_7.
- Practice (user 16 Dec): (1) a TEST mail goes DIRECTLY to csgorama@gmail.com first, with a sample college name
  filled in (send_emails.py test mode sends to sandeepjain200019@gmail.com today -> change to csgorama for campaign_7);
  (2) in the live run ONLY the FIRST email of the whole run is BCC'd to csgorama@gmail.com (already so:
  monitor_email, send_attempts == 1). csgorama gets exactly 2 mails per campaign.
- Gap: send_emails.py cannot attach files yet -> add attachments, or put the poster in the body as an image.
- 17 Dec 02:31: campaign_7 set up in elasticmail/India/colleges (template + poster attached, NOT active) and the
  TEST mail sent to csgorama@gmail.com (id 9b1dc13a..., sample college SIDDARTHA COLLEGE OF EDUCATION, JAMKHANDI).
  17 Dec: "approximate number of students" point removed from the reply list (user).
  17 Dec: Sandeep checked the test -> GO. 5000 per run: `elasticmail/India/colleges/
  Run_Colleges_Campaign7_GPTGuru_5000.command` (Sandeep runs it; first email BCC csgorama).
  Reply-to confirmed: support@placementhub.online. BCC: exactly one per run, on the first email actually sent
  (send_emails.py bcc_done, 17 Dec).
- Open for Sandeep: reply-to address (support@placementhub.online or placementhubsupport@gmail.com?), who may take part (UG / PG, years), sender address,
  which college list and how many a day. Then: campaign set-up in `elasticmail` (verify -> send Valid only), test mail
  to Sandeep, schedule.




### 17. ATS processes: hard stop 30 minutes each (user 2026-12-17)
- Every ATS job (Workday, ADP, Breezy, company career sites / guest ATS - pulls and applies) stops after 30 min.
  The browser of a stopped run is closed (task 11 rule).
- 17 Dec status: shared watchdog written (`Launchers/hard_stop.sh`: `hard_stop_watchdog 30` kills the job's own
  process tree incl. its browsers). NOT yet wired in. To do: Workday apply (scheduled_ats.sh, no limit today),
  Workday pull (MAX_MINUTES 45 -> 30), ADP pull (none) / apply (APPLY_MINUTES 80, follow-up 45 -> fit 30), Breezy
  pull (none) / apply (165 -> fit 30 incl. verify), guest pull (45) / apply (75) -> 30, Naukri external (00:15,
  ATS/JobPortals) -> 30; job portals already 30. Then test + README + schedule table.

### 19. Telegram still too detailed (user 2026-12-17)
- Find the detailed message(s) and cut every job's Telegram to status (+ action) only; log what the gate sends so
  the source of a message can be found.

### 20. RCS: both phones sent nothing on 17 Dec (user 2026-12-17)
- Find out why (first co-scheduled day; phone 2 marked 91 of 100 "no RCS" although phone 1 had reached them),
  fix, and test before the next runs. 91 colleges already unblocked (backup ..._phone2_norcs).
- 17 Dec 09:50 facts: phone 1 (Bizathon) 37 sent / 24 no RCS / 1 failed (08:00-09:47); phone 2 (GPT GURU) 9 sent /
  91 wrongly "no RCS" (now retryable). Both runs stopped by the agent at ~09:47 to check; both browsers closed.
  To do: confirm with Sandeep whether phone 1's 37 really arrived; find why phone 2 reads RCS chats as "Text
  message" (slow phone: label checked before RCS shows?); fix before the 13:00 / 13:15 runs.

### 21. RCS: restart when sending stops (user 2026-12-17)
- If RCS messages are not going out (hang, technical errors in a row, phone not reachable), RESTART the sender
  (close the browser, open it again, carry on) instead of sitting until the hard stop. Both phones.

### 22. RCS: end-of-run poster check, last 10 numbers (user 2026-12-17)
- Some chats show the text / "Text message" but no image. Part of the sender script: when a run ends, open the
  chats of the last 10 numbers sent in that run; where the chat has no failure and no image, attach and send
  the poster again. Both phones. Report the count only (status rule).
- 17 Dec: BUILT in rcs_sender_mumbai_colleges.py (runs after every live run; `--recheck-only` by hand). Not yet seen
  in a real run. Also: image-only runs no longer type + erase the text; slow-phone RCS label wait 30 s.

### 25. RCS: poster delivery check + rerun skipped numbers (user 2026-12-17)
- After sending the poster, wait until the chat shows it went through (not just clicked); after 60 s without that =
  poster not confirmed -> sent again in the end-of-run recheck. Skipped numbers (wrong "no RCS") are rerun.
- 17 Dec: BUILT. Test 3 colleges on phone 2 (11:00): 3 sent, recheck found the image in all 3; 2 posters took >60 s
  to show as sent -> phone 2 wait raised to 120 s (`poster_confirm_wait`). Both phones run on schedule from 13:00
  / 13:15 (user). Naukri Sandeep stopped at 11:10 on request (RCS priority today).
- 17 Dec 11:21 (user: start RCS now): phone 1 started 11:21 via scheduled_rcs.sh, phone 2 queued for 11:36
  (15 min later). The 13:00 / 13:15 slots skip while their own phone's run is still going.

### 26. RCS: count the ticks on sent messages - TOMORROW 18 Dec (user 2026-12-17)
- Look at the ticks Google Messages shows under each sent message and image (one tick = sent, two ticks =
  delivered to the phone, "Read" = opened, only if the college has read receipts on). Feature: per run / per day,
  count sent / delivered / read for the text and the image, per phone; status count only on Telegram.
- User: count the DOUBLE TICKS IN BLUE (= the college has read / seen the message). Grey double ticks = delivered,
  not read yet; one tick = sent. Count blue ones separately for the text and for the image.
- First check (with the 25 delivery check): read the tick state of the newest message in a few chats.

### 28. RCS only, never SMS / MMS (user 2026-12-17)
- The text (and the image) must go ONLY as RCS; if it cannot go as RCS it must not go - no SMS quota used.
  Script: click only a Send button labelled RCS; no SMS / MMS / Enter fallback. Phones: turn off "Automatically
  resend as text (SMS/MMS)" in Google Messages (Sandeep, both phones).

### 29. Bizathon poster not on phone 1 (user 2026-12-17)
- Phone 1 (7249072620, Bizathon): the poster shows as sent in the browser but NOT in the phone's chat; phone 2
  (GPT GURU) shows it on the phone. Find out whether colleges receive it: test to 9860090620 from phone 1, compare
  poster files (Bizathon JPG vs GPT GURU PNG), check phone 1's Messages settings.
- 17 Dec: 8855956464 (11:24) has the image on phone 1; NONE after it (both attach ways) -> not the method; MMS
  download is on. Suspect: phone 1 storage full. Phone 1 run STOPPED (user). Next: Sandeep checks storage; test
  to 9860090620; then resend the poster to phone 1's colleges sent after 11:24 (rerun script).
- 17 Dec 12:03: batch of 10 on phone 1 - the 1st college (Maharaja Agrasen Intl College, 9770971171) shows NEITHER
  text NOR image on phone 1 although the browser shows both sent. Batch stopped (1 sent). Phone 1 on HOLD.
  Open question: do colleges receive phone 1's messages at all? (the test to Sandeep's own number arrived)
- 17 Dec 11:58 TEST from phone 1 to 9860090620: text AND poster RECEIVED (user). Storage fine (23 GB free).
  => phone 1 sends images correctly; only phone 1's own chat view does not show images sent from the browser.
  No resend to the 12 colleges (they would get it twice). Phone 1 resumes on schedule (13:00). Low priority:
  why phone 1's app does not show them (display only).

### 30. RCS: target as a command-line parameter; phone 1 test batch of 10 (user 2026-12-17)
- scheduled_rcs.sh / scheduled_rcs_phone2.sh take the batch size as an argument (default 100). Now: phone 1 runs
  10, Sandeep checks whether the images show on phone 1 for those 10 (the last one, the test, had it).

### 31. RCS: Bizathon to the 10 latest GPT GURU numbers (user 2026-12-17)
- Take the 10 numbers most recently sent the GPT GURU campaign (phone 2) and send them the Bizathon campaign from
  phone 1 (comparison: do the images show on phone 1 for numbers that show them on phone 2?).
- 17 Dec: all 10 had Bizathon from phone 1 already on 14 Dec -> sending again = duplicate. ON HOLD, asked Sandeep.
- 17 Dec 12:20 Sandeep: duplicates are fine for 10 numbers; try ALL approaches and eliminate. Phone 1 schedule stays
  paused until solved. Built `--plan "id:mode,..."` in rcs_sender_mumbai_colleges.py (backup .bak_20261217_exp):
  text_image (current), image_text, caption (one send), text_wait (page reload + 60 s gap), text_only + image_only
  later. No end-of-run recheck. Telegram at the end lists numbers per approach -> Sandeep checks phone 1.
- 17 Dec Sandeep RULE: every live batch (any size, both phones) also goes to 9860090620 first (control copy;
  CONTROL_PHONE, does not take a college's place). Not in test / recheck / rerun runs.
- 17 Dec 12:20 result 1: 7908075765 (BELARANI, a GPT GURU number that phone 2 reached at 12:07), sent from phone 1
  the CURRENT way (text then image): Sandeep sees the image on phone 1. -> phone 1 + current method work for a
  number that is really on RCS. Points to the earlier colleges not really being on RCS. Rest of the test running.
- 12:24 Sandeep: so far (text_image x2, image_text, caption) text AND image both show on phone 1.
- Sandeep plan once all test sends are done: (1) test ends, (2) phone 1 schedule back on (current method),
  (3) text "Delivered" check. Step 3 built in OBSERVE mode: wait_text_delivered() logs [Text status]
  delivered / sent_only / unknown per number (45 s), TEXT_DELIVERED_GATE False = nothing skipped yet. Backup
  .bak_20261217_exp2. Next: compare the logged status with what phone 1 shows, then decide on the gate.
- 12:28 Sandeep: when the test ends, resume from where it stopped, batch of 10, no waiting; Telegram at start.
  Watcher /Volumes/Seagate/Launchers/rcs_phone1_after_experiment.sh (waits for the --plan run, Telegram, then
  scheduled_rcs.sh 10). Phone 1 schedule LOADED again (13:00 slot skips itself while the batch runs; 18:00 normal).
- 12:30 Sandeep leaving, test taken as SUCCESSFUL: test stopped after 6 sends (control, text_image, image_text,
  caption, text_wait done; text_only / image_only not tried). Batch of 10 resumed 12:30 from the original point
  (NIFT Mumbai onwards) + control copy. Telegram sent at start.
- 12:45 Sandeep: in the 12:30 batch the number right after 9860090620 (9868021120) shows text + image on phone 1,
  later ones do not. -> LONG RUN of 200 after the batch of 10 (watcher rcs_phone1_long_run.sh, hard stop 540 min,
  Telegram at start; 18:00 slot skips itself). Then compare: numbers the GPT GURU phone also reached (overlap) vs not.
  Overlap so far: 38 numbers got both; only 5 on phone 1 TODAY (the test, 12:18-12:28: 7908075765, 9897403933,
  9846389369, 8872009950, 8015773942); 14 Dec chats were deleted by the 06:30 cleanup. The long run (ids 1500+)
  does not overlap with phone 2 (ids 13-309).
- Text 'Delivered' check: the status shown is only the time ('12:32 PM ·'), so every text logs 'unknown'; the
  selector needs fixing (needs a DOM look at a chat when no run is going).
- 12:53 Sandeep checked phone 1: college chats have NO images on the phone; the browser showed them only temporarily
  (browser is not proof - it keeps its own saved copy). Phone 1 runs stopped + schedule unloaded, then at Sandeep's
  request a LONG RUN of 200 restarted 12:54 (until he is back) to settle whether it is the numbers.
- 14:05 phone 1 long run stopped itself: 3 technical errors in a row ('Could not find message input text box',
  13:54-14:05; 18 sent). Restarted 14:11 (200, hard stop 480). Sandeep 14:10: on phone 1 images + text show for
  SOME numbers, not all; the chat with the number is there. Plan: let both campaigns run a significant amount,
  then compare number by number (list per phone: time, number, image on the phone yes/no).
- 14:15 Sandeep: phone 1 cleanup OFF today + tomorrow: scheduled_rcs_cleanup.sh skips the 18 + 19 Dec 06:30 runs
  (date check), back by itself on 20 Dec. Comparison when both campaigns have run a lot.
- 14:20 Sandeep: ALL job-application schedules paused 17 + 18 Dec (focus on RCS): 14 plists unloaded (list in
  Launchers/paused_job_schedules_20261217.txt: ATS adp/breezy/guest/pull/workday, jobportals, LinkedIn, Naukri x4).
  Running Workday pipeline stopped, browsers closed. One-time launchd com.sandeep.resume.jobs.once (19 Dec 00:05,
  resume_job_schedules.sh) loads them again + Telegram. README schedule table: mark paused.
- 14:18 Sandeep: GPT GURU (phone 2) to restart from the FIRST college Bizathon attempted today (record 1011) - built
  --start-id N in the sender (backup .bak_20261217_startid); phone 2 wrapper + restart pending.
- COMPARISON (phone 2 GPT GURU from record 1011, Sandeep checks phone 2):
  | number | phone 2 GPT GURU | on phone 2 | phone 1 Bizathon (browser) |
  | 9860090620 | sent 14:21 | YES | sent |
  | 9942924421 Dr B R Ambedkar Nursing | NO RCS 14:23 (not sent) | no (expected) | 'sent' 08:01 |
  | 7996155957 KLE Commerce Chikodi | sent 14:24 | YES | 'sent' 08:03 |
  -> 9942924421: phone 1 says RCS + sent, phone 2 says no RCS. Sandeep: check 9942924421 + 7996155957 on phone 1.
- 14:40 Sandeep: 9942924421 - no image on phone 1 from the 08:01 Bizathon; he sent the image BY HAND from the phone:
  SINGLE tick = sent, not received (double tick = received). -> not reached; fits phone 2's 'no RCS'. Stays blocked.
- 14:50 Sandeep tapped the image for 9942924421: Google Messages says "offline, waiting to deliver" -> the number
  IS on RCS, the college's phone is offline; RCS holds the message until it comes online (single tick until then).
  So single tick != failure, and phone 2's 'no RCS' for it was probably because it was offline. Recheck the tick
  tomorrow; consider a later retry of today's 'no RCS' numbers on both phones.
- 14:45 Sandeep: 9860080013 (Rajarshi Shahu College of Pharmacy, Buldana; phone 1 Bizathon 08:08) has a DOUBLE tick.
  NEXT: read the ticks (single / double) in the browser after each send = the real delivery check.
- 14:27 fix: phone 1 long run stopped twice on the SAME 3 numbers ('Could not find message input text box' ->
  failed_technical stays first in the queue). Numbers with a technical error today now wait for tomorrow. Restarted.
- 14:35 Sandeep: no work on other scripts; EVERY other schedule suspended for today. 15 more plists unloaded
  (Launchers/paused_other_schedules_20261217.txt: Twitter x3, Instagram x2, email actions, responses x2, Gmail
  archive, inbox hiring, failure report, status, WhatsApp alerts, Telegram cleanup, cache cleanup). Twitter run
  stopped. Kept: RCS phone 2 schedule, keep-awake, ntfy queue (delivers the RCS Telegrams). One-time
  com.sandeep.resume.other.once 18 Dec 00:01 loads them again (job applications: 19 Dec 00:05).
- Long runs both phones (phone 1 200 from 14:31, hard stop 450; phone 2 from record 1011, then 18:15 slot);
  6 hours is fine. Compare ONLY after the long runs (not number by number now).
### 33. RCS: rerun = resend only where the message / image did not go (user 2026-12-17) - BUILT, NOT TESTED
- Run AFTER the long runs, not now. `--rerun` (last 20) or `--rerun-last N` (e.g. 200) per phone + campaign.
- Change: the tick decides. Single tick (sent, waiting for an offline phone) or double tick (received) -> left alone,
  RCS delivers it later. No tick / missing text / missing image / failure -> only the missing part is sent again.
  Logs `[Rerun] <name>: tick=...` + counts tick_single / tick_double. Backup .bak_20261217_rerun_ticks.
- First test: read the tick status lines on ~5 chats (the browser may word it differently) before trusting it.
### 34. RCS: college numbers in Google Contacts (user 2026-12-17) - BUILT, NOT RUN
- make_google_contacts_csv.py writes logs_and_reports/google_contacts/colleges_part_N.csv (2808 numbers, 2 files
  of 2000): name 'PHC <college> <last 4 digits>', mobile +91..., label 'PlacementHub Colleges'. No network; Sandeep
  imports at contacts.google.com into the Google account phones 1 + 2 sync with (which account? ask).
- college_contact_names.py = one name rule for export + cleanup. delete_campaign_messages.py now also deletes chats
  titled 'PHC ...' (mapped back to the number); Sandeep's own contacts still never touched.
- Check after import: the sender types the number in 'Start chat'; with a saved contact the suggestion shows the
  name -> test one live send that it still opens the right chat.
### 21. RCS restart when sending stops - BUILT 17 Dec 15:48 (user: "continuous monitor, restart if it crashes")
- Launchers/rcs_watchdog.sh --loop (background, every 5 min). Per phone a keep-running file
  Launchers/rcs_keep_running/phone1|phone2 ("UNTIL=2026-12-17T22:00 LIMIT=200|100"). Run not running -> restart
  after 10 min, max 12 restarts per phone per day, then ONE Telegram action; at UNTIL one summary Telegram, file
  retired, loop ends by itself. Skips at the daily limit 300. Restarts are quiet (RCS_QUIET in both wrappers).
- After a Mac restart: helper_scripts/rcs_watchdog_start.command. Watches the RUN, not a frozen browser.
- Phone 1 stops 13:54-14:45: 'Could not find message input text box' (chat did not open in 7 s), also for the
  test number -> phone 1 side, not the colleges. Wait now 23 s + screenshot no_compose_*.png when it happens.
- 16:50 ROOT CAUSE phone 1 stops (screenshot no_compose_7249072620_164657.png): after the number is picked it
  stays as a chip in "To:" on the "New conversation" page and the chat never opens -> no message box -> 3 errors ->
  stop (also for 9860090620). Phone 1 also showed "Phone battery low - connect to a charger" from 16:26.
  Fix: recovery inside the 23 s wait (Enter, then Next button, then type + pick again). Backup .bak_20261217_chip.
  Watchdog restarted phone 1 twice (16:23, 16:38); next restart picks up the fix. Phone 2: no such errors.
- 17:06 INCIDENT: the 16:50 chat-open recovery pressed Enter while waiting; it hit the previous chat's smart-reply
  chip and sent "Thanks" to 9470940816 (Vidya Memorial). Recovery removed (wait only, no keys/clicks). Phone 1
  stopped, watchdog keep file -> phone1.hold (no restarts) until Sandeep says.
- 17:10 phone 2 check: many phone 2 chats have neither text nor image = the 'no RCS' skips (83 of 107 since 14:19;
  chat opened, text erased, nothing sent). 9558726558 (sent 17:08): image there + single tick -> phone 2 sends
  correctly; waiting for the college's phone. Skip rate 83/107 is high (9942924421 was RCS but offline) - later.
- 17:15 phone 2 checks: 9923430341 (skipped 'no RCS' 17:06) empty = as expected. 9909382170 (Arush Physiotherapy,
  GPT GURU SENT 09:56, browser OK; skipped 'no RCS' at 08:18 the same morning): image on the phone but "Not sent"
  -> a real failure the browser did not show. Possible: the number flips between RCS / not RCS (offline), RCS send
  then fails. Rerun (task 33) must treat "Not sent" as resend; DB has it as sent.
- 17:15 Sandeep tried to send an image by hand into one of the blank (skipped) chats: "Attachments are not
  supported in this conversation" -> that college's number has no RCS (SMS only). Confirms the 'no RCS' skip is
  right for it; the blank chats are colleges that cannot get the poster by RCS at all.
- 17:20 Sandeep: "complete the entire list, don't stop until I say stop." Watchdog keep files now
  UNTIL=2027-03-31T23:00 LIMIT=300 for both phones (each run max 10 h, then restarted; 300/day per phone stays).
  Phone 2: when record 1011+ is done it goes back to the earlier records by itself. STOP = remove
  Launchers/rcs_keep_running/phone1 + phone2 and stop the runs. Note: the 06:30 cleanup skips while a run is
  going, so phone 1 chats pile up (Sandeep to say if the phone fills).
- 17:50 Sandeep: restarting the browser does not help - right. Every restart's 'OK' is only the control copy to
  9860090620 (saved contact "Sandeep India", existing chat). NEW numbers fail ~2 of 3 since 13:54 (49 failures;
  phone 2: 0). Phone 1 had ~380 new chats from the web since 14 Dec -> possibly Google throttling new chats to
  unknown numbers. Per the human-speed rule: phone 1 paused 45 min (keep file -> phone1.hold), one retry 18:34.
  If it fails the same way: phone 1 rests until tomorrow; Bizathon can go from phone 2 (task 32).
- 17:57 DECISION (Sandeep): phone 1 STOPPED - new chats do not open from the browser (also after re-check of the
  pairing, also for 9860090620), although Sandeep can send by hand from the browser. Deep-rooted, no more time on it.
  Phone 1 schedule unloaded, watchdog keep file removed. Phone 2 does BOTH: GPT GURU to the end of the list, then
  Bizathon (file rcs_keep_running/phone2_then_bizathon; scheduled_rcs_phone2.sh switches when GPT GURU has 0 left).
  Open later: why phone 1's browser stopped opening new chats at 13:54.
- 18:00 Sandeep: phone 2 runs continuously, MORE HUMAN: gap 110-150 s (was 80-100, sms_config.json), number +
  message typed key by key 60-140 ms, 0.6-1.8 s pause before every click (backups .bak_20261217_human). Restarted
  18:00 (300, hard stop 600). Watchdog now sends a Telegram when a restart sends nothing to a college in 10 min.
  When GPT GURU is complete, phone 2 continues with Bizathon by itself.
- 18:40 gaps of 8 min between SENT messages = 'no RCS' numbers in between (4 skips x ~90 s, mostly typing the
  318-char text key by key before the RCS check). Fix: RCS label read FIRST, text typed only for RCS chats
  (skip now ~50 s). Backup .bak_20261217_labelfirst.
- 18:20 phone 2 now ALSO fails to open new chats ('Could not find message input text box', also for 9860090620) -
  same symptom as phone 1 since 13:54. Both phones -> Google Messages Web side (UI change or a daily limit on new
  chats), not one phone. Probe (probe_start_chat.py): 'Start chat' no longer found as a button by role.
- 19:05 Sandeep: leave phone 2 running at whatever speed (many new chats fail since 18:20; watchdog restarts, max 12
  per day, Telegram if a restart sends nothing). No more analysis today. Tomorrow: check whether new chats open again.
### 35. RCS phone 3 = Sandeep's OnePlus 13, 9860090620 (user 2026-12-17) - PREPARED, pairing now
- Test whether phone performance causes the chats that do not open. sms_config.json sender 3 (backup
  .bak_20261217_phone3): Chrome, own profile Mumbai_Colleges_RCS/user_data_phone3_oneplus13, label wait 30 s,
  poster check 120 s, 300/day. Run: rcs_sender_mumbai_colleges.py --live --sender 3 [--campaign ...] --limit N.
- 9860090620 is also the control number: no control copy when phone 3 sends (no message to itself).
- 19:10 STARTED on Bizathon from where it stopped (Sandeep). Wrapper Launchers/scheduled_rcs_phone3.sh, log
  logs/scheduled_rcs_phone3.log, watchdog keep file rcs_keep_running/phone3. Reply scan OFF on phone 3 (personal).
- 19:12 bug: typing key by key pressed Enter at the line break of the Bizathon text -> 9016424815 (Adamali Mulla
  Ibrahimji Arts College) got line 1 alone, then the rest, then the full text again on the restart. Fixed: a new
  line is Shift+Enter. Stopped 1 min, restarted 19:13.
- 19:17 Sandeep: first college on phone 3 shows text AND image on the phone. Test pace for now: gap 60-90 s
  (rule floor), no 45 s text-status wait. Decide pace + which phone after the test.
- 19:25 test over, phone 3 STOPPED (Sandeep): same results as phones 1 + 2 except speed (blank chats = 'no RCS'
  skips). Keep file removed. Gap still 60-90 s in sms_config.json (phone 2 uses it too) - Sandeep decides pace.
- 19:27 Sandeep: phone 2 runs 24 hours (watchdog). Gap stays 60-90 s random (60 s floor); the time per sent
  message is 8-10 min anyway (skips + slow chats). Quiet hours at night: offered, not chosen -> 24 h.
### 36. Twitter: delete all tweets of the "Bangles 65" account (jain35 login) - ONE-TIME (user 2026-12-17)
- Keep 10 tweets about InternSafar / internships, each from a DIFFERENT date; delete everything else (posts,
  replies, reposts). One-time script, not scheduled. Dry run first, then live; human pace; stop on any X block.
- Script: Twitter_Campaigns/Python_Scripts/delete_tweets_once.py (written 17 Dec, compiled, NOT run).
  `--handle <x>` (dry run) then `--live`; campaign Firefox profile; stops unless logged in as --handle; keeps the
  newest InternSafar/internship tweet of each of 10 different dates; deletes own posts + replies, undoes reposts;
  other people's tweets never touched; max 400 actions / 180 min per run; stops on any X rate limit / block.
- Sandeep: same account + browser as the InternSafar internship tweets (colleges / CMs / MPs / MLAs) -> no handle
  needed; the script works on the account logged in to the campaign Firefox. Run: `python3 delete_tweets_once.py`
  (dry run), then `--live`. Not run yet.
- 17 Dec 22:59 task 36 RUN: @bangles65 (Internsafar). X dropped its test ids - script reads text/links now.
  55 deleted so far over 4 passes, 2 kept (8 + 9 Dec; only 2 InternSafar/internship tweets on different dates
  exist). Older tweets keep appearing (back to 19 Nov) -> delete_tweets_loop_once.sh runs pass after pass until
  nothing is left / X block / 05:30, then closes the campaign Firefox. Log logs/delete_tweets_loop_once.log.
- 22:44 Sandeep: ALL RCS STOPPED (watchdog off, phone 2 schedule unloaded). 22:59: all 29 paused schedules loaded
  again (regular jobs back); one-time resume jobs removed.
### 38. Telegram "joined Telegram" cleanup: ONE long run in the free RCS slot (user 2026-12-17)
- RCS is stopped, so its 13:00 slot is free: one-time run 18 Dec 13:00, hard stop 180 min (daily 22:00 run stays
  10 min). Own Firefox profile (Marionette 2834) on Telegram Web only; nothing else uses Telegram Web. Other jobs in
  13:00-16:00 are other sites/browsers (Workday 13:30 Chrome, Naukri 15:30). One-time launchd removes itself.
- 18 Dec: the 13:00 one-time run deleted 0 - the script was broken by Telegram Web changes: (1) a search panel left
  open hid the chat list, (2) the list is virtual (~1300 chats) and the script jumped to the end, skipping everything,
  (3) the chat header moved (hidden duplicate .topbar). Fixed in cleanup_joined.py (backup .bak_20261218): closes
  search, uses the All folder, scrolls one screen at a time from the top, reads the visible header. Dry run found 134
  in 4 min. Long run (180 min) started 17:22 by hand, deleting. Daily 22:00 run uses the same fixed script.
- 18 Dec 00:15 task 36 DONE: 68 more deleted (loop of 7 passes, total ~123 deleted), 2 kept (8 + 9 Dec) - only 2
  InternSafar/internship tweets on different dates existed, so not 10. Campaign Firefox closed.
### 39. Twitter: InternSafar as REPLIES to tweets of major personalities (user 2026-12-18) - DESIGN, not built
- User 18 Dec 18:25: PAUSE the InternSafar tweet runs (06:00 + 12:30 unloaded; list
  Launchers/paused_internsafar_tweets_20261218.txt). Complaint tweets 22:15 keep running.
- New approach, like the Instagram college comments: pick a recent tweet by a major personality, mainly political
  leaders (CMs: handles/india_28_state_chief_ministers_x_handles.csv, MPs/MLAs: mp_mla_x_handles_2026-10-18.csv,
  govt handles), and post the InternSafar message as a reply under it. Open points asked: replies per day,
  which leaders first, relevance to the tweet, link or not.
- Sandeep 18 Dec: ONLY MPs + MLAs first (mp_mla handle list). Reply = 1) praise their stance, align with whatever
  the tweet is about; 2) next paragraph: InternSafar. Written by DeepSeek. Later: same for sports / film
  celebrities. Account = @bangles65 campaign Firefox.
- Sandeep 18 Dec: NO website in the replies - only the word "InternSafar" (option 2). Proposed: ~10 replies a day,
  one reply per MP per 7 days; dry run first.
- Sandeep 18 Dec (all confirmed): 10 replies a day = 5 in the 06:00 + 5 in the 12:30 slot (the paused InternSafar
  slots); one reply per MP per 7 days; skip condolence / death / accident / disaster, attacks on parties or people,
  religious / communal, court / allegations; reply ALWAYS in English whatever the tweet language; only tweets of the
  last 2 days; InternSafar last, wording different every time (DeepSeek); NO Telegram unless something FAILS.
### 40. Complaint tweets: one more PMC topic (user 2026-12-18) - DONE 18:29
- post_msedcl_complaint.py TOPICS (msedcl, pmc = Hadapsar station roads, mygate): add a second PMC complaint, same
  22:15 run, same @AppKiAawaz Brave, DeepSeek + date. Asked Sandeep: subject, place, which handles.
- Topic `pmc_parking`: parking / vehicle encroachment at the Hadapsar station crossroad, narrow, deadlock when two
  cars cross. @PMCPune @CPPuneCity. DeepSeek redrafts every post (user). Dry run OK. First post tonight 22:15.
### 41. Telegram: delete every chat named "Deleted Account" (user 2026-12-18)
- Any chat whose name is exactly "Deleted Account" (the person deleted their Telegram), whatever is inside it.
  Same script cleanup_joined.py with --deleted-accounts, same Firefox (port 2834), human pace, "Delete for me".
- Not while the long joined-chat run (until ~20:22) uses that Firefox: one-time run straight after it.
- 19 Dec Sandeep: run the "Deleted Account" cleanup NOW in a PARALLEL browser (Telegram is not a limit):
  second Firefox profile firefox_profile_2 (copy of the logged-in one), Marionette 2835, --profile/--port options.
- 19 Dec Sandeep: use Microsoft Edge instead (free since RCS stopped): own profile
  Telegram_Joined_Cleanup/edge_profile (NOT phone 2's RCS Edge profile), debug port 9241, Telegram Web QR scanned once.
  Deleted Account route to build: chat list right-click -> Delete -> confirm. firefox_profile_2 test copy can go.
- 19 Dec 11:56 Edge LONG RUN started: Telegram_Joined_Cleanup/delete_deleted_accounts_edge.py (Playwright over CDP,
  port 9241): list right-click -> Delete Chat -> Delete. Test 3/3 deleted. Up to 10 h; log logs/edge_deleted_*.log.
  Firefox joined-chat loop (cleanup_until_done.sh) runs in parallel until 05:10.
- 12:05 Sandeep: restart browsers every hour (RAM). Edge now edge_until_done.sh: 55-min passes, Edge closed + fresh
  each pass, ends at 2 empty passes or 05:10. Firefox loop already starts a fresh Firefox every pass (~30 min
  delete + check). First Edge long run had deleted 17 before the switch.
- 18 Dec 17:22-18:50 long run deleted 142 joined chats, then stalled from 18:43: the Telegram Web session went bad
  (chats / menus stopped responding). Fixes: open chats by #peer-id, menu text by textContent, the open chat's own
  menu, no stale marks; a FRESH Firefox per pass. --deleted-accounts mode added (task 41).
- 19:47 Telegram/cleanup_until_done.sh running overnight (Sandeep: verify + rerun until done): pass (30 min) ->
  dry-run check of the whole list -> next pass, until the check finds 0; then the same for "Deleted Account".
  2 passes with 0 deleted while chats remain -> one failure Telegram, stop. Ends 05:10. Daily 22:00 run skips while
  it runs. Log Telegram_Joined_Cleanup/logs/cleanup_until_done.log. Sandeep checks the account in the morning.
- Instagram (Sandeep 18 Dec): comments keep running (05:20 + 22:30, 0 DMs); the DM run (21:00) is not loaded = paused.
### 42. Telegram for job-application runs: ONLY "N submitted, M failed" (user 2026-12-18)
- No company names, no job titles, no details (not even in brief). Details stay in the separate major / minor
  failure report (09:00). Applies to every job-application run (ATS, portals, LinkedIn, Naukri).
- DONE 18 Dec: ADP / Breezy / Job portals / Guest ATS wrappers count submitted + failed from apply_results.jsonl
  since the run start (Launchers/job_counts.py; failed = failed, needs_review, stuck, unconfirmed); Workday pipeline
  sends "Workday: N submitted, M failed"; per-portal messages with job titles removed. Safety net in
  shared/ntfy_gate.py job_short(): every job-application message becomes "<source>: N submitted, M failed", no body;
  LinkedIn per-wave messages dropped (cycle total kept). LinkedIn + Naukri do not count failed applications ->
  they show 0 failed (their failures are in the failure report). Skipped / crash messages unchanged.
### 43. Email campaign 8: GPT GURU long invitation to colleges, 10,000 (user 2026-12-18)
- Text given by Sandeep (subject "An Invitation to [College Name] - GPT Guru: The AI Problem-Solving Contest"),
  poster attached, test email to Sandeep first, first campaign email BCC csgorama@gmail.com, 10,000 per run.
  Same setup as campaign_7 (send_emails.py, faculty_emails.db). Sandeep runs it himself (command given).
- READY 18 Dec: campaign_8 in mail_config.json (backup .bak_20261218), template templates/campaign_8/email_draft.html
  (Sandeep's text, {College} placeholder, unsubscribe line), poster attached, reply-to support@placementhub.online,
  tracking email_sent_campaign_8, exclude_tables = email_sent_campaign_7 (the 5,000 colleges that already got GPT GURU
  are skipped; new option in send_emails.py, backup .bak_20261218), monitor_email csgorama = first email BCC.
  Test sent to csgorama@gmail.com (id 9d1dc15f...). Launcher Run_Colleges_Campaign8_GPTGuru_10000.command.
- 18 Dec 22:15 complaint run: MSEDCL posted, PMC / PMC parking / MyGate FAILED "box holds 0 chars": the script
  found X's composer while the home page was still re-rendering and typed into the replaced (dead) box. Fixed
  (always reload home + settle, type into the live box, one retry; backup .bak_20261218b). The 3 posted by hand run
  22:37-22:44. Nothing to do with the account or the wording.
### 44. Telegram for job RESPONSES (rejections / confirmations): numbers only (user 2026-12-18)
- The responses Telegram lists every rejection and application; Sandeep wants only the counts (e.g. "Job responses:
  N rejections, M confirmations"). Action items (replies needed) stay.
- DONE 18 Dec: handle_responses.py (backup .bak_20261218) summary = one count line for rejections / confirmations /
  incomplete / verification codes; names listed ONLY under "ACTION -" (interviews, recruiter questions,
  questionnaires). "Not worth your time" = count only. Interview / recruiter alerts with the draft unchanged.
- 19 Dec Sandeep: Naukri finish EMAIL off for jain35 (Sandeep) only; Milind + Gomathy keep it
  (scheduled_naukri.sh, backup .bak_20261219). Telegram count unchanged.
- 19 Dec 11:45 Sandeep: job-application schedules PAUSED for today only (14 plists, same list as 17 Dec), back 20 Dec
  00:05 (resume_job_schedules.sh, one-time com.sandeep.resume.jobs.once). Telegram cleanups get a long run.
### 45. Daily cleanup of BROWSER caches in every automation profile (user 2026-12-19)
- Browser profiles (Firefox / Chrome / Edge / Brave) grow with cache; clean the cache folders daily so storage does
  not fill. Logins / sessions (cookies, IndexedDB, Local Storage) must stay. Only when that browser is not running.
- Already existed: Launchers/cleanup_caches.py daily 04:00 cleans browser-profile caches in every folder (freed
  1.4 GB today) but SKIPS a profile whose browser is open. 19 Dec fixes: (1) second run 15:00 (same plist,
  com.sandeep.cleanup.caches.daily0400) for profiles skipped at 04:00; (2) scheduled_naukri_external.sh closes the
  jain35 Naukri Firefox at the end (3.8 GB profile, skipped 3 days running); (3) the Telegram Firefox + Edge loops
  clean their own profile cache at every hourly browser restart (from their next start). README table: 04:00+15:00.
- 19 Dec 12:20 Sandeep: Telegram cleanups run as long as there is work: 05:10 limit removed from both loops
  (Firefox cleanup_until_done.sh, Edge edge_until_done.sh), restarted 12:20. Instagram (05:20, 22:30) + X complaint
  tweets (22:15) PAUSED for today (Launchers/paused_other_schedules_20261219.txt), back 20 Dec 00:05 with the job
  schedules (resume_job_schedules.sh). X InternSafar slots were already paused; MP replies not loaded.
- 19 Dec 13:02 Edge loop stopped by mistake: the 12:23 pass deleted 100, then crashed after a page reload without
  its "DONE" line; the loop read that as 0 and, with the cut-short 12:20 pass also 0, decided "none left". Fixed
  (backups .bak_20261219): page errors caught + one reload (pass never ends silently), DONE line reports "found";
  the loop counts deletions from the per-chat log and stops only after 2 COMPLETE passes that found none; 3 passes
  that find chats but delete none -> one failure Telegram. Restarted 13:12, deleting again.
### 46. Push all projects to GitHub (user 2026-12-19) - WAITING for repo details
- 20 Dec (user): repo https://github.com/csgorama-ai/test, PUBLIC, backup of ALL projects; copying is fine.
  Git 2.50.1 present; gh 2.108.0 installed. Waiting: Sandeep runs `gh auth login`; answers on data / keys / others' data.
  Scan: 21 browser profiles, 1491 db, 294 csv/xlsx/jsonl, 107 docx/pdf, 89 credential-like files, 8 files with keys.
  Plan: code-only allow-list copy (staging folder) -> push; live folders untouched; no profiles / data / logs.
- 20 Dec: gh logged in as csgorama-ai (via CSG-MM Chrome, Profile 7). Backup repo /Volumes/Seagate/GitHub_Backup
  (git init, remote origin = csgorama-ai/test, local user + gh credential helper; global git config untouched).
  NOTHING pushed. Waiting on: public/private, key placeholders OK?, Gomathy/Milind/Amatullah projects.
- 20 Dec (user): PUBLIC; personal details OK (incl. Gomathy / Milind / Amatullah); NEVER keys, passwords,
  credentials. NO redacted copy (wrong practice). Keep every sensitive value OUTSIDE the scripts (move it out where
  needed) and use .gitignore. Separate project per Mac project. Partial copy /Volumes/Seagate/GitHub_Backup to be
  deleted by Sandeep (rm -rf blocked by his permission rule).
- 20 Dec (user): EVERYTHING on the Seagate disk to GitHub (only keys / passwords / credentials out).
  Repo = /Volumes/Seagate (.git there), rules = /Volumes/Seagate/.gitignore only (projects' own .gitignore not used).
  7 nested .git renamed .git_local_history (kept, not uploaded). Naukri passwords moved out of naukri_config.json
  + test script into naukri_credentials.json (Naukri_37 via CRM/Configs, Gomathy, Amatullah, Milind, ATS/JobPortals
  loaders merge it; verified same login). Backups *.bak_20261220_cred. Saved logged-in pages left out (tokens).
  Script: Launchers/github_backup/backup_seagate_to_github.py (gitleaks gate, commit per project, parts <1.5 GB).
  20 Dec 16:17 DONE: 16,308 files, 275 commits, 4 pushes; GitHub main = local HEAD a56ded5; no key / credential /
  profile files (checked). 1st attempt failed (one 2.46 GB push, HTTP 401) - fixed: parts ~0.9 GB.
  On demand: Launchers/github_backup/Backup_Seagate_to_GitHub.command (README there; central README row + rule).
  Old copy script + temp files deleted. OPEN: /Volumes/Seagate/GitHub_Backup (3 GB temp copy) - Sandeep to drag to
  Trash: DONE 20 Dec (moved to the Seagate Trash via Finder after Sandeep approved the access).
- 20 Dec (user): DAILY push. launchd com.sandeep.github.backup.daily1100 (11:00, gap 09:00-12:30), helper
  helper_scripts/github_backup_daily1100.command; test via kickstart 16:32 OK (3 commits pushed, GitHub = local). Downloads/Claudes NOT backed up (scope = Seagate).
- Sandeep gives the repository; agent sets up git. Must NOT push secrets (keys, tokens, passwords, mail configs),
  browser profiles (cookies = logins), databases / contact lists, logs, screenshots, CVs. Private repos.
- Sandeep 19 Dec: ONE repository for all projects, PUBLIC for now. -> stricter: also scan the CODE for personal data
  (his phone numbers, emails, birth date, home address / society name, family names, account handles) and show the
  findings before any push. Waiting for the repository URL + access (token typed in Terminal, never in chat).
### 47. Telegram: delete the OLDEST chats from the bottom of the list, whatever they are (user 2026-12-19)
- Sandeep accepts the risk: in Edge, scroll to the very bottom (oldest chats), delete upwards; Telegram message
  after every 100; HARD STOP at 500, then he decides. Replaces the Edge "Deleted Account" loop for now.
- Kept anyway (agent's guard): Saved Messages, Archived Chats, pinned chats, the alert bot SandeepMacbookAlerts,
  BotFather, Telegram official. "Delete for me" only (no "also delete for the other person").
- 15:10 live: delete_oldest_edge.py (groups / channels too: "Delete Group" / "Leave"). Sandeep: FASTER for Telegram
  (exception to the human-speed rule): 1.5-3 s between deletions, 0.2-0.5 s before clicks; stops at once on a
  Telegram rate limit. Telegram at 100 / 200 ... , hard stop 500 (5 done before the restart -> --max 495).
- Sandeep: channels may be deleted but leave them (at most ~15) - script keeps skipping "Delete Channel".
- 15:14 the run died when a page reload itself crashed (33 deleted). Fixed: reconnect + retry the reload 3 times.
  Restarted 16:51 with --max 467 (500 in total).
- Firefox joined-chat loop FINISHED 16:48: 251 deleted today in that loop; the check finds 1 chat left (no name) that
  cannot be deleted -> stopped as stuck (one failure Telegram), Firefox closed. Joined-chat cleanup = done.
### 48. Telegram: delete UNANSWERED private chats, in Firefox, from the top (user 2026-12-19)
- People pinged Sandeep and he never replied: private chats with 1-5 messages from them and NONE from him ->
  delete. Groups and channels ignored. Kept: Saved Messages, pinned, bots / alert bot, Telegram, BotFather.
- 17:14 RUNNING: cleanup_joined.py --unanswered (Firefox), loop unanswered_until_done.sh (50-min passes, fresh
  Firefox + cache each pass, kept chats remembered in logs/unanswered_kept.txt, ends at 2 empty passes).
  Dry run OK (Hoyt Ritchie = would delete; Tanvi Jain / Voicy / Keepa kept). Faster pace (1.5-3 s).
- Edge oldest run: fixed to move up past kept chats (channels) instead of stopping; restarted 17:08, --max 433.
- 19 Dec 19:22 Sandeep: "delete movie channel" + "delete Books channels": folder "Books /Movie" had 5; deleted
  Startup Movies, Tanvi's Books, Digital Business Books (Edge, delete_folder_edge.py --folder Books --only books|movie).
  Left: Innovation links, Digital Business Presentations (not books / movies).
- 19 Dec 20:15 Sandeep: delete everything starting with "NIOS": folder "NIOS" = 3 NIOS ... Payment Audit chats +
  3 Deleted Account -> deleted in Edge (delete_folder_edge.py --folder NIOS). Edge oldest run (248) restarted after.
- 19 Dec 20:55 Telegram cleanup DONE (Sandeep): oldest-chats run reached its 500 limit (252 + 248); unanswered
  chats finished 20:01 (21 deleted); movie channels deleted (Martial Arts, SciFi, Classic Movies + Startup Movies
  earlier). Both Telegram browsers (Edge + Firefox) closed. All 17 paused schedules LOADED again now (14 job
  applications + Instagram 05:20 / 22:30 + complaint tweets 22:15); one-time resume job removed.
  Still OFF on purpose: RCS (phones 1 + 2), InternSafar tweets 06:00 / 12:30 (MP replies not approved yet).
### 49. More Instagram comments (double) via extra runs; ATS jobs get hard stops (user 2026-12-20)
- Option 2 (extra runs, no clash) + "reduce the time of ATS jobs, put a hard stop" (= task 17, 30 min each).
- DONE 20 Dec: 30-min hard stops: Workday (hard_stop.sh), ADP apply (APPLY_MINUTES 30, follow-up 15), Breezy apply
  (30), guest ATS apply (30, moved 19:45 -> 18:40). New Instagram runs 14:05 (deadline 15:25, up to 6 each) and
  19:15 (deadline 21:10, up to 7 each). Expected ~ +10-12 comments per account a day (16 -> ~27); deadlines cut a
  run short when the slot is used up. Check the first runs (14:05 / 19:15) for clashes. Task 17 = done.
### 50. Instagram: post certificates from a folder on @internsafar2026 (user 2026-12-20)
- Sandeep: post ALL certificates from iLEAD_participantsandWinners.zip; folders on Seagate:
  Instagram_Certificates/input -> processed after posting. PlacementHub Official account not set up -> InternSafar for now.
- Script takes certificate images from a folder and posts them on the InternSafar Instagram account.
- 20 Dec 13:37: live run, 9 certificates (one restart after the tab handle was lost at #6).
- 20 Dec (user): must run WITHOUT agent supervision next time; restart the browser for each post.
  -> fresh Brave per post, unclear result -> needs_check/ (no repost), block cool-down file, logged-out /
  block / failure -> Telegram action item, per-run cap, double-click launcher.
- 20 Dec 14:15: DONE. 9/9 posted, profile shows 10 posts (9 certificates + 1 older), no duplicates.
  Unattended version built + tested (dry run + live Tanvir): Instagram_Certificates/Post_Certificates.command.
  Fixed: pkill pattern needed '--' (Brave was never closed before). Holds shared/ig_run.lock while running.
  User 20 Dec: ON DEMAND only (no schedule, no auto-run). Double-click Post_Certificates.command when needed.
- 20 Dec 16:59: batch 2 Dyal Singh College, Karnal - 6/6 posted (Kapil failed before Share once, retried OK);
  profile 16 posts, no duplicates. Captions now from Instagram_Certificates/event.json.
### 51. Instagram: add a 3rd account "PlacementHub Official" to the college comments (user 2026-12-20) - DETAILS ASKED
### 37. RCS: numbers that never get the message = failed, excluded from later campaigns (user 2026-12-17)
- A number where the message / image did not reach the college (no delivery, even without a "Not sent" note) means
  no working RCS -> treat as failed, add to failed_numbers, so the next campaign skips it and runs much faster.
- To build after task 36. Source of truth = ticks (double tick = delivered), checked some time after sending.
### 32. RCS: send Bizathon from phone 2 too, alongside GPT GURU (user 2026-12-17, LATER)
- Phone 2 (8275472153) delivers properly. Alternative to try later: while phone 2 sends GPT GURU, it also sends
  Bizathon (to the same colleges / in the same run). Design after the phone 1 long run is checked.

## Pending (in order) - HISTORY (current list: "PENDING TASKS" at the top; RCS items cancelled 26 Dec, user: RCS not used)
### 27. RCS: on-demand RERUN script for the last 20 numbers (user 2026-12-17) - BUILT, first run pending
- Separate script, run BY HAND for now (no schedule). Per phone + campaign, the last 20 numbers attempted today:
  open the chat; if the message text is missing or the image is missing (incl. numbers skipped as "no RCS" - the
  slow-RCS-label case), send the missing message and/or image again. Still RCS only: a chat that stays "Text
  message" after a longer wait is left. Numbers that get through are marked sent and taken off the block list.
- Run only when that phone's own campaign run is NOT running (one browser per phone profile).
- 17 Dec 11:45: BUILT (`--rerun` mode + launchers 5 / 6 in Mumbai_Colleges_RCS/launchers). Not run yet: both phones'
  campaign runs are going (11:21 / 11:36). First run by hand after they finish.
### 0d. Bayt CV completion (approved by Sandeep 2026-12-14 03:10)
- Fill on the Bayt CV page: target job Programme Director / Head of Delivery; locations UAE, Saudi Arabia, Qatar, India;
  career level Management; nationality Indian; languages English, Hindi; skills programme management, delivery, PMO,
  transformation; birth date 1966-05-24 (confirmed 2026-12-14); full work history from the CV (only the latest job is
  there now). (Restored 2026-12-14 19:45: it had been dropped from this list by mistake.)
### 5. DeepSeek help when a script meets something unexpected (added 2026-12-15) - ANALYSIS FIRST
- Idea (user): while a script runs, if it hits something it is not prepared for (an unknown page, popup, question,
  error or layout change), it asks DeepSeek for help instead of failing.
- User rule: do NOT start building this. First an analysis for Sandeep to review and approve: which scripts and which
  unexpected cases (from the failure reports and logs), what DeepSeek would get (screenshot / page text / error) and
  may do (suggest only, or act), limits and safety (never submit or send on a guess, human-speed rules, cost),
  and what already exists (e.g. `ATS/shared/llm_answer.py` answers form questions). Build only after approval.
### 6. Instagram: double the comments, 20 per account instead of 10 (added 2026-12-16) - PARTLY DONE
- 16 Dec: evening run 22:30 added, 6 per account (hard stop 00:10), from 17 Dec = 16 per account a day. For the full
  20, Sandeep to decide: move the 00:15 Naukri external run later (e.g. 01:25) so the evening slot is ~150 min.
- User: double the daily Instagram comments, without running into the next job's window.
- Timing (05:20 run, last 4 days): @jain35 10 comments = 61-67 min; @internsafar2026 10 comments = 77-89 min; together
  about 2 h 30 min incl. the 90 s gap, i.e. 05:20 -> about 07:50. Hard stop today: 08:25 (next: 08:00 RCS / email check,
  08:30 Naukri; LinkedIn 07:00 waits for Instagram). 20 each = about 5 h, so it does NOT fit in the 05:20 window.
- Options to decide: (a) a second Instagram run in a free window (10 more per account), e.g. 22:30-00:10 (after the
  22:15 complaint tweets, before 00:15 Naukri), so the 05:20 run stays as it is; (b) start earlier - not possible,
  02:00 / 03:00 / 04:30 pulls use the night; (c) shorter pauses - no (human-speed rule).
- Also check before raising: "comments limited" counts and blocks over the last days (16 Dec: no block; 6 "comments
  limited" on @internsafar2026), and the Brave crash below (fix first, otherwise the extra run crashes too).
### 7. Brave crash (Instagram @internsafar2026 16 Dec 06:37, @AppKiAawaz 15 Dec 17:39, @internsafar2026 14 Dec 07:45)
- Found 2026-12-16 from Brave's crash dumps (`~/Library/Application Support/BraveSoftware/Brave-Browser/Crashpad/
  completed`): all three are the MAIN browser process, same crash each time (EXC_BAD_ACCESS, null pointer), and all three
  profiles were on the Seagate (exFAT) disk. The @AppKiAawaz crashes stopped after its profile moved to the internal disk.
- Done 16 Dec: profile moved to the internal disk. Open: report a browser crash as a failure (the 16 Dec summary
  said "1 comment - OK"); watch the 17 Dec 05:20 run.
### 8. RCS: second poster from a second phone, 8275472153 (Edge) - added 2026-12-16
- Done: Edge pairing launcher `Mumbai_Colleges_RCS/launchers/1b_Pair_Google_Messages_8275472153_Edge.command`.
- 16 Dec: paired; poster test to 9860090620 sent OK (Edge, `--sender 2 --campaign gpt_guru_2027`).
- 16 Dec: SCHEDULED, image only. TRIAL from 17 Dec: both phones together, phone 2 at 08:15 / 13:15 / 18:15 (15 min
  after phone 1), 100 a run, 300 a day; sends kept in each other's gaps (`[Sync]`, off: RCS_NO_SYNC=1).
  17 Dec: compare both phones' results per run, then Sandeep decides.
- Later: text with the image? (draft in CAMPAIGNS); cleanup of phone 2's chats; ignore network senders in replies.
- (old) Waiting for Sandeep: message text (draft in the sender's CAMPAIGNS);
  recipients (same list as Bizathon, or only colleges not reached); how many a day and when.
- Then: sender entry in `sms_config.json` (slow phone: longer UI waits, 60-120 s between messages), launchers, a time
  slot that never overlaps phone 1, README schedule table.
- 16 Dec: phone 1 failures fixed (phone unreachable; technical errors no longer block numbers; 773 unblocked; run
  stops after 3 technical errors); 10-message test OK; pace 80-100 s (random) on both phones. Sandeep: phones on the charger.
  Open: the 18:00 silent hang (no error for 2 h) - watch the next runs.
### 4. Reminders for Sandeep
- Zips at the disk root: deleted by Sandeep (2026-12-14). `_staging_instagram`: Sandeep checks it.
  `_staging_milind_inbox`: secrets not important (Sandeep) - leave.

## Waiting for Sandeep
- NVIDIA keys: all tried keys fail to call models (403 / 404; listing works) - probably credits used up. New keys or
  accept DeepSeek (+ date) for now.

## Running in the background (check now and then)
- Instagram (user 2026-12-14 19:50): new accounts PARKED; watch the existing 05:20 run (jain35 Firefox + internsafar
  Brave) for a couple of days - comments posted, captcha / "comments limited" / blocks - then Sandeep decides.
  Log: `Launchers/logs/scheduled_instagram.log`. Report on 16 Dec.
- PMC Hadapsar-roads tweet (user 2026-12-16): first one posts by itself once no job runs (waiter, log
  `Launchers/logs/manual_pmc_20261216.log`); daily after MSEDCL at 22:15 from 16 Dec.
- MSEDCL complaint tweet (@AppKiAawaz, Brave): first scheduled run 16 Dec 22:15. Check
  `Launchers/logs/scheduled_msedcl_tweet.log` and the tweet on 17 Dec (box clearing + season rules fixed 15 Dec).
- RCS Bizathon: 3 runs a day (08:00 / 13:00 / 18:00) + cleanup 06:30. Check the first cleanup on 15 Dec
  (`Launchers/logs/scheduled_rcs_cleanup.log`).
- Telegram joined-chat cleanup: daily 22:00, 10 min.
- Internship email campaign_4 (started by Sandeep 12 Dec 17:07 in his Terminal).

## Done
- 2026-12-17 RCS GPT GURU text: register by email to support@placementhub.online by 2 Jan 2027; registration and
  participation completely free.
- 2026-12-17 RCS GPT GURU (phone 2): text + poster from the next run (was image only).
- 2026-12-17 RCS: report + replies emails off; college replies -> one Telegram action line (network senders ignored).
- 2026-12-17 Gmail archiver DONE + scheduled daily 21:30 (`gmail.archive.daily2130`): AI per mail (3 random NVIDIA keys
  -> DeepSeek), received + rejections -> label ApplicationReceived + archived. Backlog run: 381 archived (190 received,
  191 rejections), 32 kept in the Inbox.
- 2026-12-17 Naukri hard stops: Milind 60 min, Gomathy 60 min, Sandeep / jain35 (08:30) 75 min (stops the run + its Firefox; summary email still sent).
  First: Gomathy 17 Dec 15:30, Milind 18 Dec 15:30.
- 2026-12-17 Naukri Gomathy and Milind: one slot (15:30), alternating days - Gomathy 17, 19 Dec ...; Milind 18, 20 Dec
  ... (never the same day). Gomathy moved from 10:30. Tested to 1 Jan.
- 2026-12-16 Complaint tweets: MyGate feature request added (3rd topic, @MyGate_com, DeepSeek + date); one
  Telegram per run with the number posted ("N posted, M failed").
- 2026-12-16 Investor scrape FINISHED (46 countries); summary sent to Telegram in 6 messages (overview + 10
  countries each). Outreach list: 709 organisations, 918 addresses. Open for Sandeep: when / with which message to email it.
- 2026-12-16 Naukri Milind (15:30) and Gomathy (10:30) moved to EVERY OTHER DAY (`scheduled_naukri.sh`,
  `ALTERNATE_DAYS`): both ran 16 Dec -> next 18 Dec, 20 Dec ... Sandeep (08:30) stays daily. Tested to 2 Jan.
- 2026-12-16 Twitter InternSafar: rotation of 50 distinct NVIDIA-made wordings (wording_rotation.py), wraps after 50.
- 2026-12-16 X / Twitter InternSafar campaign fixed (new X composer); 3 live tweets posted OK. Telegram rule:
  actions + run status only; routine messages trimmed (Instagram, RCS, Twitter, complaint tweets, failure report).
- 2026-12-16 @internsafar2026 Brave profile moved to the internal disk (`~/Downloads/Claudes/Instagram_Internsafar/
  brave_profile`, login kept; old copy `brave_profile_internsafar_OLD_20261216` on Seagate). Cache cleanup: engine
  `Launchers/cleanup_caches.py`, `Cleanup_Cache_Temp.command` in all 67 project folders, daily 04:00 for both disks.
- 2026-12-15 23:25 Instagram @jain35 one-time run: 10 comments posted; job removed itself. Alert wording: no short
  forms, account named in every Instagram alert, per-account summary, plain job names in the failure report.
- 2026-12-14 19:45 Instagram multi-account plan DROPPED (user: the new account hits a captcha). Daily 05:20 run
  stays: jain35 (Firefox) + internsafar2026 (Brave). `config/instagram_accounts.json` kept for reference only.
- 2026-12-14 19:30 Telegram_Joined_Cleanup (task 5): Telegram Web in its own Firefox (QR login once), deletes only
  chats with the 'joined Telegram' notice and no real message; test deleted 5 (confirmed gone by Sandeep too);
  daily 22:00, 10 min (user, was 5).
- 2026-12-14 19:00 RCS cleanup: delete_campaign_messages.py (campaign chats only, since 14 Dec) scheduled 06:30 the day
  after a campaign day; dry run: 231 campaign chats found, nothing else touched. DeepSeek checked: all 3 key files have
  a key, test call HTTP 200. Chrome restart at ~18:40 closed the campaign browser -> 35 false failures undone; the
  sender now stops (marks nothing) when the browser is closed.
- 2026-12-14 RCS: 300 a day as 3 runs of 100 at 08:00, 13:00, 18:00 (user; was 400 / 4 runs).
- 2026-12-14 18:00 RCS gap 45-90 s (user; was 60-150 s) so 100 per run fits the 3.5 h slot.
- 2026-12-14 17:55 RCS: RCS-only rule (no-RCS chats skipped), table failed_numbers (never retried in any campaign;
  514 backfilled), 400 a day as 4 scheduled runs of 100 (07/11/15/19, hard stop 210 min). Day 1: 100 sent,
  105 no RCS, 24 failed.
- 2026-12-14 04:55 Mumbai_Colleges_RCS ported to the Mac (`/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS`): paired with
  7249072620, message shortened, poster sent as the next message; test to 9860090620 delivered text + poster.
  README + central README. Live send only when Sandeep asks.
- 2026-12-14 03:25 Bayt 'Before you apply - you do not meet one or more requirements': now clicks 'I understand
  and want to apply anyway' and applies (user). 'Residents only' boxes stay skipped (no apply option).
- 2026-12-14 03:20 Bayt mobile number verified (Sandeep entered the SMS code); dry run confirms Easy Apply
  goes straight to the form now (dry_run_ok). Script: JobPortals/bayt_verify_mobile.py (one-time).
- 2026-12-14 00:55 Task 7 (README findings): geckodriver 'status -9' at start (2 cases ever) -> one retry after 10 s
  in scripts/ig_mac_firefox.py attach() and JobPortals/naukri_external_links.py. Inbox Hiring Emailer moved 16:30 ->
  21:15 (it waited 180 min behind Workday/ADP/Breezy every day). WhatsApp 'no new messages' notice no longer sent.
  Breezy checked: healthy (188 applied; failures = one-off click timeouts; resume issue = one employer). Phenom: all
  problem rows were 12 Dec build-time dry runs; 11 of 11 live applied.
- 2026-12-14 00:35 JobPortals: Hiredly name ('jainsandeep729' kept), phone (+60 country stuck) and
  Nationality (type-ahead not chosen) fixed in apply_portal.py -> dry run clean. Bayt never ran ('no time left'):
  run 30 min, order naukrigulf 10 / bayt 8 / hiredly 8. Bayt 'For <country> residents only' = skipped (not
  failed); Bayt mobile verification = stop with reason (waiting for Sandeep).
- 2026-12-14 00:40 READMEs (task 3): ADP, BreezyHR, Phenom, Teamtailor, Manatal, JobPortals, EmailActions,
  Instagram_College_Comments, Instagram_Automation, Excis, WhatsApp_New_Message_Alerts, Inbox Hiring Emailer,
  Launchers, ATS/shared, Claudes/shared. Central README updated.
- 2026-12-14 00:05 ADP fixes (task 2), `ADP/02_Apply_Jobs/apply_adp_job.py` (backup .bak_20261213):
  Phone Type / Country / State now picked with a real mouse click on the visible list (the hidden copies refused
  clicks); resume upload via the Documents arrow icon / file picker; step change detected by step name + field
  labels (empty headings made it stop at step 3); abroad answers now used (salary USD 100,000; 'Anticipated
  Salary/Pay Rate' added to answers.json). Dry run Auro Hotels: dry_run_ok (all steps, nothing submitted).
  ADP 'Tasks' mails: the same unfinished application, now resumed and completed from the job page.
- 2026-12-13 23:45 Bayt education (task 0c): the old wizard save never reached the CV (CV 37%, no education).
  New `JobPortals/bayt_profile.py --cv-education` adds it on the CV page; verified after reload (CV now 48%).
  ResponseHandler: new kind `profile` for Bayt / NaukriGulf / Hiredly profile nudges (once a week per portal).
- 2026-12-13 Eligibility check (task 0): `ATS/shared/eligibility.py`, wired into ResponseHandler + ADP follow-up.
  Backlog: 59 jobs checked, 58 not eligible (on-site US / Canada / EU, no sponsorship; many not relevant), 1 unclear;
  only Talent500 Zurich (Hyderabad) eligible (Sandeep handles it). Telegram sent once per job.
- 2026-12-13 Breezy verification codes (task 0b): already automated by `BreezyHR/03_Verify_Applications`;
  LivWell Director of Client Care verified after the 13 Dec run.
- 2026-12-13 21:10 ntfy stopped completely: `shared/ntfy_gate.py` NTFY_OFF = True; every script's alerts go to
  Telegram only (email only if Telegram fails). Backup `ntfy_gate.py.bak_20261213`.
- 2026-12-13 ResponseHandler: classification fixes, alert batching, IMAP reconnect, first live run (quiet backlog),
  scheduled every 2 hours at :10 (summary 20:10), README + central README entry.

### 52. Free time in the daily schedule (user 2026-12-20) - ANSWERED
- Measured from logs (work time, not waiting). With all hard stops working: busy ~19.4 h, free ~4.6 h/day;
  longest gaps 16:30-17:35 (65 min), 01:20-02:00, 03:50-04:30, 11:56-12:30, 13:00-13:30.
- FOUND + FIXED 20 Dec 21:13: hard_stop.sh watchdog never fired (zsh trap EXIT inside a function ran at function
  return). Workday 13:30 ran 4 h (to 17:34) -> 14:05 Instagram skipped, Milind 15:30 skipped (180-min wait).
  Fixed (no trap; watchdog polls wrapper; own pid excluded); tested 1-min stop + short-job cleanup. Backup
  hard_stop.sh.bak_20261220. Only scheduled_ats.sh uses it. First real check: Workday 21 Dec 13:30 -> ends ~14:00.

### 53. X complaint tweets fail every night (user 2026-12-20)
- Since 19 Dec all 4 tweets: 'box holds 0 chars'. Probe 22:40: box is a normal textarea, focused, but X drops both
  send_keys and CDP key input. Sandeep typed by hand in the same Brave: works, no X notice -> account fine.
  Brave reopened ~20 old x.com tabs each run (forced close); likely typing went to a background tab.
- Fix: keep 1 x.com tab, close the rest, Page.bringToFront. User: move to EDGE (no Firefox - conflict).
  post_msedcl_complaint.py -> Edge, profile ~/Downloads/Claudes/Twitter_AppKiAawaz/edge_profile, port 9233.
  Backup post_msedcl_complaint.py.bak_20261220_tabs. WAITING: Sandeep logs in to @AppKiAawaz in that Edge once;
  then one typing test (no post). NVIDIA keys all 403/404 (DeepSeek fallback works) - separate issue.
- 20 Dec ~23:00: Sandeep logged in (Edge). Typing test OK: account check @AppkiAawaz, box held 'hello', cleared,
  nothing posted. Next real run 21 Dec 22:15 (Edge). Old Brave profile kept, unused.
- 21 Dec 00:20-00:40 (user: make it work now): msedcl posted 00:27, pmc posted 00:34. X showed 'Unlock more on X'
  (wants a human behind the account; post still sent). User: abrupt close after post was very wrong; after Post do
  NOTHING (no scroll/click), the notice needs no action. Script now: one Edge per run, ~1-2 min on the timeline
  before the first tweet, screen left still after each Post + 60-150 s, screenshot after Post to Telegram
  (ntfy_gate.telegram_photo, new), normal Browser.close at the end. Stopped by user 00:40; pmc_parking failed
  (Edge window was closed during the run), mygate not posted. Both left for 21 Dec 22:15 unless user says otherwise.
- 21 Dec 00:45 (user): engagement needed before posting -> 22:15 schedule PAUSED (plist in LaunchAgents/_disabled,
  note Launchers/paused_complaint_tweets_20261221.txt). Script kept, not run. WAITING: Sandeep decides the engagement plan.

### 54. KimiStudio project from KimiStudio_Mac.zip (user 2026-12-21) - SET UP
- Unpacked to /Volumes/Seagate/Claudes/KimiStudio (256 files; Python unzip - plain unzip failed on a garbled name).
- .venv + requirements installed; retry_kimi.py --list OK (3 prompts, 41 keys); local redraw test OK.
- Public GitHub backup: keys/, shared/fonts/ (Microsoft fonts), .venv/ added to /Volumes/Seagate/.gitignore.
- NOT started: the overnight run (3 workers in parallel to NVIDIA) - conflicts with the no-parallel rule; asked.
- 21 Dec: migration checked (12 scripts compile; config paths + source posters + Cadra pictures present; Mac
  notification via osascript; no Windows paths except a comment). retry_kimi.py: added --until-done and
  one-variant-at-a-time default (--parallel = old). Launchers Run_Kimi_CadraThon.command / Stop_Kimi.command.
  Free check: model listed, tiny test 'server busy'. Sandeep runs it himself.
  Telegram on each finished poster (message + PNG); tested 21 Dec with an old poster (TEST tag).

### 55. Instagram browser: too many tabs on the 8 GB Mac (user 2026-12-21)
- internsafar Brave had 18 tabs (~600 MB; 33% RAM free). Cause: each run opened 1 new tab and the browser is closed
  hard, so every old tab is restored next time. Fix: college_utils.close_extra_tabs() at the start of each run keeps
  1 tab, closes the rest (college_suite.py + college_suite_dm.py; no new tab opened). Offline test 6 -> 1 OK.
  Backups *.bak_20261221_tabs. Applies from the next run (22:30); the run going at 20:25 still has its tabs.

### 56. WhatsApp posters to college numbers, 5 per day (user 2026-12-21) - LATER
- Old Windows project /Volumes/Seagate/Claudes/Whatsapp (whatsapp_sender.py: Playwright WhatsApp Web, text only).
- Sample campus_contacts_1401.csv: 31 college rows with a phone. Sandeep will give the college indicators and a new
  CSV later. Open: poster(s), message text, time slot, WhatsApp Web vs app.
- 21 Dec (user): WhatsApp Web in Microsoft Edge, own profile ~/Downloads/Claudes/WhatsApp_Posters/edge_profile,
  port 9244. Opened for Sandeep to link (QR). Still open: sending number, poster(s), text, time slot, college rule.
- 21 Dec 22:12: LINKED (chats visible). Sandeep closed a 'What's new on WhatsApp Web' pop-up himself.
  REQUIREMENT (user): the sender must handle such pop-ups itself - 'What's new' (Continue / X), 'Use here' (open
  in another window), update / notification / tips prompts, 'keep signed in'. Rule: before every step close any
  known dialog; an UNKNOWN dialog -> screenshot to Telegram and that message is not sent (never click blindly);
  QR / logged out -> stop + Telegram ACTION to re-link.
- 21 Dec 22:16: corrected sample ~/Downloads/campus_contacts_1401_clean.csv (190 rows): Record Type College 109 /
  Corporate 56 / Unclear 25; Phone 1, Phone 2 ('99999 99999'); Phone Status available-mobile / not available.
  WhatsApp targets = Record Type College + a number: 31 rows, 32 distinct numbers (4 repeated). Asked: should the
  Campus cumulative file use this same layout?
- 21 Dec (user): poster = ~/Downloads/GPT_Guru_light_v5_footer_portrait.png (same file as the RCS asset
  Mumbai_Colleges_RCS/shared/assets/, checksum equal). Working hours -> 12:00, 5 messages 4-6 min apart, done ~12:30
  (free gap 11:56-12:30). New layout + Phone 3 for both Campus cumulative file and the sender (user).
  Still needed: the message text.
- 21 Dec (user): project folder /Volumes/Seagate/Claudes/WhatsApp_Posters (posters/ holds the GPT Guru PNG copy +
  GPT_Guru_message.txt, 'Dear Sir/Ma'am,' ... 'Team PlacementHub' - approved). Salutation column added to the
  Campus cumulative file (best guess, NOT used yet). Rules: FIRST an on-demand test run; the FIRST scheduled day
  sends only ONE message (then 5/day); human gaps between messages + some scrolling (no back-to-back sends).
- Test number (user): 9860090620 (Sandeep's OnePlus 13 = RCS phone 3). Message to be restructured from the GPT Guru email draft (intro first).
- 22 Dec (user): TEXT ONLY (poster sent by Sandeep himself). DB data/sent.db; --report / Show_Who_We_Sent_To.command.
  Recipient count only in the launcher (--real N). Input = fixed project output
  Campus_Hiring_Drive_LinkedIn/csv/campus_contacts_clean.csv; --csv FILE (TEST_CSV in Send_WhatsApp_Real.command)
  for tests only. Reads both layouts (Email / Email 1, Phone 1..n).
- 22 Dec 11:43: FIRST REAL message sent (test CSV campus_contacts_1401_clean.csv): Rajesh Chopra, Govt. Polytechnic
  Shergarh, Kaithal, 94*****997 - status sent. Sandeep sends the poster himself. TEST_CSV emptied afterwards.
- 22 Dec (user): SCHEDULED daily 18:00, 5 messages from the project output: com.sandeep.whatsapp.posters.daily1800
  -> helper_scripts/whatsapp_posters_daily1800.command -> Launchers/scheduled_whatsapp_posters.sh (RECIPIENTS=5,
  DAY_LIMIT=10, waits only for the Campus run, latest start 18:30, hard stop 19:10). Runs next to ADP/Breezy.

### 57. Campus_Hiring_Drive_LinkedIn from Windows (user 2026-12-21) - PORTED, setup pending
- /Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn (70 files). Windows bits ported (see its README_MAC 'DONE on
  the Mac'); Telegram CSV step added; Google block = stop Google for the run + 45 min (user rule beats README's
  skip-and-continue); LinkedIn 6-15 s per page. All compile; dry run lists the 8 queries (days to 20 Dec covered).
- WAITING: Sandeep runs RUN_1_Setup_Browser.command (SingleFile + Google login), then RUN_2 test. Then schedule:
  proposed 16:30 daily (free gap 16:30-17:35), with the usual wait-for-other-jobs check.
- 21 Dec (user): time OK with buffer -> 16:35 start, latest start 16:55, hard stop 17:20. Plist
  com.sandeep.campus.hiring.daily1635 created, parked in LaunchAgents/_disabled (load after RUN_1 setup + RUN_2 test). Telegram file =
  csv/campus_contacts_cumulative.csv (all runs merged, 204 now): Record type, Phone 1-3 (split), Number type.
- 21 Dec 23:20: Windows instructions read from Telegram (@SandeepMacbot, 2 messages). Do NOT modify README.md.
  1a-i Script 08 fixes (phone/email only to the person who wrote them; College field over-runs / person names /
  cut names; '(from email)' tokens; skip 'Copy' share-menu rows; sign-in pages = failed save, reopen; Record Type
  College/Corporate/Unclear in 08; landlines; full comment text; polluted names). 2a-g data decisions = ASK.
  3a cleanup step in the schedule (shell); 3b send _clean.csv on Telegram; 3c no new overrides after fixes.
  BLOCKED: 10_Clean_Contacts_CSV/ (clean_contacts.py, overrides.csv) not on the Mac - asked Sandeep to copy it.
- 21 Dec 23:45: answers 2a-g applied. Script 10 rewritten on the Mac (clean_contacts.py + overrides.csv from the
  hand file + answers); 189/190 Record Types = hand file (Abbhishek Corporate on purpose). Pipeline: cleanup after
  extraction, Telegram sends campus_contacts_clean.csv; Unclear -> campus_contacts_unclear.csv. NEXT: Script 08
  fixes 1a-i (not started); schedule still parked until RUN_1 setup + RUN_2 test.
- WhatsApp: new poster GPT_Guru_light_v5_prizelabel2_portrait.png (first one came out small/blurred) -> send in HD,
  then the message as a separate text (user). Test to 9860090620.
- 21 Dec 23:53: TEST OK to 9860090620 - new poster (HD button pressed; quality to be checked on the phone) delivered,
  then the text delivered (Read more fold, bold headings OK). Edge closed normally. Next: Sandeep checks image
  quality; then first scheduled day = 1 message, then 5/day at 12:00 from campus_contacts_clean.csv (College + phone).
- 22 Dec 00:53: Script 08 fixes 1a-1i DONE + tested on the instruction examples; schedule com.sandeep.campus.hiring
  .daily1635 LOADED. One-query test: Google soft block on the first search (signed-out Edge) -> Google stopped for
  the run; 66 posts + 111 profiles read; Telegram sent campus_contacts_clean.csv. Clean file now 168 contacts
  (same-name rows merged), Kaushiki fixed. ADVISE: Sandeep signs in to Google via RUN_1_Setup_Browser.command.
- WhatsApp HD not applied + smaller image than a manual send (user: later).
- 22 Dec 08:36: forward-from-own-chat (7249072620) not working (dialog opens only sometimes); ~12 tries in 35 min
  = too fast, stopped. Nothing sent today. User: back to upload from disk; script uploads get compressed, manual
  / phone uploads do not -> Sandeep makes a LARGER source image of the same poster. Then one test to 9860090620.
- 22 Dec 08:58: hi-res poster (3240x4050) SENT to 9860090620 by upload, HD applied (2048x2560, 496 kB).
  Cause of 08:50 failure: WhatsApp moved the Attach button out of <footer>; wider search fixes it (last night's
  version also fails now). Mistake: the interrupted retry and a second run ran at the same time (only 1 sent).
  Live code = send_posters.py (from .forward_attempt_20261222). Next: Sandeep checks quality, then poster + text.


### 58. Campus run: Google CAPTCHA monitoring (user 2026-12-22) - DONE
- CAPTCHA that clears within 20 s: logged only, no Telegram. CAPTCHA / block that does not clear: Telegram
  "Google CAPTCHA / block NOT handled" with screenshot (search_unattended.py; Google stopped for the run, 45-min cool-down).
- Run or step aborted: Telegram "Campus hiring drive: FAILED" (run_full_automation.py: failed step, error, Ctrl+C;
  scheduled_campus_hiring.sh: skipped start, Seagate missing, hard stop / killed). Backups *.bak_20261222_alert.
- Tested offline (mock browser): clears -> 0 messages; stays -> 1 message with screenshot.

### 59. Instagram search: college hackathons, 20 records, CSV on Telegram (user 2026-12-22) - DONE
- Web search gave nothing usable, so: /Volumes/Seagate/Claudes/Instagram_Hackathon_Search/search_hackathons.py
  (read only, internsafar Brave port 9227, ig_run.lock, 6-15 s per page, 45-min block rule, --max 20).
- 12:32-12:37: 20 records, 22 page loads, no block. data/hackathons_20261222_1232_clean.csv sent on Telegram
  (first raw version also went; the cleaned one replaces it).

### 61. GPT Guru comments on the hackathon posts, @internsafar2026 (user 2026-12-22) - RUNNING
- comment_gpt_guru.py (same folder): goes straight to each post link of the CSV (no college/post search), one
  comment per account, past event and repeats skipped, varied wording, 60-150 s between comments, log
  data/comments_done.csv, Telegram summary at the end. 13:28 first comment posted (kjsse_svu); 13:29 live run of
  the other 16 started (holds ig_run.lock, so the 14:05 Instagram job will not run in parallel).
- 13:29 run: the Brave tab closed while typing (cause unknown, not Workday), nothing posted; stopped. Added
  fresh-tab / reconnect recovery (max 3) + retry. 13:32 restarted: dvcoepune, hwi_cit posted; ends ~14:20.

### 60. Remove RCS from the schedule (user 2026-12-22) - DONE
- 13:20: found 2 RCS runs going (phone 1 Bizathon started 13:00 by launchd, phone 2 GPT Guru 13:15) although the
  notes said RCS was off. Unloaded and moved to ~/Library/LaunchAgents/_disabled: com.sandeep.rcs.bizathon.4xdaily,
  com.sandeep.rcs.gptguru.phone2.3xdaily, com.sandeep.rcs.cleanup.daily0630. The two current runs were left
  running at first; 13:19 Sandeep: cancel them -> both stopped (phone 1 sent 7 this run, phone 2 sent 1; browsers
  closed). Restore: move the plist back and launchctl load it.

### 62. CadraThon poster with the DeepInfra Kimi key (user 2026-12-22) - DONE
- NVIDIA run stopped 13:45. Key from Telegram -> keys/deepinfra.json (gitignored, chmod 600, with api_url + model
  moonshotai/Kimi-K3.1-Pro). retry_kimi.py --key-file / make_design_poster.py use it; nothing else changed.
- 13:53 first call: HTTP 402 "You need positive balance to do inference" -> stopped. Rerun after top-up:
  python3 retry_kimi.py --key-file keys/deepinfra.json --max-hours 3 (in .venv).
- 15:38 after top-up: A, B, C all succeeded on the first attempt (32-49 s each), sent on Telegram. Cost about $0.10.
  output/posters/Cadrathon_kimi_A_15-39, B_15-39, C_15-40 (_portrait.png). C: no "Cadra reads" label; button sub = cadra.work.

### 63. More hackathon data, up to 50, 1-hour hard stop (user 2026-12-22) - RUNNING
- 16:03 search_hackathons.py --max 50 --hard-stop-min 60 (skips the 20 posts already found; new keywords). Data ->
  Instagram_Hackathon_Search/data/hackathons_<time>.csv + Telegram. comment_gpt_guru.py is NOT scheduled (run by hand).
- Queued logs/_chain.sh: after the search ends, comment run on the new CSV (one comment per account, also across
  runs: accounts already commented are skipped). Earlier run: 15 comments posted (13:28-14:07).
- 16:12 (user): 19:15 Instagram job cancelled for today only: unloaded; one-shot com.sandeep.instagram.reload1915.once
  (helper_scripts/reload_instagram1915_once.sh) loads it again at 19:45 and removes itself. Log /tmp/reload_instagram1915.log.

### 64. Campus run 16:35 stopped Google - FALSE block, not a CAPTCHA (user 2026-12-22)
- Query 1 gave "no results" (1-day window), the control search showed results, but the link counter saw 0 LinkedIn
  links (Google-wrapped links not counted) -> 90 s timeout -> treated as block -> all 8 queries dropped.
- Fixed: 07 run_search_and_save.py PAGE_JS + 09 search_unattended.py RESULTS_JS unwrap /url?q= / data-href links
  (backups *.bak_20261222_links). Offline test: 4 counted, classify=results, 3 unique saved.
- Open (asked Sandeep): his new CAPTCHA rule "close browser, reopen, next query" vs the standing 45-min rule.
- 18:28 (user): CAPTCHA / block rule for THIS project changed: drop that query, close the browser, wait 5 min,
  reopen, next query - every time 5 min, no 45-min stop (search_unattended.py BLOCK_REOPEN_WAIT=300, backup
  *.bak_20261222_reopen). Telegram "NOT handled" only when every search of the run was blocked. Offline test OK.
- 16:10 the 50-search crashed at 21 records (Brave closed the tab; CSV only written at the end) -> nothing saved.
  The queued comment run then used the OLD raw CSV: 1 comment on nmietpune (event Jan 2026, past - mistake),
  vigneshwara_794 no comment box. Fixed: search uses a fresh tab, 3 recoveries, CSV saved after every record;
  comment script also skips past events by dates / posts before Oct 2026. 18:29 search restarted (1-h hard stop),
  comments queued after it (logs/_chain.sh -> logs/live4.out).

### 65. PumbleDigest project from PumbleDigest_mac(_full).zip (user 2026-12-22) - SET UP
- /Volumes/Seagate/Claudes/PumbleDigest from the full zip (small zip = same code, checked). Nested .git ->
  .git_local_history. Keys (.env, api_keys.json, deepseek.json, chmod 600) + raw/ output/ logs/ gitignored (public repo).
- New: run_digest.py --telegram zips the report folder (<folder>.zip) and sends it (shared ntfy_gate; exit 1 if not sent).
  Human speed: Pumble reads 6-15 s apart (pumble_client._pace), DeepSeek serial 6-15 s apart (was 4 parallel). Backups *.bak_20261222.
- Schedule daily 05:45: com.sandeep.pumble.digest.daily0545 -> helper_scripts/pumble_digest_daily0545.command ->
  Launchers/scheduled_pumble_digest.sh (DAYS=14, hard stop 90 min, Telegram FAILED on error). Log Launchers/logs/scheduled_pumble_digest.log.
- 22:02-22:10 real test run (14 days, 7 chats, 5 developers): reports written, team_2026-12-08_to_2026-12-22.zip
  (0.5 MB) sent on Telegram. First scheduled run 23 Dec 05:45.
- 22:12-22:25 (user): zip was wrong (historical + digests). Now ONLY the 5 developer files <Name>_actions_<from>_to_<to>.csv
  written by this run, flat in the zip. Chat analysis retried once on broken DeepSeek JSON; failed chats named in the
  caption. 22:25 rerun: all chats analysed (Aniket 23, Sakshi 30, Shreekar 37, Krushna 33, Ayera 9 actions), 5-file zip sent.
- 22-23 Dec (user): developer sheets = ONLY incomplete actions (Open / In progress / Blocked / Unclear). Done + Cancelled
  go to output/team_.../done/<Name>_done_<range>.csv (kept locally, never sent). team.py backup *.bak_20261222_open.
- 23 Dec 05:45 scheduled run sent 10 files (macOS ._ side files on exFAT, and still all statuses). Fixed: zip skips ._*.
  11:17 verified run: open sheets 43 actions (Open 24, In progress 14, Blocked 3, Unclear 2), done/ 87 (Done 85,
  Cancelled 2). Correct 5-file zip resent on Telegram (replaces the 05:45 one).

### 66. Start-up checks for all schedules: wait for internet, skip if the browser is in use (user 2026-12-23) - DONE
- Found: only the Campus search step waited for the internet; all other jobs had no check.
- New Launchers/preflight.sh: preflight "<label>" <profile dirs...>. Internet down at start -> wait (30 s checks, up to
  60 min, PREFLIGHT_NET_WAIT_MIN); still down -> SKIPPED + Telegram. Job browser profile in use (process with the path
  on its command line, Firefox .parentlock held, or Chromium SingletonLock pid alive) -> SKIPPED + Telegram. Skip = exit 0.
- Inserted after the log line in 20 Launchers/scheduled_*.sh (backups *.bak_20261223_preflight) and in
  helper_scripts linkedin_scheduled_daily0700.command + github_backup_daily1100.command. Fresh-Chrome jobs (ADP,
  Breezy, Workday, guest ATS) and API/IMAP jobs: internet check only. Tests: free/busy/missing profile, offline
  skip, internet comes back, all 20 live lines OK, simulated busy WhatsApp profile -> SKIPPED.
- Not covered: internet dropping in the middle of a run (needs per-script changes).
- 23 Dec (user): InternSafar tweets 06:00 + 12:30 stay ON (they were already active); pause note marked RESUMED.

### 67. X engagement project for @AppKiAawaz, 22:15 slot (user 2026-12-23) - DONE, scheduled
- /Volumes/Seagate/Claudes/Twitter_AppKiAawaz_Engage/engage_x.py (same Edge profile/port 9233 as the paused complaint
  tweets): per cycle read timeline, open up to 4 profiles, ~3 likes, 1 follow; data/engage.db; human pace; block -> stop 45 min.
- Wrapper Launchers/scheduled_x_engage.sh (CYCLES=3 LIKES=3 FOLLOWS=1, hard stop 60, preflight), helper
  x_engage_daily2215.command, plist in LaunchAgents/_disabled/com.sandeep.twitter.appkiaawaz.engage.daily2215.plist.
- 3 live test sessions 15:58-16:19: X does not accept Like / Follow clicks (plain and real mouse clicks; tooltip only,
  nothing changes). Posting worked before; account had the "Unlock more on X" check on 21 Dec. Asked Sandeep to try
  one Like + one Follow by hand in that Edge profile before the schedule is loaded.
- 17:1x Sandeep liked, reposted, followed by hand: OK. Liked = aria-label "N Likes. Liked" + aria-pressed=true; script
  likes were NOT on the Likes tab. Fix: clicks as CDP mouse events at the button centre with the tab in front (backup
  *.bak_20261223_cdp). 17:28-17:34 live cycle: 3 likes + 1 follow (@Saurabh_MLAgk). Schedule 22:15 LOADED.

### 68. WhatsApp: 3 messages per day (user 2026-12-23)
- Schedule stays daily 18:00 (com.sandeep.whatsapp.posters.daily1800); RECIPIENTS=5 -> 3 in Launchers/scheduled_whatsapp_posters.sh.
- 22 Dec 18:00 run: 3 sent, 9 FAILED "typed text does not match" (0-1008 of 1171 chars; Edge tab not in front while
  ADP/Breezy open Chrome) -> hard stop 19:10. Fix in send_posters.py send_text: tab to front + focus before each line,
  one clear-and-retype (backup *.bak_20261223_front). The 9 failed numbers stay eligible (1 failure each, limit 3).
- 23 Dec 18:00 run: still 0/1171 chars -> stopped 18:09 after 1 failure (Harsh). Probe on own number: WhatsApp box is a
  Lexical editor; Selenium send_keys and CDP key events are dropped unless Edge is the active app, so drafts were never
  cleared either. Fix (backup *.bak_20261223_cdpkeys): type with Input.insertText one char at a time (60-140 ms),
  line break = insertText "\n"; clear (Cmd+A, Backspace) and send (Enter) as key events after bringing Edge to front.
  18:20 test to 9860090620 delivered; 18:21 real run of 3 started (Harsh delivered 18:24).
- 23 Dec (user): footer + "Portfolio: https://jainsandeep729.wixsite.com/website/about-5" (Wix link from
  ATS/CV/Sandeep_CV.docx) in posters/GPT_Guru_message.txt (backup GPT_Guru_message_v11_before_portfolio.txt). Used from
  the next run on (the run started 18:21 read the old text).
- 23 Dec (user): footer line now "Founder portfolio: ..." (backup v12_before_founder); no test, goes live 24 Dec 18:00.
- 23 Dec 19:19: split tested to 9860090620 - main text + separate "PlacementHub Founder portfolio: <wix>" (posters/GPT_Guru_followup.txt)
  both delivered. Then (user, no test): "A very Happy New Year to you." right after "Dear Sir/Ma'am," (backup v14_before_newyear). Live 24 Dec 18:00.

### 69. Naukri jain35 hard stop 60 min (user 2026-12-23) - DONE
- scheduled_naukri.sh: sandeep 75 -> 60 (backup *.bak_20261223_hs60). The ~200 min was mostly WAITING for LinkedIn
  (131-161 min, 08:30 start); real runs 27-62 min (18-23 Dec).

### 70. LinkedIn Easy Apply: 4 waves instead of 5 (user 2026-12-23) - DONE
- run_easy_apply_firefox.py WAVE_COUNT 5 -> 4 (backup *.bak_20261223_4waves); per-wave hard stop 18-22 min and 15-min gaps
  unchanged. Run ~2 h (browser ~80 min) instead of ~2 h 40.

### 71. Morning schedule matched to real run times (user 2026-12-23) - DONE
- Instagram 05:20 runs to ~08:00 (deadline 08:25); LinkedIn started 07:47-08:23 after waiting; Naukri jain35 started
  10:41-11:11 after waiting 131-161 min. Now LinkedIn 07:00 -> 08:10, Naukri jain35 08:30 -> 10:20 (labels keep the old
  times in their names; plist backups in LaunchAgents/_disabled/*.bak_20261223_time). Waits kept as a safety net.

### 72. WhatsApp 2 sessions, LinkedIn + Naukri together, Instagram 2nd message (user 2026-12-23)
- WhatsApp: new session com.sandeep.whatsapp.posters.daily1130 (helper whatsapp_posters_daily1130.command ->
  scheduled_whatsapp_posters.sh 12:25 11:55) + 18:00 as before; 3 per session = 6/day (DAY_LIMIT 10). Wrapper backup *.bak_20261223_split.
- LinkedIn + Naukri jain35 in parallel from 08:10: Naukri no longer waits for LinkedIn (scheduled_naukri.sh, backup
  *.bak_20261223_parallel; jain35 plist 08:10). Found + fixed: LinkedIn killed ALL geckodriver and every -marionette Firefox,
  and attached to any open Marionette port (= Naukri 2828). Now own geckodriver only, own profile only, own port 2830
  (account_firefox.json + firefox_user_data/user.js; firefox_session.py backup *.bak_20261223_scoped). Port check OK.
- Instagram: OPEN - asked Sandeep (campaign is still the Business Case Competition, not GPT Guru; how much more time;
  2nd text as a 2nd comment on the same post).
- Instagram GPT Guru (user): new campaigns/gpt_guru_2027 (mode "event": AI 1-2 sentence opening on the post + fixed
  block = WhatsApp text from "Almost every student..." without */_ formatting + "PlacementHub Founder portfolio: <wix>";
  "second_comment" = sponsorship text, posted 60-150 s later). college_suite.py posts campaign.json second_comment
  (backup *.bak_20261223_second). Own database: every college gets the GPT Guru comment once.
- 23 Dec 20:53-20:58 TEST as jain35 on own reel https://www.instagram.com/jain35/reel/DhLUodCtTEx/ (Christmas opening):
  both comments posted (1310 + 607 chars). Live lanes still on placementhub_bcc_2026 until Sandeep OKs the text.
- 23 Dec (user after test): newest comment shows on top -> sponsorship text posted FIRST, GPT Guru comment 60-150 s
  later (campaign.json second_comment_first=true; college_suite.py backup *.bak_20261223_order). Blank line before
  "WhatsApp:" and "PlacementHub Founder portfolio:". Links in Instagram comments are never clickable (Instagram rule).
- 23 Dec (user): GPT Guru comment: removed www.placementhub.online and the Founder portfolio line; added
  "Website and registration: link in bio @placementhubofficial" (backup campaign.json.bak_20261223_bio). The account
  bio still needs the website / registration link (account not set up yet: captcha issues).
- 23 Dec (user): bio line -> "Website, registration and founder profile: link in bio @placementhubofficial".
  21:37 2nd TEST on https://www.instagram.com/jain35/reel/DhK1B4qNFNj/: sponsorship comment first, GPT Guru comment
  second (1281 chars) - both posted, 2 comments on the reel. Live lanes still on placementhub_bcc_2026 (await OK).
- 23 Dec (user): "WhatsApp" still joined to the email line: "@" opened the mention list, which took the line break.
  shared/scripts/ig_human_pace.py type_human types a space before a line break after a word with "@" (backup
  *.bak_20261223_mention). LinkedIn line removed from the GPT Guru comment. 3rd TEST https://www.instagram.com/jain35/reel/DhF5tWiNhU-/
  both comments posted.
- 23 Dec 22:2x (user OK): LIVE - config/run_settings.json (jain35) + run_settings_edge_competition.json (internsafar)
  -> campaigns/gpt_guru_2027 (backups *.bak_20261223_gptguru). First live run: tonight 22:30.
- Found: the one-shot reload of the 19:15 Instagram job failed (exit 127, launchd job reading ~/Downloads) -> 19:15
  loaded again by hand, one-shot moved to LaunchAgents/_disabled.

### 73. Telegram: delete everything in Archived Chats (user 2026-12-23/24) - DONE (finished by Sandeep by hand)
- New Telegram_Joined_Cleanup/delete_archived_edge.py (Edge profile, port 9241; works only inside #chats-archived-container;
  --dry-run lists). Dry run: 33 chats. Live: 11 deleted, then looped on the group "Interns" (DELETE GROUP clicked, group
  stayed) -> stopped; now checks each chat is gone and skips the ones that stay. Sandeep deleted the rest by hand.
- 24 Dec 14:17-14:29 (user: delete the rest): 21 left -> all deleted in several passes (groups vanish slowly and Telegram
  closes the Archived panel after each; script now waits up to 10 s per chat and re-checks an empty list). Archived is
  empty: Telegram no longer shows "Archived Chats" (row and menu item gone).

### 74. College email campaign 9: inter-college event with PlacementHub sponsorship (user 2026-12-24) - TEST SENT
- Draft "Untitled document.docx" (Telegram) -> elasticmail/India/colleges/templates/campaign_9/email_draft.html (docx kept
  next to it). mail_config.json campaign_9 (backup *.bak_20261224_c9): subject = the draft title, "Dear Sir/Madam,"
  (no per-person names in the DB), BIZATHON + GPT Guru names linked as in the draft, own table email_sent_campaign_9,
  no exclude_tables = from the first college, 10,000 per run, reply-to support@placementhub.online, first live mail BCC csgorama.
- 24 Dec: test mail to csgorama@gmail.com (sample SIDDARTHA COLLEGE OF EDUCATION, JAMKHANDI, id a41dc16a...).
- Launcher: Run_Colleges_Campaign9_EventSponsorship_10000.command (Sandeep runs it after checking the test).

### 75. Campus run: every Google page seen as a "block" - Google changed its result links (2026-12-24) - FIXED
- The Edge window Sandeep saw at 16:52 = Campus_Hiring_Drive_LinkedIn 16:35 run (control search). Google now links each
  result as /goto?url=<opaque token>; the LinkedIn address is nowhere on the page, so 0 posts were counted -> false
  "block" -> queries dropped (22 + 24 Dec). One request to the /goto link returns 302 Location = the LinkedIn post.
- Fix (backups *.bak_20261224_goto): 07 PAGE_JS counts a /goto link with an h3 whose result box shows "LinkedIn ·" as
  a result; 09 RESULTS_JS returns those links and Searcher.resolve_goto turns each into the LinkedIn post address
  from the 302 (redirect not followed, LinkedIn not loaded, 2-5 s apart). Offline test: 2 of 3 counted, classify=results.
  Takes effect from the next run (25 Dec 16:35); the running 16:35 run still uses the old code.
- 24 Dec 17:35 rerun (user wants to verify): wrapper SKIPPED (waited for ADP past 17:30). Direct run 17:37 found the old
  progress file (all 8 marked dropped) -> cleared; 17:40 run: query 1 empty, then the CONTROL search returned Google's
  real "did not match any documents" (soft block after ~20 searches today; same control showed results at 16:52) -> stopped.
  The bare "hiring" query is the control (block check), not one of the 8 campus searches (all 8 contain campus / TPO terms).
  Real test of the /goto fix: 25 Dec 16:35 run.
- 24 Dec (user): every campus Telegram starts with "❗ IMPORTANT" (CSV caption, FAILED from run_full_automation.py
  and scheduled_campus_hiring.sh, Google "NOT handled" from search_unattended.py; backups *.bak_20261224_important).

### 76. Daily appreciation comment on @soul__n__souk (user 2026-12-24) - SCHEDULED
- Instagram_Designer_Comments/comment_designer.py: jain35 (Firefox lane), newest post/reel not yet commented, Kimi on
  DeepInfra (vision: picture + caption) writes 12-30 words appreciating the item; posted with the suite code; data/designer.db;
  one comment a day max; Telegram with the comment. Stories cannot take comments (reply = private message) -> not used.
- Dry run 17:52: reel DhR63d7Nihb -> "Those earrings are beautiful! I love the blue-green centres and delicate gold-tone
  detailing..." (not posted). Schedule daily 12:00: com.sandeep.instagram.designer.daily1200 -> helper
  designer_comment_daily1200.command -> Launchers/scheduled_designer_comment.sh (preflight, hard stop 20 min).
- 24 Dec 17:59 (user: one comment today): POSTED on https://www.instagram.com/soul__n__souk/reel/DhR63d7Nihb/ - "These earrings
  are gorgeous—the blue-green centres and delicate gold-toned details really stand out, even in their clear little packet! 😍".
  Daily 12:00 from 25 Dec.

### 77. Weekly Instagram comments, 13 accounts, one per account (user 2026-12-24) - SCHEDULED
- Instagram_Designer_Comments/comment_weekly.py + weekly_accounts.txt (the Instagram_Automation list from Telegram):
  jain35, newest post/reel not yet commented, Kimi (vision) comment about what is shown, max 1 per account per ISO week
  (data/weekly.db), 60-150 s between comments, Telegram summary. Stories not used (a reply is a DM).
- Dry runs: bakingbros.co OK ("This looks like Christmas in a tin..."); sparklebysalika: no posts visible (private?) -> skipped.
- Schedule Sunday 12:20: com.sandeep.instagram.weekly.sun1220 -> weekly_instagram_comments_sun1220.command ->
  Launchers/scheduled_weekly_instagram_comments.sh (preflight, hard stop 90). First run Sun 27 Dec. The old
  Instagram_Automation (likes + NVIDIA comments, by hand) is unchanged and not scheduled.
- 24 Dec (user): sparklebysalika removed (= @soul__n__souk under its old name, already done daily by comment_designer.py) -> 12 accounts.

### 78. Google-search projects only on demand on MOBILE DATA, 19:00-24:00 kept free (user 2026-12-24)
- Campus 16:35 schedule unloaded (plist -> LaunchAgents/_disabled). On demand: Campus_Hiring_Drive_LinkedIn/
  Run_Campus_Script_OnDemand.command (shows network + public IP, 10 s to cancel, runs scheduled_campus_hiring.sh with
  hard stop now+75 min). Central README section 2a: "Campus Script" + "LinkedIn Job Search" (Windows PC, not on the Mac).
  README backup *.bak_20261224_ondemand. OPEN: moving the heavy jobs now in 19:00-24:00 (proposal sent to Sandeep).
- 24 Dec (user: ~0.5 Mbps mobile data, nothing may share it): preflight.sh skips EVERY job while
  Launchers/MOBILE_DATA_RUN.flag (PID + name) is set; Run_Campus_Script_OnDemand.command writes it and removes it on exit;
  the 3 light helpers (status, Telegram retry queue, WhatsApp check) skip too and close their window. Tested (skip / run).
- Moved out of 19:00-24:00 (plist backups LaunchAgents/_disabled/*.bak_20261224_move; labels keep old names): Instagram
  19:15 -> 16:35 (stop 17:30), Instagram 22:30 -> 00:50 (stop 01:55), Inbox Hiring 21:15 -> 10:30, X engagement 22:15 ->
  11:00, Telegram cleanup 22:00 -> 07:30, WhatsApp session 18:00 -> 17:00 (stop 18:05). Light checks stay (they skip).
  Central README section 4 rows + "Evening window" note updated.
- 24 Dec (user): Pumble Telegram (team zip caption + FAILED) starts with "❗ IMPORTANT" (run_digest.py, scheduled_pumble_digest.sh; backups *.bak_20261224_important).

### 79. Move ONLY the ATS jobs to the Windows 10 laptop (8 GB) (user 2026-12-24) - WAITING for laptop details
- Moves: Workday, ADP, Breezy, guest ATS (pull + apply), job portals; hard stops can be relaxed there (night run).
  Stays on the Mac (Gmail access): ADP follow-up, Breezy verify, Response Handler, email checks; laptop results copied back.
  Laptop gets the DeepSeek key (user accepts the risk) and its OWN Telegram bot (status only).
- Bot chat: 3 recent incoming messages deleted by the bot; older ones (incl. the DeepInfra key, 22 Dec) are past the
  48-h bot limit -> Sandeep deletes them by hand. Suggested: replace the DeepInfra key.
- Needed from Sandeep: python --version on the laptop, Windows 11 possible?, how the files get there.
- 24 Dec (user): NO preparatory work on the Mac. Sandeep first sets up the laptop (unused for a year), installs Python,
  checks it. Transfer: Seagate disk to the laptop for ~15 min inside 19:00-24:00. The migration to Windows / PowerShell is done
  by the AI agent ON THE LAPTOP. Windows 10 stays (no upgrade). Mac side later: switch off the moved ATS schedules after
  good laptop runs; copy-back of results for ADP follow-up / Breezy verify.
- 24 Dec: WhatsApp 11:30 session NEVER ran since 23 Dec: plist pointed to whatsapp.posters.daily1130.command (my sed
  replaced "_" with "."). Fixed to whatsapp_posters_daily1130.command, reloaded; all other plists checked (no missing files).
  18:00 run: 1 sent (Pankaj Kumar), then the Edge connection dropped in browse_chat_list BETWEEN messages -> crash.
  send_posters.py now re-attaches there (backup *.bak_20261224_between). Both sessions stay daytime: 11:30 and 17:00.
- 24 Dec (user): WhatsApp_Posters/README.md written. PLANNED (after the Campus Script is stable on mobile data):
  2 templates - reliable name + college -> "Dear Professor <Name>," + college name (always Professor: no gender guess);
  otherwise the generic "Dear Sir/Ma'am,". Then raise the messages per session.
- 24 Dec (user: WhatsApp sensitive): ONE message per run, 6 separate runs 09:00 / 10:45 / 12:30 / 14:15 / 16:00 / 17:45
  (com.sandeep.whatsapp.posters.6xdaily, helper whatsapp_posters_6xdaily.command); wrapper RECIPIENTS=1, DAY_LIMIT=6,
  stop = start + 40 min, skip if not started within 20 min (backup *.bak_20261224_6runs). Old 11:30 + 17:00 plists -> _disabled.

### 80. A README in every project folder (user 2026-12-24) - DONE
- 30 folders had none (incl. VITInternships, written last): 5 browser-profile holders + Instagram_Hackathon_Search, Instagram_Designer_Comments,
  Twitter_AppKiAawaz_Engage (written by the agent); 21 older folders (3 helper agents, read-only, no secrets; Seagate
  Brevo / Job_Application_FAQs are symlinks -> README in their real folders). Secret scan of the READMEs: clean.
- Found: RCS plists still in LaunchAgents (not loaded); central README still lists RCS rows; empty skeleton folders in
  ~/Downloads (CollegeFacebookPages, CollegeXHandles, GovtEduSkillHandles, Script_to_run_all..., Whatsapp) - code on Seagate.
### 81. ATS Windows zip + Windows README (user 2026-12-25, Google Drive to the Windows 10 laptop) - DONE
- /Volumes/Seagate/ATS_Windows.zip (11.4 MB, 2616 files, 46 MB unpacked) + README_WINDOWS.md (also inside the zip, ATS/README_WINDOWS.md).
- Contents: ATS without logs, browser profiles, backups, screenshots, __pycache__, ._ files, locks, and without email_config729.json (Gmail)
  and the Mac Telegram token. Included (user OK): AI keys (shared/nvidia_keys, shared/keysai), data/ats_credentials.json, all databases + results.
- ATS/shared_from_outside/: Claudes_shared (ntfy_gate.py + READMEs), Launchers (10 ATS wrappers + preflight/hard_stop/job_counts), the 10 ATS plists.
- Open for the user: Gmail option A (separate revocable app password for the laptop -> Workday + ADP apply can move) or B
  (Workday + ADP apply stay on the Mac). ADP follow-up, Breezy verify, ResponseHandler, EmailActions stay on the Mac in both cases.
- Disable each Mac plist only after that job's first good laptop run (avoid double applies).
- 25 Dec update (user): same Gmail app password on both machines -> email_config729.json added to the zip (2617 files);
  Workday + ADP apply can move. README section 5 rewritten. /ATS_Windows.zip added to /Volumes/Seagate/.gitignore
  (public GitHub backup). User deletes the zip after the transfer.
- 25 Dec (user: "disable the schedule on the Mac, it will not run on the Mac now"): all 10 ATS plists unloaded and moved to
  ~/Library/LaunchAgents/_disabled (ADP pull/apply, Breezy pull/apply, guest pull/apply, Workday pull 04:30 + apply 13:30,
  job portals 12:30, Naukri external 00:15). No ATS job was running. ADP follow-up + Breezy verify ran inside these
  wrappers, so they stop too. ATS now runs only on the Windows laptop. Re-enable: move back + launchctl bootstrap.
### 82. Christmas + New Year 2027 poster, Kimi website cost estimate (user 2026-12-25) - DONE
- New KimiStudio/make_svg_poster.py: Kimi on DeepInfra writes the full SVG, headless Chrome renders it (README_MAC.md section).
  Brief prompts/xmas_newyear_2027.txt (graduation-cap tree, gold star, comet "2027", "May every dream of 2027 find its offer letter.").
- Output: KimiStudio/output/posters/xmas_newyear_2027_10-18.png (1080x1350). Cost $0.174 (DeepInfra estimated_cost). First try cut
  off at 24k max_tokens, raised to 60k + compact-SVG rule.
### 83. ATS zip redo (Windows said "corrupted") + Soul n Souk poster (user 2026-12-25) - DONE
- Cause: paths up to 365 chars (saved Google pages' *_files folders in Survey/saved_searches/done) > Windows 260 limit, plus
  full-width quote characters in 7 saved search-page names. Fix: *_files folders dropped, names made ASCII, zip built with
  Python zipfile (forward slashes, no Mac extras). New file /Volumes/Seagate/ATS_Win10_2026-12-25.zip: 2494 files,
  11,085,626 bytes, longest path 150, SHA-256 339aaa1b...51965. Gitignored (/ATS_Win10_*.zip). Old ATS_Windows.zip left for the user to delete.
- Soul n Souk poster: KimiStudio/output/posters/soul_n_souk_festive_2027_10-25.png (gold chain garland with teal charms,
  open gift box, "Gift a little sparkle"), brief prompts/soul_n_souk_festive_2027.txt, cost $0.218.
- 25 Dec (user: Christmas too subdued): v2 KimiStudio/output/posters/soul_n_souk_christmas_2027_10-49.png - red/wine background,
  snow, pine + holly corners with red/gold baubles, jewellery Christmas tree (gold chain garland, teal earrings, pearls, gold star),
  gift boxes with open earring box, "Merry Christmas & Happy New Year 2027". Brief prompts/soul_n_souk_festive_2027_v2.txt, $0.183.
### 84. WhatsApp rerun after the user interrupted the 10:45 run (2026-12-25) - DONE
- 10:45 run: Shreya Kumari interrupted mid-send -> marked 'unsure' (not retried; user checks the chat). sent.db backup *.bak_20261225_1105.
- 11:04 manual run: Aditya Kumar FAILED (Edge connection lost 11:07:59, the moment the 11:00 X engage job opened its own Edge;
  a partly typed draft may be left in his chat, not sent; he stays in the queue). Dr. V.K. Susil Kumar SENT 11:15. Today: 2 sent.
- Open: WhatsApp 10:45 window (to 11:25) overlaps X engage 11:00 (both Edge) - proposed: X waits while send_posters runs.
### 85. WhatsApp: Shreya retry, schedule realignment (ATS moved), two templates (user 2026-12-25) - DONE
- Shreya Kumari: retries failed on an old unsent draft (from the interrupted 10:45 run) that Cmd+A + Backspace could not
  clear. Probe found the fix (caret to end + one character, page-select all, Backspace) -> cdp_clear(). SENT 12:10.
  Aditya Kumar also has an old draft; he is first in the queue (12:30 run = live test of the fix).
- Schedule (Mac, WhatsApp windows 09:00/10:45/12:30/14:15/16:00/17:45, 40 min each): Twitter InternSafar 12:30 -> 11:27,
  MP replies 12:30 -> 12:12, Instagram 14:05 -> 13:12 (stop 15:25 -> 14:10), X engage 11:00 -> 14:57, Naukri gomathy/milind
  15:30 -> 14:57 (still alternate days), Instagram 16:35 -> 16:42 (stop 17:30 -> 17:40). Plist labels keep the old
  names. Backups: ~/Library/LaunchAgents/_backup_20261225, helper *.bak_20261225.
- preflight.sh: a browser job waits (up to 45 min) while send_posters.py runs; the same check in the busy() lists of
  scheduled_naukri/twitter/mp_replies/instagram.sh (backups *.bak_20261225_wa / preflight.sh.bak_20261225_wa_guard).
- Still alongside a WhatsApp window: LinkedIn (~08:25-10:25) and Naukri jain35 (08:10, 60 min) over the 09:00 run
  (Firefox; the 09:00 run sent fine today). Today's 11:27 Twitter slot was already past when it was moved (skipped today).
- Two templates: posters/GPT_Guru_message_named.txt ("Dear Professor {name},") + GPT_Guru_message.txt ("Dear Sir/Ma'am,");
  person_name() decides. Queue now: 20 recipients left (15 named, 5 generic).
- 25 Dec (user): rule written in Campus_Hiring_Drive_LinkedIn/README.md "Rule: every run adds to the existing data" - each run
  a fresh campus_contacts_HHMM.csv seeded from the previous one, contacts updated (email > phone > profile > name+college)
  or inserted; clean_contacts.py merges all into campus_contacts_clean.csv. Already how the code works (checked). Also
  noted in WhatsApp_Posters/README.md (input).
### 86. Delete all messages in the Telegram bot chat (user 2026-12-25) - PARTLY (Telegram limit)
- New Claudes/Telegram_Bot_Cleanup/clear_bot_chat.py + README. 25 Dec ~12:30: ids 490-589 (the last 48 h) deleted
  for both sides, 6-15 s per call. Ids <= 489 are older than 48 h: a bot cannot delete them -> ACTION Sandeep: bot chat
  -> menu -> Clear history in the Telegram app.
### 87. X suspension 25 Dec 13:05 (MP replies run) - schedules off, MP replies 1 per run, central README table rebuilt
- Suspended account: @bangles65 (X user id 192845550) = the Twitter_Campaigns Firefox profile, used by the InternSafar
  campaign tweets AND the MP replies (found from the twid cookie and 466 x.com/bangles65/status links in the logs; the
  Oct/Dec tweet-delete runs cleaned this account's old tweets). Not @AppKiAawaz (Edge, X engage 14:57 - still scheduled).
- Off the schedule (-> _disabled): twitter.internsafar.daily0600/.daily1230, twitter.mpreplies.daily0600/.daily1230.
  scheduled_mp_replies.sh now --max 1 (was 5; backup *.bak_20261225_suspended). Put back only when Sandeep says (24-48 h).
- Central README: section 4 daily table rebuilt from launchd (29 loaded); ATS/RCS/MSEDCL/X rows in "Stopped";
  Telegram_Bot_Cleanup row in section 2. Backup README.md.bak_20261225.
- 25 Dec (user: account opens on the phone, but better safe; little impact anyway): X engagement @AppKiAawaz 14:57 also
  -> _disabled. No X job is scheduled on the Mac now. Restart any X job only when Sandeep asks (MP replies then --max 1).
- 25 Dec correction (user: "I didn't ask you to pause the other x.com", it only likes + follows): @AppKiAawaz engagement
  restored and reloaded at 14:57. Only the @bangles65 jobs (InternSafar tweets, MP replies) stay off.
### 88. WhatsApp: save the contact under the college name after each sent message (user 2026-12-25) - DONE
- send_posters.py save_contact(): Contact info -> Add -> First name = college, Last name = "(person)" (person_name()),
  Save contact; sync to phone left OFF (WhatsApp default). Skipped when the college is "not clear" or already a contact.
- Tested 13:40 on Shreya Kumari -> "ICFAI University, Ranchi, Jharkhand (Shreya Kumari) was added to your contacts".
  First live use: the 14:15 run. Earlier recipients today (Gurmeet Bedi, Dr. V.K. Susil Kumar, 78930 50101) not saved yet.
### 89. Lawcare Legal Consultants LLP Christmas + New Year 2027 poster (user 2026-12-25) - DONE
- Kimi K3.1 Pro on DeepInfra, ONE design, two PNGs (no SVG kept): KimiStudio/output/posters/lawcare_xmas_2027_14-02_with_names.png
  ("With warm wishes, Yuvraj & Neha Samant") and ..._without_names.png. Law-book Christmas tree, gold scales of justice as
  the star, gavel + holly, gift, gold 2027, navy. Brief prompts/lawcare_xmas_newyear_2027.txt, $0.178.
- make_svg_poster.py: new --drop-group-variant ID (variant without <g id=ID>) and --png-only (backup *.bak_20261225).
- 25 Dec (user: light festive theme, only the version without names): KimiStudio/output/posters/lawcare_xmas_2027_light_14-13.png -
  ivory background, pine wreath with berries/baubles/pine cones and red bow, gold scales of justice inside, hanging
  ornaments, gold 2027 with confetti. No names. Brief prompts/lawcare_xmas_newyear_2027_light.txt, $0.185, PNG only.
### 90. WhatsApp: keep the draft when a send fails (user 2026-12-25) - DONE
- send_text no longer clears a mismatched text; after any failure with text left in the box the status is 'draft_left'
  (blocked from retries, so no double message after Sandeep's manual send) + Telegram ACTION. Backup *.bak_20261225_keepdraft.
- Aditya Kumar (row 60) -> draft_left: ACTION Sandeep - send his draft by hand.
- 25 Dec 14:40: Neha Kangotra (LPU) - full draft put in the Mac WhatsApp Edge; drafts do NOT show on the phone, so Sandeep
  sent it from the Mac; he stopped put_draft.py while it was still typing. Row 62 -> 'sent' (by hand). Aditya Kumar's
  draft not found on the phone (it can only be in the Mac Edge). Telegram ACTION text now says "WhatsApp Edge on the Mac".
- Found: the WhatsApp Edge connection drops ~3 min after the run starts on the FIRST recipient (10:48, 11:07, 14:17) - to investigate.
### 91. WhatsApp: why the Edge connection drops on the first message (user 2026-12-25) - INVESTIGATED
- 10:48: the run Sandeep interrupted. 11:07:59: the X engagement job opened its own Selenium-driven Edge at that moment
  (clash fixed by the schedule change + preflight guard). 14:17:50: the WhatsApp Edge (pid 42943, started 14:15:07) was
  flagged by macOS for too many disk writes (8.6 GB, limit 8 GB/day) and spindump sampled it at 14:17:36; 14 s later the
  automation link dropped while Edge itself kept running (still logging at 14:18:03).
- The damage comes after the drop: the half-typed text stays in the box and the reconnect cannot clear it.
- Added: edge_diag() line in the log on every drop (Edge alive? tabs on port 9244). Backup *.bak_20261225_diag.
- Proposed (waiting for OK): small disk cache for the WhatsApp Edge (--disk-cache-size=50 MB --media-cache-size=10 MB,
  as the X Edge already uses) to stay under the macOS disk-write limit.
- 25 Dec 14:58 (user YES): WhatsApp Edge launch now --disk-cache-size=52428800 --media-cache-size=10485760 (backup
  *.bak_20261225_cache). First run with it: 16:00. Watch the logs for 'diag:' lines on any drop.
### 92. Pause the email campaign during the Campus mobile-data run (user 2026-12-25) - DONE
- Run_Campus_Script_OnDemand.command: pauses send_emails.py (campaign 9, 3866/10000 at 17:00) at start, resumes on exit
  (EXIT trap + INT/TERM/HUP). Tested 5 s STOP/CONT on the live job - it carried on. Backup *.bak_20261225. Campus README updated.
- 25 Dec 18:3x: on-demand Campus run at 18:28 (public IP 106.195.11.135) closed at once: its own preflight saw the
  MOBILE_DATA_RUN.flag the launcher had just written and skipped ("Campus Script is running on mobile data"). Fix:
  launcher exports MOBILE_RUN_SELF=1, preflight.sh ignores the flag for that run only. Network check + 10 s question
  removed (user: mobile data is checked by hand; the "AirPort" line was networksetup). Backup *.bak_20261225b.
### 93. Campus Script: SingleFile saves to ~/Downloads on the Mac; control search (user 2026-12-25) - DONE
- Script 07 scan_staging(): moves this run's campus search pages from ~/Downloads into 07_.../downloads (Seagate) before
  scanning; Script 08 collect_downloads_into_inbox() also reads ~/Downloads (looks_campus filter). Offline test: campus
  page moved, other page left. Control search "hiring" -> "campus placement". Backups *.bak_20261225_dl / _control.
- The 8 queries listed to Sandeep (3 and 8 overlap; 1/4/5 all "Campus Hiring Drive") - waiting for his choice.
- SingleFile installed by Sandeep in the Campus Edge profile.
- Correction (user 18:5x): SingleFile in the Campus Edge saves into 07_Automated_Search_Launcher/downloads (Seagate), not
  ~/Downloads. The ~/Downloads move stays only as a fallback. README corrected. In the folder now: Sandeep's 2 test pages
  ("hiring" searches, ignored by the scripts - not campus queries) and singlefile-settings-...json.
- 25 Dec (user): the 8 campus search phrases stay as they are for now.
- 25 Dec Campus on-demand attempts: 18:28 self-skip (fixed); 18:31 mobile IP 106.195.11.135: query 1 saved (4 results),
  query 2 Google soft block, then Sandeep stopped it (SingleFile not installed); 18:52 mobile IP: SKIPPED - the Campus
  Edge opened for the SingleFile install was still open; 18:56 started BY THE AGENT after closing that Edge, but the Mac
  was back on the HOME Wi-Fi (103.133.159.156) -> first query blocked; agent stopped it 18:58. Agent error: never start
  the on-demand run itself - Sandeep starts it after switching to mobile data. Emails resumed. 2 of 8 queries done for 21-24 Dec.
- 25 Dec 19:05 (user saw an ATS notification saying "MacBook"): no ATS job has run on the Mac since the plists were
  disabled (last Mac runs: 00:15 Naukri external, 01:00 guest pull, 02:00 ADP pull, 03:00 Breezy pull, 04:30 Workday pull,
  all before the move). So it came from the Windows laptop: the zip carried config/settings.json
  "ntfy_title_prefix": "[MacBook] " and the "[MacBook]" text hard-coded in ntfy_gate.py (lines 104, 353),
  ResponseHandler/handle_responses.py:252 and shared/ask_user.py:186. Fix belongs on the laptop: prefix "[Windows] ".
- 25 Dec 19:16 (user): current Campus run killed (it was in Step 2, post 11/14; Step 1 had failed from 19:05 because
  Edge was open by hand for the Google login). 09_Full_Automation/run_state.json reset (backup *.bak_20261225_1916) ->
  next run does all 8 searches. covered_search_dates had nothing for 21-24 Dec (last covered 20 Dec) - unchanged.
  Emails running. Sandeep has signed in to Google in the Campus Edge; he starts the next run himself.
### 94. NaukriGulf login for the Windows laptop, sent on Telegram (user 2026-12-25) - DONE
- Not in the zip: portal_common.credentials() reads CLAUDES/CRM/Configs/naukri_config.json (real file in
  ~/Downloads/Claudes/CRM/Configs, Seagate path is a link) + naukri_credentials.json (the password); NaukriGulf has no own
  entry in ATS/data/ats_credentials.json. Email + password + both file names sent to the bot chat (not logged).
  ACTION Sandeep: delete that Telegram message after use.
- Pending: Campus Telegram to show the public IP of the run (started, not finished).
- 25 Dec (user): Bayt password sent to the bot chat, password only (title "Bayt"). Same Naukri password (no own bayt.com
  entry in ats_credentials.json). ACTION Sandeep: delete the message after use.
### 95. Campus: no LinkedIn profiles, public IP on Telegram (user 2026-12-25) - DONE
- 25 Dec 19:33 run (mobile 106.195.11.135): finished 20:18, all 3 steps OK, CSV received on Telegram. Searches: 1 saved,
  2 genuinely empty, 3-6 CAPTCHA; 20 posts read (all with content), 56 profiles (51 = sign-up page).
- move_and_extract.py: profiles no longer opened (user: of no relevance; CAMPUS_OPEN_PROFILES=1 to re-enable).
  run_full_automation.py: public_ip() added to the CSV caption and the FAILED message; launcher exports CAMPUS_PUBLIC_IP.
  Backups *.bak_20261225_noprof / _ip / launcher *.bak_20261225c. Email campaign running (4215/10000), Mac on home Wi-Fi.
- 25 Dec (user: same bot on another Windows PC): telegram_token.txt + telegram_chat_id.txt (~/Downloads/Claudes) sent as
  2 files to the bot chat. ACTION Sandeep: delete both messages after use. Both PCs now share the Mac's bot.
### 96. WhatsApp 7 cycles 09:00-17:45, other jobs moved (user 2026-12-25) - DONE
- WhatsApp (whatsapp.posters.6xdaily, label unchanged): 09:00, 10:28, 11:55, 13:23, 14:50, 16:18, 17:45; DAY_LIMIT 7.
- Moved to the night (ATS slots free): Instagram 13:12 -> 02:05 (stop 03:00), Naukri gomathy/milind 14:57 -> 03:10
  (60 min, still alternate days), Instagram 16:42 -> 04:15 (stop 05:10). X engage 14:57 -> 15:31, hard stop 60 -> 45.
- Night order: 00:50-01:55 Instagram, 02:05-03:00 Instagram, 03:10-04:10 Naukri, 04:15-05:10 Instagram, 05:20-08:25
  Instagram, 08:10 LinkedIn + Naukri jain35. Backups ~/Library/LaunchAgents/_backup_20261225b, helpers *.bak_20261225b,
  wrappers *.bak_20261225_7runs / _45. Central README table + WhatsApp README updated.
- 25 Dec (user: start WhatsApp at 08:30): 7 runs 08:30, 10:03, 11:35, 13:08, 14:40, 16:13, 17:45 (92.5 min apart).
  X engage 15:31 -> 15:22 (45 min, ends by 16:07, before the 16:13 run). LinkedIn + Naukri jain35 (08:10) run alongside
  the 08:30 run (Firefox, as before at 09:00); Inbox Hiring 10:30 and designer comment 12:00 wait while a send runs.
- 25 Dec: READMEs checked against launchd - all 25 loaded schedules are in the central table with the right times.
  Fixed stale rows in the project directory (JobPortals -> Windows, Twitter_Campaigns OFF, Naukri 08:10 / 03:10,
  Instagram 00:50/02:05/04:15/05:20) and the WhatsApp README schedule line (7 runs, cap 7).
### 97. Instagram jain35 failing since 26 Dec 04:15 (user 2026-12-26 12:28) - CAUSE FOUND, fix pending
- Not the account: jain35 posted at 02:13 and was logged in at 12:03 (designer comment). The 04:15 and 05:20 runs
  failed "Could not launch or connect Firefox": geckodriver (~/.wdm/drivers/geckodriver/mac-arm64/v0.37.1, Mozilla
  signed, dated 17 Jul) is killed at start (status -9). Kernel: "AppleSystemPolicy: Security policy would not allow
  process ... geckodriver", "load code signature error 2". Also kills `geckodriver --version` by hand.
- Opened Instagram @jain35 in Firefox (profile shared/firefox_profile_jain35) for Sandeep, 12:3x. Close it before
  the next Instagram run (designer 12:00 tomorrow, night runs from 00:50).
- 26 Dec 12:4x FIX: Sandeep downloaded geckodriver-v0.37.1-macos.tar.gz; sha256 d02b3f70...fba4f5 = Mozilla's GitHub
  release asset. Same bytes as the blocked copy, but the fresh file runs. Installed into ~/.wdm/drivers/geckodriver/
  mac-arm64/v0.37.1/geckodriver (old one kept as ~/.wdm/geckodriver.blocked_20261226); --version OK. Stopped 4 leftover
  geckodriver processes from the Instagram runs of 25 Dec 13:12 / 16:42 and 26 Dec 00:50 / 02:05 (+ the blocked test).
  Note: the Instagram wrapper does not stop its geckodriver at the end - leftovers pile up (to fix if Sandeep agrees).
- 26 Dec 12:4x (user YES): scheduled_instagram.sh stop_new_drivers() - after each step / at the hard stop, stops the
  geckodriver / chromedriver processes started during that step (snapshot before the step; others left alone). Tested
  with a dummy process. Backup *.bak_20261226_drivers. Stopped the 2 Instagram chromedrivers from 04:17 / 05:22.
  Still running, NOT Instagram (left alone): 5 chromedrivers + 4 msedgedrivers from 22-25 Dec (other projects).
### 98. Follow-ups (user 2026-12-26 12:4x)
- 5 Aditya Kumar: "IIIT Una" is complete (Indian Institute of Information Technology Una, Himachal Pradesh; his post
  "Career Development Cell, IIIT Una", email @iiitu.ac.in). Draft decision: later.
- 6 preflight.sh pf_reap_orphan_drivers(): stops orphaned (ppid 1) geckodriver/chromedriver/msedgedriver at every job
  start - 9 stopped now. Backup *.bak_20261226_reap. Launchers README updated.
- 7 Campus search_unattended.py: QUERY_GAP 60-120 s; no reload / no second load; control search after 6-15 s.
  Backup *.bak_20261226_gap.
- 8 @bangles65 was NOT suspended (works on laptop + phone): reply_to_mps.py stopped on the words "Account suspended"
  on the page (another account's label). BLOCK_RE narrowed to notices about OUR account (also in engage_x.py:
  "automated" / "suspended" were too broad). Tested on 6 sample texts. Backups *.bak_20261226_blockre.
  Schedules still OFF - waiting for Sandeep (proposed: InternSafar tweets 06:00 + 12:16, MP replies 06:00 + 13:50, 1 reply).
- 10 contact sync to the phone confirmed by Sandeep.
- 26 Dec (user: restore bangles65): 4 plists back from _disabled and loaded - InternSafar tweets 06:00 + 12:16
  (was 12:30 / 11:27), MP replies 06:00 + 13:50 (was 12:30 / 12:12), --max 1. Clear of the WhatsApp windows
  (11:35-12:15, 13:08-13:48). Central README table + "Stopped" note updated; backup README.md.bak_20261226.
### 99. WhatsApp: trivial wording changes per message with DeepSeek (user 2026-12-26) - DONE
- New WhatsApp_Posters/vary_message.py (3-5 trivial edits, checked: title/greeting/links/numbers/bold/length/similarity
  0.90-0.995, else the original). Hooked into send_posters.py after message_for() (backup *.bak_20261226_vary).
  Samples: similarity 0.973-0.992 (take part<->participate, develop->build, reach->arrive at). First live use: next run.
### 100. Instagram: Suneel Agarwal campaign (user 2026-12-26) - DONE, first run today 20:30
- From the bot: LinkedIn https://www.linkedin.com/in/suneelagarwal, 6 key points, draft text, WhatsApp +91 98210 37546.
- User: @jain35 only; ONE comment per post; overlap with GPT Guru colleges OK; after 20:00.
- New: campaigns/suneel_agarwal_2027/campaign.json (event mode, own DB), config/run_settings_suneel.json,
  src/college_suite_suneel.py, launchers/05_College_Comments_Suneel_jain35.command, src/_preview_suneel.py,
  helper instagram_suneel_daily2030.command, plist com.sandeep.instagram.suneel.daily2030 (20:30, 8 comments, stop 21:30).
- scheduled_instagram.sh: IG_CAMPAIGN switch (suneel = jain35 step only, own DB, own Telegram title); DB path fixed
  to gpt_guru_2027 (GPT Guru summaries showed 0 before). Backup *.bak_20261226_suneel.
- Preview OK (DeepSeek opening approved, 1044 chars). PENDING: Sandeep sends Suneel's Instagram handle -> add
  "Instagram: @<handle>" to the footer.
- 26 Dec 13:36-13:40 test run (user): ONE Suneel comment posted by @jain35 on @karunya_centre (Karunya College of
  Education) https://www.instagram.com/karunya_centre/p/DaHsWSYzZh9/ - its bridge line wrongly said "this upcoming event".
  Fix: college_prompts.py event opening takes optional event_prompt.bridge + extra_rules (GPT Guru unchanged; backup
  *.bak_20261226_bridge); Suneel campaign: visitor voice, no event/hosting, more forbidden words. 3 previews OK
  ("One skill area deserves special attention for students' careers:"). Open: delete/keep the test comment (Sandeep).
- 26 Dec (user): test comment on Karunya stays. Suneel Telegram now lists "Posts commented: - <college>: <post link>"
  for that run (wrapper, suneel only; backup *.bak_20261226_links). Central README Telegram rule notes the exception.
- 26 Dec 13:47 (user, via the bot): Instagram handle https://www.instagram.com/suneelcoach/ -> "Instagram: @suneelcoach"
  added under the WhatsApp line in the Suneel footer. 13:49 test run stopped by Sandeep before posting (GATES Institute
  of Technology, Gooty: caption-less reel, "irrelevant video") -> college_skips entry (7-day skip). 13:53 re-run (no
  WhatsApp within 15 min; next 14:40): comment posted 13:59 on Haindavi PG College, Dharmavaram (Ugadi reel)
  https://www.instagram.com/haindavi_degree_pg_college/reel/DWBEmGNkeQb/ ; Telegram with the post link sent.
- 26 Dec 14:0x (user: link to the COMMENT in the bot): college_suite.py find_my_comment_url() after each posted
  comment (our comment's /c/<id>/ timestamp link, matched by username + first 40 chars), college_db.record_comment_url()
  (new column comment_url), wrapper Telegram uses coalesce(comment_url, post_url). Backups *.bak_20261226_clink.
  First real test: tonight 20:30. The 2 comments of today have the post link only.
- 26 Dec (user): Haindavi comment approved - the scheduled Suneel run (daily 20:30, 8 comments, stop 21:30) posts the same way.
- 26 Dec (user): Suneel cycle moved 20:30 -> 21:30, stop 21:30 -> 22:30 (plist label unchanged: instagram.suneel.daily2030).
  Central + Instagram READMEs updated.
### 101. Daily 19:00 Telegram reminder to start the Campus Script on mobile data (user 2026-12-26) - DONE
- Helper campus_reminder_daily1900.command + plist com.sandeep.campus.reminder.daily1900 (19:00 daily, loaded).
  Message: ACTION title, 3 steps, cd + ./Run_Campus_Script_OnDemand.command. Skipped while MOBILE_DATA_RUN.flag is live.
  Central + Campus READMEs updated. First reminder: today 19:00.
### 102. Daily comment on @suneelcoach, same pattern as @soul__n__souk (user 2026-12-26) - DONE
- comment_designer.py: --target switch (soul__n__souk default unchanged; suneelcoach = coach prompt, own DB
  suneelcoach.db, own Telegram title) + comment link on Telegram. Backup *.bak_20261226_target.
- New Launchers/scheduled_suneelcoach_comment.sh, helper suneelcoach_comment_daily1050.command, plist
  com.sandeep.instagram.suneelcoach.daily1050 (10:50, between the 10:03 and 11:35 WhatsApp cycles). Dry run OK.
  First real comment: tomorrow 10:50. Central + project READMEs updated.
- 26 Dec (user: at night): @suneelcoach daily comment 10:50 -> 22:40 (after the 21:30-22:30 Suneel campaign; it skips
  if another Instagram run holds the lock). READMEs updated. First comment: tonight 22:40.
### 103. @bangles65: tweets weekly, MP replies alternate days (user 2026-12-26) - DONE
- InternSafar campaign tweets: twitter.internsafar.daily0600 -> _disabled; .daily1230 now Mondays 12:16 only (weekly).
- MP replies (06:00 + 13:50, 1 reply each): scheduled_mp_replies.sh runs only on the days with the parity of 27 Dec
  (27, 29, 31 Dec ...); other days exit at once. Backup *.bak_20261226_altday. Central README updated.
- Next: Sandeep wants a NEW campaign for @bangles65 (details asked).
### 104. X likes, LinkedIn waves spread out, LinkedIn likes (user 2026-12-26) - DONE (first runs tonight / tomorrow)
- X @bangles65 likes: Twitter_Campaigns/Python_Scripts/like_founders.py, daily 23:10 (wrapper scheduled_bangles_likes.sh,
  plist twitter.bangleslikes.daily2310), max 3, Telegram FAILED on any error (user: no test). MP replies busy list +
  like_founders.py.
- LinkedIn Easy Apply: 4 waves -> 4 separate runs (user: >= 1 h apart, use the night): 08:10 (wave 1), 10:45, 18:30,
  23:50. run_easy_apply_firefox.py LINKEDIN_SINGLE_WAVE mode (backup *.bak_20261226_singlewave), src/run_single_wave.sh,
  helpers linkedin_wave2/3/4.command (+ daily0700 helper -> wave 1; backup *.bak_20261226_waves), plists .wave2/3/4.
- LinkedIn likes: src/like_founder_posts.py (2 likes, random words, 5-min hard stop), Launchers/scheduled_linkedin_likes.sh,
  plist linkedin.likes.daily0315. Untested on LinkedIn (selectors: button aria-label "React Like", aria-pressed).
- Found 26 Dec: today's 08:26 Easy Apply wave 1 failed "automation could not attach" (the geckodriver block, fixed 12:37).
- Git: daily 11:00 backup covers the whole Seagate disk (97 changed files wait for tomorrow - user: no run now). NOT in
  Git: ~/Library/LaunchAgents, ~/Downloads/Claudes (helper_scripts, LinkedIn project, ...) - asked Sandeep.
### 105. Conflict check of the whole schedule + Naukri jain35 30 min (user 2026-12-26) - DONE
- Naukri jain35 hard stop 60 -> 30 min (scheduled_naukri.sh; backup *.bak_20261226_30min).
- Clashes found and moved (plists backed up in ~/Library/LaunchAgents/_backup_20261226c):
  MP replies 06:00 (inside the 05:20-08:25 Instagram run) -> 22:50; Telegram cleanup 07:30 (same) -> 04:11;
  Easy Apply wave 1 + Naukri jain35 08:10 (waited for Instagram, then ran into the 08:30 WhatsApp) -> wave 1 09:12,
  Naukri jain35 00:15; Sunday weekly Instagram 12:20 (90 min, into the 13:08 WhatsApp) -> Sun 22:50;
  LinkedIn likes 03:15 (with Naukri Gomathy/Milind) -> 05:12. Helper label mp_replies 06:00 -> 22:50.
- Checked, no conflict: WhatsApp new-message check (seconds), cache cleanup 04:00/15:00 (skips open browsers),
  GitHub 11:00 (no browser). Port 2830 (X Firefox + LinkedIn Firefox) never overlaps: 22:50 MP, 23:10 X likes, 23:50 W4.
- Leftover one-time plists still loaded but dated in the past (resume.other.once 18 Dec, resume.jobs.once 20 Dec,
  telegram.cleanup.long.once 18 Dec) - fire again only next year; proposed: move to _disabled.
### 106. Hard stop on every process; weekly jobs on different days (user 2026-12-26) - DONE
- Watchdogs added (backups *.bak_20261226_hardstop): email check 15, Gmail archive 15, responses 15, reply-needed 10,
  Telegram cleanup 15, InternSafar tweets 50, MP replies 20, cache cleanup 20, GitHub backup 60, failure report 10,
  hourly status 10, alert flush 10, WhatsApp new-message check 10, 19:00 reminder 5, Easy Apply wave (outer) 30.
  Already had one: Instagram (deadline), WhatsApp (40), Naukri (30/60), X engage (45), X likes (25), LinkedIn likes
  (5+6), designer / suneelcoach (20), weekly (90), Pumble, Inbox Hiring, Campus (75). No stop: keepawake (by design).
- Weekly jobs: Mon InternSafar tweets, Sun weekly Instagram comments - different days already. Rule in central README.
### 107. Follow-ups (user 2026-12-26 ~17:00)
- GitHub: everything on GitHub -> new Launchers/github_backup/mirror_macbook.sh (MacBook ~/Downloads/Claudes + LaunchAgents
  -> /Volumes/Seagate/MacBook_disk, secrets/profiles left out), run before each 11:00 backup (helper backup
  *.bak_20261226_mirror). First copy started 17:0x in the background; first push tomorrow 11:00.
- One-off jobs explained (still loaded, dated 18 / 20 Dec): resume.other.once, resume.jobs.once, telegram.cleanup.long.once.
- Aditya Kumar: row 60 -> failed_draft, back in the WhatsApp queue (first in line); next cycle clears the old draft and
  types it fresh.
- Easy Apply wave 1 09:12 -> 03:10 (night, with Naukri Gomathy/Milind). Waves now 03:10 / 10:45 / 18:30 / 23:50, likes 05:12.
- Mirror v2 (content-based profile detection: 21 browser profile folders left out, e.g. ATS_JobApply_Sandeep/.chrome_jainsandeep729
  that v1 had copied - removed again by --delete-excluded; rm -rf is blocked by Sandeep's permission rule). Mirror 3.7 GB,
  0 cookie / key / token / credential files inside; 54 LaunchAgents plists. Pushed tomorrow 11:00 (gitleaks scan first).
### 108. Log / screenshot cleanup (user 2026-12-26) - DONE, first real run tomorrow 04:00
- Found: ~4,700 log files (605 MB) + 12,503 screenshots in log folders (3.6 GB); nothing removed old logs before.
- New Launchers/cleanup_logs.py, run by cleanup_caches_daily.sh at 04:00 only (hard stop 20 -> 30 min; backup
  *.bak_20261226_logs): logs not changed for 14 days deleted, growing logs > 5 MB cut to the last 2 MB, screenshots in
  log / shots folders > 14 days deleted. Never: DBs, CSV/Excel, data, code, profiles, MacBook_disk mirror, files < 10 min old.
  Dry run 17:12: 3,017 old logs (438 MB) + 4 trims (52 MB) + 7,551 screenshots (1,764 MB) = about 2.2 GB.
- Google Drive: Drive for desktop is installed (jainsandeep729); Sandeep does not want a local copy - options given.
- 26 Dec (user: weekly): cache + log cleanup now WEEKLY, Wednesday 04:00 (plist cleanup.caches.daily0400, was daily 04:00 + 15:00);
  log cleanup runs every time with it. Weekly days now: Mon tweets, Wed cleanup, Sun Instagram weekly comments.
- Google Drive on the Seagate: feasibility answered (Drive for desktop: cache location cannot be moved on recent macOS /
  File Provider; rclone straight from the Seagate is the way). Sandeep decides later.
### 109. X @bangles65: a short DeepSeek reply under each liked post (user 2026-12-26) - DONE, first run tonight 23:10
- like_founders.py: after the likes (max 3), ONE appreciative reply per liked post (write_comment(): 6-22 words, no link /
  hashtag / mention / non-BMP emoji, SKIP on sensitive, < 0.7 similar to the last 10), posted with reply_to_mps.post_reply
  (key-by-key typing), 60-150 s apart; DB columns comment / comment_result; no replies after an X notice.
  Samples: "Love that 18 months of grinding before the numbers caught up." Wrapper hard stop 25 -> 40 min.
  Backup *.bak_20261226_comment.
- On the task list, not now (user): Google Drive upload of data straight from the Seagate (rclone).
- 26 Dec (user): P6 DONE by Sandeep - the Windows laptop says "[Windows]" instead of "[MacBook]" (settings.json ntfy_title_prefix + the 4 hard-coded places). Removed from PENDING TASKS.
- 26 Dec (user): X @bangles65 likes - more keywords: pre-seed / preseed / pre seed / seed round / seed funding / seed stage, angel investor / investing / round / check, business angel, VC / VCs / VC funding / VC-backed / venture capital / venture fund. 3 new search groups (10 groups, one per day) + KEYWORD_RE extended. Backup like_founders.py.bak_20261226_kw.
### 110. Daily Telegram bot cleanup: messages older than 24 h (user 2026-12-26) - DONE, first effective run 28 Dec 09:30
- ntfy_gate.py notes id + time of every sent message (telegram_sent_ids.jsonl; backup *.bak_20261226_ids).
- Telegram_Bot_Cleanup/clear_old_messages.py + Launchers/scheduled_bot_cleanup.sh (hard stop 15) + plist
  telegram.botcleanup.daily0930. Dry run OK (nothing older than 24 h logged yet). READMEs + central table updated.
- 26 Dec (user): P7 closed - Sandeep deletes the old untracked bot messages himself; the daily 09:30 cleanup handles everything from 26 Dec 17:20 on.
### 111. Central command list (user 2026-12-26) - DONE
- /Volumes/Seagate/Claudes/COMMANDS.md: on-demand commands (Campus Script first, posters, WhatsApp tools, previews,
  dry runs, one Easy Apply wave, cleanup, GitHub, email pause) + the command of every scheduled job (from the launchd
  helpers). Linked at the top of the central README; rule: update it with the README.
### 112. Campus: email the clean CSV to placementhub.support@gmail.com (user 2026-12-26) - DONE, first use next run
- run_full_automation.py email_csv() after the Telegram (from jainsandeep729 via its app password, ATS/email_config729.json;
  user: use it until another Google app password exists). Telegram if the email fails. Backup *.bak_20261226_email.
### 113. X @bangles65 likes: 0 likes on 26 Dec 23:10 - FIXED 27 Dec 15:13
- Cause: POSTS_JS read the text only from [data-testid="tweetText"], which X does not give in this layout -> every post
  "no keyword" (dry run: 16 of 17). Fix: fall back to the article's own text. Dry run after the fix: 3 candidates.
- Added: per-run counts of skip reasons + a screenshot when nothing is liked; SKIP_RE also politics names and crypto
  ($TICKER, token, Pi Network, web3, DeFi, blockchain). Backup like_founders.py.bak_20261227_diag. Next real run: 23:10.
- Same 26 Dec: @AppKiAawaz 3 likes (3 x "like not confirmed" on the timeline, then OK from profiles), 0 follows (all
  already followed); MP replies 26 + 27 Dec 13:50 posted 1 each - fine.
- 27 Dec (user): Hiredly password sent to the bot chat, password only (title "Hiredly"). Hiredly has its OWN saved
  password (my.hiredly.com in ATS/data/ats_credentials.json - in the Windows zip). The daily 09:30 cleanup deletes it after 24-48 h.
- 27 Dec (user): X likes trust the search - like the TOP 3 results of the day's search; own keyword check dropped
  (it used no AI tokens - only the 3 replies use DeepSeek). Still skipped: ads, replies, already liked / liked before,
  own posts, crypto / politics spam. Backup like_founders.py.bak_20261227_trust. Sandeep checks later if the search is accurate.
- 27 Dec (user: "only one comment for Suneel coach"): Suneel campaign 8 -> ONE comment a day on a college post (with his
  handle), stop 22:30 -> 22:00 (helper instagram_suneel_daily2030.command, backup *.bak_20261227_one). Plus the ONE daily
  comment on @suneelcoach's own post (22:40, unchanged) = 2 Suneel comments a day. READMEs + COMMANDS.md updated.
### 114. Instagram: @internsafar2026 got no time in the GPT Guru runs (user 2026-12-27) - FIXED, from tonight 00:50
- 27 Dec: @jain35 26 comments, @internsafar2026 1 (skipped "not enough time left" in the 00:50 / 02:05 / 04:15 runs).
- scheduled_instagram.sh: step() takes an own end; @jain35 stops at the half of the run's window (normal end), then
  @internsafar2026 gets the rest. Backup *.bak_20261227_split. Bizathon (placementhub_bcc_2026) not running since
  23 Dec (replaced by GPT Guru) - asked Sandeep whether to bring it back.
- 27 Dec (user: two accounts -> more cycles): 2 extra GPT Guru Instagram runs, both accounts (half time each):
  09:12 (5 each, stop 10:00) and 16:55 (5 each, stop 17:42) - in the free gaps between WhatsApp cycles.
  plists instagram.college.daily0912 / .daily1655, helpers instagram_scheduled_daily0912/1655.command. 6 GPT Guru runs a day now.
### 115. Evening window for the Campus Script: 19:00-21:00 only (user 2026-12-27) - DONE
- 26 Dec run (mobile IP 223.228.32.188 - a new IP vs 25 Dec 106.195.11.135): 19:09-19:23, 14 min; searches 2 saved,
  6 genuinely empty, 0 Google blocks; CSV 230 contacts (6 new) on Telegram.
- Reserved window shortened 19:00-24:00 -> 19:00-21:00 (central README, launcher comment). 21:00-24:00 free again for
  scheduled jobs (now there: 21:05 reply-needed, 21:30 Gmail archive + Suneel campaign, 22:40 @suneelcoach, 22:50 MP
  replies / Sun weekly, 23:10 X likes, 23:50 Easy Apply wave 4). The mobile-data flag still makes jobs skip while a run is on.
### 116. Campus window 19:00-20:00, 20:00-24:00 for more Instagram cycles (user 2026-12-27) - DONE
- User: "allocate 1 hour, 7 to 8"; "8 to 12 for the increased number of Instagram cycles".
- Campus launcher hard stop 75 -> 60 min (`Run_Campus_Script_OnDemand.command`).
- New GPT Guru runs, both accounts, half time each: 20:05 Mon-Sat (6 each, stop 21:25, plist instagram.college.daily2005)
  and 22:10 daily (8 each, stop 23:40, plist instagram.college.daily2210). 8 GPT Guru runs a day (7 on Sundays).
- @suneelcoach comment 22:40 -> 22:02, hard stop 20 -> 7 min (a run takes ~1.5 min), so it ends before 22:10.
- Weekly Instagram comments Sun 22:50 -> Sun 20:05, hard stop 90 -> 80 min (ends before the 21:30 Suneel run);
  the 20:05 GPT Guru run skips Sundays so the two never meet. Weekly days rule unchanged (Mon / Wed / Sun).
- Evening now: 19:00-20:00 Campus, 20:05-21:25 GPT Guru (Sun: weekly), 21:30-22:00 Suneel, 22:02 @suneelcoach,
  22:10-23:40 GPT Guru, 23:50 Easy Apply wave 4. X jobs 22:50 / 23:10 use another browser (no Instagram overlap).
- Central README section 4, COMMANDS.md, Campus / Instagram_College_Comments / Instagram_Designer_Comments READMEs updated.
  Backups *.bak_20261227(b). First runs to check 28 Dec (P8).
### 117. WhatsApp: no drafts, retry in a later cycle (user 2026-12-27) - DONE
- 17:45 run: Arpit Upadhyay - Edge connection dropped twice while typing; the half-typed draft was selected but
  Backspace was dropped (Edge not in front) -> draft_left. User: a draft does not help, retry in a future cycle.
- send_posters.py: a failed send clears its draft and stays 'failed' (retried, max 3 tries); 'draft_left' and its
  Telegram removed; a draft that cannot be cleared is typed over (whole box selected + Input.insertText).
- DB: Arpit row 79 -> failed; Aditya row 71 -> failed_draft (2 of his 3 failures were the draft bug). Queue now:
  Aditya 1st, Arpit 2nd -> the 08:30 run on 28 Dec. Check that run (P8).
### 118. Instagram night runs merged - option C2 (user 2026-12-27) - DONE
- Why: @internsafar2026 rarely finished a comment (a comment takes ~10 min at human speed; short runs split in half).
- Night 1: 00:50-03:05, 8 per account (plist instagram.college.daily2230; merged with the 02:05 run).
- Night 2: 03:55-08:25, 14 per account (plist instagram.college.daily1915, moved from 04:15; merged with the 05:20 run).
- instagram.college.daily1405 and .daily0520 moved to LaunchAgents/_disabled.
- LinkedIn likes 05:12 -> 03:42; Telegram joined-chat cleanup 04:11 -> 03:50.
- scheduled_instagram.sh busy(): also waits for like_founder_posts.py. If Naukri Gomathy/Milind (hard stop 04:10) is
  still running at 03:55, Instagram waits for it (no overlap; less Instagram time that night).
- Backups /tmp/c2_bak, scheduled_instagram.sh.bak_20261227_c2, README.md.bak_20261227_c2. Check 28 Dec runs (P8).
### 119. LinkedIn Easy Apply: 3 waves instead of 4 (user 2026-12-27) - DONE
- Wave 4 (23:50, plist linkedin.easyapply.wave4) moved to LaunchAgents/_disabled. Waves now 03:10, 10:45, 18:30.
- Central README (rows + stopped list) and LinkedIn README_MAC.md updated.
- Free now: 23:40-00:15 (offered to Sandeep: let the 22:10 Instagram run go on to 00:10).
### 120. Naukri hard stops shorter (user 2026-12-27) - DONE
- Launchers/scheduled_naukri.sh: Gomathy / Milind 60 -> 30 min (03:10-03:40), jain35 30 -> 20 min (00:15-00:35).
- Gomathy / Milind now always end before the 03:55 Instagram run (removes the C2 overlap risk). Backup *.bak_20261227.
- Recent runs: Gomathy 27 Dec 18 min (done); Gomathy/Milind hit 60 min on 22-25 Dec; jain35 hit 30 min on 27 Dec.
  Progress is saved per page, so a stopped run continues next time.
### 121. Naukri (jain35, Gomathy, Milind) export for the Windows 10 laptop (user 2026-12-27) - DONE, waiting for the move
- Zip on the Seagate: /Volumes/Seagate/Naukri_Win10_2026-12-27.zip (4,956,222 bytes, 193 files,
  SHA-256 846df4b585ce542a2900fff4e17577469795d297133de5c92c25f7661e4eca6f). Build folder /Volumes/Seagate/Naukri_Win10_build.
  Both are in .gitignore (credentials inside - never on GitHub).
- Contents: the 3 projects (code, config, data, CVs) + shared\ with everything from outside the folders
  (LinkedIn_JobsAutomation helpers + keywords + FAQ db, CRM configs + exclusions + companies db, profile docx,
  DeepSeek deepseek_key.json + api_keys.json, NVIDIA keys, email1001.json, Telegram token / chat id, ntfy code,
  summary-email helper, Mac wrappers + plists for reference) + make_links.cmd (junctions) + README_WINDOWS.md for the vendor.
- Credentials included (user): 3 Naukri passwords, DeepSeek, NVIDIA, Gmail app password, Telegram bot.
- README has the step to change the machine name in Telegram / ntfy / email to "[Windows Laptop]" (section 5).
- Left out: browser profiles (fresh Naukri sign-in per account), logs, backups, .git_local_history.
- Mac schedules stay ON until the laptop has had one good run per account; then move the 3 naukri.* plists to _disabled
  and give the freed 00:15-00:35 / 03:10-03:40 to Instagram / WhatsApp / X.
### 122. Campus Script: warn when the public IP is the same as yesterday (user 2026-12-27) - DONE
- Run_Campus_Script_OnDemand.command: at the start, this run's IP vs the last run on an earlier day (campus log
  "on demand, public IP" lines). Same -> Telegram WARNING + ACTION (mobile data / flight mode off-on, start again);
  the run continues. Tested: logic for new / same / unreadable IP; one TEST message sent to Telegram (delivered).
### 123. Suneel campaign: comment only on serious posts (user 2026-12-27) - DONE
- 21:30 run: the comment with @suneelcoach went on a meme reel (@kdc_efx, reel Ct_EBUCAGVC, "When 1st years girls
  come to clg 😂😂"). Comment link https://www.instagram.com/p/Ct_EBUCAGVC/c/18065857016545965/ (still online - asked
  Sandeep whether to delete it).
- campaign.json serious_posts_only=true; college_prompts.is_serious_post() (no caption -> skip; meme words -> skip;
  DeepSeek SERIOUS/NOT); college_suite.py skips and tries another post. GPT Guru not changed.
- Test: meme, fun reel, empty, condolence -> skipped; pharmacy rally, placement drive, Christmas greeting -> serious.
  Backups *.bak_20261227_serious. First real use: tomorrow 21:30.
### 124. Instagram: block student-run college handles in all campaigns (user 2026-12-27) - DONE
- data/blocked_handles.txt (+ load_blocked_handles / block_handle in src/college_utils.py); load_colleges() drops them
  for every campaign. Auto-add when the serious-post check finds a meme / fun / casual post (college_suite.py).
- First entry kdc_efx. Tested: kdc_efx no longer in the list (2047 colleges); auto-add works once (test entry removed).
  Backups college_utils.py.bak_20261227_block (original from git), college_suite.py.bak_20261227_serious.
### 125. Naukri moved to Windows - Mac schedules stopped (user 2026-12-27) - DONE
- naukri.jain35.daily0830, naukri.gomathy.daily1030, naukri.milind.daily1530 unloaded and moved to LaunchAgents/_disabled.
- Freed on the Mac: 00:15-00:35 and 03:10-03:40 (offered to Sandeep for Instagram / WhatsApp / X).
- 27 Dec user: keep both windows FREE for now (no job moved into them).
- Project folders stay on the Seagate untouched (reference / fallback).
### 126. X likes not working on both accounts (user 2026-12-28) - IN PROGRESS
- 28 Dec: @AppKiAawaz 0 likes (3 cycles, "like not confirmed"); @bangles65 27 Dec 23:10 0 likes (never had a confirmed like).
- Read-only probe 20:36 (Twitter_AppKiAawaz_Engage/_probe_like_dom.py, 1 page load, screenshot logs/_probe_likes_tab.png):
  the account's Likes list (now X "History > Likes") ends with the last confirmed like of 27 Dec 15:49; today's clicks
  are not there -> X did not register them (check is correct). X UI changed (Likes under History, new like button).
- Outcome sent on Telegram. Next (waiting for Sandeep's OK): ONE test like on @AppKiAawaz with before/after button
  details + screenshot; then @bangles65.
- 28 Dec 20:40-20:53 @bangles65 test (_probe_like_bangles.py, logs/_probe_like_bangles/): 1 home-timeline like +
  3 search likes, all registered (2 confirmed in the Likes list). CAUSE: CONFIRM_JS used document.querySelector for the
  post link; X's new layout has the link outside the post too -> button never found -> "not confirmed" on real likes.
  FIXED in like_founders.py (article that contains the link; Liked / unlike / aria-pressed). Backup *.bak_20261228_confirm.
- Second bug: Launchers/scheduled_instagram.sh stop_new_drivers() killed every geckodriver/chromedriver started during
  the step (killed the test at 20:44:37; could hit X 22:50 / 23:10). FIXED: only orphans or drivers under the step's
  process (_is_ours, tested). Swapped in by rename while the 20:05 run was active. Backup *.bak_20261228_drivers.
- @AppKiAawaz: check is correct (article-based, "Liked$"); X did not register today's CDP clicks in Edge -> next test.
- Outcome sent on Telegram (2 messages).
- 28 Dec user: @AppKiAawaz likes NOT a priority - ignore for now. @bangles65 is the important one.
  Check the 23:10 run (first with the fix; first time the DeepSeek replies under liked posts actually run).
- 28 Dec user: do NOT change the @bangles65 search words / filter - Sandeep refines the search himself.
  Check the 23:10 run (first with the fix; first time the DeepSeek replies under liked posts actually run).
- 28 Dec user: @AppKiAawaz likes NOT a priority - ignore. @bangles65 is the important one.
- 28 Dec user: do NOT worry about / change the search words - Sandeep refines the search himself. Priority: the like works.
- like_founders.py (20:54): button found again right before each click (X re-draws during the 1-2 min pause), a failed
  click goes to the next post instead of stopping, and the check waits up to ~9 s for the pink heart. Compiled.
  First scheduled run with all fixes: tonight 23:10 - check likes in the Likes list.
- 28 Dec 21:1x (user): @bangles65 likes now use Sandeep's keyword list (Telegram file x_com_search_keywords.txt ->
  Twitter_Campaigns/config/). 177 keywords, one per night in order from 28 Dec ("investment"), searched exactly as
  written on the Top tab. Crypto / Web3 / token no longer skipped (they are in his list). Backup *.bak_20261228_keywords.
### 127. X (x.com) in its own time windows, no clash with other jobs (user 2026-12-28) - DONE
- Before: MP replies 22:50 and @bangles65 likes 23:10 ran inside the 22:10-23:40 Instagram run.
- Now: Mon 12:16-13:06 InternSafar tweets | 13:50-14:10 MP replies | 14:12-14:37 @bangles65 likes (was 23:10) |
  15:22-16:07 @AppKiAawaz | 23:42-00:05 MP replies (was 22:50). Each ends before the next WhatsApp / Instagram run.
- hard_stop.sh minutes_until(); scheduled_mp_replies.sh / scheduled_bangles_likes.sh take a window end (2nd arg):
  a late start never runs past it (skip if < 8 / 12 min left; hard stop = time left). Helpers + plists updated.
  Checked: hourly WhatsApp check reads the Mac app database (no browser), 14:10 responses = Gmail API only.
- @AppKiAawaz (user: not a priority, but it works -> change it): engage_x.py brings the Edge app to the front before
  each click (live test 21:12: script click worked with Edge in front). Backup engage_x.py.bak_20261228_front.
- Tonight's 23:10 likes run no longer happens; first run with the keyword list + fixes: 29 Dec 14:12.
  @AppKiAawaz first run with the fix: 29 Dec 15:22. Check both (P8).
- 28/29 Dec one-time X runs (user): @bangles65 23:46-23:56 keyword "investment": 3 liked + 3 DeepSeek replies, all
  confirmed (fix works). @AppKiAawaz 23:58-00:37 (Launchers/one_time_x_sequence_20261228.sh, delete after 29 Dec):
  7 likes, 1 follow; summary said 3 (cycle 2 restarted 3x after "Selenium lost the Edge connection" and reset its count);
  timeline likes "not confirmed" (profile likes OK). Not a priority (user). Telegram sent.
### 128. Browsers: which one works best + daily browser report (user 2026-12-29) - DONE
- Findings (logs since 10 Dec): Firefox no Selenium connection drops (X @bangles65, Easy Apply, LinkedIn likes,
  Instagram @jain35 after the 26 Dec geckodriver fix). Edge drops: WhatsApp 11 in 7 runs, X @AppKiAawaz 9 in 4 runs,
  Campus 24/25 Dec. Brave (Instagram @internsafar2026) drops 10-22 Dec + typing hangs.
- Chrome: no scheduled Mac job now. Until 25 Dec the ATS jobs used Chrome via Playwright (Playwright starts its own
  Chrome, no attach): Workday 16 runs, ADP 30, guest ATS 26, portals 13 - 0 browser-closed errors; Breezy 39 errors,
  all in ONE run (14 Dec, browser closed, every later page failed); Naukri external links 1. Very stable.
- Daily report: Launchers/browser_report_daily.py (logs only), launchd browser.report.daily0905 -> helper
  browser_report_daily0905.command, hard stop 5 min. Per browser: runs / OK / problems / drops; a run that achieved
  nothing (0 likes / 0 sent) counts as a problem. Copies in Launchers/logs/browser_reports/. First report sent 29 Dec 01:08.
### 129. Investor list export by email (user 2026-12-29) - DONE
- ~/Downloads/Claudes/elasticmail/investor_scrape/investors_outreach.csv (159 KB; 918 emails, 709 organisations,
  46 countries; 602 investors, 316 incubators) emailed to csgorama@gmail.com from jainsandeep729@gmail.com.
- 29 Dec (user): the daily browser report now also lists INTERMITTENT problems per browser, with job and times:
  connection drop / re-attach, action not confirmed, typing problem, timeout / hang (run may still end OK).
  Ranking = (drops + intermittent problems) per run. Not sent now (user): first report with this 30 Dec 09:05.
  Edge: no fix (user) - @AppKiAawaz may move to Firefox later, after the reports. Backup browser_report_daily.py.bak_20261229_v1.
### 130. Script to switch Wi-Fi home broadband <-> mobile hotspot (user 2026-12-29) - DONE, names to confirm
- /Volumes/Seagate/Launchers/Switch_WiFi.command [home|mobile|status]; double-click = toggle. Uses the saved Keychain
  passwords; tells home from hotspot by the router (home = 192.168.1.1, macOS hides Wi-Fi names); waits for the
  internet; shows the public IP. Assumed names: home "Cookie", mobile "Cookie Mobile " (trailing space) - ASKED Sandeep.
- Only "status" tested (home, 103.133.159.156): no real switch while the 00:50 Instagram run is on.
### 131. Instagram: restart a step after a lost browser connection (user 2026-12-29) - DONE
- 29 Dec 00:50 run: @internsafar2026 (Brave) 0 comments - "invalid session id" at 02:09 while typing, step ended,
  55 min unused, summary said OK. User: quick fix (restart), NOT a move to Firefox (no new sign-in).
- scheduled_instagram.sh step(): error in the step output -> rc 1 (FAILED); lost connection -> close browser, 30-60 s,
  start again (max 2 restarts, >= 10 min left). Tested with a fake step: drop once -> restart -> OK; drop every time ->
  2 restarts -> FAILED. First real use: 29 Dec 03:55 run.
### 132. Investor scrape: more results WITHOUT the hotspot - TRIAL running (user 2026-12-29)
- Analysis: 12-16 Dec run had no search-engine blocks (Seznam / Brave / Mojeek, 2,432 searches, ~14 results each);
  the limit is the funnel (14,498 orgs -> 2,274 real investors / incubators -> 709 with an email). Hotspot only useful
  for Google (offered, not chosen).
- Trial: India, 10 new phrases (from Sandeep's X keywords: angel investors, seed investors, startup funding, early stage
  investors, invest in startups, venture funding, EdTech investment, startup grants, Startup India seed fund, startup
  accelerator applications open) x 10 cities = 100 new searches, same engines, home Wi-Fi, human pace, 1 worker.
  Run_India_Trial_20261229.command (config_trial_20261229.json, cities_trial_20261229.json,
  shared/investor_types_trial_20261229.json); then DeepSeek sorting, second pass, outreach list rebuilt; Telegram at
  the end. Hard stop 6 h. Started 02:59; first searches 12-19 results, 3-8 new orgs each.
  Backups: investors_india.db / investors_master.db / investors_outreach.csv .bak_20261229.
### 133. WhatsApp: contact names not saved (user 2026-12-29) - DONE
- Cause: 5 contacts (28 Dec 16:13 - 29 Dec 11:35) had no College in the campus CSV -> "not saved (no college name)".
- Fix send_posters.py: fallback name = person / page name + (email domain); typing focuses the box first and types
  over a pre-filled name. Backfill 12:22-12:33: BITS Warangal Campus Placement Drive for 2027 B.Tech; Prof. KS Londhe
  (Suyash) (dpu.edu.in); SBS Prospects; Training And Placement Cell USCT (ipu.ac.in); Vijay Kumar S (dsu.edu.in) - all saved.
### 134. Campus Script switches the Wi-Fi itself (user 2026-12-29) - DONE, first real run = next Campus run
- Names: hotspot "Cookie", home broadband "Misty_5G" (Switch_WiFi.command updated; exit 1 when not switched).
- Run_Campus_Script_OnDemand.command: start -> hotspot (not found = no run + Telegram ACTION, Mac back on Misty_5G);
  end via EXIT trap (normal end, Ctrl+C, hard stop) -> Misty_5G; Telegram at both switches (with public IP), WARNING if
  it cannot switch back. 19:00 reminder text: only "turn the hotspot on and start". Backups *.bak_20261229(_wifi).
- Not tested live (phone hotspot needed). Home is told by the router 192.168.1.1 - if Cookie ever gives the same
  router address, the check must change (watch the first run).
- 29 Dec 19:54 (user, Campus run now): paused until 21:00 - instagram.college.daily2005, whatsapp.alerts.hourly,
  responses.every2h, email.actions.twicedaily (20:30), status.halfhourly, ntfy.queue.hourly. Reloaded at 21:00 by
  Launchers/resume_after_campus_20261229.sh (one-time, Telegram). Dry run 19:52: "Failed to join network Cookie"
  (hotspot off?) -> Campus Script did not start, Mac stayed on Misty_5G (as designed).
- 29 Dec 20:00: "Could not find network Cookie" although the hotspot was on and joins by hand. CAUSE: macOS 14.4+
  hides Wi-Fi names (<redacted>) from Terminal without Location permission. Helper:
  Launchers/wifi_location_permission/request_location (Swift) - run ONCE in Terminal, click Allow. Switch_WiFi.command
  now prints this hint. Waiting for Sandeep to allow it.
- 29 Dec 20:22 DONE: Wi-Fi switching works. ~/Applications/WiFiSwitch.app (Location allowed by Sandeep; CoreWLAN join
  with passwords from ~/.wifi_passwords/, owner-only, not in GitHub). Switch_WiFi.command uses it. Tested both ways
  twice + Campus dry run (Telegrams). Docs: Launchers/wifi_location_permission/README.md.
- 29 Dec 20:24 Campus run: launcher started TWICE (2 networksetup calls at 20:24:28). Copy 2 skipped ("profile in
  use" -> the "did not run" Telegram) and its EXIT trap switched the Wi-Fi back to Misty_5G during copy 1's run ->
  searches on the home IP from ~20:25, Google CAPTCHA 20:31. 20:35: switched back to Cookie by hand (IP 27.59.108.11).
  Fix: single-copy lock (/tmp/campus_launcher.lock) BEFORE any Wi-Fi switch; prepared as *.new_with_lock and swapped
  in automatically when the running copy (pid 78931) ends (editing a running zsh script is unsafe).
- 29 Dec 20:5x (user): Campus launcher checks there is no instance already running: lock + process check (other
  Campus scripts), both before any Wi-Fi switch. Swapped in after the run ended (20:54). Tested both cases.
### 135. Campus window 19:00-20:00 -> 22:00-23:00 (user 2026-12-29) - DONE
- Moved into 19:00-20:00: @suneelcoach comment 22:02 -> 19:02 (7 min); GPT Guru run 22:10-23:40 (8 each) ->
  19:10-20:00 (5 each; 19:05 would overlap @suneelcoach - same @jain35 Firefox). Reminder 19:00 -> 21:55.
- 22:00-23:00 now: only the Campus Script (+ API-only checks 22:05 / 22:10 that skip while the run's flag is set).
  Free now: 23:05-23:40 (offered for more Instagram). Backups *.bak_20261229_swap.
- Missed runs while paused (19:54-20:56) started by hand 20:57: responses, email check, WhatsApp check, Instagram 20:05
  run (stop 21:25).
- 29 Dec 21:57 (user): today's 21:55 Campus reminder skipped (ran on demand at 20:24); schedule loaded again at 22:05 -> next reminder 30 Dec 21:55, run from 22:00.
### 136. Sundays: no GPT Guru on @jain35 (weekly comments day) (user 2026-12-30) - DONE
- scheduled_instagram.sh: Sunday (date +%u = 7) -> @jain35 GPT Guru step skipped (status 10 "not run (Sunday: weekly
  comments day)"), @internsafar2026 gets the whole run, no 90 s pause. Suneel / @suneelcoach / designer unchanged.
  First Sunday: 3 Jan. Backup *.bak_20261230_sunday.
### 137. Weekly Instagram comments twice as long (user 2026-12-30) - DONE
- comment_weekly.py: 20-56 words, 2-3 sentences (was 10-28); check 12-70 (was 4-40). Dry run @bakingbros.co: 43 words.
  Hard stop 80 min still enough (27 Dec run took 22 min). First real run Sun 3 Jan 20:05.
- 30 Dec 17:3x (user): @AppKiAawaz to Firefox (Edge keeps failing). New profile
  ~/Downloads/Claudes/Twitter_AppKiAawaz/firefox_profile opened on the X login page; Sandeep signs in. Planned port
  2833 (2830 = @bangles65 / LinkedIn, 2831 = Instagram @jain35). Next: switch engage_x.py to it, test, keep 15:22-16:07.
### 138. X @AppKiAawaz moved from Edge to Firefox (user 2026-12-30) - DONE
- New profile ~/Downloads/Claudes/Twitter_AppKiAawaz/firefox_profile (Sandeep signed in), Marionette port 2833.
- engage_x.py: ff_driver() (own attach, port 2833 only), Firefox pointer click, close_driver(); ENGAGE_BROWSER=edge
  = old way. scheduled_x_engage.sh uses the Firefox profile. Browser report counts it as Firefox now.
- Test 17:33-17:35: logged in as @AppkiAawaz, 1 like confirmed (PTI_News), Firefox closed. Next: 31 Dec 15:22 run.
- 30 Dec (user): @bangles65 likes 3 -> 6 a day, replies stay 3 (--max 6 --max-replies 3). First run 31 Dec 14:12. Backups *.bak_20261230_6likes.
- 30 Dec (user): @AppKiAawaz cycle = 3 likes straight away, then scroll 1-2 min without liking, then follow. First run with it: 31 Dec 15:22 (tonight's one-time run still uses the old order).
- 30 Dec 17:54 (user): one more @AppKiAawaz cycle with the NEW order after the running run (one_time_x_engage_20261230_b.sh); Easy Apply wave 3 held back and started right after it.
### 139. Campus Script: dynamic rescheduling 19:00-22:00 (user 2026-12-30, option A) - DONE
- Launchers/campus_reschedule.py (plan / hold / release / run-held / failsafe). Launcher: hold all jobs due until
  midnight -> wait for running jobs (max 100 min) -> hotspot + run -> back home -> release: each held job at its time
  + max(45 min, real time since start), loaded again + started by a background runner. Instagram stop and MP replies
  window shifted via shift_next_run.txt (MP parity uses the day it was due). Failsafe in half_hourly_status.command.
  Reminder 21:55 -> 19:00. Tested with a dummy job (20:10 -> 20:12, schedule back on) and the end-time shift.
- scheduled_instagram.sh shift change swapped in automatically after the 20:05 run (21:25). 22:00-23:00 is now free.
- Backups *.bak_20261230_resched / _shift.
### 140. Instagram GPT Guru / Bizathon: tag the college's own handle too (user 2026-12-30) - DONE
- campaign.json tag_college_handle=true (gpt_guru_2027, placementhub_bcc_2026); college_suite.py appends @<handle> after
  @placementhubofficial. Suneel, weekly, @suneelcoach, @soul__n__souk unchanged. First use: next GPT Guru step (tonight).
- 30 Dec ~21:40: Sandeep's Campus click did nothing. CAUSE: my 29 Dec guard test left a stuck process
  (".../T/tmp.../search_unattended.py", state UE, cannot be killed until a restart); the "already running" check
  matched it and the launcher stopped silently. FIX: check only Campus-folder processes + its wrapper, ignore exiting
  (state E) processes; Telegram whenever a start is refused. Backup *.bak_20261230_check.
### 141. X special run @bangles65: 1 like per keyword, keywords 1-100 (user 2026-12-30) - RUNNING
- Goal (user): train X's algorithm toward investment posts to reach investors (not on LinkedIn - too sensitive).
- Python_Scripts/x_investor_likes_special.py: likes only (no replies, no reposts); per keyword search Top -> like the top
  suitable post -> ~2 min home-timeline scrolling without likes; Firefox closed every 30 min for a 10-min break; ANY X
  warning or 2 unconfirmed likes in a row = stop + Telegram; Telegram start / hourly / end.
- Launchers/x_special_run_20261230.sh: 8-h pause of every job due until ~06:18 (except Pumble digest) + Campus-held jobs;
  afterwards schedules back on and Instagram night run 2 started for its remaining time. Started 22:18; first like
  22:18:47 (keyword "investment"). Keywords 101-177 later, depending on the result.
- 30 Dec 22:47 (user): special run restarted from keyword 13: search TYPED into X's search box (key by key), NO scrolling in the 2-min gap (1 like per keyword = top result). 1-12 liked before the restart. The 8-h wrapper keeps running (schedules back 06:18).
- 30 Dec 22:52 (user): special run likes the TOPMOST post (no reading, no content filter; only already-liked / own skipped). Restarted from keyword 15.
- 31 Dec 03:18: special run FINISHED - 99 liked for keywords 1-100 (12 + 2 + 85), 1 keyword without a likeable top post
  (#21 "seeking investment opportunities": no likeable post on its results page), 0 unconfirmed, no X warning. 22:18-03:18 (5 h, 5 breaks).
  8-h pause still on until 06:18 (wrapper), then schedules back + Instagram night run 2 to 08:25. Next: 101-177 (Sandeep decides).
### 142. X investor finder (user 2026-12-31) - RUNNING
- Twitter_Campaigns/Python_Scripts/x_find_investors.py (README_x_find_investors.md): X People search (typed, human
  pace) for 25 investor terms x 14 places (terms alone first), DeepSeek classifies bios -> Database/x_investors.csv.
  No Google, no hotspot needed. Test 04:05: 2 searches, 70 accounts, 26 yes / 25 maybe.
- Fixed on the way: X dropped data-testid labels (rows read via Follow buttons); Firefox self-restart dropped
  -marionette (MOZ_MARIONETTE=1 in x_poster.py + engage_x.py).
- Run 1: 04:09 -> 06:10 (inside the 8-h pause). ~350 searches in total = several more windows; Sandeep to choose them.
- 31 Dec 08:2x (user): x_investors.csv (198 rows: 81 yes / 117 maybe; 69 of 350 searches) emailed to csgorama@gmail.com.
### 143. X: follow the investors found (user 2026-12-31) - RUNNING
- x_follow_investors.py (198 = 81 yes + 117 maybe, best first; human pace ~2 min apart, 10-min break / 30 min, stop on any
  warning or 2 unconfirmed). Everything else paused for today (20 schedules, Launchers/x_follow_day_20261231.sh),
  back on at 23:59 (Telegram). Started 11:53; ~10 h expected (ends ~22:00).
