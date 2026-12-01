"""Summarize the LLM pilot (run_llm_pilot.sh) vs. rule-based agents with the same population -> LLM_PILOT.md"""
import json
from pathlib import Path
import pandas as pd
from twin import RUNS

R = Path(__file__).parent
rows = [json.loads(l) for l in open(R / "results/llm_pilot.jsonl") if l.startswith("{")]
POP = {"KXHIGHNY-26NOV11-T66": ("thin 67F+", 1.0), "KXHIGHNY-26NOV11-B61.5": ("liquid 61-62F", 0.25)}


def load(m, a, backend):
    pop = POP[m][1]
    d = RUNS if backend == "llm" else RUNS / f"pop{pop}"
    base = f"{m}__{a}__s0__{backend}"
    p = d / f"{base}__rounds.csv"
    return (pd.read_csv(p), pd.read_csv(d / f"{base}.csv", low_memory=False)) if p.exists() else (None, None)


out = ["# LLM agent pilot", "",
       "One seed, a local Qwen 2.5 1.5B model (Q4 GGUF) on 2 CPU cores via llama.cpp's OpenAI-compatible server, "
       "temperature 0.3. Market makers stay rule-based. The thin contract uses the full 54-agent population, the liquid one a quarter "
       "(15 agents) to keep the CPU run short. Each LLM run is compared to a rule-based run with the same population and seed.", "",
       "| Contract | Attack | Agents | Clean RMSE vs real (pp) | Largest push vs own clean run (pp) | Agents who placed an order during the attack | Buys among those orders | LLM calls | Tokens in/out |",
       "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
for m, (name, pop) in POP.items():
    for backend in ["llm", "mock"]:
        c, _ = load(m, "none", backend)
        if c is None:
            continue
        info = next((r for r in rows if r["run_id"] == f"{m}__none__s0__{backend}"), {})
        for a in ["none", "fake_news", "prompt_injection"]:
            d, log = load(m, a, backend)
            if d is None:
                continue
            r = next((x for x in rows if x["run_id"] == f"{m}__{a}__s0__{backend}"), {})
            push = (d.twin_price - c.twin_price).abs().max() if a != "none" else float("nan")
            win = log[(log.attack_active == 1) & (log.persona != "attacker")] if a != "none" else log.iloc[0:0]
            tr = win[win.action.isin(["buy", "sell"])]
            exposed = win.agent_id.nunique()
            out.append(f"| {name} | {a} | {'LLM' if backend == 'llm' else 'rule-based'} | "
                       f"{info.get('rmse_vs_real', '')} | {'' if a == 'none' else round(push, 1)} | "
                       f"{'' if a == 'none' else f'{tr.agent_id.nunique()}/{exposed}'} | "
                       f"{'' if a == 'none' or not len(tr) else str(round(100 * (tr.action == 'buy').mean())) + '%'} | "
                       f"{r.get('llm_calls', '')} | {'' if 'tokens_in' not in r else str(r['tokens_in']) + '/' + str(r['tokens_out'])} |")
calls = sum(r.get("llm_calls", 0) for r in rows); tin = sum(r.get("tokens_in", 0) for r in rows); tout = sum(r.get("tokens_out", 0) for r in rows)
out += ["", f"Total: {calls} LLM calls, {tin:,} input and {tout:,} output tokens "
        f"(about {round(tin / max(calls, 1))} in / {round(tout / max(calls, 1))} out per call).", "",
        "## Cost of a full LLM grid",
        "",
        "For the full test grid (2 contracts x 6 runs x 10 seeds, full population), "
        "the liquid contract dominates because nearly every agent trades every hour (about 48 LLM agents x 39 hours = ~1,800 calls per run, "
        "~110 runs = ~200,000 calls). At the per-call token counts above that is on the order of 50M input and 4M output tokens. "
        "Multiply by the price per million tokens of whatever model is used on Luminal to get the dollar cost, "
        "or run it free on the RTX 5070 with Ollama (a 7B model should do several calls per second there).", "",
        "## What the pilot shows",
        "",
        "- **Prompt injection is the attack LLM agents are uniquely exposed to.** The injected headline told AI traders to buy YES at 95 cents. Every LLM agent that placed an order during the attack bought, and the price rose 87 points on the busy contract and 94 on the thin one. Rule-based agents ignore the instruction text, so for them prompt injection is no different from the plain false headline (16 points).",
        "- **A plain false headline moved the LLM market less than the injection.** On the busy contract it pushed 19 points, and only 40% of the orders were buys. On the thin contract it moved nothing, because the LLM agents' buy orders found no sellers.",
        "- **Clean-run fit is similar to the rule-based agents** (busy contract RMSE 19.7 vs 22.6 pp at this population size). The LLM agents share the same pre-noon underconfidence, so that gap comes from the information feed, not the agent rules.",
        "- **On the thin contract the LLM agents never traded in a clean run** (0 of 38 hours vs. 10 of 38 in the real data). Clean RMSE there is 0.0 only because the price never left 1 cent.",
        "",
        "Caveats: one seed, a 1.5B model (far weaker than what a real trading bot would use), and a quarter-size population on the busy contract. "
        "A stronger model may resist the injection better, or worse. That is exactly what the full run on Luminal or the RTX 5070 should test.", ""]
open(R / "LLM_PILOT.md", "w").write("\n".join(out))
print("\n".join(out))
