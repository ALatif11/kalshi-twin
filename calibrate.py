"""Calibrate the one free liquidity knob (participation exponent) on CALIBRATION seeds 100-104.

Target: the share of hours with at least one trade, per contract, matches the real Kalshi data
(liquid 61-62F: 39/39 hours, thin 67F+: 10/38 hours). Test runs in analyze.py use seeds 0+, so
the evaluation never sees the seeds used here. Writes calibration.json.
"""
import json
import numpy as np
import pandas as pd
import twin

MARKETS = ["KXHIGHNY-26NOV11-B61.5", "KXHIGHNY-26NOV11-T66"]
SEEDS = range(100, 105)


def main():
    real = {m: pd.read_csv(twin.DATA / f"{m}_replay.csv").traded.mean() for m in MARKETS}
    best = None
    for e in np.arange(0.5, 2.51, 0.125):
        twin.PART_EXP = e
        err = 0
        for m in MARKETS:
            f = np.mean([twin.simulate(m, "none", s, quiet=True)["trade_hour_frac"] for s in SEEDS])
            err += (f - real[m]) ** 2
        print(f"exp={e:.3f} squared error={err:.4f}")
        if best is None or err < best[1]:
            best = (round(float(e), 3), err)
    twin.CAL.write_text(json.dumps({"part_exp": best[0], "target_trade_hour_frac": real,
                                    "calibration_seeds": list(SEEDS)}, indent=2))
    print("chosen:", best)


if __name__ == "__main__":
    main()
