"""Plan §17 topic 33: the futures drift control. Four books on topic 20's
frozen universe and settings — `trend_carry`, an always-long book on the
same cells, and each of them with an expanding volatility estimate. No
book is a candidate; nothing passes or advances.

  uv run python tools/run_battery33.py --data <.../data/futures>
      in sample, 2000-2019. Reads no row after 2019-12-31.
  uv run python tools/run_battery33.py --prepare-reread <in-sample run dir>
      builds the run directory the user signs (HG2b); reads nothing.
  uv run factory approve <run-id> hg2b              (the human's signature)
  uv run python tools/run_battery33.py --data <...> --reread <run-id>
      verifies the signature, then reads 2020-01-01 -> 2024-03-28 again.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_battery import LEDGER, ROOT  # noqa: E402

from factory import futures  # noqa: E402
from factory.screens import drift_control as dc  # noqa: E402
from factory.screens.book import BookSpec, simulate  # noqa: E402
from factory.screens.ts_screen import run_net_book_screen, window_stats  # noqa: E402

SOURCE_RUN = "battery-topic20-20261203-134744"
READ22 = "20261203-140534-futures-holdout-read-topic"
HOLDOUT_LEDGER = ROOT / "ledgers" / "holdout_futures.json"
WINDOW = "20200101-20240328"
HOLDOUT = ("2020-01-01", "2024-03-28")
IS_SPAN = (futures.IS_START, futures.HARD_STOP)
IS_SR_NET = 1.112
CARVER = dict(vol_target_annual=0.20, ann_factor=futures.ANN_FACTOR,
              idm=2.5, vol_floor_annual=0.005)
SPEC = BookSpec(buffer=0.10, **CARVER)
FILL_DELAY = 1
T_MIN = 2.0
CONTROLS = ["long_only", "trend_carry_slowvol", "long_only_slowvol"]


def books(data_dir: Path, hard_stop: str, span) -> dict:
    """Run the four books with data up to `hard_stop`; stats on `span`."""
    src = json.loads((ROOT / "runs" / SOURCE_RUN / "results.json").read_text())
    allowed = src["universe"]["allowed"]
    frames = futures.load_frozen(data_dir, sorted(allowed), hard_stop)
    fc, used = futures.net_forecast_panel(frames, "trend_carry", allowed)
    rets = futures.panel(used, "ret", fill=0.0)
    costs = futures.cost_panel(data_dir, used)
    hold = futures.holding_cost_panel(
        costs, futures.rolls_per_year(data_dir, list(used)))
    lo = dc.long_only_panel(fc)
    slow = dc.expanding_vol(rets, SPEC)

    def run(forecast, sigma=None):
        return simulate(forecast, rets, SPEC, sigma=sigma, cost_per_side=costs,
                        holding_cost=hold, fill_delay=FILL_DELAY)

    sims = {"trend_carry": run(fc), "long_only": run(lo),
            "trend_carry_slowvol": run(fc, slow),
            "long_only_slowvol": run(lo, slow)}

    # the regression arm: the same book through the judge topics 20 and 22 used
    judged = run_net_book_screen("trend_carry", fc, rets, SPEC,
                                 [("window", span[0], span[1])],
                                 cost_per_side=costs, holding_cost=hold,
                                 fill_delay=FILL_DELAY)
    same = float((judged["daily"]["net"] - sims["trend_carry"]["daily"]["net"])
                 .abs().max())
    regression = {"sr_net": judged["book"]["sr_net"],
                  "t": judged["pooled"]["trend_carry"]["t"],
                  "max_abs_diff_vs_direct_simulate": same,
                  "n_instruments": len(used)}

    out = {}
    for name, sim in sims.items():
        d = sim["daily"].loc[span[0]:span[1]]
        net_held = sim["held"].loc[span[0]:span[1]].sum(axis=1)
        out[name] = {
            "net": window_stats(sim["daily"]["net"], *span, futures.ANN_FACTOR),
            "gross": window_stats(sim["daily"]["gross"], *span, futures.ANN_FACTOR),
            "net_per_fold": {fid: window_stats(sim["daily"]["net"], s, e,
                                               futures.ANN_FACTOR)
                             for fid, s, e in futures.FOLDS
                             if s >= span[0] and e <= span[1]},
            "vol_ann": round(float(d["net"].std()) * futures.ANN_FACTOR ** 0.5, 4),
            "turnover_ann": round(float(d["turnover"].mean()) * futures.ANN_FACTOR, 2),
            "cost_ann": round(float(d["cost"].mean()) * futures.ANN_FACTOR, 4),
            "exposure_mean": round(float(d["exposure"].mean()), 2),
            "net_exposure_mean": round(float(net_held.mean()), 2),
            "share_days_net_long": round(float((net_held > 0).mean()), 3),
        }
    daily = {n: s["daily"]["net"].loc[span[0]:span[1]] for n, s in sims.items()}
    return {"regression": regression, "books": out, "daily": daily}


def readings(res: dict, span, b: float | None = None) -> dict:
    """Q1-Q3 of the registration. `b` None fits beta on this span."""
    d, bk = res["daily"], res["books"]
    fitted = b is None
    if fitted:
        b = dc.beta(d["trend_carry"], d["long_only"])
    resid = window_stats(dc.residual(d["trend_carry"], d["long_only"], b),
                         *span, futures.ANN_FACTOR)
    lo = bk["long_only"]["net"]
    return {
        "Q1_long_only_t": lo["t"], "Q1_long_only_sr_net": lo["sr_ann"],
        "Q1_long_only_reaches_t2": bool(lo["t"] >= T_MIN),
        "Q2_beta": round(b, 4), "Q2_beta_fitted_on_this_span": fitted,
        "Q2_residual": resid,
        "Q2_beyond_drift": bool(resid and resid["t"] >= T_MIN),
        "Q3_trend_carry_minus_slowvol": round(
            bk["trend_carry"]["net"]["sr_ann"]
            - bk["trend_carry_slowvol"]["net"]["sr_ann"], 3),
        "Q3_long_only_minus_slowvol": round(
            bk["long_only"]["net"]["sr_ann"]
            - bk["long_only_slowvol"]["net"]["sr_ann"], 3),
        "corr_trend_carry_long_only": round(
            float(d["trend_carry"].corr(d["long_only"])), 3),
    }


def in_sample(data_dir: Path) -> None:
    from factory.ledgers import trials

    res = books(data_dir, futures.HARD_STOP, IS_SPAN)
    reg = res["regression"]
    r1 = (abs(reg["sr_net"] - IS_SR_NET) < 1e-9
          and reg["max_abs_diff_vs_direct_simulate"] == 0.0)
    out_dir = ROOT / "runs" / f"battery-topic33-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True)
    out = {"span": IS_SPAN, "valid_R1": r1, "regression": reg,
           "books": res["books"]}
    if r1:
        out["readings"] = readings(res, IS_SPAN)
    trials.append(LEDGER, "factor_screen", out_dir.name,
                  {"factor": "trend_carry", "battery": "topic33-regression",
                   "design": "time_series_book_net", "identical": r1})
    for name in CONTROLS:
        trials.append(LEDGER, "factor_screen", out_dir.name,
                      {"factor": name, "battery": "topic33",
                       "design": "time_series_book_net_control",
                       "run_valid": r1})
    (out_dir / "results.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    print("results:", out_dir / "results.json")
    if not r1:
        sys.exit("R1 failed: the regression arm does not reproduce topic 20 — "
                 "the run is invalid and nothing is read")


def prepare_reread(is_run: Path) -> None:
    from factory.orchestrator import manifest as mf
    from review_packet import topic_text

    res = json.loads((is_run / "results.json").read_text())
    if not res.get("valid_R1"):
        sys.exit("the in-sample run is invalid; no reread is prepared")
    run_dir = mf.new_run("futures drift control second read topic 33",
                         ROOT / "runs")
    art = mf.artifacts_dir(run_dir)
    (art / "prereg.md").write_text(
        topic_text((ROOT / "docs" / "PLAN.md").read_text(), 33))
    (art / "dossier.json").write_text(json.dumps(
        {"in_sample_run": is_run.name, **res}, indent=1))
    print("prepared:", run_dir.name)
    print("the user signs with:  uv run", mf.approve_command(run_dir.name, "hg2b"))


def reread(data_dir: Path, run_id: str) -> None:
    from factory.ledgers import trials
    from factory.orchestrator.approvals import verify

    run_dir = ROOT / "runs" / run_id
    rec = verify(run_dir, "hg2b")   # raises unless signed and untampered
    dossier = json.loads((run_dir / "artifacts" / "dossier.json").read_text())
    b = dossier["readings"]["Q2_beta"]
    print(f"HG2b verified (signed {rec['signed_at']}); reading {WINDOW} again.")

    res = books(data_dir, HOLDOUT[1], HOLDOUT)
    reg = res["regression"]
    prior = json.loads((ROOT / "runs" / READ22 / "holdout_result.json").read_text())
    r2 = (reg["sr_net"] == prior["book"]["sr_net"]
          and reg["t"] == prior["pooled"]["trend_carry"]["t"]
          and reg["max_abs_diff_vs_direct_simulate"] == 0.0)
    out = {"window": HOLDOUT, "reread": True, "valid_R2": r2,
           "regression": reg, "books": res["books"],
           "beta_from_in_sample": b}
    if r2:
        out["readings"] = readings(res, HOLDOUT, b)
    trials.append(LEDGER, "holdout_read", run_dir.name,
                  {"factors": ["trend_carry"] + CONTROLS, "battery": "topic33",
                   "window": WINDOW, "reread": True,
                   "design": "time_series_book_net_control", "run_valid": r2})
    led = json.loads(HOLDOUT_LEDGER.read_text())
    for w in led["windows"]:
        if w["range"] == WINDOW:
            w.setdefault("rereads", []).append(
                {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "run": run_dir.name,
                 "approval": rec["signed_at"],
                 "note": "descriptive second read, Plan §17 topic 33"})
    HOLDOUT_LEDGER.write_text(json.dumps(led, indent=1))
    (run_dir / "holdout_reread.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    if not r2:
        sys.exit("R2 failed: the regression arm does not reproduce topic 22")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path)
    ap.add_argument("--prepare-reread", type=Path)
    ap.add_argument("--reread")
    a = ap.parse_args()
    if a.prepare_reread:
        prepare_reread(a.prepare_reread)
    elif a.reread:
        reread(a.data, a.reread)
    else:
        in_sample(a.data)


if __name__ == "__main__":
    main()
