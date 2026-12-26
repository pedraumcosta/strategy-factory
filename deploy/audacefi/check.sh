#!/bin/bash
# Check, run by the account owner while no gateway runs: online preflight, then for every
# lane in LANES its config and a dry start.
# The API key is typed at a hidden prompt, lives only in this shell, and is never written.
set -u; H=$HOME/audacefi; . $H/season.env; SD=$H/state/$SEASON; export SEASON; mkdir -p $SD/lanes && chmod 700 $SD $SD/lanes
# The key comes from secrets/audacefi.env when that file exists (owner-only, placed there
# by the owner's decision on 2026-12-07); otherwise it is typed at a hidden prompt.
[ -f $H/secrets/audacefi.env ] && { set -a; . $H/secrets/audacefi.env; set +a; }
[ -n "${AUDACEFI_API_KEY:-}" ] || { read -r -s -p "AudaceFi API key: " AUDACEFI_API_KEY; echo; }
export AUDACEFI_API_KEY
node $H/tools/direct/preflight.mjs --kit $H/kit/dist --out $SD > $SD/preflight.log 2>&1; echo "preflight exit=$? (log: $SD/preflight.log)"; tail -1 $SD/preflight.log
pgrep -f "^node .*run\.mjs --config" >/dev/null && { echo "a gateway is running: the dry start would open a live journal. Not checking the lanes."; exit 1; }
i=0
for lane in $LANES; do
  IFS=: read -r SYM PAIR BPS <<< "$lane"; SYM=${SYM^^}; PORT=$((8787 + i)); i=$((i + 1)); LD=$SD/lanes/$SYM
  # A journal with no operations may be rebuilt for a changed policy; one with operations is never touched.
  if [ -d $LD/journal ] && [ -z "$(ls $LD/journal | grep -v '^policy.json$')" ] && [ ! -f $LD/forwarder.json ]; then rm -rf $LD/journal; fi
  python3 $H/make-config.py $SYM $PAIR $BPS $PORT 2>&1 | tee $LD.make-config.log; [ -f $LD/operator-config.json ] || { echo "lane $SYM: no config"; continue; }
  AUDACEFI_RECEIVER_TOKEN=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n') node $H/tools/direct/run.mjs --config $LD/operator-config.json > $LD/drystart.log 2>&1
  echo "lane $SYM dry start exit=$?"; tail -3 $LD/drystart.log
done
