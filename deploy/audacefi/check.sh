#!/bin/bash
# Read-only check, run by the account owner: online preflight, config, dry start.
# The API key is typed at a hidden prompt, lives only in this shell, and is never written.
set -u; H=$HOME/audacefi; S5=$H/state/s5
# The key comes from secrets/audacefi.env when that file exists (owner-only, placed there
# by the owner's decision on 2026-12-07); otherwise it is typed at a hidden prompt.
[ -f $H/secrets/audacefi.env ] && { set -a; . $H/secrets/audacefi.env; set +a; }
[ -n "${AUDACEFI_API_KEY:-}" ] || { read -r -s -p "AudaceFi API key: " AUDACEFI_API_KEY; echo; }
export AUDACEFI_API_KEY
node $H/tools/direct/preflight.mjs --kit $H/kit/dist --out $S5 > $S5/preflight.log 2>&1; echo "preflight exit=$? (log: $S5/preflight.log)"; tail -1 $S5/preflight.log
python3 $H/make-config.py | tee $S5/make-config.log
AUDACEFI_RECEIVER_TOKEN=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n') node $H/tools/direct/run.mjs --config $S5/operator-config.json > $S5/drystart.log 2>&1
echo "dry start exit=$?"; cat $S5/drystart.log
