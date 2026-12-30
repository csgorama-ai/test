# Commands for every project (run by hand)
Central list (user 2026-12-26). Copy a line into Terminal. Times and schedules: `README.md` section 4.
Every scheduled job can be started by hand with the same command launchd uses (its log goes to
`/Volumes/Seagate/Launchers/logs/<wrapper name>.log`; it waits for other jobs and has its own hard stop).
**Human speed and the "one job at a time" rules still apply** - do not start a job while its scheduled run or
another job on the same site / browser is running. When a project or schedule changes, this file is updated too.

## On demand (no schedule)
| What | Command |
|---|---|
| Wi-Fi: switch HOME broadband <-> MOBILE hotspot (double-click = the other one; checks the internet, shows the new public IP) | `/Volumes/Seagate/Launchers/Switch_WiFi.command` (or `... home` / `... mobile` / `... status`) |
| **Campus Script** (Google searches for campus / TPO LinkedIn posts; turn the phone hotspot 'Cookie' ON first - the script switches the Wi-Fi to it and back to Misty_5G itself; close any Campus Edge window; the CSV comes on Telegram and by email to placementhub.support@gmail.com; time 22:00-23:00, the launcher stops itself after 60 min) | `cd /Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn && ./Run_Campus_Script_OnDemand.command` |
| Campus: retry all 8 searches for the same days (reset the session state) | `rm /Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn/09_Full_Automation/run_state.json` |
| Campus: open its Edge (e.g. to sign in to Google / fix SingleFile) | `"/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" --user-data-dir="$HOME/Downloads/Claudes/Campus_Hiring_Drive/edge_profile" --remote-debugging-port=9333 --no-first-run &` |
| Campus: rebuild the clean contacts CSV only | `cd /Volumes/Seagate/Claudes/Campus_Hiring_Drive_LinkedIn/10_Clean_Contacts_CSV && python3 clean_contacts.py` |
| Poster with Kimi (DeepInfra), free design, PNG only | `cd /Volumes/Seagate/Claudes/KimiStudio && .venv/bin/python make_svg_poster.py --brief prompts/<brief>.txt --out output/posters/<name> --png-only` |
| Poster, two variants (with / without a `<g id="signature">` group) | add `--drop-group-variant signature` to the line above |
| Telegram bot chat: delete everything < 48 h now | `cd /Volumes/Seagate/Claudes/Telegram_Bot_Cleanup && python3 clear_bot_chat.py --span 600` |
| WhatsApp: who is next in the queue (sends nothing) | `cd /Volumes/Seagate/Claudes/WhatsApp_Posters && python3 send_posters.py --list-real` |
| WhatsApp: who got the message (report + CSV) | `cd /Volumes/Seagate/Claudes/WhatsApp_Posters && python3 send_posters.py --report` |
| WhatsApp: preview the trivial wording changes (DeepSeek, sends nothing) | `cd /Volumes/Seagate/Claudes/WhatsApp_Posters && python3 vary_message.py` |
| WhatsApp: put the full message into ONE chat as a draft (never sends) | `cd /Volumes/Seagate/Claudes/WhatsApp_Posters && python3 _probe/put_draft.py <10-digit number>` |
| WhatsApp: save one earlier recipient as a contact | `cd /Volumes/Seagate/Claudes/WhatsApp_Posters && python3 _probe/_test_save_contact.py <10-digit number>` |
| Instagram Suneel campaign: preview one comment (posts nothing) | `cd /Volumes/Seagate/Claudes/Instagram_College_Comments/src && python3 _preview_suneel.py` |
| Instagram @suneelcoach / @soul__n__souk comment, dry run | `cd /Volumes/Seagate/Claudes/Instagram_Designer_Comments && python3 comment_designer.py --target suneelcoach --dry-run` (no `--target` = @soul__n__souk) |
| Instagram: open the @jain35 Firefox (close it again before the next run) | `/Applications/Firefox.app/Contents/MacOS/firefox -no-remote -profile /Volumes/Seagate/Claudes/shared/firefox_profile_jain35 https://www.instagram.com/ &` |
| X @bangles65 likes, dry run (finds posts, likes nothing) | `cd /Volumes/Seagate/Claudes/Twitter_Campaigns/Python_Scripts && python3 like_founders.py --dry-run` |
| LinkedIn likes, dry run | `cd "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79" && python3 src/like_founder_posts.py --dry-run` |
| LinkedIn Easy Apply: one wave now (1-4) | `/bin/zsh "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/src/run_single_wave.sh" 2` |
| Log cleanup, count only | `python3 /Volumes/Seagate/Launchers/cleanup_logs.py --dry-run` |
| GitHub backup now (incl. the MacBook-disk copy) | `/bin/zsh /Volumes/Seagate/Launchers/github_backup/mirror_macbook.sh && python3 /Volumes/Seagate/Launchers/github_backup/backup_seagate_to_github.py` |
| GitHub: stage + key scan only, no upload | `python3 /Volumes/Seagate/Launchers/github_backup/backup_seagate_to_github.py --check` |
| Pause / resume the running email campaign | `pkill -STOP -f send_emails.py` / `pkill -CONT -f send_emails.py` |
| All loaded schedules | `launchctl list \| grep com.sandeep` |

## Scheduled jobs (same command as launchd)
| Job (launchd `com.sandeep.` + ...) | Command |
|---|---|
| WhatsApp message to one college contact (`whatsapp.posters.6xdaily`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_whatsapp_posters.sh` |
| WhatsApp new-message check (`whatsapp.alerts.hourly`) | `/bin/zsh "/Volumes/Seagate/Claudes/WhatsApp_New_Message_Alerts/Check_WhatsApp_New_Messages.command"` |
| Instagram GPT Guru comments, both accounts (`instagram.college.*`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_instagram.sh <comments each> 0 <stop HH:MM>` e.g. `... 6 0 03:00` |
| Instagram Suneel campaign, @jain35 (`instagram.suneel.daily2030`) | `IG_CAMPAIGN=suneel /bin/zsh /Volumes/Seagate/Launchers/scheduled_instagram.sh 1 0 22:00` |
| Instagram @suneelcoach daily comment (`instagram.suneelcoach.daily1050`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_suneelcoach_comment.sh` |
| Instagram @soul__n__souk daily comment (`instagram.designer.daily1200`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_designer_comment.sh` |
| Instagram weekly comments, 12 accounts (`instagram.weekly.sun1220`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_weekly_instagram_comments.sh` |
| LinkedIn Easy Apply wave N (`linkedin.easyapply.daily0700` / `.wave2-4`) | `/bin/zsh "/Users/sandeepjain/Downloads/Claudes/Firefox LinkedIn_JobsAutomation_Sandeep_79/src/run_single_wave.sh" <1-4>` |
| LinkedIn likes (`linkedin.likes.daily0315`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_linkedin_likes.sh` |
| Naukri apply: jain35 / Gomathy / Milind (`naukri.*`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_naukri.sh sandeep` (or `gomathy` / `milind`) |
| X @bangles65 likes + replies (`twitter.bangleslikes.daily2310`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_bangles_likes.sh` |
| X @bangles65 MP replies (`twitter.mpreplies.*`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_mp_replies.sh 13:50` |
| X @bangles65 InternSafar tweets, weekly (`twitter.internsafar.daily1230`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_twitter.sh 12:16` |
| X @AppKiAawaz likes + follows (`twitter.appkiaawaz.engage.daily2215`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_x_engage.sh` |
| Inbox Hiring Emailer (`inbox.hiring.daily1630`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_inbox_hiring.sh` |
| Email check + questions (`email.actions.twicedaily`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_email_actions.sh` |
| Job responses (`responses.every2h`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_responses.sh` |
| "Email reply needed" (`responses.emailreply.daily2105`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_email_reply_needed.sh` |
| Gmail clean-up of job mails (`gmail.archive.daily2130`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_archive_job_mails.sh` |
| Pumble digest (`pumble.digest.daily0545`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_pumble_digest.sh` |
| Telegram joined-chat cleanup (`telegram.cleanup.daily2200`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_telegram_cleanup.sh` |
| Telegram bot chat: messages older than 24 h (`telegram.botcleanup.daily0930`) | `/bin/zsh /Volumes/Seagate/Launchers/scheduled_bot_cleanup.sh` |
| Browser performance report, last 24 h (`browser.report.daily0905`; `--dry-run` = print only, `--hours N`) | `python3 /Volumes/Seagate/Launchers/browser_report_daily.py --dry-run` |
| Cache + log cleanup, weekly (`cleanup.caches.daily0400`) | `/bin/zsh /Volumes/Seagate/Launchers/cleanup_caches_daily.sh` |
| GitHub backup (`github.backup.daily1100`) | see "GitHub backup now" above |
| Failure report (`failure.report.daily0900`) | `python3 /Volumes/Seagate/Launchers/daily_failure_report.py` |
| Status (`status.halfhourly`) | `python3 /Volumes/Seagate/Launchers/half_hourly_status.py` |
| Telegram retry queue (`ntfy.queue.hourly`) | `python3 /Volumes/Seagate/Claudes/shared/ntfy_gate.py` |
| 21:55 Campus reminder (`campus.reminder.daily1900`) | `/bin/zsh ~/Downloads/Claudes/helper_scripts/campus_reminder_daily1900.command` |

## Windows laptop (not run from the Mac)
ATS (Workday, ADP, Breezy, guest ATS, job portals, Naukri external links) and the LinkedIn Job Search via Google run on
the Windows 10 laptop - see `/Volumes/Seagate/README_WINDOWS.md` and the laptop's own setup.
