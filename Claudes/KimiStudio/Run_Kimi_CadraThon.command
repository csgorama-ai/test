#!/bin/zsh
# Double-click: ask Kimi (NVIDIA) for the CadraThon poster designs A, B and C, and keep trying until all three are
# done (2026-12-21). One request to NVIDIA at a time. Runs in the background: closing this window does NOT stop it.
# Stop: double-click Stop_Kimi.command.   Posters: output/posters/Cadrathon_kimi_<A|B|C>_<HH-MM>_portrait.png
# Optional: pass options, e.g. "--only A" or "--every 10" (Terminal: ./Run_Kimi_CadraThon.command --only A).
cd "/Volumes/Seagate/Claudes/KimiStudio" || { echo "Seagate disk not connected"; read -k1; exit 1; }
if pgrep -f "retry_kimi.py" >/dev/null; then
  echo "Kimi run is already going. Showing its log (Ctrl-C closes the view only)."
else
  source .venv/bin/activate
  nohup caffeinate -i python3 retry_kimi.py --until-done "$@" > retry.out 2>&1 &
  echo "Kimi run started (PID $!): variants A, B, C one after another, until done."
  sleep 3
fi
echo "Log: logs/retry_kimi.log   Posters: output/posters/"
echo "------------------------------------------------------------"
tail -n 20 -f logs/retry_kimi.log
