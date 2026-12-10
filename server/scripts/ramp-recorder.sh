#!/usr/bin/env bash
# Raise recorder sessions step by step on borg and measure API latency + load at each level.
# Usage: ./ramp-recorder.sh 3 5 8 11   (run on borg; stops and reverts to the last good level on failure)
set -u
ENV=/home/vizi/apps/dosradio-api/.env
HEALTH=http://127.0.0.1:3015/radio-api/health
SOAK_SECONDS=${SOAK_SECONDS:-240}
MAX_API_LATENCY=1.5
MAX_FAILURE_RATIO=0.34
last_good=1
for level in "$@"; do
  sed -i "s/^DOSRADIO_RECORDER_SESSIONS=.*/DOSRADIO_RECORDER_SESSIONS=$level/" "$ENV"
  pm2 restart dosradio-recorder --update-env </dev/null >/dev/null 2>&1
  sleep 30
  worst=0; fails_start=$(curl -s -m5 $HEALTH | python3 -c "import sys,json;print(json.load(sys.stdin)['recorder'].get('session_failures',0))" 2>/dev/null || echo 0)
  end=$(( $(date +%s) + SOAK_SECONDS ))
  while [ "$(date +%s)" -lt "$end" ]; do
    t=$(curl -s -m5 -o /dev/null -w "%{time_total}" $HEALTH || echo 9)
    worst=$(python3 -c "print(max($worst,$t))")
    sleep 5
  done
  body=$(curl -s -m5 $HEALTH)
  read -r active segs fails alive <<<"$(echo "$body" | python3 -c "import sys,json;r=json.load(sys.stdin)['recorder'];print(len(r.get('active_stations',[])),r.get('total_recorded_segments',0),r.get('session_failures',0),r.get('alive'))" 2>/dev/null || echo "0 0 999 False")"
  load=$(cut -d' ' -f1 /proc/loadavg)
  new_fails=$(( fails - fails_start ))
  echo "level=$level active=$active segments=$segs new_failures=$new_fails alive=$alive load1=$load worst_api_s=$worst"
  bad=$(python3 -c "print(1 if ($worst>$MAX_API_LATENCY or '$alive'!='True' or $new_fails > $level*$MAX_FAILURE_RATIO*($SOAK_SECONDS/180.0)) else 0)")
  if [ "$bad" = 1 ]; then
    echo "LEVEL $level NOT OK, reverting to $last_good"
    sed -i "s/^DOSRADIO_RECORDER_SESSIONS=.*/DOSRADIO_RECORDER_SESSIONS=$last_good/" "$ENV"
    pm2 restart dosradio-recorder --update-env </dev/null >/dev/null 2>&1
    exit 1
  fi
  last_good=$level
done
echo "ALL OK, final level=$last_good"
