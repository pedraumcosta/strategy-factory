"""AudaceFi forwarder (§17 topic 17) — mirrors ONE pair's confirmed freqtrade
position into AudaceFi long/flat signals. It never originates a decision: the
only thing it ever says is "the bot's confirmed position changed".

Shape: poll freqtrade's REST API (the poller's credentials), derive the
confirmed spot position for the single mapped pair, and when — and only when —
it differs from the last AudaceFi-confirmed state, emit one signal event
(`{id, sequence, symbol, side, targetBps, expiresAtMs}`) to the configured
sink: stdout JSON Lines (the kit's offline preview) or the kit's local HTTP
receiver. Everything ambiguous fails closed: an unreachable API, a bot not
running, a short or malformed position, a corrupt state file, or an
unresolved earlier signal each emit nothing. An entry order that is placed
but wholly unfilled is not ambiguous, only early: that cycle waits.

State is one JSON file (`AUDACEFI_STATE`), written atomically BEFORE any send
(the kit's save-before-send rule), holding the last confirmed side, the
per-journal sequence, and the pending signal until a ranked receipt confirms
it. `forwarder.py init` creates it only after the operator asserts a
reconciled zero position — a missing file is never defaulted.

Env: FT_API_URL/FT_API_USER/FT_API_PASS (as the poller), AUDACEFI_PAIR
(freqtrade pair, e.g. ETH/USDT), AUDACEFI_SYMBOL (approved spot symbol),
AUDACEFI_TARGET_BPS, AUDACEFI_EXPIRY_S (<=60), AUDACEFI_STATE (file path),
AUDACEFI_EMIT (stdout|http|direct), AUDACEFI_RECEIVER_PORT,
AUDACEFI_RECEIVER_TOKEN, AUDACEFI_RUN_SCOPE (http and direct sinks; the token
never appears in argv or logs), AUDACEFI_FLAT_AFTER (optional ISO-8601 time
with an offset).

The one thing it says that the bot did not: from AUDACEFI_FLAT_AFTER on, the
target is flat whatever freqtrade holds, and freqtrade is no longer read. The
league forfeits a wallet that is not back in USDC at the season's end
snapshot, so the exit cannot depend on the bot or on the link to it.

Sinks: `http` is the kit's own receiver, where only a `ranked` receipt
confirms. `direct` is the direct gateway kept outside this repo, which drives
the kit's lower-level flow on a deployment that cannot prove a ranking: it
confirms on `finalized`, and its `closed-unsent` (nothing reached the venue)
drops the pending signal so the next cycle re-derives it from freqtrade.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from factory.observer import poller

SIDES = ("long", "flat")
SYMBOL_RE = re.compile(r"[A-Z0-9_-]{1,16}\Z")
ID_RE = re.compile(r"[A-Za-z0-9_-]{8,64}\Z")

# Receiver replies that leave the pending signal pending (retry next cycle).
HOLD = {"finality-pending", "ranking-pending", "busy"}
# Replies that stop the forwarder until an operator looks (pending kept).
HALT = {"review-required", "rejected", "unknown", "scope-mismatch", "closed-unranked"}


@dataclass(frozen=True)
class Replies:
    """What one sink's replies mean. Anything in none of the sets halts."""
    confirm: frozenset   # the pending side is now the confirmed side
    hold: frozenset      # keep the pending signal; resend the same bytes next cycle
    drop: frozenset = frozenset()   # nothing was sent: forget the signal, side unchanged


# The kit's receiver (and the stdout preview): only a ranked receipt confirms.
RANKED = Replies(confirm=frozenset({"ranked"}), hold=frozenset(HOLD))
# The direct gateway finalizes on chain but can never prove a ranking, so it never
# says "ranked" — and a "ranked" reply on this sink is unrecognized, i.e. a halt.
DIRECT = Replies(confirm=frozenset({"finalized"}),
                 hold=frozenset({"finality-pending", "pending", "busy"}),
                 drop=frozenset({"closed-unsent"}))


class Halt(Exception):
    """A condition the forwarder refuses to act past without an operator."""


class Unsettled(Exception):
    """The bot is mid-transition and its position is not yet a fact: wait a
    cycle, send nothing, change nothing. Never a halt — it resolves by itself
    within the bot's own order timeout."""


# ---------------------------------------------------------------- position --

def position_from_snapshot(snap: dict, pair: str) -> str:
    """Confirmed spot position for one pair, from a poller snapshot.

    Returns "long" or "flat"; raises Halt on anything ambiguous, and
    Unsettled while an entry order sits wholly unfilled (a partial fill is
    already a long). Other pairs' trades are ignored — the bot may trade
    many, we mirror one.
    """
    if not snap.get("ok"):
        raise Halt(f"freqtrade unreachable: {snap.get('error')}")
    if snap.get("state") != "running":
        raise Halt(f"bot state {snap.get('state')!r}, expected 'running'")
    rows = snap.get("status")
    if not isinstance(rows, list):
        raise Halt("status payload is not a list")
    mine, unfilled = [], []
    for row in rows:
        if not isinstance(row, dict) or "pair" not in row:
            raise Halt("malformed status row")
        if row["pair"] != pair:
            continue
        if row.get("is_short"):
            raise Halt("short position needs operator review; spot has no mapping")
        if not row.get("is_open", True):
            continue
        amount = row.get("amount")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) \
                or amount < 0:
            raise Halt(f"open trade with non-positive amount: {amount!r}")
        if amount == 0:
            # freqtrade opens the trade row when it PLACES the entry order, so
            # until the first fill the row is open with amount 0 and an open
            # order (2026-12-08: a poll landed in that window and halted the
            # run for a day). Zero with no open order is still unexplained.
            if row.get("has_open_orders") is not True:
                raise Halt("open trade with non-positive amount: "
                           f"{amount!r} and no open order")
            unfilled.append(row)
            continue
        mine.append(row)
    if len(mine) + len(unfilled) > 1:
        raise Halt(f"{len(mine) + len(unfilled)} open trades on {pair}; "
                   "expected at most one")
    if unfilled:
        raise Unsettled("entry order placed, nothing filled yet")
    return "long" if mine else "flat"


# ------------------------------------------------------------------ signal --

def build_signal(*, signal_id: str, sequence: int, symbol: str, side: str,
                 target_bps: int, expires_at_ms: int) -> bytes:
    """One signal event, validated against the kit's documented constraints."""
    if not ID_RE.fullmatch(signal_id):
        raise ValueError("signal id must be 8-64 URL-safe characters")
    if type(sequence) is not int or sequence < 1:
        raise ValueError("sequence must be a positive integer")
    if not SYMBOL_RE.fullmatch(symbol) or symbol == "USDC":
        raise ValueError(f"not an approved spot symbol: {symbol!r}")
    if side not in SIDES:
        raise ValueError(f"side must be long or flat, got {side!r}")
    if side == "long" and not 1 <= target_bps <= 10_000:
        raise ValueError("a long needs targetBps in 1..10000")
    if side == "flat" and target_bps != 0:
        raise ValueError("a flat carries targetBps 0")
    if type(expires_at_ms) is not int or expires_at_ms <= 0:
        raise ValueError("expiresAtMs must be a positive integer")
    payload = json.dumps({
        "id": signal_id, "sequence": sequence, "symbol": symbol, "side": side,
        "targetBps": target_bps, "expiresAtMs": expires_at_ms,
    }, separators=(",", ":")).encode("ascii")
    if len(payload) > 512:
        raise ValueError("signal exceeds 512 bytes")
    return payload


# ------------------------------------------------------------------- state --

@dataclass
class State:
    confirmed: str                 # last AudaceFi-confirmed side
    sequence: int                  # last used sequence for this journal
    pending: dict | None           # {"side", "payload" (str), "run_scope"} | None
    path: Path

    @classmethod
    def init(cls, path: Path) -> "State":
        """Create the initial file; refuses to overwrite. The operator calling
        this asserts the AudaceFi position is a reconciled zero."""
        if path.exists():
            raise Halt(f"{path} exists — init never overwrites a journal state")
        state = cls(confirmed="flat", sequence=0, pending=None, path=path)
        state.save()
        return state

    @classmethod
    def load(cls, path: Path) -> "State":
        try:
            raw = json.loads(path.read_text())
            confirmed, sequence, pending = raw["confirmed"], raw["sequence"], raw["pending"]
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as e:
            raise Halt(f"state file unreadable ({e!r}) — run init or restore it") from e
        pending_ok = pending is None or (
            isinstance(pending, dict)
            and pending.get("side") in SIDES
            and isinstance(pending.get("payload"), str))
        if confirmed not in SIDES or type(sequence) is not int or sequence < 0 \
                or not pending_ok:
            raise Halt("state file failed validation — restore it before forwarding")
        return cls(confirmed=confirmed, sequence=sequence, pending=pending, path=path)

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"confirmed": self.confirmed,
                                   "sequence": self.sequence,
                                   "pending": self.pending}))
        tmp.replace(self.path)


# ------------------------------------------------------------------- cycle --

@dataclass
class Config:
    pair: str
    symbol: str
    target_bps: int
    expiry_s: int
    flat_after_ms: int | None = None   # from this time on the target is flat

    def __post_init__(self) -> None:
        if not 0 < self.expiry_s <= 60:
            raise ValueError("expiry must be within (0, 60] seconds")
        if self.flat_after_ms is not None and (
                type(self.flat_after_ms) is not int or self.flat_after_ms <= 0):
            raise ValueError("flat_after_ms must be a positive integer")


def parse_flat_after(text: str) -> int:
    """AUDACEFI_FLAT_AFTER -> epoch ms. A time without an offset is refused:
    a deadline read in the wrong zone is hours off."""
    from datetime import datetime
    when = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    if when.tzinfo is None:
        raise ValueError("AUDACEFI_FLAT_AFTER needs a UTC offset, e.g. 2026-12-12T04:00:00+00:00")
    return int(when.timestamp() * 1000)


def _settle(state: State, reply_status: str, replies: Replies = RANKED) -> dict:
    """Apply one transport reply to the pending signal. Fail-closed mapping."""
    pending = state.pending
    assert pending is not None
    if reply_status in replies.confirm:
        state.confirmed = pending["side"]
        state.pending = None
        state.save()
        return {"event": "confirmed", "side": state.confirmed}
    if reply_status in replies.drop:
        # The sink asserts the signal never reached the venue, so the position
        # there is what it was. The sequence stays consumed; the next cycle
        # re-derives the transition from freqtrade under a new id.
        state.pending = None
        state.save()
        return {"event": "dropped", "reply": reply_status, "side": state.confirmed}
    if reply_status in replies.hold:
        return {"event": "pending", "reply": reply_status}
    # HALT statuses and anything unrecognized: keep the saved signal, stop.
    raise Halt(f"receiver replied {reply_status!r}; operator must inspect "
               "before any further signal")


def cycle(state: State, cfg: Config,
          read_snapshot: Callable[[], dict],
          send: Callable[[bytes], str],
          now_ms: Callable[[], int] = lambda: time.time_ns() // 1_000_000,
          replies: Replies = RANKED) -> dict:
    """One forwarding cycle. Returns a report dict; emits at most one signal.

    Order: settle any pending signal first (same saved bytes — the kit treats
    a resend as reconciliation); only with nothing pending read freqtrade and
    forward a confirmed transition. Every refusal raises Halt upward.
    `replies` is the sink's reply table (RANKED unless the sink is direct).
    """
    if state.pending is not None:
        return _settle(state, send(state.pending["payload"].encode()), replies)

    past_cutoff = cfg.flat_after_ms is not None and now_ms() >= cfg.flat_after_ms
    # Past the cutoff freqtrade is not read at all: the exit must not wait on it.
    try:
        current = ("flat" if past_cutoff
                   else position_from_snapshot(read_snapshot(), cfg.pair))
    except Unsettled as wait:
        # Not a transition yet: the confirmed side stands and nothing is sent.
        # If the order fills, the next cycle sees a long; if it times out, the
        # bot drops the row and the next cycle sees flat.
        return {"event": "unsettled", "side": state.confirmed, "reason": str(wait)}
    if current == state.confirmed:
        return {"event": "unchanged", "side": current, **({"cutoff": True} if past_cutoff else {})}

    payload = build_signal(
        signal_id=f"fwd-{uuid.uuid4().hex[:24]}",
        sequence=state.sequence + 1, symbol=cfg.symbol, side=current,
        target_bps=cfg.target_bps if current == "long" else 0,
        expires_at_ms=now_ms() + cfg.expiry_s * 1000)
    # save-before-send: the journal knows the signal before the wire does.
    state.sequence += 1
    state.pending = {"side": current, "payload": payload.decode("ascii")}
    state.save()
    return _settle(state, send(payload), replies)


# -------------------------------------------------------------------- sinks --

def send_stdout(payload: bytes) -> str:
    """Offline sink: print the event for the kit's preview; nothing confirms
    it, so it reports 'ranked' ONLY under AUDACEFI_EMIT=stdout where the
    operator accepts preview semantics (state advances optimistically)."""
    print(payload.decode("ascii"), flush=True)
    return "ranked"


KIT_STATUSES = frozenset({"ranked", "finality-pending", "ranking-pending",
                          "review-required", "closed-unranked"})
DIRECT_STATUSES = frozenset({"finalized", "finality-pending", "pending",
                             "closed-unsent", "closed-failed", "review-required"})


def _post_signal(payload: bytes, *, port: int, token: str, run_scope: str,
                 statuses: frozenset) -> str:
    """POST one saved signal to a loopback receiver; returns its status.

    Only a 200 reply carrying one of `statuses` is passed through. Anything
    that is not a well-formed JSON reply maps to 'unknown' (halt).
    """
    import http.client
    if b"\n" in payload or b"\r" in payload or len(payload) > 512:
        raise ValueError("payload must be one line of at most 512 bytes")
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=65)
        try:
            conn.request("POST", "/signal", body=payload, headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "Content-Length": str(len(payload)),
                "X-AudaceFi-Run-Scope": run_scope,
            })
            resp = conn.getresponse()
            body = resp.read(4096)
            reply = json.loads(body) if body else {}
            if not isinstance(reply, dict):
                return "unknown"
            status = reply.get("status")
            if resp.status == 200 and status in statuses:
                return status
            if resp.status == 429 and reply.get("code") == "SIGNAL_IN_PROGRESS":
                return "busy"
            if resp.status == 409 and reply.get("code") == "SIGNAL_RUN_SCOPE_MISMATCH":
                return "scope-mismatch"
            if status == "rejected":
                return "rejected"
            return "unknown"
        finally:
            conn.close()
    except (OSError, ValueError):
        return "unknown"


def send_http(payload: bytes, *, port: int, token: str, run_scope: str) -> str:
    """POST one saved signal to the kit's local receiver (settle with RANKED)."""
    return _post_signal(payload, port=port, token=token, run_scope=run_scope,
                        statuses=KIT_STATUSES)


def send_direct(payload: bytes, *, port: int, token: str, run_scope: str) -> str:
    """POST one saved signal to the direct gateway (settle with DIRECT).

    Same wire shape as the kit's receiver, different vocabulary: the gateway
    reports 'finalized', never 'ranked'.
    """
    return _post_signal(payload, port=port, token=token, run_scope=run_scope,
                        statuses=DIRECT_STATUSES)


# --------------------------------------------------------------------- cli --

def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description="AudaceFi one-pair position forwarder")
    ap.add_argument("command", choices=["init", "once", "run"])
    args = ap.parse_args()

    state_path = Path(os.environ.get("AUDACEFI_STATE", "audacefi_state.json"))
    if args.command == "init":
        State.init(state_path)
        print(f"initialized {state_path} (confirmed=flat, sequence=0)")
        return

    cfg = Config(pair=os.environ["AUDACEFI_PAIR"],
                 symbol=os.environ["AUDACEFI_SYMBOL"],
                 target_bps=int(os.environ.get("AUDACEFI_TARGET_BPS", "2000")),
                 expiry_s=int(os.environ.get("AUDACEFI_EXPIRY_S", "55")),
                 flat_after_ms=(parse_flat_after(os.environ["AUDACEFI_FLAT_AFTER"])
                                if os.environ.get("AUDACEFI_FLAT_AFTER") else None))

    def read_snapshot() -> dict:
        base = os.environ.get("FT_API_URL", "http://127.0.0.1:8080")
        return poller.snapshot(base, os.environ.get("FT_API_USER", "freqtrader"),
                               os.environ.get("FT_API_PASS", ""))

    emit = os.environ.get("AUDACEFI_EMIT", "stdout")
    if emit not in ("stdout", "http", "direct"):
        raise SystemExit(f"AUDACEFI_EMIT must be stdout, http or direct, got {emit!r}")
    replies = RANKED
    if emit == "stdout":
        send = send_stdout
    else:
        port = int(os.environ["AUDACEFI_RECEIVER_PORT"])
        token = os.environ["AUDACEFI_RECEIVER_TOKEN"]
        scope = os.environ["AUDACEFI_RUN_SCOPE"]
        post = send_direct if emit == "direct" else send_http
        replies = DIRECT if emit == "direct" else RANKED
        send = lambda p: post(p, port=port, token=token, run_scope=scope)  # noqa: E731

    interval = int(os.environ.get("OBS_INTERVAL_SECS", "300"))
    while True:
        state = State.load(state_path)
        try:
            report = cycle(state, cfg, read_snapshot, send, replies=replies)
        except Halt as halt:
            report = {"event": "halt", "reason": str(halt)}
        print(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **report}),
              flush=True)
        if args.command == "once" or report["event"] == "halt":
            break
        time.sleep(interval)


if __name__ == "__main__":
    main()
