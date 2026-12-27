#!/bin/zsh
# Wait until ~07:00 IST (after LinkedIn Easy Apply UTC-midnight reset ≈ 05:30 IST),
# then run the double-prove cycles (force-apply=1 on Wave 1 only).
# Prefer the LaunchAgent for durable daily runs; this script is for one-shot overnight arming.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 - <<'PY'
from datetime import datetime, timezone, timedelta
import time

IST = timezone(timedelta(hours=5, minutes=30))
now = datetime.now(IST)
# ~07:00 IST — after daily Easy Apply reset (~05:30 IST / 00:00 UTC).
target = now.replace(hour=7, minute=0, second=0, microsecond=0)
if target <= now:
    target += timedelta(days=1)
secs = max(0, int((target - now).total_seconds()))
print(
    f"WAIT_UNTIL_DAILY_RESET {now.strftime('%Y-%m-%d %H:%M:%S')} → "
    f"{target.strftime('%Y-%m-%d %H:%M:%S')} ({secs}s / {secs/3600:.2f}h)",
    flush=True,
)
end = time.time() + secs
while True:
    left = end - time.time()
    if left <= 0:
        break
    chunk = min(1800, left)
    time.sleep(chunk)
    rem = max(0, int(end - time.time()))
    print(
        f"WAIT_HEARTBEAT remaining={rem}s (~{rem/3600:.2f}h) at "
        f"{datetime.now(IST).strftime('%H:%M:%S')}",
        flush=True,
    )
print(f"DAILY_RESET_REACHED {datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
PY

echo "ARMED_DOUBLE_CYCLE $(date '+%Y-%m-%d %H:%M:%S') — handing off to run_double_prove_cycles.sh"
exec zsh "$ROOT/src/run_double_prove_cycles.sh"
