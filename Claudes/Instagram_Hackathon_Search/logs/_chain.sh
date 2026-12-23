#!/bin/zsh
cd /Volumes/Seagate/Claudes/Instagram_Hackathon_Search
while pgrep -f "search_hackathons.py --max 50" >/dev/null; do sleep 20; done
sleep 30
f=$(ls -t data/hackathons_*.csv | grep -v _clean | head -1)
echo "$(date '+%H:%M:%S') comment run on $f"
caffeinate -i /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 -u comment_gpt_guru.py --csv "$f"
