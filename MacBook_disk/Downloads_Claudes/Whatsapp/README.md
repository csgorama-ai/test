# Whatsapp (MacBook): empty skeleton of the old WhatsApp / RCS project

Empty folders (0 B) left from the 2026-12-06 move to the Seagate disk. The code, databases and contact files of the old WhatsApp /
RCS / SMS campaign tools are in `/Volumes/Seagate/Claudes/Whatsapp` (see its README).

## Status
**Archived / data only (empty).** Not scheduled. RCS sending is STOPPED since 2026-12-22.

## Contents
| Path | What |
|---|---|
| `Launchers/` | Empty |
| `RCS/Launchers/7249072620`, `8275472153`, `9860090620` | Empty folders, one per phone number |
| `RCS/user_data_sms`, `user_data_sms_8275472153`, `user_data_sms_9860090620` | Chrome browser-profile folders for Google Messages for Web (not inspected) |
| `user_data/` | Chrome browser-profile folder for WhatsApp Web (not inspected) |
| `Cleanup_Cache_Temp.command` | Standard cache cleanup |

Some old Seagate scripts and `.bat` files still use paths under `/Users/sandeepjain/Downloads/Claudes/Whatsapp` (e.g. the DB path in `import_iic_numbers.py`), so the folder is kept.

## How to run
Nothing to run.

## Pair on both disks
- Live copy: `/Volumes/Seagate/Claudes/Whatsapp` (scripts, 3 trackers, contact CSVs, working browser profiles). The live RCS sender is `Mumbai_Colleges_RCS` on the Seagate disk.
- This copy: only empty folders and Chrome profile shells (not inspected). Safe to ignore.
