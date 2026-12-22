#!/bin/zsh
# Double-click: stop the Kimi CadraThon run (posters already saved stay in output/posters/).
if pgrep -f "retry_kimi.py" >/dev/null; then
  pkill -f "retry_kimi.py"; pkill -f "make_design_poster.py --input prompts/cadrathon_"
  sleep 2
  echo "$(date '+%Y-%m-%d %H:%M:%S')  [main] stopped by hand (Stop_Kimi.command)" >> "/Volumes/Seagate/Claudes/KimiStudio/logs/retry_kimi.log"
  echo "Kimi run stopped."
else
  echo "No Kimi run is going."
fi
ls -1 /Volumes/Seagate/Claudes/KimiStudio/output/posters/Cadrathon_kimi_*_portrait.png 2>/dev/null | sed 's#.*/#Poster: #'
