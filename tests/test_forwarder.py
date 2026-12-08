"""Forwarder (§17 topic 17): confirmed transitions in, at most one signal out,
everything ambiguous fails closed."""

import json

import pytest

from factory.observer import forwarder
from factory.observer.forwarder import Config, Halt, State, Unsettled


def snap(rows, ok=True, state="running", error=None):
    out = {"ok": ok, "state": state, "status": rows}
    if error:
        out["error"] = error
    return out


def trade(pair, amount=1.5, is_open=True, is_short=False, has_open_orders=False):
    return {"pair": pair, "amount": amount, "is_open": is_open,
            "is_short": is_short, "has_open_orders": has_open_orders}


def unfilled(pair):
    """What freqtrade reports between placing an entry order and its first fill."""
    return trade(pair, amount=0.0, has_open_orders=True)


CFG = Config(pair="ETH/USDT", symbol="TEST", target_bps=2000, expiry_s=55)


def new_state(tmp_path):
    return State.init(tmp_path / "state.json")


# ---------------------------------------------------------------- position --

def test_position_flat_on_empty_ok_snapshot():
    assert forwarder.position_from_snapshot(snap([]), "ETH/USDT") == "flat"


def test_position_long_on_one_open_trade_ignoring_other_pairs():
    rows = [trade("BTC/USDT"), trade("ETH/USDT"), trade("SOL/USDT")]
    assert forwarder.position_from_snapshot(snap(rows), "ETH/USDT") == "long"


def test_position_closed_trade_rows_do_not_count():
    rows = [trade("ETH/USDT", is_open=False)]
    assert forwarder.position_from_snapshot(snap(rows), "ETH/USDT") == "flat"


@pytest.mark.parametrize("bad", [
    snap([], ok=False, error="conn refused"),
    snap([], state="stopped"),
    snap(None),
    snap([{"amount": 1}]),                                  # row without pair
    snap([trade("ETH/USDT", is_short=True)]),               # short needs review
    snap([trade("ETH/USDT", amount=0)]),                    # zero, no open order
    snap([trade("ETH/USDT", amount=-1, has_open_orders=True)]),   # negative
    snap([trade("ETH/USDT", amount=None, has_open_orders=True)]),
    snap([{"pair": "ETH/USDT", "amount": 0.0}]),            # zero, field absent
    snap([trade("ETH/USDT"), unfilled("ETH/USDT")]),        # filled + unfilled
    snap([trade("ETH/USDT"), trade("ETH/USDT")]),           # duplicate opens
])
def test_position_fails_closed_on_ambiguity(bad):
    with pytest.raises(Halt):
        forwarder.position_from_snapshot(bad, "ETH/USDT")


def test_position_unfilled_entry_is_unsettled_not_a_halt():
    """2026-12-08 05:15:13 UTC: the poll landed 12 s after the bot placed its
    first entry order, read amount 0.0, and halted the Season 5 run."""
    with pytest.raises(Unsettled):
        forwarder.position_from_snapshot(snap([unfilled("ETH/USDT")]), "ETH/USDT")
    # another pair's unfilled order is not ours
    assert forwarder.position_from_snapshot(
        snap([unfilled("BTC/USDT")]), "ETH/USDT") == "flat"
    # a partial fill is already a position, open order or not
    assert forwarder.position_from_snapshot(
        snap([trade("ETH/USDT", amount=0.01, has_open_orders=True)]),
        "ETH/USDT") == "long"


@pytest.mark.parametrize("confirmed", ["flat", "long"])
def test_cycle_waits_through_an_unfilled_entry_and_sends_nothing(tmp_path, confirmed):
    state = new_state(tmp_path)
    state.confirmed = confirmed
    state.save()
    sent = []

    def send(payload):
        sent.append(payload)
        return "ranked"

    report = forwarder.cycle(state, CFG, lambda: snap([unfilled("ETH/USDT")]), send)
    assert report["event"] == "unsettled" and report["side"] == confirmed
    assert sent == []
    saved = State.load(state.path)
    assert (saved.confirmed, saved.sequence, saved.pending) == (confirmed, 0, None)


def test_cycle_forwards_the_long_once_the_entry_fills(tmp_path):
    state = new_state(tmp_path)
    snaps = iter([snap([unfilled("ETH/USDT")]), snap([trade("ETH/USDT")])])
    sent = []

    def send(payload):
        sent.append(json.loads(payload))
        return "ranked"

    assert forwarder.cycle(state, CFG, lambda: next(snaps), send)["event"] == "unsettled"
    report = forwarder.cycle(state, CFG, lambda: next(snaps), send)
    assert report == {"event": "confirmed", "side": "long"}
    assert [e["side"] for e in sent] == ["long"] and sent[0]["sequence"] == 1


def test_cycle_stays_flat_when_the_unfilled_entry_times_out(tmp_path):
    state = new_state(tmp_path)
    snaps = iter([snap([unfilled("ETH/USDT")]), snap([])])
    sent = []
    forwarder.cycle(state, CFG, lambda: next(snaps), lambda p: sent.append(p) or "ranked")
    report = forwarder.cycle(state, CFG, lambda: next(snaps),
                             lambda p: sent.append(p) or "ranked")
    assert report == {"event": "unchanged", "side": "flat"} and sent == []


# ------------------------------------------------------------------ signal --

def test_signal_shape_and_constraints():
    raw = forwarder.build_signal(signal_id="fwd-12345678", sequence=1,
                                 symbol="TEST", side="long", target_bps=2000,
                                 expires_at_ms=1_700_000_000_000)
    event = json.loads(raw)
    assert set(event) == {"id", "sequence", "symbol", "side", "targetBps",
                          "expiresAtMs"}
    assert len(raw) <= 512 and b"\n" not in raw


@pytest.mark.parametrize("kw", [
    dict(signal_id="short"),                      # id too short
    dict(side="short"),                           # no shorts, ever
    dict(side="flat", target_bps=100),            # flat carries 0
    dict(target_bps=0),                           # long needs positive bps
    dict(target_bps=10_001),                      # above cap
    dict(symbol="USDC"),                          # quote is not a target
    dict(symbol="eth"),                           # symbol charset
    dict(sequence=0),                             # sequence starts at 1
])
def test_signal_rejects_bad_fields(kw):
    base = dict(signal_id="fwd-12345678", sequence=1, symbol="TEST",
                side="long", target_bps=2000, expires_at_ms=1_700_000_000_000)
    with pytest.raises(ValueError):
        forwarder.build_signal(**{**base, **kw})


# ------------------------------------------------------------------- state --

def test_state_init_refuses_overwrite(tmp_path):
    State.init(tmp_path / "s.json")
    with pytest.raises(Halt):
        State.init(tmp_path / "s.json")


def test_state_missing_or_corrupt_fails_closed(tmp_path):
    with pytest.raises(Halt):
        State.load(tmp_path / "absent.json")
    (tmp_path / "bad.json").write_text("{not json")
    with pytest.raises(Halt):
        State.load(tmp_path / "bad.json")
    (tmp_path / "badpending.json").write_text(json.dumps(
        {"confirmed": "flat", "sequence": 1, "pending": {"side": "up"}}))
    with pytest.raises(Halt):
        State.load(tmp_path / "badpending.json")


# ------------------------------------------------------------------- cycle --

def run_cycle(state, rows, send, **kw):
    return forwarder.cycle(state, CFG, lambda: snap(rows), send,
                           now_ms=kw.get("now_ms", lambda: 1_700_000_000_000))


def test_unchanged_position_emits_nothing(tmp_path):
    state = new_state(tmp_path)
    sent = []
    report = run_cycle(state, [], sent.append)
    assert report == {"event": "unchanged", "side": "flat"} and sent == []


def test_transition_emits_one_signal_and_ranked_advances(tmp_path):
    state = new_state(tmp_path)
    sent = []

    def send(payload):
        sent.append(json.loads(payload))
        # save-before-send: the pending signal is on disk before the wire call
        on_disk = json.loads(state.path.read_text())
        assert on_disk["pending"]["side"] == "long"
        return "ranked"

    report = run_cycle(state, [trade("ETH/USDT")], send)
    assert report == {"event": "confirmed", "side": "long"}
    assert len(sent) == 1 and sent[0]["side"] == "long" and sent[0]["sequence"] == 1
    assert sent[0]["targetBps"] == 2000
    # and back: flat transition
    report = run_cycle(state, [], lambda p: "ranked")
    assert report == {"event": "confirmed", "side": "flat"}
    reloaded = State.load(state.path)
    assert reloaded.confirmed == "flat" and reloaded.sequence == 2


def test_expiry_comes_from_clock_and_config(tmp_path):
    state = new_state(tmp_path)
    seen = []

    def send(payload):
        seen.append(json.loads(payload))
        return "ranked"

    run_cycle(state, [trade("ETH/USDT")], send, now_ms=lambda: 1_000_000)
    assert seen[0]["expiresAtMs"] == 1_000_000 + 55_000


def test_pending_blocks_new_signals_until_ranked(tmp_path):
    state = new_state(tmp_path)
    report = run_cycle(state, [trade("ETH/USDT")], lambda p: "finality-pending")
    assert report == {"event": "pending", "reply": "finality-pending"}
    # next cycle resends the SAME saved bytes, no new signal even on change
    resent = []

    def send(payload):
        resent.append(json.loads(payload))
        return "ranked"

    state2 = State.load(state.path)
    report = run_cycle(state2, [], send)       # position flipped back meanwhile
    assert report == {"event": "confirmed", "side": "long"}
    assert resent[0]["sequence"] == 1          # the original signal, not a new one


def test_halt_statuses_keep_pending_and_stop(tmp_path):
    state = new_state(tmp_path)
    with pytest.raises(Halt):
        run_cycle(state, [trade("ETH/USDT")], lambda p: "rejected")
    reloaded = State.load(state.path)
    assert reloaded.pending is not None and reloaded.confirmed == "flat"
    # still halted next cycle; nothing new is prepared
    with pytest.raises(Halt):
        run_cycle(reloaded, [trade("ETH/USDT")], lambda p: "unknown")


def test_sequence_monotonic_across_restarts(tmp_path):
    state = new_state(tmp_path)
    ids = []

    def send(payload):
        ids.append(json.loads(payload))
        return "ranked"

    run_cycle(state, [trade("ETH/USDT")], send)
    state = State.load(state.path)             # simulated restart
    run_cycle(state, [], send)
    state = State.load(state.path)
    run_cycle(state, [trade("ETH/USDT")], send)
    assert [e["sequence"] for e in ids] == [1, 2, 3]
    assert len({e["id"] for e in ids}) == 3


# ------------------------------------------------------------ direct sink --
# The direct gateway (outside this repo) finalizes on chain and never ranks.

def direct_cycle(state, rows, send):
    return forwarder.cycle(state, CFG, lambda: snap(rows), send,
                           now_ms=lambda: 1_700_000_000_000,
                           replies=forwarder.DIRECT)


def test_direct_finalized_confirms_and_round_trips(tmp_path):
    state = new_state(tmp_path)
    assert direct_cycle(state, [trade("ETH/USDT")], lambda p: "finalized") == \
        {"event": "confirmed", "side": "long"}
    assert direct_cycle(state, [], lambda p: "finalized") == \
        {"event": "confirmed", "side": "flat"}
    reloaded = State.load(state.path)
    assert reloaded.confirmed == "flat" and reloaded.sequence == 2
    assert reloaded.pending is None


@pytest.mark.parametrize("reply", ["finality-pending", "pending", "busy"])
def test_direct_hold_replies_resend_the_same_bytes(tmp_path, reply):
    state = new_state(tmp_path)
    first = []
    assert direct_cycle(state, [trade("ETH/USDT")],
                        lambda p: first.append(p) or reply) == \
        {"event": "pending", "reply": reply}
    again = []
    state2 = State.load(state.path)
    assert direct_cycle(state2, [], lambda p: again.append(p) or "finalized") == \
        {"event": "confirmed", "side": "long"}
    assert again == first                       # byte-identical resend


def test_direct_closed_unsent_drops_and_rederives(tmp_path):
    state = new_state(tmp_path)
    report = direct_cycle(state, [trade("ETH/USDT")], lambda p: "closed-unsent")
    assert report == {"event": "dropped", "reply": "closed-unsent", "side": "flat"}
    reloaded = State.load(state.path)
    # nothing reached the venue: side unchanged, signal forgotten, sequence spent
    assert reloaded.confirmed == "flat" and reloaded.pending is None
    assert reloaded.sequence == 1
    # the position still differs, so the next cycle issues a NEW signal
    sent = []
    report = direct_cycle(reloaded, [trade("ETH/USDT")],
                          lambda p: sent.append(json.loads(p)) or "finalized")
    assert report == {"event": "confirmed", "side": "long"}
    assert sent[0]["sequence"] == 2
    # ...and if freqtrade went back to flat meanwhile, nothing is sent at all
    (tmp_path / "b").mkdir()
    state3 = new_state(tmp_path / "b")
    direct_cycle(state3, [trade("ETH/USDT")], lambda p: "closed-unsent")
    assert direct_cycle(State.load(state3.path), [], lambda p: 1 / 0) == \
        {"event": "unchanged", "side": "flat"}


@pytest.mark.parametrize("reply", ["closed-failed", "review-required", "rejected",
                                   "scope-mismatch", "unknown", "ranked",
                                   "ranking-pending", "closed-unranked"])
def test_direct_everything_else_halts_and_keeps_pending(tmp_path, reply):
    state = new_state(tmp_path)
    with pytest.raises(Halt):
        direct_cycle(state, [trade("ETH/USDT")], lambda p: reply)
    reloaded = State.load(state.path)
    assert reloaded.pending is not None and reloaded.confirmed == "flat"


def test_kit_sink_never_accepts_direct_vocabulary(tmp_path):
    # 'finalized' and 'closed-unsent' mean nothing to the ranked reply table.
    for i, reply in enumerate(["finalized", "closed-unsent", "pending"]):
        (tmp_path / str(i)).mkdir()
        state = new_state(tmp_path / str(i))
        with pytest.raises(Halt):
            run_cycle(state, [trade("ETH/USDT")], lambda p, r=reply: r)
        assert State.load(state.path).pending is not None


class FakeConn:
    """Stands in for http.client.HTTPConnection — no socket is opened."""
    reply = (200, b"{}")
    seen = None

    def __init__(self, host, port, timeout):
        assert host == "127.0.0.1" and timeout == 65

    def request(self, method, path, body, headers):
        FakeConn.seen = (method, path, body, headers)

    def getresponse(self):
        status, body = FakeConn.reply

        class Resp:
            pass
        resp = Resp()
        resp.status = status
        resp.read = lambda n: body
        return resp

    def close(self):
        pass


@pytest.mark.parametrize("http_status,body,kit,direct", [
    (200, b'{"status":"ranked"}', "ranked", "unknown"),
    (200, b'{"status":"finalized"}', "unknown", "finalized"),
    (200, b'{"status":"closed-unsent"}', "unknown", "closed-unsent"),
    (200, b'{"status":"pending"}', "unknown", "pending"),
    (200, b'{"status":"closed-failed"}', "unknown", "closed-failed"),
    (200, b'{"status":"ranking-pending"}', "ranking-pending", "unknown"),
    (200, b'{"status":"closed-unranked"}', "closed-unranked", "unknown"),
    (200, b'{"status":"finality-pending"}', "finality-pending", "finality-pending"),
    (200, b'{"status":"review-required"}', "review-required", "review-required"),
    (200, b'{"status":"rejected","code":"X"}', "rejected", "rejected"),
    (429, b'{"code":"SIGNAL_IN_PROGRESS"}', "busy", "busy"),
    (409, b'{"code":"SIGNAL_RUN_SCOPE_MISMATCH"}', "scope-mismatch", "scope-mismatch"),
    (500, b'{"status":"finalized"}', "unknown", "unknown"),
    (200, b'not json', "unknown", "unknown"),
    (200, b'["finalized"]', "unknown", "unknown"),
    (200, b'', "unknown", "unknown"),
])
def test_receiver_replies_map_per_sink(monkeypatch, http_status, body, kit, direct):
    import http.client
    monkeypatch.setattr(http.client, "HTTPConnection", FakeConn)
    FakeConn.reply = (http_status, body)
    payload = b'{"id":"fwd-000000000000000000000001"}'
    kw = dict(port=8787, token="t" * 40, run_scope="s" * 64)
    assert forwarder.send_http(payload, **kw) == kit
    assert forwarder.send_direct(payload, **kw) == direct
    method, path, sent, headers = FakeConn.seen
    assert (method, path, sent) == ("POST", "/signal", payload)
    assert headers["Authorization"] == "Bearer " + "t" * 40
    assert headers["X-AudaceFi-Run-Scope"] == "s" * 64
    assert headers["Content-Length"] == str(len(payload))


# ------------------------------------------------------------------ cutoff --

CUT = Config(pair="ETH/USDT", symbol="TEST", target_bps=2000, expiry_s=55,
             flat_after_ms=1_000_000)


def unreachable():
    raise AssertionError("freqtrade must not be read past the cutoff")


def test_before_the_cutoff_the_bot_position_is_mirrored(tmp_path):
    state, sent = new_state(tmp_path), []
    report = forwarder.cycle(state, CUT, lambda: snap([trade("ETH/USDT")]),
                             lambda p: sent.append(p) or "ranked", now_ms=lambda: 999_999)
    assert report == {"event": "confirmed", "side": "long"} and len(sent) == 1


def test_past_the_cutoff_a_long_is_closed_without_reading_the_bot(tmp_path):
    state, sent = new_state(tmp_path), []
    forwarder.cycle(state, CUT, lambda: snap([trade("ETH/USDT")]),
                    lambda p: sent.append(p) or "ranked", now_ms=lambda: 999_999)
    report = forwarder.cycle(state, CUT, unreachable,
                             lambda p: sent.append(p) or "ranked", now_ms=lambda: 1_000_000)
    assert report == {"event": "confirmed", "side": "flat"}
    flat = json.loads(sent[-1])
    assert flat["side"] == "flat" and flat["targetBps"] == 0 and flat["sequence"] == 2


def test_past_the_cutoff_a_flat_book_stays_flat_whatever_the_bot_holds(tmp_path):
    state, sent = new_state(tmp_path), []
    report = forwarder.cycle(state, CUT, unreachable, sent.append, now_ms=lambda: 2_000_000)
    assert report == {"event": "unchanged", "side": "flat", "cutoff": True} and sent == []


def test_a_pending_entry_is_settled_first_then_closed(tmp_path):
    state, sent = new_state(tmp_path), []
    forwarder.cycle(state, CUT, lambda: snap([trade("ETH/USDT")]),
                    lambda p: sent.append(p) or "finality-pending", now_ms=lambda: 999_999)
    assert state.pending["side"] == "long"
    forwarder.cycle(state, CUT, unreachable, lambda p: "ranked", now_ms=lambda: 1_500_000)
    assert state.confirmed == "long" and state.pending is None
    report = forwarder.cycle(state, CUT, unreachable, lambda p: "ranked", now_ms=lambda: 1_500_000)
    assert report == {"event": "confirmed", "side": "flat"}


def test_the_cutoff_time_needs_an_offset():
    assert forwarder.parse_flat_after("2026-12-12T04:00:00+00:00") == 1_797_048_000_000
    assert forwarder.parse_flat_after("2026-12-12T01:00:00-03:00") == 1_797_048_000_000
    assert forwarder.parse_flat_after("2026-12-12T04:00:00Z") == 1_797_048_000_000
    with pytest.raises(ValueError):
        forwarder.parse_flat_after("2026-12-12T04:00:00")
