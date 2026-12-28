"""Runs ON the gateway VM, fed over ssh by tools/outside_check.sh (PLAN §17
topic 29). Read-only: prints one JSON document of facts and changes nothing.
It opens no journal, sends nothing to a gateway and makes no league call —
the league facts come from the newest read the collector already saved.
Stdlib only."""
import json
import os
import subprocess
from datetime import datetime, timezone

H = os.path.expanduser("~/audacefi")


def sh(cmd: str) -> str:
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()


def mtime(path: str):
    try:
        return datetime.fromtimestamp(os.path.getmtime(path), timezone.utc).isoformat()
    except OSError:
        return None


KEYS = ("SEASON", "SEASON_START", "FLAT_AFTER", "END_READ_AT", "COLLECT_UNTIL", "LANES")
# the file is shell with inline comments, so let a shell read it
vals = sh(f". {H}/season.env; " + "; ".join(f'echo "${{{k}:-}}"' for k in KEYS)).split("\n")
season = dict(zip(KEYS, (v.strip() for v in vals)))
SD = f"{H}/state/{season.get('SEASON', '')}"

lanes = {}
for entry in (season.get("LANES") or "").split():
    sym = entry.split(":")[0]
    LD = f"{SD}/lanes/{sym}"
    if not os.path.isdir(LD):
        continue
    try:
        fj = json.load(open(f"{LD}/forwarder.json"))
    except (OSError, ValueError):
        fj = {}
    try:
        exited = open(f"{LD}/gateway.log").read().count("GATEWAY EXITED")
    except OSError:
        exited = None
    lanes[sym] = {"forwarder_log_at": mtime(f"{LD}/forwarder.log"),
                  "gateway_exited": exited,
                  "confirmed": fj.get("confirmed"),
                  "pending": bool(fj.get("pending"))}

# matched on the real command line (a finished reads collector execs `sleep`)
collectors = {
    "reads": int(sh(r"pgrep -cf '^bash .*collect\.sh reads'") or 0) > 0,
    "snapshots": int(sh(r"pgrep -cf '^python3 -m factory\.observer\.poller'") or 0) > 0,
}

read = {}
try:
    newest = sorted(os.listdir(f"{SD}/reads"))[-1]
    R = f"{SD}/reads/{newest}"
    s = json.load(open(f"{R}/state.raw.json"))
    m = json.load(open(f"{R}/me.raw.json"))
    read = {"at": datetime.strptime(newest, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat(),
            "account_status": (m.get("account") or {}).get("status"),
            "levers": ((s.get("discipline") or {}).get("entry") or {}).get("levers")}
except (OSError, ValueError, IndexError) as e:
    read = {"error": str(e)}

print(json.dumps({
    "season": season,
    "gateways": int(sh(r"pgrep -cf '^node .*run\.mjs'") or 0),
    "lanes": lanes, "collectors": collectors, "read": read}))
