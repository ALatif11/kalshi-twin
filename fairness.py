"""Who pays for manipulation? Fairlearn MetricFrame over agent groups (PLACEHOLDER for Prajin's analysis).

For each market x attack, each agent's P&L change = settled P&L in the attacked run minus the paired clean
run (same seed). An agent is "harmed" if it lost more than $1 because of the attack. The placebo row is the
noise floor (a 1-contract trade with no push).
Groups: persona, experience, income band, age band (all SYNTHETIC simulation assumptions).
Per the team deck: these comparisons describe the simulation; real-world fairness needs separate evidence.

Usage: python fairness.py   (after analyze.py)
"""
from pathlib import Path
import pandas as pd
from fairlearn.metrics import MetricFrame
from twin import RUNS

RES = Path(__file__).parent / "results"
GROUPS = ["persona", "experience", "income_band", "age_band"]
HARM = -1.0  # dollars


def placebo_rows():
    out = []
    for f in (RUNS / "placebo").glob("*__final.csv"):
        m, _, s, _ = f.name.split("__")[:4]
        clean = pd.read_csv(RUNS / f"{m}__none__{s}__mock__final.csv")
        j = pd.read_csv(f).merge(clean[["agent_id", "final_pnl"]], on="agent_id", suffixes=("", "_clean"))
        j = j[j.persona != "attacker"].assign(market=m, attack="placebo", seed=int(s[1:]))
        j["pnl_change"] = j.final_pnl - j.final_pnl_clean
        out.append(j)
    return pd.concat(out)


def main():
    pp = pd.concat([pd.read_csv(RES / "persona_pnl.csv"), placebo_rows()])
    rows, disp = [], []
    for (m, a), g in pp.groupby(["market", "attack"]):
        harmed = (g.pnl_change < HARM).astype(int)
        for feat in GROUPS:
            mf = MetricFrame(metrics={"harm_rate": lambda yt, yp: yp.mean(),
                                      "mean_pnl_change": lambda yt, yp: yt.mean()},
                             y_true=g.pnl_change, y_pred=harmed, sensitive_features=g[feat])
            for grp, r in mf.by_group.iterrows():
                rows.append({"market": m, "attack": a, "feature": feat, "group": grp, **r.round(3).to_dict()})
            disp.append({"market": m, "attack": a, "feature": feat,
                         "harm_rate_gap": round(mf.difference()["harm_rate"], 3),
                         "pnl_change_gap": round(mf.difference()["mean_pnl_change"], 2),
                         "worst_group_pnl": mf.by_group["mean_pnl_change"].idxmin()})
    by = pd.DataFrame(rows); by.to_csv(RES / "fairness_by_group.csv", index=False)
    d = pd.DataFrame(disp); d.to_csv(RES / "fairness_disparity.csv", index=False)
    print(d[d.feature.isin(["persona", "experience"])].to_string(index=False))


if __name__ == "__main__":
    main()
