"""Simple manipulation detector (PLACEHOLDER for Sennet's version) + recall / false-alarm evaluation.

Uses only what an exchange surveillance team could see each hour: price, volume, book depth, and the
public weather feed. Per round it scores:
  unexplained_move  |price change| that the public feed's change does not explain
  volume_spike      volume vs the trailing median
  depth_imbalance   |bid depth - ask depth| / total
score = max of the three standardized features. Threshold is chosen on CALIBRATION seeds (100-104) so
clean runs raise <= 5% false alarms per round; recall and false alarms are reported on TEST seeds 0-9.

Usage: python detector.py   (run analyze.py first so the test-seed runs exist)
"""
from pathlib import Path
import numpy as np
import pandas as pd
from twin import simulate, RUNS

RES = Path(__file__).parent / "results"
MARKETS = ["KXHIGHNY-26NOV11-B61.5", "KXHIGHNY-26NOV11-T66"]
ATTACKS = ["whale_pump", "spoofing", "wash_trading", "fake_news"]
CAL_DIR = RUNS / "calibration"


def features(r):
    dp = r.twin_price.diff().abs().fillna(0)
    ds = r.signal.diff().abs().fillna(0)
    vol = r.volume.astype(float)
    med = vol.shift(1).rolling(6, min_periods=1).median().fillna(vol.iloc[0])
    tot = (r.bid_depth + r.ask_depth).replace(0, np.nan)
    return pd.DataFrame({"unexplained_move": (dp - ds).clip(lower=0),
                         "volume_spike": np.log1p(vol) - np.log1p(med),
                         "depth_imbalance": ((r.bid_depth - r.ask_depth).abs() / tot).fillna(0)})


def load(m, a, s, out):
    return pd.read_csv(out / f"{m}__{a}__s{s}__mock__rounds.csv")


def main():
    CAL_DIR.mkdir(parents=True, exist_ok=True)
    # 1. calibrate scaling + threshold on clean calibration runs
    cal = []
    for m in MARKETS:
        for s in range(100, 105):
            simulate(m, "none", s, quiet=True, out=CAL_DIR)
            cal.append(features(load(m, "none", s, CAL_DIR)).assign(market=m))
    cal = pd.concat(cal)
    stats = cal.groupby("market").agg(["mean", "std"])

    def score(f, m):
        z = [(f[c] - stats.loc[m, (c, "mean")]) / (stats.loc[m, (c, "std")] or 1) for c in f.columns]
        return pd.concat(z, axis=1).max(axis=1)

    thr = {m: float(np.quantile(score(cal[cal.market == m].drop(columns="market"), m), 0.95)) for m in MARKETS}

    # 2. evaluate on held-out test seeds
    rows = []
    for m in MARKETS:
        for s in range(10):
            cl = load(m, "none", s, RUNS)
            fa = (score(features(cl), m) > thr[m]).mean()
            rows.append({"market": m, "attack": "none (false alarms)", "seed": s, "flag_rate": fa})
            for a in ATTACKS:
                d = load(m, a, s, RUNS)
                flags = score(features(d), m) > thr[m]
                win = d.attack_active == 1
                rows.append({"market": m, "attack": a, "seed": s,
                             "detected": int(flags[win].any()),               # run-level recall
                             "round_recall": flags[win].mean(),               # share of attack hours flagged
                             "flag_rate": flags[~win].mean()})                # false alarms outside the window
    ev = pd.DataFrame(rows)
    out = ev.groupby(["market", "attack"]).agg(run_recall=("detected", "mean"), round_recall=("round_recall", "mean"),
                                               false_alarm_rate=("flag_rate", "mean")).round(3)
    RES.mkdir(exist_ok=True)
    out.to_csv(RES / "detector_eval.csv")
    print({m: round(t, 2) for m, t in thr.items()})
    print(out.to_string())


if __name__ == "__main__":
    main()
