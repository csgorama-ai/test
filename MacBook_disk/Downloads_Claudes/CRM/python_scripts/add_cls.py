"""Obsolete one-shot patcher.

Scrapers now use console_progress.py:
  beep every 20 records, clear every 50 console lines, speak pending % every 500 lines.
Do not re-run this script — it would inject the old every-100-records clear logic.
"""

print(
    "add_cls.py is obsolete. Progress UX lives in console_progress.py "
    "(beep/20 records, clear/20 lines, speak pending%/500 lines)."
)
