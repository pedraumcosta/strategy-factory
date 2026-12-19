#!/bin/bash
# Start the season's run (season.env): gateway + forwarder in a tmux session named "audacefi".
# Run by the account owner. The API key is typed at a hidden prompt and lives only in
# the memory of this shell and the processes it starts; after a VM reboot, run it again.
set -u; H=$HOME/audacefi; . $H/season.env; SD=$H/state/$SEASON; CFG=$SD/operator-config.json
# FLAT_AFTER: a running forwarder keeps the value it started with.
export SEASON; mkdir -p $SD && chmod 700 $SD
if tmux -L audacefi has-session -t audacefi 2>/dev/null; then echo "already running: tmux -L audacefi attach"; exit 1; fi
if pgrep -f "^node .*run\.mjs --config" >/dev/null; then echo "a gateway process is already running"; exit 1; fi
# The key comes from secrets/audacefi.env when that file exists (owner-only, placed there
# by the owner's decision on 2026-12-07); otherwise it is typed at a hidden prompt.
[ -f $H/secrets/audacefi.env ] && { set -a; . $H/secrets/audacefi.env; set +a; }
[ -n "${AUDACEFI_API_KEY:-}" ] || { read -r -s -p "AudaceFi API key: " AUDACEFI_API_KEY; echo; }
export AUDACEFI_API_KEY
[ -n "$AUDACEFI_API_KEY" ] || { echo "no key typed"; exit 1; }
node $H/tools/direct/preflight.mjs --kit $H/kit/dist --out $SD > $SD/preflight.log 2>&1 || { echo "PREFLIGHT flagged something:"; grep '!!' $SD/preflight.log; exit 1; }
# A journal with no operations may be rebuilt for a changed policy; one with operations is never touched.
if [ -d $SD/journal ] && [ -z "$(ls $SD/journal | grep -v '^policy.json$')" ] && [ ! -f $SD/forwarder.json ]; then rm -rf $SD/journal; fi
OUT=$(python3 $H/make-config.py --require-eligible) || { echo "$OUT"; echo "Not started. Try again closer to the season start."; exit 1; }
echo "$OUT"; SYMBOL=$(echo "$OUT" | sed -n 's/^SYMBOL=//p')
export AUDACEFI_RECEIVER_TOKEN=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n')
SCOPE=$(node $H/tools/direct/run.mjs --config $CFG | sed -n 's/.*"runScope":"\([0-9a-f]*\)".*/\1/p')
[ -n "$SCOPE" ] || { echo "dry start failed"; exit 1; }
echo "run scope $SCOPE, symbol $SYMBOL"
rm -f $SD/state/gateway.lock      # safe: no gateway process exists (checked above)
set -a; . $H/secrets/ft15.env; set +a   # 2026-12-07: the ETH 15m exerciser bot (port 8081), not the 1d bot behind the tunnel
export AUDACEFI_EMIT=direct AUDACEFI_RECEIVER_PORT=8787 AUDACEFI_RUN_SCOPE=$SCOPE AUDACEFI_PAIR=ETH/USDT AUDACEFI_SYMBOL=$SYMBOL \
  AUDACEFI_TARGET_BPS=1000 AUDACEFI_STATE=$SD/forwarder.json AUDACEFI_FLAT_AFTER=$FLAT_AFTER OBS_INTERVAL_SECS=60 SEASON_START END_READ_AT H SD CFG
tmux -L audacefi kill-server 2>/dev/null
tmux -L audacefi new-session -d -s audacefi -n gateway "node $H/tools/direct/run.mjs --config $CFG --execute 2>&1 | tee -a $SD/gateway.log; echo GATEWAY EXITED | tee -a $SD/gateway.log; sleep infinity"
tmux -L audacefi new-window -t audacefi -n forwarder "bash $H/forwarder-loop.sh 2>&1 | tee -a $SD/forwarder.log; sleep infinity"
# One read of the server's view just before the end snapshot (Season 5 never obtained one).
tmux -L audacefi new-window -t audacefi -n end-read "d=\$(( \$(date -u -d \"\$END_READ_AT\" +%s) - \$(date -u +%s) )); [ \$d -gt 0 ] && sleep \$d; bash $H/read-state.sh 2>&1 | tee -a $SD/end-read.log; sleep infinity"
unset AUDACEFI_API_KEY AUDACEFI_RECEIVER_TOKEN
sleep 4; tail -2 $SD/gateway.log; tail -2 $SD/forwarder.log
echo "started. Watch: tmux -L audacefi attach   (detach with Ctrl-b d)"
