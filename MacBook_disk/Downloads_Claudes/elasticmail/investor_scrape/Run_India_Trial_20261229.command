#!/bin/zsh
# 2026-12-29 TRIAL (user: "give it a try without the hotspot"): India only, 10 NEW search phrases x 10 cities
# = 100 searches on the same engines (Seznam / Brave / Mojeek), home Wi-Fi, human pace (6-15 s), one worker.
# Then the usual steps: DeepSeek sorting, second pass on investors' own sites, outreach list rebuilt.
# At the end: a Telegram with what the trial added. Hard stop 6 h. Resume-safe (run again to continue).
cd ~/Downloads/Claudes/elasticmail/investor_scrape || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.13/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin${PATH:+:$PATH}"
LOG="logs/india_trial_20261229_$(date +%H%M).log"
exec > >(tee -a "$LOG") 2>&1
source /Volumes/Seagate/Launchers/hard_stop.sh; hard_stop_watchdog 360
DB=India/data/investors_india.db
before_orgs=$(sqlite3 $DB "select count(*) from companies"); before_cls=$(sqlite3 $DB "select count(*) from classification where class in ('investor','incubator')")
before_rows=$(($(wc -l < investors_outreach.csv) - 1))
echo "=== $(date '+%F %T') India trial start: orgs $before_orgs, investors+incubators $before_cls, outreach rows $before_rows"
PY=/Users/sandeepjain/Downloads/Claudes/.venv/bin/python
CPY=/Library/Frameworks/Python.framework/Versions/3.13/bin/python3
( cd India && caffeinate -i $PY -u scrape.py --config config_trial_20261229.json )
caffeinate -i $CPY -u shared/classify_investors.py "$PWD/$DB"
caffeinate -i $PY -u shared/deep_crawl.py India
caffeinate -i $CPY -u shared/build_outreach_list.py
after_orgs=$(sqlite3 $DB "select count(*) from companies"); after_cls=$(sqlite3 $DB "select count(*) from classification where class in ('investor','incubator')")
after_rows=$(($(wc -l < investors_outreach.csv) - 1))
done_q=$(sqlite3 $DB "select count(*) from search_queries where industry in (select value from json_each(readfile('shared/investor_types_trial_20261229.json'))) and status='done'" 2>/dev/null)
msg="India trial (10 new phrases x 10 cities, home Wi-Fi): searches done ${done_q:-?}/100
New organisations: $((after_orgs - before_orgs))
New real investors / incubators: $((after_cls - before_cls))
Outreach list: $before_rows -> $after_rows addresses (+$((after_rows - before_rows)))
Log: $LOG"
echo "$msg"
/usr/bin/python3 -c 'import sys; sys.path.insert(0,"/Volumes/Seagate/Claudes/shared"); from ntfy_gate import _telegram; _telegram("Investor scrape trial - done", sys.argv[1])' "$msg"
