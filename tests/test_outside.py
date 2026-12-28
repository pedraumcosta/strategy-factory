"""The outside check (PLAN §17 topic 29): every failure branch on a fixture,
and --no-accrue leaving the holdout ledger untouched."""

import copy
import json
import sys
from datetime import datetime, timezone

from factory import cli
from factory.observer import outside

NOW = datetime(2026, 12, 28, 16, 40, tzinfo=timezone.utc)
LEVERS = {k: {"inPolicy": True, "breach": None}
          for k in ("dailyLoss", "tradesPerDay", "cooldown")}
GOOD = {
    "previous_run": "2026-12-28T15:40:00Z",
    "expected_instances": ["dry", "gw"],
    "instances": {"dry": "RUNNING", "gw": "RUNNING"},
    "dryrun_vm": "dry", "gateway_vm": "gw",
    "dryrun": {"last_snapshot": "2026-12-28T16:37:36+0000", "last_snapshot_ok": True,
               "containers": {"deploy-freqtrade-1": "Up 3 weeks",
                              "deploy-observer-1": "Up 3 weeks",
                              "deploy-parity-1": "Up 3 weeks"}},
    "gateway": {
        "season": {"SEASON": "s8", "SEASON_START": "2026-12-28T10:00:00+00:00",
                   "FLAT_AFTER": "2027-01-02T00:00:00+00:00",
                   "END_READ_AT": "2027-01-02T09:45:00+00:00",
                   "LANES": "ETH:ETH/USDT:1500 RAY:RAY/USDT:1500"},
        "gateways": 2,
        "lanes": {s: {"forwarder_log_at": "2026-12-28T16:39:10+00:00",
                      "gateway_exited": 0, "confirmed": "long", "pending": False}
                  for s in ("ETH", "RAY")},
        "collectors": {"reads": True, "snapshots": True},
        "read": {"at": "2026-12-28T16:35:02+00:00", "account_status": "active",
                 "levers": LEVERS}},
}


def fails(facts, now=NOW):
    return [name for ok, name, _ in outside.judge(facts, now) if not ok]


def broken(path, value):
    f = copy.deepcopy(GOOD)
    d = f
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = value
    return f


def test_a_healthy_set_of_facts_passes_every_check():
    assert fails(GOOD) == []


def test_each_failure_branch_is_named():
    cases = [
        (("previous_run",), "2026-12-28T09:00:00Z", "previous run"),
        (("instances", "dry"), "TERMINATED", "instance dry"),
        (("instances",), {"dry": "RUNNING"}, "instance gw"),
        (("dryrun", "last_snapshot"), "2026-12-28T16:00:00+0000", "dry-run snapshot"),
        (("dryrun", "last_snapshot_ok"), False, "dry-run poll"),
        (("dryrun", "containers", "deploy-parity-1"), "Exited (1) 2 hours ago", "container parity"),
        (("gateway", "gateways"), 1, "gateway processes"),
        (("gateway", "lanes", "RAY", "forwarder_log_at"), "2026-12-28T16:00:00+00:00", "lane RAY forwarder"),
        (("gateway", "lanes", "ETH", "gateway_exited"), 1, "lane ETH gateway"),
        (("gateway", "collectors", "reads"), False, "collector reads"),
        (("gateway", "read", "at"), "2026-12-28T15:00:00+00:00", "league read"),
        (("gateway", "read", "account_status"), "disqualified", "league account"),
        (("gateway", "read", "levers", "dailyLoss"), {"inPolicy": False, "breach": "x"}, "lever dailyLoss"),
    ]
    for path, value, expected in cases:
        assert fails(broken(path, value)) == [expected], path


def test_uncollected_facts_fail_rather_than_pass_in_silence():
    assert fails(broken(("dryrun",), {"error": "ssh failed"})) == ["dry-run VM"]
    assert fails(broken(("gateway",), {})) == ["gateway VM"]
    f = broken(("gateway", "lanes"), {"ETH": GOOD["gateway"]["lanes"]["ETH"]})
    assert fails(f) == ["lane RAY"]
    assert "league levers" in fails(broken(("gateway", "read", "levers"), None))


def test_after_flat_after_a_lane_still_long_or_pending_fails():
    late = datetime(2027, 1, 2, 1, 0, tzinfo=timezone.utc)
    f = copy.deepcopy(GOOD)
    for L in f["gateway"]["lanes"].values():
        L["forwarder_log_at"] = "2027-01-02T00:59:00+00:00"
    f["gateway"]["read"]["at"] = "2027-01-02T00:55:00+00:00"
    f["dryrun"]["last_snapshot"] = "2027-01-02T00:57:00+0000"
    f["previous_run"] = "2027-01-02T00:00:00Z"
    f["gateway"]["lanes"]["ETH"]["confirmed"] = "flat"
    assert fails(f, late) == ["lane RAY flat after FLAT_AFTER"]
    f["gateway"]["lanes"]["RAY"].update(confirmed="flat", pending=True)
    assert fails(f, late) == ["lane RAY flat after FLAT_AFTER"]
    f["gateway"]["lanes"]["RAY"]["pending"] = False
    assert fails(f, late) == []


def test_outside_the_season_the_gateway_checks_do_not_run():
    after = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
    f = broken(("gateway", "gateways"), 0)
    f["previous_run"] = "2027-01-02T11:00:00Z"
    f["dryrun"]["last_snapshot"] = "2027-01-02T11:58:00+0000"
    assert fails(f, after) == []


def test_no_accrue_leaves_the_holdout_ledger_byte_identical(tmp_path, monkeypatch):
    ledger = tmp_path / "holdout.json"
    ledger.write_text(json.dumps({"windows": []}))
    before = ledger.read_bytes()
    monkeypatch.setattr(cli, "HOLDOUT", ledger)
    monkeypatch.setattr("factory.observer.review.assemble", lambda d: {})
    monkeypatch.setattr("factory.observer.review.render", lambda r: "md")
    monkeypatch.setattr(sys, "argv", ["factory", "dryrun-review", str(tmp_path), "--no-accrue"])
    cli.main()
    assert ledger.read_bytes() == before
    assert (tmp_path / "review.md").read_text() == "md"
