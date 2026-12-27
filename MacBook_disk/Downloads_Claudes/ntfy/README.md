# ntfy: ntfy.sh push notifier for older MacBook scripts (stopped 2026-12-13)

A small notifier that posted phone push alerts through ntfy.sh. `ntfy_notify.py` has `notify(title, message)` and a CLI
(`--test`, `--title`, `--message`, `--tags`). `run_helpers.sh` is a shell wrapper: `run_notified "Label" -- cmd ...` sends a start and a finish
message around any command (with `caffeinate`).

## Status
**Helper, push alerts stopped 2026-12-13.** Telegram through `/Volumes/Seagate/Claudes/shared/ntfy_gate.py` replaced them. `ntfy_notify.py` now sends through
that gate (it imports `gate_send`), so it no longer reaches the ntfy server directly. `run_helpers.sh` is **still sourced**: 13 files in
`~/Downloads/Claudes/elasticmail` reference it (e.g. the `Run_Colleges_*.command` launchers in `India/colleges`), so do not delete it.
Not scheduled. (The launchd job `com.sandeep.ntfy.queue.hourly` is the gate's queue flush, not this folder.) `ntfy_config.json` still says `enabled: true`.

## Main files
| Path | What |
|---|---|
| `ntfy_notify.py` | Notifier module / CLI; sends via the shared gate |
| `run_helpers.sh` | `ntfy_ping` and `run_notified` shell functions |
| `ntfy_config.json` | Settings: enabled, server, topic, token, device_label. Token is in this file, not shown |
| `Cleanup_Cache_Temp.command` | Standard cache cleanup |

## How to run
Mac: `python3 ntfy_notify.py --test`; in a launcher: `source "/Users/sandeepjain/Downloads/Claudes/ntfy/run_helpers.sh"`. No Windows version.

## Pair on both disks
No copy on the Seagate disk. The gate that replaced it is `/Volumes/Seagate/Claudes/shared/ntfy_gate.py`.
