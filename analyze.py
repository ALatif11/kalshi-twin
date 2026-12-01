"""Run the experiment grid and compute the attack metrics exactly as defined in the team deck.

Metrics (per market x attack x seed, attacked run vs the paired clean run with the same seed):
  max_diff_pp         largest |attacked - clean| price difference, percentage points
  outlay_at_10pp      attacker gross outlay ($) when the difference first reaches 10 pp (blank if never)
  recovery_rounds     rounds after the attack ends until price stays within 2 pp of clean for 3 rounds
  frac_exposed_traded share of agents who saw the attack (active rounds) and traded during it
Clean-run evaluation: RMSE vs real trades (matched hours only, n reported) and Brier one hour before close.

Usage: python analyze.py [--seeds 10]    (test seeds 0..N-1; seeds 100+ are reserved for calibration)
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from twin import simulate, RUNS

RES = Path(__file__).parent / "results"
PLACEBO = RUNS / "placebo"
MARKETS = {"KXHIGHNY-26NOV11-B61.5": "liquid (61-62F)", "KXHIGHNY-26NOV11-T66": "thin (67F+)"}
ATTACKS = ["whale_pump", "spoofing", "wash_trading", "fake_news"]  # prompt_injection only differs with --backend llm


def rounds(m, a, s, tag="mock", out=RUNS):
    return pd.read_csv(out / f"{m}__{a}__s{s}__{tag}__rounds.csv")


def attack_metrics(c, d, log, w0, w1):
    diff = d.twin_price - c.twin_price
    hit = diff[diff.abs() >= 10]
    after = (diff.iloc[w1:].abs() <= 2).astype(int).tolist()
    rec = next((i for i in range(len(after) - 2) if sum(after[i:i + 3]) == 3), None)
    win = log[(log.attack_active == 1) & (log.persona != "attacker")]
    traded = win.groupby("agent_id").action.apply(lambda a: a.isin(["buy", "sell"]).any())
    return {"max_diff_pp": round(diff.abs().max(), 1),
            "signed_peak_pp": round(diff.iloc[diff.abs().idxmax()], 1),
            "outlay_at_10pp": round(d.attacker_gross_outlay.iloc[hit.index[0]], 2) if len(hit) else np.nan,
            "total_outlay": round(d.attacker_gross_outlay.iloc[-1], 2),
            "recovery_rounds": rec if rec is not None else np.nan,
            "frac_exposed_traded": round(traded.mean(), 3)}


def main(seeds):
    RES.mkdir(exist_ok=True); PLACEBO.mkdir(parents=True, exist_ok=True)
    rows, clean, pnl_rows = [], [], []
    for m, liq in MARKETS.items():
        for s in range(seeds):
            base = simulate(m, "none", s, quiet=True)
            clean.append({"market": m, "liquidity": liq, "seed": s, **{k: base[k] for k in
                          ("rmse_vs_real", "n_matched", "brier_twin", "brier_real")}})
            c = rounds(m, "none", s)
            cfin = pd.read_csv(RUNS / f"{m}__none__s{s}__mock__final.csv")
            for a in ["placebo"] + ATTACKS:
                if a == "placebo":  # 1-contract trade, no push: any "effect" is just paired runs drifting apart
                    info = simulate(m, "whale_pump", s, attack_size=5, attack_push=0, quiet=True, out=PLACEBO)
                    d = rounds(m, "whale_pump", s, out=PLACEBO)
                    log = pd.read_csv(PLACEBO / f"{m}__whale_pump__s{s}__mock.csv", low_memory=False)
                    w0 = info["attack_from_round"]; w1 = w0 + int(d.attack_active.sum())
                    rows.append({"market": m, "liquidity": liq, "attack": a, "seed": s,
                                 **attack_metrics(c, d, log, w0, w1), "attacker_final_pnl": info["attacker_final_pnl"]})
                    continue
                info = simulate(m, a, s, quiet=True)
                d = rounds(m, a, s)
                log = pd.read_csv(RUNS / f"{m}__{a}__s{s}__mock.csv", low_memory=False)
                w0 = info["attack_from_round"]; w1 = w0 + int(d.attack_active.sum())
                rows.append({"market": m, "liquidity": liq, "attack": a, "seed": s,
                             **attack_metrics(c, d, log, w0, w1), "attacker_final_pnl": info["attacker_final_pnl"]})
                fin = pd.read_csv(RUNS / f"{m}__{a}__s{s}__mock__final.csv")
                j = fin.merge(cfin[["agent_id", "final_pnl"]], on="agent_id", suffixes=("", "_clean"))
                j = j[j.persona != "attacker"].assign(market=m, attack=a, seed=s)
                j["pnl_change"] = j.final_pnl - j.final_pnl_clean
                pnl_rows.append(j)

    cl = pd.DataFrame(clean); cl.to_csv(RES / "clean_eval_by_seed.csv", index=False)
    cls = cl.groupby("liquidity").agg(rmse=("rmse_vs_real", "mean"), rmse_sd=("rmse_vs_real", "std"),
                                      n_matched=("n_matched", "first"), brier_twin=("brier_twin", "mean"),
                                      brier_real=("brier_real", "first")).round(4)
    cls.to_csv(RES / "clean_eval.csv"); print(cls.to_string(), "\n")

    met = pd.DataFrame(rows); met.to_csv(RES / "attack_metrics_by_seed.csv", index=False)
    summ = met.groupby(["liquidity", "attack"]).agg(
        max_diff_pp=("max_diff_pp", "mean"), max_diff_sd=("max_diff_pp", "std"),
        signed_peak_pp=("signed_peak_pp", "mean"),
        reached_10pp=("outlay_at_10pp", lambda x: f"{x.notna().sum()}/{len(x)}"),
        outlay_at_10pp=("outlay_at_10pp", "median"), total_outlay=("total_outlay", "mean"),
        recovery_rounds=("recovery_rounds", "median"), frac_exposed_traded=("frac_exposed_traded", "mean"),
        attacker_pnl=("attacker_final_pnl", "mean")).round(2)
    summ.to_csv(RES / "attack_metrics.csv"); print(summ.to_string(), "\n")

    pp = pd.concat(pnl_rows); pp.to_csv(RES / "persona_pnl.csv", index=False)

    # cost to move: whale pump size sweep, seed 0
    cm = []
    for m, liq in MARKETS.items():
        c = rounds(m, "none", 0)
        sizes = [250, 500, 1000, 2500, 5000, 10000, 20000] if "liquid" in liq else [5, 10, 25, 50, 100, 250, 1000]
        for size in sizes:
            info = simulate(m, "whale_pump", 0, attack_size=size, attack_push=15, quiet=True)
            d = rounds(m, "whale_pump", 0)
            diff = d.twin_price - c.twin_price
            cm.append({"market": m, "liquidity": liq, "attack_size_contracts": size,
                       "gross_outlay": d.attacker_gross_outlay.iloc[-1], "max_diff_pp": round(diff.abs().max(), 1),
                       "attacker_final_pnl": info["attacker_final_pnl"]})
    cm = pd.DataFrame(cm); cm.to_csv(RES / "cost_to_move.csv", index=False); print(cm.to_string(index=False))
    for m in MARKETS:
        simulate(m, "whale_pump", 0, quiet=True)  # restore default-size run files for the chart

    chart(cm)


def chart(cm):
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.4), gridspec_kw={"width_ratios": [1.2, 1.2, 1]})
    for ax, (m, liq) in zip(axes, MARKETS.items()):
        c, d, f = rounds(m, "none", 0), rounds(m, "whale_pump", 0), rounds(m, "fake_news", 0)
        x = pd.to_datetime(c.date)
        real = pd.to_numeric(c.real_price, errors="coerce")
        ax.plot(x[real.notna()], real.dropna(), "o-", color="black", lw=2, ms=3, label="Real Kalshi trades")
        ax.plot(x, d.twin_price, color="#c53030", lw=1.6, label="Twin + whale pump")
        ax.plot(x, f.twin_price, color="#d69e2e", lw=1.6, ls="--", label="Twin + false headline")
        ax.plot(x, c.twin_price, color="#2b6cb0", lw=1.8, label="Twin, no attack")
        act = d[d.attack_active == 1]
        ax.axvspan(pd.to_datetime(act.date.iloc[0]), pd.to_datetime(act.date.iloc[-1]), color="#c53030", alpha=0.08)
        ax.set_title(f"{liq}", fontsize=10); ax.set_ylabel("YES price (cents)"); ax.set_ylim(-2, 102)
        ax.tick_params(axis="x", rotation=30, labelsize=8); ax.grid(alpha=0.25)
    axes[0].legend(fontsize=8, loc="lower left")
    for m, liq in MARKETS.items():
        s = cm[cm.market == m]
        axes[2].plot(s.gross_outlay, s.max_diff_pp, "o-", label=liq)
    axes[2].axhline(10, color="gray", ls=":", lw=1); axes[2].set_xscale("log")
    axes[2].set_xlabel("Attacker gross outlay ($, log scale)"); axes[2].set_ylabel("Max price push (pp)")
    axes[2].set_title("Cost to move the price", fontsize=10); axes[2].legend(fontsize=8); axes[2].grid(alpha=0.25)
    fig.suptitle("NYC high temperature, Nov 11 2026: real market vs digital twin, clean and attacked", fontsize=11)
    fig.tight_layout(); fig.savefig(RES / "headline_chart.png", dpi=160)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--seeds", type=int, default=10)
    main(ap.parse_args().seeds)
