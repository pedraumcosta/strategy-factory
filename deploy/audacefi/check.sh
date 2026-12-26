#!/bin/bash
# Read-only check, run by the account owner: online preflight, config, dry start.
# The API key is typed at a hidden prompt, lives only in this shell, and is never written.
set -u; H=$HOME/audacefi; . $H/season.env; SD=$H/state/$SEASON; export SEASON; mkdir -p $SD && chmod 700 $SD
# The key comes from secrets/audacefi.env when that file exists (owner-only, placed there
# by the owner's decision on 2026-12-07); otherwise it is typed at a hidden prompt.
[ -f $H/secrets/audacefi.env ] && { set -a; . $H/secrets/audacefi.env; set +a; }
[ -n "${AUDACEFI_API_KEY:-}" ] || { read -r -s -p "AudaceFi API key: " AUDACEFI_API_KEY; echo; }
export AUDACEFI_API_KEY
node $H/tools/direct/preflight.mjs --kit $H/kit/dist --out $SD > $SD/preflight.log 2>&1; echo "preflight exit=$? (log: $SD/preflight.log)"; tail -1 $SD/preflight.log
python3 $H/make-config.py | tee $SD/make-config.log
AUDACEFI_RECEIVER_TOKEN=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n') node $H/tools/direct/run.mjs --config $SD/operator-config.json > $SD/drystart.log 2>&1
echo "dry start exit=$?"; cat $SD/drystart.log
