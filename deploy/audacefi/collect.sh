#!/bin/bash
# Season collectors (Plan §17 topic 17), read-only, in their own tmux server so start.sh
# and stop.sh never touch them:
#   reads     - read-state.sh every 5 minutes until COLLECT_UNTIL -> state/$SEASON/reads/
#   snapshots - the exerciser bot's raw API snapshot every 60 s   -> state/$SEASON/snapshots/snapshots.jsonl
# Neither sends anything to the gateway. Usage: bash collect.sh        (refuses if already running)
set -u; H=$HOME/audacefi; . $H/season.env; SD=$H/state/$SEASON
if [ "${1:-}" = "reads" ]; then
  end=$(date -u -d "$COLLECT_UNTIL" +%s)
  while [ $(date -u +%s) -lt $end ]; do echo "$(date -u +%FT%TZ) $(bash $H/read-state.sh 2>&1 | head -1)"; sleep 300; done
  echo "$(date -u +%FT%TZ) reads finished (COLLECT_UNTIL)"; exec sleep infinity
fi
if [ "${1:-}" = "snapshots" ]; then
  set -a; . $H/secrets/ft15.env; set +a
  cd $H/factory && OBS_INTERVAL_SECS=60 exec python3 -m factory.observer.poller --out $SD/snapshots
fi
tmux -L audacefi-collect has-session -t collect 2>/dev/null && { echo "already running: tmux -L audacefi-collect attach"; exit 1; }
mkdir -p $SD/snapshots && chmod 700 $SD $SD/snapshots
tmux -L audacefi-collect new-session -d -s collect -n reads "bash $H/collect.sh reads 2>&1 | tee -a $SD/collect-reads.log; sleep infinity"
tmux -L audacefi-collect new-window -t collect -n snapshots "bash $H/collect.sh snapshots 2>&1 | tee -a $SD/collect-snapshots.log; sleep infinity"
echo "collectors started: tmux -L audacefi-collect attach"
