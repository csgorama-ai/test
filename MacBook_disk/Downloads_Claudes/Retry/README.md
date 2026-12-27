# Retry: scratch pad of Windows screen-automation scripts for a "Kimi" auto-continue bot (parked)

## What it does
Everything sits in the inner `Retry/Retry/` folder, a git repo (`.git`, `git.txt`). It has many short Python variants (`A.py` to `Z.py`, `kimi.py`) that use pyautogui, OpenCV, pytesseract and pygetwindow to find on-screen buttons and click them, so a Kimi chat keeps continuing. The scripts use `winsound`, `ctypes.windll` and `C:\Program Files\Tesseract-OCR`, so they are written for Windows. Its own `readme.txt` calls it a disposable scratch pad for UI-automation debugging.

## Status
Parked, Windows-only. No LaunchAgent, `/Volumes/Seagate/Launchers/*.sh` or helper script references it. Last changed 17 Dec 2026. The git history shows pushes in May to June 2026.

## Main files (inside `Retry/Retry/`)
| Path | What it is |
|---|---|
| `T.py` | Run by `run_kimi_bot.bat` ("Kimi Auto-Continue bot") |
| `V.py`, `W.py` | Run by `runv.bat` and `runw.bat` (`W.py.bak` is a backup) |
| `A.py`, `U.py`, `X.py`, `Y.py`, `Z.py` | Other lettered experiments |
| `kimi.py` | Kimi button-finder variant |
| `run_kimi_bot.bat`, `runv.bat`, `runw.bat` | Windows launchers |
| `readme.txt` | Original purpose notes |
| `debug/` (about 225 files), `debug_full.png`, `debug_blue_*.png` | Debug screenshots |
| `logs/` | About 19 files, including `git_push_*.touch` markers |
| `Cleanup_Cache_Temp.command` | Cache cleanup, in the outer folder |

No configs or secrets seen. About 530 files in total.

## How to run
Windows only: double-click `run_kimi_bot.bat`, `runv.bat` or `runw.bat`. They `cd` to their own folder first. Not runnable on the Mac as written. The `KimiStudio` project in `/Volumes/Seagate/Claudes` has its own `retry_kimi.py`; whether it replaces this is unclear.
