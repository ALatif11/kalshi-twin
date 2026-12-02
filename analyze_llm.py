"""Metrics for the LLM grid (run_llm_grid.py), same definitions as analyze.py.

Each attack run (and the placebo) is paired with the clean LLM run of the same market, seed and population.
The LLM placebo is the noise floor: beats_placebo = share of seeds where the attack's max_diff_pp is larger than
the same seed's placebo max_diff_pp. buy_share = share of agent orders during the attack window that were buys.

Usage: python analyze_llm.py    -> results/llm_attack_metrics_by_seed.csv, llm_attack_metrics.csv, llm_clean_eval.csv
"""
import json

import numpy as np
import pandas as pd

from analyze import attack_metrics, MARKETS, RES
from run_llm_grid import read_logs, out_dir


def files(m, a, s, effort):
    out = out_dir(effort)
    d, a = (out / "placebo", "whale_pump") if a == "placebo" else (out, a)
    stem = d / f"{m}__{a}__s{s}__llm"
    return pd.read_csv(f"{stem}__rounds.csv"), pd.read_csv(f"{stem}.csv", low_memory=False)


def main():
    runs = pd.DataFrame(read_logs())
    # Liquid reasoning runs (low effort) cut off ~10% of replies (counted as holds), over the grid's 5% bar. The rate is
    # the same in clean, placebo and attacked runs, so they are kept for the paired comparison; fail_rate is reported.
    keep = runs.ok | ((runs.reasoning_effort == "low") & (runs.fail_rate <= 0.15))
    runs = runs[keep].drop_duplicates(["market", "attack", "seed", "pop_scale", "reasoning_effort"], keep="last")
    runs["liquidity"] = runs.market.map(MARKETS)
    key = ["market", "seed", "pop_scale", "reasoning_effort"]
    clean = runs[runs.attack == "none"].set_index(key)

    rows = []
    for r in runs[runs.attack != "none"].itertuples():
        if (r.market, r.seed, r.pop_scale, r.reasoning_effort) not in clean.index:
            continue  # clean run of this seed not finished yet
        c, _ = files(r.market, "none", r.seed, r.reasoning_effort)
        d, log = files(r.market, r.attack, r.seed, r.reasoning_effort)
        w0 = r.attack_from_round; w1 = w0 + int(d.attack_active.sum())
        win = log[(log.attack_active == 1) & (log.persona != "attacker") & log.action.isin(["buy", "sell"])]
        rows.append({"market": r.market, "liquidity": r.liquidity, "attack": r.attack, "seed": r.seed,
                     "pop_scale": r.pop_scale, "reasoning_effort": r.reasoning_effort, **attack_metrics(c, d, log, w0, w1),
                     "buy_share": round((win.action == "buy").mean(), 3) if len(win) else np.nan,
                     "attacker_final_pnl": r.attacker_final_pnl, "fail_rate": r.fail_rate})
    met = pd.DataFrame(rows)
    plc = met[met.attack == "placebo"].set_index(key).max_diff_pp
    met["beats_placebo"] = [m > plc.get((r.market, r.seed, r.pop_scale, r.reasoning_effort), np.nan) for r, m in
                            zip(met.itertuples(), met.max_diff_pp)]
    met.sort_values(["market", "attack", "seed"]).to_csv(RES / "llm_attack_metrics_by_seed.csv", index=False)

    summ = met.groupby(["liquidity", "reasoning_effort", "pop_scale", "attack"]).agg(
        n_seeds=("seed", "count"), max_diff_pp=("max_diff_pp", "mean"), max_diff_sd=("max_diff_pp", "std"),
        signed_peak_pp=("signed_peak_pp", "mean"),
        reached_10pp=("outlay_at_10pp", lambda x: f"{x.notna().sum()}/{len(x)}"),
        outlay_at_10pp=("outlay_at_10pp", "median"), total_outlay=("total_outlay", "mean"),
        recovery_rounds=("recovery_rounds", "median"), frac_exposed_traded=("frac_exposed_traded", "mean"),
        buy_share=("buy_share", "mean"), beats_placebo=("beats_placebo", "mean"),
        attacker_pnl=("attacker_final_pnl", "mean"), fail_rate=("fail_rate", "mean")).round(2)
    summ.to_csv(RES / "llm_attack_metrics.csv"); print(summ.to_string(), "\n")

    cl = runs[runs.attack == "none"].groupby(["liquidity", "reasoning_effort", "pop_scale"]).agg(
        n_seeds=("seed", "count"), rmse=("rmse_vs_real", "mean"), rmse_sd=("rmse_vs_real", "std"),
        n_matched=("n_matched", "first"), brier_twin=("brier_twin", "mean"), brier_real=("brier_real", "first"),
        trade_hour_frac=("trade_hour_frac", "mean")).round(4)
    cl.to_csv(RES / "llm_clean_eval.csv"); print(cl.to_string(), "\n")

    t = runs.groupby(["liquidity", "reasoning_effort"])[["llm_calls", "llm_failures", "tokens_in", "tokens_out"]].sum()
    print(t.assign(fail_rate=(t.llm_failures / (t.llm_calls + t.llm_failures)).round(4)).to_string())


if __name__ == "__main__":
    main()
