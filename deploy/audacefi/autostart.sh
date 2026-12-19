#!/bin/bash
# Start the season's run as soon as the league allows it, unattended. Every 15 minutes:
# one read-state.sh read; when the registration reads "materialized" and ETH is listed
# eligible and not exempt, run start.sh once and stop. start.sh keeps its own refusals.
# Run it in its own tmux server (start.sh kills the "audacefi" one):
#   tmux -L audacefi-auto new-session -d -s auto "bash ~/audacefi/autostart.sh"
set -u; H=$HOME/audacefi; . $H/season.env; SD=$H/state/$SEASON; LOG=$SD/autostart.log
ASSET=7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs
mkdir -p $SD
while :; do
  R=$(bash $H/read-state.sh 2>&1 | sed -n 's/^preflight exit=.* -> //p' | head -1)      # this read's own folder (collect.sh writes reads too)
  v=$(python3 - "$R" "$ASSET" <<'PY'
import json, sys
try:
    s = json.load(open(sys.argv[1] + "/state.raw.json")); a = json.load(open(sys.argv[1] + "/allowlist.raw.json"))
    reg = [r.get("status") for r in s.get("registrations", [])]
    t = next((t for t in a.get("tokens", []) if t.get("mint") == sys.argv[2]), None)
    ok = "materialized" in reg and bool(t and t.get("eligible") and not t.get("exempt"))
    print(("READY" if ok else "WAIT"), "registration", reg, "ETH", (t.get("eligible"), t.get("exempt")) if t else "not listed")
except Exception as e:
    print("WAIT read failed:", e)
PY
)
  echo "$(date -u +%FT%TZ) $v" | tee -a $LOG
  case "$v" in READY*) if bash $H/start.sh 2>&1 | tee -a $LOG; [ ${PIPESTATUS[0]} -eq 0 ]; then echo "$(date -u +%FT%TZ) STARTED" | tee -a $LOG; break; fi ;; esac
  sleep 900
done
sleep infinity
