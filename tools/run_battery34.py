"""Plan §17 topic 34: the opening-range retest on the 17 legacy crypto pairs,
1-minute bars, anchored on 09:30 America/New_York. Two candidates
(`ORR_loose`, `ORR_strict`) judged on the net daily t; ORACLE and NOISE arms
on the loose candidate's own entries.

  uv run python tools/fetch_klines_1m_session.py        (once)
  uv run python tools/run_battery34.py

Topic 35 runs the same code on Binance's US-stock perpetuals: the settings
below are module globals that `tools/run_battery35.py` replaces through
`configure`. `--check <results.json>` recomputes with the current settings,
writes nothing, and compares every figure with a recorded run.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_battery import LEDGER, ROOT  # noqa: E402

from factory.costs import WORKING  # noqa: E402
from factory.screens import opening_range as orr  # noqa: E402
from factory.universe import LEGACY_17  # noqa: E402

DATA = Path.home() / "freqtrade-data" / "binance_1m_us_session"
SPAN = ("2021-01-01", "2025-12-31")
SEED = 20261228
T_MIN = 2.0
FEE_ARTICLE_ROUND_TRIP = 0.0005
UNIVERSE = list(LEGACY_17)
FEE_SIDE = WORKING.fee_per_side      # the judged net figure
HOLIDAYS: frozenset = frozenset()    # New York dates dropped from every pair
TOPIC, BATTERY = 34, "topic34"
CLASSES: dict = {}                   # {label: [symbols]} reported, not judged


def configure(**kw) -> None:
    """Replace module settings (topic 35). Unknown names are an error."""
    for k, v in kw.items():
        if k not in globals():
            raise KeyError(k)
        globals()[k] = v


def load(sym: str) -> pd.DataFrame:
    df = pd.read_feather(DATA / f"{sym}_USDT-1m.feather")
    lo = pd.Timestamp(SPAN[0], tz="UTC")
    hi = pd.Timestamp(SPAN[1], tz="UTC") + pd.Timedelta(days=1)
    return df[(df["date"] >= lo) & (df["date"] < hi)]   # nothing after HARD_STOP


def trades_for(sym: str, df: pd.DataFrame, rng) -> tuple[list, dict]:
    rows, skips = [], {}
    for day, minute, o, h, l, c in orr.sessions(df):
        if not (SPAN[0] <= day <= SPAN[1]) or day in HOLIDAYS:
            continue
        for name, strict in (("ORR_loose", False), ("ORR_strict", True)):
            s = orr.find_setup(minute, o, h, l, c, strict=strict)
            if "skip" in s:
                key = f"{name}:{s['skip']}"
                skips[key] = skips.get(key, 0) + 1
                continue
            base = {"sym": sym, "day": day, "book": name, "side": s["side"],
                    "entry": s["entry"], "risk": s["risk"],
                    "risk_pct": s["risk"] / s["entry"]}
            res = orr.resolve(o, h, l, c, s["entry_idx"], s["side"],
                              s["entry"], s["risk"])
            other = orr.resolve(o, h, l, c, s["entry_idx"], -s["side"],
                                s["entry"], s["risk"])
            res["excess"] = orr.excess(res["r"], other["r"])
            res["baseline"] = 0.5 * (res["r"] + other["r"])
            rows.append({**base, **res})
            if strict:
                continue
            by_side = {s["side"]: res["r"], -s["side"]: other["r"]}
            # the article's table: the same entries at thirteen targets
            for tg in orr.TARGETS:
                r = orr.resolve(o, h, l, c, s["entry_idx"], s["side"],
                                s["entry"], s["risk"], target=float(tg))
                rows.append({**base, "book": f"loose@{tg}", **r})
            # arms: same bar, same R distance, same target and exit rules
            for arm, side in (("ORACLE", orr.oracle_side(c, s["entry"])),
                              ("NOISE", 1 if rng.random() < 0.5 else -1)):
                r = orr.resolve(o, h, l, c, s["entry_idx"], side,
                                s["entry"], s["risk"])
                r["excess"] = orr.excess(by_side[side], by_side[-side])
                r["baseline"] = 0.5 * (by_side[1] + by_side[-1])
                rows.append({**base, "book": arm, "side": side, **r})
    return rows, skips


def book_stats(t: pd.DataFrame) -> dict:
    fee_r = 2 * FEE_SIDE / t["risk_pct"]
    art_r = FEE_ARTICLE_ROUND_TRIP / t["risk_pct"]
    out = {
        "gross": orr.day_stats(t["day"], t["r"]),
        "net": orr.day_stats(t["day"], t["r"] - fee_r),
        "net_5bp_round_trip": orr.day_stats(t["day"], t["r"] - art_r),
        "excess_gross": (orr.day_stats(t["day"], t["excess"])
                         if t["excess"].notna().all() else None),
        "baseline_mean_R": round(float(t["baseline"].mean()), 4),
        "share_both_level_exit": round(float(t["both"].mean()), 4),
        "win_rate": orr.day_clustered_rate(t["day"], t["kind"] == "target"),
        "share_time_exit": round(float((t["kind"] == "time").mean()), 4),
        "share_long": round(float((t["side"] == 1).mean()), 4),
        "median_risk_pct": round(float(t["risk_pct"].median()) * 100, 4),
        "median_fee_in_R": round(float(fee_r.median()), 3),
        "by_year": {},
    }
    if FEE_SIDE != WORKING.fee_per_side:
        out["net_working_fee"] = orr.day_stats(
            t["day"], t["r"] - 2 * WORKING.fee_per_side / t["risk_pct"])
    for y, g in t.groupby(t["day"].str[:4]):
        out["by_year"][y] = {
            "gross": orr.day_stats(g["day"], g["r"]),
            "net": orr.day_stats(g["day"], g["r"] - 2 * FEE_SIDE / g["risk_pct"]),
        }
    return out


def compute() -> dict:
    rng = np.random.default_rng(SEED)
    rows, skips, bars = [], {}, {}
    for sym in UNIVERSE:
        df = load(sym)
        bars[sym] = int(len(df))
        r, s = trades_for(sym, df, rng)
        rows += r
        for k, v in s.items():
            skips[k] = skips.get(k, 0) + v
    t = pd.DataFrame(rows)
    books = {b: book_stats(t[t["book"] == b])
             for b in ("ORR_loose", "ORR_strict", "ORACLE", "NOISE")}

    oracle_t = books["ORACLE"]["gross"]["t"]
    noise_t = books["NOISE"]["excess_gross"]["t"]     # amended: on the excess
    valid = bool(oracle_t is not None and oracle_t >= T_MIN
                 and noise_t is not None and abs(noise_t) < T_MIN)

    table = []
    for tg in orr.TARGETS:
        g = t[t["book"] == f"loose@{tg}"]
        w = orr.day_clustered_rate(g["day"], g["kind"] == "target")
        table.append({"target_R": tg, "break_even": round(1 / (1 + tg), 4),
                      "win_rate": w["rate"], "se_days": w["se"],
                      "share_time_exit": round(float((g["kind"] == "time").mean()), 4),
                      "share_both_level_exit": round(float(g["both"].mean()), 4),
                      "mean_R_gross": round(float(g["r"].mean()), 4)})
    g10 = t[t["book"] == "loose@10"]
    loose = t[t["book"] == "ORR_loose"]
    daily_sum = loose.groupby("day")["r"].sum()
    top5 = float(daily_sum.nlargest(5).sum())
    total = float(daily_sum.sum())
    described = {
        "targets": table,
        "mfe_mean_R_to_10R_exit": round(float(g10["mfe"].mean()), 3),
        "mae_mean_R_to_10R_exit": round(float(g10["mae"].mean()), 3),
        "gross_R_total": round(total, 1),
        "gross_R_best_five_days": round(top5, 1),
        "trades_per_day": round(len(loose) / loose["day"].nunique(), 2),
        "strict_minus_loose_win_rate": round(
            books["ORR_strict"]["win_rate"]["rate"] - books["ORR_loose"]["win_rate"]["rate"], 4),
    }
    et = books["ORR_loose"]["excess_gross"]["t"]      # amended: on the excess
    described["article_reproduces_on_crypto"] = bool(et is not None and abs(et) < T_MIN)

    verdicts = {}
    for b in ("ORR_loose", "ORR_strict"):
        nt = books[b]["net"]["t"]
        verdicts[b] = "PASS" if (valid and nt is not None and nt >= T_MIN) else (
            "KILL" if valid else "INVALID_RUN")

    if CLASSES:
        described["by_class"] = {}
        for label, syms in CLASSES.items():
            g = t[t["sym"].isin(syms)]
            described["by_class"][label] = {
                b: {k: v for k, v in book_stats(g[g["book"] == b]).items()
                    if k != "by_year"}
                for b in ("ORR_loose", "ORR_strict")}
        described["by_quarter"] = {}
        q = loose["day"].str[:4] + "Q" + ((loose["day"].str[5:7].astype(int) + 2) // 3).astype(str)
        for label, g in loose.groupby(q):
            described["by_quarter"][label] = {
                "gross": orr.day_stats(g["day"], g["r"]),
                "excess_gross": orr.day_stats(g["day"], g["excess"])}
    return {"topic": TOPIC, "span": SPAN, "universe": UNIVERSE, "seed": SEED,
            "fee_per_side_judged": FEE_SIDE,
            "bars_read": bars, "run_valid": valid, "verdicts": verdicts,
            "books": books, "described": described, "skips": skips}


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--check":
        old = json.loads(Path(sys.argv[2]).read_text())
        new = json.loads(json.dumps(compute()))
        new.pop("fee_per_side_judged")
        same = new == old
        print("identical to the recorded run" if same else "DIFFERS from the recorded run")
        sys.exit(0 if same else 1)
    result = compute()
    valid, verdicts, books = result["run_valid"], result["verdicts"], result["books"]
    window = SPAN[0].replace("-", "") + "-" + SPAN[1].replace("-", "")
    out_dir = ROOT / "runs" / f"battery-{BATTERY}-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True)
    (out_dir / "results.json").write_text(json.dumps(result, indent=1))

    from factory.ledgers import trials
    for b in ("ORR_loose", "ORR_strict"):
        trials.append(LEDGER, "factor_screen", out_dir.name, {
            "factors": [b], "battery": BATTERY, "design": "event_study_days",
            "window": window, "run_valid": valid,
            "verdict": verdicts[b], "t_net": books[b]["net"]["t"],
            "t_gross": books[b]["gross"]["t"],
            "t_excess_gross": books[b]["excess_gross"]["t"]})
    for b in ("ORACLE", "NOISE"):
        trials.append(LEDGER, "factor_screen", out_dir.name, {
            "factors": [b], "battery": BATTERY, "design": "event_study_days",
            "window": window, "arm": True, "run_valid": valid,
            "t_gross": books[b]["gross"]["t"],
            "t_excess_gross": books[b]["excess_gross"]["t"]})
    print(json.dumps({k: result[k] for k in
                      ("run_valid", "verdicts", "described")}, indent=1))
    print(f"written: {out_dir}/results.json")


if __name__ == "__main__":
    main()
