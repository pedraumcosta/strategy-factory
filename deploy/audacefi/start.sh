#!/bin/bash
# Start the season's run (season.env): one lane per token in LANES. A lane is a gateway and a
# forwarder for one token, in its own tmux server "audacefi-lane-SYMBOL", with its own port,
# journal, state and logs under state/$SEASON/lanes/SYMBOL/. The tmux server "audacefi" holds
# the end read and marks the run as started. Run by the account owner. The API key lives only
# in the memory of this shell and the processes it starts; after a VM reboot, run it again.
set -u; H=$HOME/audacefi; . $H/season.env; SD=$H/state/$SEASON
# FLAT_AFTER: a running forwarder keeps the value it started with.
export SEASON; mkdir -p $SD/lanes && chmod 700 $SD $SD/lanes
if tmux -L audacefi has-session -t audacefi 2>/dev/null; then echo "already running: tmux -L audacefi attach"; exit 1; fi
if pgrep -f "^node .*run\.mjs --config" >/dev/null; then echo "a gateway process is already running"; exit 1; fi
# The key comes from secrets/audacefi.env when that file exists (owner-only, placed there
# by the owner's decision on 2026-12-07); otherwise it is typed at a hidden prompt.
[ -f $H/secrets/audacefi.env ] && { set -a; . $H/secrets/audacefi.env; set +a; }
[ -n "${AUDACEFI_API_KEY:-}" ] || { read -r -s -p "AudaceFi API key: " AUDACEFI_API_KEY; echo; }
export AUDACEFI_API_KEY
[ -n "$AUDACEFI_API_KEY" ] || { echo "no key typed"; exit 1; }
node $H/tools/direct/preflight.mjs --kit $H/kit/dist --out $SD > $SD/preflight.log 2>&1 || { echo "PREFLIGHT flagged something:"; grep '!!' $SD/preflight.log; exit 1; }
set -a; . $H/secrets/ft15.env; set +a   # the 15m exerciser bot (port 8081), not the 1d bot behind the tunnel
export AUDACEFI_EMIT=direct AUDACEFI_FLAT_AFTER=$FLAT_AFTER OBS_INTERVAL_SECS=60 SEASON_START END_READ_AT H SD
i=0; started=""
for lane in $LANES; do
  IFS=: read -r SYM PAIR BPS <<< "$lane"; SYM=${SYM^^}; PORT=$((8787 + i)); DELAY=$((20 * i)); i=$((i + 1))
  LD=$SD/lanes/$SYM; CFG=$LD/operator-config.json
  if tmux -L audacefi-lane-$SYM has-session 2>/dev/null; then echo "lane $SYM: its tmux server already exists; not started"; continue; fi
  # A journal with no operations may be rebuilt for a changed policy; one with operations is never touched.
  if [ -d $LD/journal ] && [ -z "$(ls $LD/journal | grep -v '^policy.json$')" ] && [ ! -f $LD/forwarder.json ]; then rm -rf $LD/journal; fi
  OUT=$(python3 $H/make-config.py $SYM $PAIR $BPS $PORT --require-eligible 2>&1) || { echo "lane $SYM NOT started: $OUT"; continue; }
  echo "$OUT"
  export AUDACEFI_RECEIVER_TOKEN=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')
  SCOPE=$(node $H/tools/direct/run.mjs --config $CFG 2>$LD/drystart.err | sed -n 's/.*"runScope":"\([0-9a-f]*\)".*/\1/p')
  [ -n "$SCOPE" ] || { echo "lane $SYM NOT started: dry start failed ($(tail -1 $LD/drystart.err))"; continue; }
  rm -f $LD/state/gateway.lock      # safe: no gateway process exists (checked above) and this lane has no server
  export AUDACEFI_RECEIVER_PORT=$PORT AUDACEFI_RUN_SCOPE=$SCOPE AUDACEFI_PAIR=$PAIR AUDACEFI_SYMBOL=$SYM \
    AUDACEFI_TARGET_BPS=$BPS AUDACEFI_STATE=$LD/forwarder.json LANE_DELAY=$DELAY LD CFG
  tmux -L audacefi-lane-$SYM new-session -d -s lane -n gateway "node $H/tools/direct/run.mjs --config $CFG --execute 2>&1 | tee -a $LD/gateway.log; echo GATEWAY EXITED | tee -a $LD/gateway.log; sleep infinity"
  tmux -L audacefi-lane-$SYM new-window -t lane -n forwarder "bash $H/forwarder-loop.sh 2>&1 | tee -a $LD/forwarder.log; sleep infinity"
  echo "lane $SYM started: port $PORT, pair $PAIR, $BPS bps, run scope $SCOPE"; started="$started $SYM"
done
unset AUDACEFI_API_KEY AUDACEFI_RECEIVER_TOKEN
[ -n "$started" ] || { echo "No lane started. Try again closer to the season start."; exit 1; }
# One read of the server's view just before the end snapshot (Season 5 never obtained one).
tmux -L audacefi new-session -d -s audacefi -n end-read "d=\$(( \$(date -u -d \"\$END_READ_AT\" +%s) - \$(date -u +%s) )); [ \$d -gt 0 ] && sleep \$d; bash $H/read-state.sh 2>&1 | tee -a $SD/end-read.log; sleep infinity"
sleep 4; for SYM in $started; do tail -2 $SD/lanes/$SYM/gateway.log; tail -1 $SD/lanes/$SYM/forwarder.log; done
echo "started lanes:$started. Watch: tmux -L audacefi-lane-SYMBOL attach   (detach with Ctrl-b d)"
