"""The outside check (PLAN §17 topic 29): judge facts collected from OUTSIDE
the machines being watched.

`tools/outside_check.sh` gathers the facts (instance states from the cloud
API, a few file ages and process counts over ssh) into one JSON document;
this module turns them into one line per check. It reports and never acts:
nothing here restarts, stops or changes anything.

A fact that could not be collected is a failed check, never a skipped one —
the November 2026 outage reviewed as a pass because silence was not counted.

Usage: python -m factory.observer.outside facts.json   (exit 1 on any failure)
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone

SNAPSHOT_MAX_AGE = timedelta(minutes=15)   # three 5-minute polls
FORWARDER_MAX_AGE = timedelta(minutes=5)   # the forwarder polls every 60 s
READ_MAX_AGE = timedelta(minutes=15)       # the collector reads every 5 min
RUN_GAP = timedelta(hours=3)               # the timer is hourly
DRYRUN_CONTAINERS = ("freqtrade", "observer", "parity")

Check = tuple[bool, str, str]


def _t(s: str) -> datetime:
    """Parse the timestamp forms in use: ...+0000, ...+00:00, ...Z."""
    s = s.strip().replace("Z", "+00:00")
    if len(s) > 5 and s[-5] in "+-" and s[-3] != ":":
        s = s[:-2] + ":" + s[-2:]
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _age(label: str, at: str | None, limit: timedelta, now: datetime) -> Check:
    if not at:
        return (False, label, "no timestamp collected")
    try:
        age = now - _t(at)
    except ValueError:
        return (False, label, f"unreadable timestamp {at!r}")
    mins = age.total_seconds() / 60
    return (age <= limit, label,
            f"{mins:.0f} min old (limit {limit.total_seconds() / 60:.0f})")


def lanes_of(season: dict) -> list[str]:
    return [x.split(":")[0] for x in (season.get("LANES") or "").split()]


def judge(facts: dict, now: datetime) -> list[Check]:
    out: list[Check] = []

    prev = facts.get("previous_run")
    if prev:
        gap = now - _t(prev)
        out.append((gap <= RUN_GAP, "previous run",
                    f"{gap.total_seconds() / 3600:.1f} h ago"
                    + ("" if gap <= RUN_GAP else " — the check itself was not running")))
    else:
        out.append((True, "previous run", "none recorded (first run)"))

    inst = facts.get("instances") or {}
    for name in facts.get("expected_instances") or []:
        st = inst.get(name)
        out.append((st == "RUNNING", f"instance {name}", st or "not found"))

    if facts.get("dryrun_vm"):
        out += _dryrun(facts.get("dryrun") or {}, now)
    if facts.get("gateway_vm"):
        out += _gateway(facts.get("gateway") or {}, now)
    return out


def _dryrun(d: dict, now: datetime) -> list[Check]:
    if d.get("error") or not d:
        return [(False, "dry-run VM", d.get("error") or "no facts collected")]
    out = [_age("dry-run snapshot", d.get("last_snapshot"), SNAPSHOT_MAX_AGE, now)]
    if d.get("last_snapshot_ok") is False:
        out.append((False, "dry-run poll", "the newest poll failed"))
    cont = d.get("containers") or {}
    for want in DRYRUN_CONTAINERS:
        hit = [(n, s) for n, s in cont.items() if want in n]
        up = bool(hit) and all(s.startswith("Up") for _, s in hit)
        out.append((up, f"container {want}",
                    "; ".join(f"{n}: {s}" for n, s in hit) or "not listed"))
    return out


def _gateway(g: dict, now: datetime) -> list[Check]:
    if g.get("error") or not g:
        return [(False, "gateway VM", g.get("error") or "no facts collected")]
    season = g.get("season") or {}
    try:
        start, flat_after, end_read = (_t(season[k]) for k in
                                       ("SEASON_START", "FLAT_AFTER", "END_READ_AT"))
    except (KeyError, ValueError):
        return [(False, "season.env", "dates missing or unreadable")]
    if not (start <= now <= end_read):
        return [(True, "season", f"none running ({season.get('SEASON', '?')} "
                 f"{'not started' if now < start else 'over'})")]

    names = lanes_of(season)
    lanes = g.get("lanes") or {}
    out: list[Check] = [(g.get("gateways") == len(names), "gateway processes",
                         f"{g.get('gateways')} of {len(names)}")]
    for n in names:
        L = lanes.get(n)
        if not L:
            out.append((False, f"lane {n}", "no lane folder"))
            continue
        out.append(_age(f"lane {n} forwarder", L.get("forwarder_log_at"),
                        FORWARDER_MAX_AGE, now))
        if L.get("gateway_exited"):
            out.append((False, f"lane {n} gateway", "GATEWAY EXITED in its log"))
        if now >= flat_after:
            flat = L.get("confirmed") == "flat" and not L.get("pending")
            out.append((flat, f"lane {n} flat after FLAT_AFTER",
                        f"confirmed={L.get('confirmed')} pending={bool(L.get('pending'))}"))

    col = g.get("collectors") or {}
    for c in ("reads", "snapshots"):
        out.append((col.get(c) is True, f"collector {c}",
                    "alive" if col.get(c) is True else "not running"))

    r = g.get("read") or {}
    out.append(_age("league read", r.get("at"), READ_MAX_AGE, now))
    out.append((r.get("account_status") == "active", "league account",
                str(r.get("account_status"))))
    lev = r.get("levers")
    if not lev:
        out.append((False, "league levers", "not in the read"))
    for k, v in (lev or {}).items():
        ok = isinstance(v, dict) and v.get("inPolicy") is True and not v.get("breach")
        out.append((ok, f"lever {k}", "in policy" if ok else json.dumps(v)))
    return out


def render(checks: list[Check]) -> str:
    return "\n".join(f"{'ok  ' if ok else 'FAIL'} {name}: {detail}"
                     for ok, name, detail in checks)


def main() -> None:
    facts = json.load(open(sys.argv[1]))
    now = _t(facts["now"]) if facts.get("now") else datetime.now(timezone.utc)
    checks = judge(facts, now)
    print(render(checks))
    sys.exit(0 if all(ok for ok, _, _ in checks) else 1)


if __name__ == "__main__":
    main()
