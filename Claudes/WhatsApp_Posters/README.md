# WhatsApp_Posters: GPT Guru message to college contacts (WhatsApp Web)

Sends the GPT Guru contest message, **text only**, to college contacts (TPOs, placement cells, staff) from the
Campus Script's cleaned CSV. Sandeep sends the poster himself. Started 2026-12-22.

## How it runs
| What | Detail |
|---|---|
| Browser | Microsoft Edge, own profile `~/Downloads/Claudes/WhatsApp_Posters/edge_profile`, port 9244, linked by QR to Sandeep's WhatsApp |
| Input | `Campus_Hiring_Drive_LinkedIn/csv/campus_contacts_clean.csv` (fixed name, written by the Campus Script). Only Record Type = College, Phone Status = available-mobile; never Sandeep's own numbers (9860090620, 7249072620) |
| Messages | 1) `posters/GPT_Guru_message.txt` (main text), 2) `posters/GPT_Guru_followup.txt` ("PlacementHub Founder portfolio: <Wix link>") as a separate message, so WhatsApp shows its link preview |
| Typing | one character at a time (60-140 ms) via the browser's text input (WhatsApp's box ignores Selenium keys); clear / send keys with Edge brought to the front |
| Database | `data/sent.db`, table `sent` - nobody gets the message twice; 3 failed tries on a number = it is skipped. `Show_Who_We_Sent_To.command` / `--report` lists who got it |
| Schedule | **7 separate runs a day, ONE message each** (user 2026-12-25; was 6): 08:30, 10:03, 11:35, 13:08, 14:40, 16:13, 17:45 (`com.sandeep.whatsapp.posters.6xdaily` -> `helper_scripts/whatsapp_posters_6xdaily.command` -> `/Volumes/Seagate/Launchers/scheduled_whatsapp_posters.sh`); each run stops within 40 min, is skipped if it cannot start within 20 min; daily cap 7 (`DAY_LIMIT`). Change counts only in that wrapper (`RECIPIENTS`, `DAY_LIMIT`) |
| Pace | one recipient per run (about 1 h 45 min between messages); 20-45 s before the portfolio message |
| By hand | `Send_WhatsApp_Real.command` (real, `RECIPIENTS` at the top); `python3 send_posters.py --test 9860090620` (test to Sandeep's phone) |
| Python | `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3` |

## Input: the cumulative Campus file
`/Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn/csv/campus_contacts_clean.csv`. Every Campus run writes a fresh file that carries all existing data forward (each contact is updated or inserted, never dropped), see the Campus README, "Rule: every run adds to the existing data". New contacts join the queue automatically; numbers in `data/sent.db` are never messaged twice.

## Two message templates (built 2026-12-25, user)
| Name in the CSV | Template | Salutation |
|---|---|---|
| A person's name | `posters/GPT_Guru_message_named.txt` | **"Dear Professor <Name>,"** (always "Professor", so no gender is guessed) |
| No name, or not a person (e.g. "Training and Placement Cell", "SBS Prospects", "IIIT UNA") | `posters/GPT_Guru_message.txt` | "Dear Sir/Ma'am," |

- The rule is `person_name()` in `send_posters.py`: titles (Dr., Prof., Mr., Ms. ...) and anything in brackets are
  dropped; 1-4 words of letters only (initials like "V.K." allowed); no digits; no organisation words (placement,
  cell, office, college, university, campus, team, HR, TPO ...) and no acronyms (IIT, NIT, BITS, SBS ...). An
  all-caps name is written normally ("RAJESH CHOPRA" -> "Rajesh Chopra").
- Both files hold the same text except the salutation line. **Edit both** when the message changes.
  The named file keeps the placeholder `{name}`.
- The log shows the greeting used for each message; `sent.message_file` records which template was used.
- The college name is not added to the text (user 25 Dec: Professor + name only).

## A failed send is RETRIED in a later cycle, no draft is kept (user 2026-12-27)
User: a draft does not help - it cannot be sent from the phone, and the Edge is closed when Sandeep is back. Now a
failed send clears its draft and stays `failed`, so a later cycle tries the number again (at most 3 tries per number;
`failed_draft` rows, caused by the draft bug, do not count). No more `draft_left` and no "draft left" Telegram.
If an old draft cannot be cleared (27 Dec, Arpit Upadhyay: the whole draft was selected, but Backspace is dropped while
Edge is not the front window), the script types over the selected draft (`Input.insertText` arrives even then). The
typed-text check still has to match before Enter is pressed.
27 Dec: Arpit Upadhyay (CSJM University) and Aditya Kumar (IIIT Una) put back in the queue (Aditya first, Arpit second).
Backups: `send_posters.py.bak_20261227_draft`, `data/sent.db.bak_20261227_draft`.

## Until 27 Dec: a failed send kept its draft (user 2026-12-25)
When a message fails after typing has started, the typed text is **left in the chat** (WhatsApp shows "Draft:" in the
chat list) so Sandeep can check it and send it by hand. The row gets status **`draft_left`**, and that number is
**never retried** by the script (no double message after a manual send). A Telegram ACTION line says a draft was left.
At the start of a new send, an old draft in a chat that is NOT `draft_left` (e.g. from an interrupted run) is still
cleared and the message typed fresh.
- **Drafts exist only in the Mac's WhatsApp Edge** (WhatsApp Web keeps drafts in that browser; they do NOT appear on
  the phone). To send one by hand, open the WhatsApp Edge on the Mac (profile `~/Downloads/Claudes/WhatsApp_Posters/edge_profile`).
- 25 Dec: Aditya Kumar (IIIT Una) marked `draft_left` (draft not found by Sandeep on the phone - see above).
  Neha Kangotra (Lovely Professional University): full draft put by `_probe/put_draft.py`, sent by hand from the Mac.

## Trivial wording changes per message (user 2026-12-26)
Each real message gets 3-5 TRIVIAL edits by DeepSeek (`vary_message.py`: a synonym, a small reorder, punctuation),
so no two messages are byte-identical. Example: "take part" <-> "participate", "develop" -> "build", "reach" -> "arrive at".
The edit is checked; if anything important changed, the ORIGINAL text is sent instead:
title line and "Dear ..." greeting unchanged; every link, email, number and amount unchanged; same *bold* markers;
no characters the browser cannot type; length within 6 %; similarity 0.90-0.995.
The log shows `wording: varied by DeepSeek (similarity 0.98) - <old> -> <new>` or `wording: original text (<reason>)`;
`sent.message_file` ends in "varied". The portfolio-link message is not changed.
Try it without sending: `python3 vary_message.py` (3 samples, 10 s apart). Key: Twitter_Campaigns/shared/keysai/deepseek_key.json.

## Saving the contact after a sent message (built 2026-12-25, user)
After every SENT message (real runs only), `save_contact()` saves the number in WhatsApp: chat header -> Contact info ->
**Add** -> First name = **the college name**, Last name = **(the person's name)** when `person_name()` finds a reliable one,
then **Save contact**. Example: "ICFAI University, Ranchi, Jharkhand (Shreya Kumari)".
- Not saved (logged): no college name in the CSV ("not clear"), or the number is already a contact (no Add button).
- "Sync contact to phone" is left OFF (WhatsApp's default): the contact is saved in WhatsApp only, not in the phone's
  address book. Change it only if Sandeep asks.
- Typed key by key; success = WhatsApp's "... was added to your contacts" notice (screenshot `contact_saved`).
- A failed save never affects the message: the log line is "contact: NOT saved (...)".
- Probe: `_probe/_probe_add_contact.py` (opens the form, saves nothing); one-off save for an earlier recipient:
  `python3 _probe/_test_save_contact.py <10-digit number>`.

## Old drafts in a chat (fixed 2026-12-25)
An interrupted run can leave the typed message as an unsent draft. Cmd+A + Backspace did not clear it.
`cdp_clear()` now puts the cursor at the end, types one space, selects the whole box with the page selection and
presses Backspace (probe `_probe/_probe_focus.py`: 798 chars -> 0).

## History
- 26 Dec: trivial DeepSeek wording changes for every message (vary_message.py).
- 25 Dec: 7 runs a day, spread evenly 08:30-17:45: 08:30, 10:03, 11:35, 13:08, 14:40, 16:13, 17:45 (DAY_LIMIT 7). Each run still sends ONE message, max 40 min.
- 25 Dec: the WhatsApp Edge starts with a small cache (50 MB disk, 10 MB media) after macOS flagged it for disk writes at 14:17 and the automation link dropped; every drop now logs a `diag:` line.
- 25 Dec: contact saved after each sent message (college name + person); Shreya Kumari saved as the first test.
- 25 Dec: two templates (named / generic); old-draft clearing fixed; Shreya Kumari sent on retry 12:10.
- 22 Dec: first real message (Rajesh Chopra, Govt. Polytechnic Shergarh, Kaithal); schedule 18:00, 5 a day.
- 23 Dec: 3 per session, two sessions (11:30 + 18:00); typing fixed (WhatsApp box = Lexical editor); portfolio link as
  a separate message; "A very Happy New Year to you." after the salutation.
- 24 Dec (later): 6 separate runs of ONE message each, 09:00-17:45 (the 11:30 / 17:00 sessions of 3 removed).
- 24 Dec: 11:30 session had never run (wrong helper file name in its plist) - fixed; 18:00 session moved to 17:00
  (19:00-24:00 kept for the on-demand mobile-data runs); re-attach to Edge between messages (a dropped connection
  ended the run after 1 message).

## Contacts without a college name (fixed 2026-12-29)
From 28 Dec 16:13 five contacts were messaged but not saved ("no college name": the CSV row had no College).
`contact_name()` now falls back to: First name = the person / page name, Last name = (email domain), e.g.
"Vijay Kumar S (dsu.edu.in)"; no domain for gmail / yahoo / outlook. The name typing also (1) focuses the box and
checks it has the cursor (the last name had gone into the First name box), (2) types over a pre-filled profile name
that cannot be deleted (WhatsApp filled one in Telugu). The 5 missed contacts were saved by
`_backfill_contacts_20261229.py` (29 Dec 12:22-12:33, all confirmed, synced to the phone). Backup `send_posters.py.bak_20261229_contact`.
