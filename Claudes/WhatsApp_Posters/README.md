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
| Schedule | **6 separate runs a day, ONE message each** (user 2026-12-24: WhatsApp is sensitive): 09:00, 10:45, 12:30, 14:15, 16:00, 17:45 (`com.sandeep.whatsapp.posters.6xdaily` -> `helper_scripts/whatsapp_posters_6xdaily.command` -> `/Volumes/Seagate/Launchers/scheduled_whatsapp_posters.sh`); each run stops within 40 min, is skipped if it cannot start within 20 min; daily cap 6 (`DAY_LIMIT`). Change counts only in that wrapper (`RECIPIENTS`, `DAY_LIMIT`) |
| Pace | one recipient per run (about 1 h 45 min between messages); 20-45 s before the portfolio message |
| By hand | `Send_WhatsApp_Real.command` (real, `RECIPIENTS` at the top); `python3 send_posters.py --test 9860090620` (test to Sandeep's phone) |
| Python | `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3` |

## PLANNED: personalised message (user 2026-12-24) - NOT built yet
Start only **after the Campus Script runs stably on mobile data** (first run on mobile data: 25 Dec 2026), and after
the current two sessions are stable. Then increase the number of messages.

Two use cases, chosen per recipient:

| Data in the CSV for this contact | Template |
|---|---|
| **Reliable person name AND college name** | personalised: salutation **"Dear Professor <Name>,"** (always "Professor" - never Mr / Ms / Dr, so the gender is never guessed) and the college name in the text |
| Name or college missing / not reliable (e.g. "Harsh .", "and Internship Cell, Shivaji College") | the generic template as today: "Dear Sir/Ma'am," and no college name |

To decide when building it: what counts as "reliable" (e.g. a real first + last name, a college name that is a real
institution name, not a fragment), the second template file, and a test to 9860090620 with both versions.

## History
- 22 Dec: first real message (Rajesh Chopra, Govt. Polytechnic Shergarh, Kaithal); schedule 18:00, 5 a day.
- 23 Dec: 3 per session, two sessions (11:30 + 18:00); typing fixed (WhatsApp box = Lexical editor); portfolio link as
  a separate message; "A very Happy New Year to you." after the salutation.
- 24 Dec (later): 6 separate runs of ONE message each, 09:00-17:45 (the 11:30 / 17:00 sessions of 3 removed).
- 24 Dec: 11:30 session had never run (wrong helper file name in its plist) - fixed; 18:00 session moved to 17:00
  (19:00-24:00 kept for the on-demand mobile-data runs); re-attach to Edge between messages (a dropped connection
  ended the run after 1 message).
