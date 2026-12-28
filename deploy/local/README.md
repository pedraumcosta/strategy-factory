# The outside check on a workstation (PLAN §17 topic 29, Layer B)

`tools/outside_check.sh` watches the two VMs from a machine that is neither of them.
It reports and never acts.

## Install

1. Settings, outside the repo, readable by you only:

   ```
   mkdir -p ~/.config/strategy-factory
   cat > ~/.config/strategy-factory/outside-check.env <<EOT
   FACTORY_REPO=/path/to/strategy-factory
   PROJECT=<cloud project id>
   ZONE=<zone>
   DRYRUN_VM=factory-dryrun
   GATEWAY_VM=audacefi-gateway
   PATH=<dir of gcloud>:/usr/local/bin:/usr/bin:/bin
   EOT
   chmod 600 ~/.config/strategy-factory/outside-check.env
   ```

   Leave `GATEWAY_VM=` empty when no gateway VM exists.

2. The timer:

   ```
   cp deploy/local/factory-outside-check.{service,timer} ~/.config/systemd/user/
   systemctl --user daemon-reload
   systemctl --user enable --now factory-outside-check.timer
   ```

## Read it

- One run by hand: `bash tools/outside_check.sh` (exit 1 when a check fails).
- The log and the weekly dry-run reviews: `~/.local/state/strategy-factory/outside-check/`.
- Next firing: `systemctl --user list-timers factory-outside-check.timer`.

## Limits

- The timer runs only while you are logged in on this computer (unless lingering is
  enabled). `deploy/gcp/alerts.sh` (Layer A) is the cover for the rest.
- A failed check shows a desktop notification; nobody is paged.
- The weekly review is written with `--no-accrue`: it never edits `ledgers/holdout.json`.
