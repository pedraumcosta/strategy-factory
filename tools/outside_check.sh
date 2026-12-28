#!/bin/bash
# The outside check (PLAN §17 topic 29, Layer B): run from a machine that is NOT one of
# the VMs. Collects facts (cloud API + two read-only ssh calls), has
# factory.observer.outside judge them, logs every line, and raises a desktop
# notification when a check fails. It reports and never acts.
#
# Settings come from the environment or ~/.config/strategy-factory/outside-check.env:
#   PROJECT, ZONE            the cloud project and zone (never committed)
#   DRYRUN_VM, GATEWAY_VM    instance names; leave GATEWAY_VM empty when there is none
# Usage: bash tools/outside_check.sh            (exit 1 when any check fails)
#        bash tools/outside_check.sh --weekly   (force the weekly dry-run review now)
set -u
CONF=${OUTSIDE_CHECK_ENV:-$HOME/.config/strategy-factory/outside-check.env}
# a value already in the environment wins over the file
if [ -f "$CONF" ]; then
  while IFS='=' read -r k v; do
    case "$k" in ''|\#*) continue ;; esac
    { [ "$k" != PATH ] && [ -n "${!k+x}" ]; } || export "$k=$v"
  done < "$CONF"
fi
: "${PROJECT:?set PROJECT}" "${ZONE:?set ZONE}"
DRYRUN_VM=${DRYRUN_VM-factory-dryrun}; GATEWAY_VM=${GATEWAY_VM-}
REPO=$(cd "$(dirname "$0")/.." && pwd)
PY=$REPO/.venv/bin/python; [ -x "$PY" ] || PY=python3
STATE=${OUTSIDE_CHECK_STATE:-${XDG_STATE_HOME:-$HOME/.local/state}/strategy-factory/outside-check}
mkdir -p "$STATE"; LOG=$STATE/outside-check.log; FACTS=$STATE/facts.json
NOW=$(date -u +%FT%TZ)

remote() {  # remote VM SCRIPT -> JSON on stdout, or an {"error": ...} document
  local out
  if out=$(timeout 90 gcloud compute ssh "$1" --project "$PROJECT" --zone "$ZONE" \
             --command 'python3 -' < "$REPO/tools/$2" 2>"$STATE/ssh-$1.err") && [ -n "$out" ]; then
    printf '%s' "$out"
  else
    printf '{"error": "ssh or remote script failed (see %s)"}' "ssh-$1.err"
  fi
}

INSTANCES=$(timeout 60 gcloud compute instances list --project "$PROJECT" \
              --format='json(name,status)' 2>"$STATE/gcloud.err") || INSTANCES='[]'
D='{}'; G='{}'
[ -n "$DRYRUN_VM" ] && D=$(remote "$DRYRUN_VM" outside_remote_dryrun.py)
[ -n "$GATEWAY_VM" ] && G=$(remote "$GATEWAY_VM" outside_remote_gateway.py)
PREV=$(cat "$STATE/last-run" 2>/dev/null || true)

NOW=$NOW PREV=$PREV DRYRUN_VM=$DRYRUN_VM GATEWAY_VM=$GATEWAY_VM "$PY" - "$FACTS" <<PYEOF
import json, os, sys
def load(s):
    try: return json.loads(s)
    except ValueError: return {"error": "unreadable output"}
inst = load('''$INSTANCES''')
facts = {"now": os.environ["NOW"], "previous_run": os.environ["PREV"] or None,
         "dryrun_vm": os.environ["DRYRUN_VM"], "gateway_vm": os.environ["GATEWAY_VM"],
         "expected_instances": [v for v in (os.environ["DRYRUN_VM"], os.environ["GATEWAY_VM"]) if v],
         "instances": {i["name"]: i["status"] for i in inst} if isinstance(inst, list) else {},
         "dryrun": load(r'''$D'''), "gateway": load(r'''$G''')}
json.dump(facts, open(sys.argv[1], "w"), indent=1)
PYEOF

RESULT=$(cd "$REPO" && "$PY" -m factory.observer.outside "$FACTS"); RC=$?
echo "$NOW" > "$STATE/last-run"
{ echo "== $NOW rc=$RC"; echo "$RESULT"; } >> "$LOG"
echo "$RESULT"

# once a week: fetch and review the dry-run, outside the tree, ledger untouched
LAST=$(ls -d "$STATE"/dryrun-review-* 2>/dev/null | tail -1)
if [ -n "$DRYRUN_VM" ] && { [ "${1:-}" = "--weekly" ] || [ -z "$LAST" ] || \
     [ $(( $(date +%s) - $(stat -c %Y "$LAST") )) -ge 604800 ]; }; then
  DEST=$STATE/dryrun-review-$(date -u +%Y%m%d)
  if (cd "$REPO" && NAME=$DRYRUN_VM PROJECT=$PROJECT ZONE=$ZONE bash tools/fetch_dryrun.sh "$DEST" \
        && "$PY" -m factory.cli dryrun-review "$DEST" --no-accrue) > "$DEST.log" 2>&1; then
    W="weekly dry-run review written: $DEST/review.md"
  else
    W="FAIL weekly dry-run review (see $DEST.log)"; RC=1
  fi
  echo "$W" | tee -a "$LOG"; RESULT="$RESULT"$'\n'"$W"
fi

if [ $RC -ne 0 ]; then
  FAILS=$(echo "$RESULT" | grep '^FAIL' | head -6)
  command -v notify-send >/dev/null && notify-send -u critical -a strategy-factory \
    "Outside check: $(echo "$FAILS" | wc -l) failed" "$FAILS" 2>/dev/null || true
fi
exit $RC
