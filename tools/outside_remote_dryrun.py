"""Runs ON the dry-run VM, fed over ssh by tools/outside_check.sh (PLAN §17
topic 29). Read-only: prints one JSON document of facts and changes nothing.
Stdlib only."""
import json
import os
import subprocess

D = os.path.expanduser("~/factory-deploy/deploy")


def last_line(path: str) -> str:
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - 4_000_000))   # one snapshot line is well under this
        return f.read().splitlines()[-1].decode("utf-8", "replace")


out = {}
try:
    snap = json.loads(last_line(f"{D}/observer_data/snapshots.jsonl"))
    out["last_snapshot"], out["last_snapshot_ok"] = snap.get("at"), snap.get("ok")
except (OSError, ValueError, IndexError) as e:
    out["snapshot_error"] = str(e)
ps = subprocess.run("docker ps -a --format '{{.Names}}|{{.Status}}'", shell=True,
                    capture_output=True, text=True).stdout
out["containers"] = dict(l.split("|", 1) for l in ps.splitlines() if "|" in l)
print(json.dumps(out))
