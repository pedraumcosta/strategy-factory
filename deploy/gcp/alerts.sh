#!/bin/bash
# The outside check, Layer A (PLAN §17 topic 29): Cloud Monitoring emails the owner when
# a VM has reported no uptime sample for 15 minutes. It runs in the cloud, so it works
# with every machine of ours switched off. Idempotent: existing objects are kept.
#
# Usage: PROJECT=... ALERT_EMAIL=... bash deploy/gcp/alerts.sh VM [VM ...]
#        PROJECT=... bash deploy/gcp/alerts.sh --list
# The project id and the address come from the environment and are never committed.
set -euo pipefail
: "${PROJECT:?set PROJECT}"
CH_NAME="strategy-factory owner email"
if [ "${1:-}" = "--list" ]; then
  gcloud beta monitoring channels list --project "$PROJECT" \
    --format='table(displayName,type,enabled)'
  gcloud alpha monitoring policies list --project "$PROJECT" \
    --format='table(displayName,enabled,conditions[0].conditionAbsent.duration)'
  exit 0
fi
: "${ALERT_EMAIL:?set ALERT_EMAIL}"; [ $# -ge 1 ] || { echo "name at least one VM"; exit 1; }

CH=$(gcloud beta monitoring channels list --project "$PROJECT" \
       --filter="displayName=\"$CH_NAME\"" --format='value(name)' | head -1)
if [ -z "$CH" ]; then
  CH=$(gcloud beta monitoring channels create --project "$PROJECT" --display-name "$CH_NAME" \
         --type email --channel-labels "email_address=$ALERT_EMAIL" --format='value(name)')
  echo "channel created"
else echo "channel kept"; fi

for VM in "$@"; do
  NAME="strategy-factory: $VM silent for 15 min"
  if [ -n "$(gcloud alpha monitoring policies list --project "$PROJECT" \
               --filter="displayName=\"$NAME\"" --format='value(name)')" ]; then
    echo "policy kept: $VM"; continue
  fi
  F=$(mktemp); trap 'rm -f "$F"' EXIT
  cat > "$F" <<JSON
{
  "displayName": "$NAME",
  "combiner": "OR",
  "enabled": true,
  "documentation": {"mimeType": "text/markdown",
    "content": "The VM **$VM** has reported no uptime sample for 15 minutes: it is stopped, deleted or dead. Nothing was done about it. See strategy-factory docs/PLAN.md §15.3 and §17 topic 29."},
  "conditions": [{
    "displayName": "$VM reports no uptime",
    "conditionAbsent": {
      "filter": "metric.type=\"compute.googleapis.com/instance/uptime\" AND resource.type=\"gce_instance\" AND metric.labels.instance_name=\"$VM\"",
      "duration": "900s",
      "aggregations": [{"alignmentPeriod": "300s", "perSeriesAligner": "ALIGN_RATE"}]
    }
  }],
  "notificationChannels": ["$CH"]
}
JSON
  gcloud alpha monitoring policies create --project "$PROJECT" --policy-from-file "$F" \
    --format='value(displayName)'
done
