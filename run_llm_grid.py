"""LLM agent grid on any OpenAI-compatible endpoint (Luminal by default). Resumable and parallel.

Runs markets x (clean, placebo, 5 attacks) x seeds with --backend llm. Logs go to runs/llm_grid/ (the pilot's
runs/*__llm* files are never touched); one JSON summary per run is appended to results/llm_grid.jsonl.
Rerunning skips runs already finished with a low failure rate, so a crash or Ctrl+C loses at most the runs in flight.

Endpoint settings come from env vars or a .env file next to this script (LLM_BASE_URL, LLM_API_KEY, LLM_MODEL,
LLM_MAX_TOKENS, LLM_TEMPERATURE). Keep .env out of git.

  python run_llm_grid.py --check                                  # one test call, prints the reply
  python run_llm_grid.py --seeds 1 --markets KXHIGHNY-26NOV11-T66 --attacks none   # one-run smoke test
  python run_llm_grid.py --seeds 10 --workers 8                   # full grid
  python run_llm_grid.py --reasoning default --max-tokens 200 --seeds 3 --attacks none placebo fake_news prompt_injection
                                                                  # reasoning comparison -> runs/llm_grid_reasoning_default/
"""
import argparse, json, os, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).parent
env = HERE / ".env"
if env.exists():  # env vars already set win over the file
    for line in env.read_text().splitlines():
        k, sep, v = line.strip().partition("=")
        if sep and not k.startswith("#"):
            os.environ.setdefault(k.strip(), v.strip().strip('"\''))
os.environ.setdefault("LLM_BASE_URL", "https://flash.luminal.cloud/v1")
# DeepSeek-V4.1-Flash reasons by default and spends the whole 60-token budget on it (empty reply = hold).
# "none" gives a direct JSON answer in ~20 tokens, like the non-reasoning pilot model. Set "default" to allow reasoning.
os.environ.setdefault("LLM_REASONING_EFFORT", "none")
# Luminal allows about 65 requests/minute per key (measured Dec 1: burst of ~20, then ~1/s). Pace under it.
os.environ.setdefault("LLM_RPM", "60")

from twin import LLM, simulate, RUNS  # after .env so LLM() sees the settings

RES = HERE / "results"
EFFORT = os.environ.get("LLM_REASONING_EFFORT") or "default"


def out_dir(effort):
    """Main grid (reasoning off) in runs/llm_grid/, reasoning comparisons in runs/llm_grid_reasoning_<effort>/."""
    return RUNS / ("llm_grid" if effort == "none" else f"llm_grid_reasoning_{effort}")


OUT = out_dir(EFFORT)
LOG = RES / "llm_grid.jsonl"  # --log picks another file (one per machine); all results/llm_grid*.jsonl count as done
MARKETS = ["KXHIGHNY-26NOV11-T66", "KXHIGHNY-26NOV11-B61.5"]  # thin first: ~20x fewer calls, finds problems fast
ATTACKS = ["none", "placebo", "whale_pump", "spoofing", "wash_trading", "fake_news", "prompt_injection"]
MAX_FAIL = 0.05  # a run with more failed calls than this is redone on the next invocation


def check():
    llm = LLM()
    print(f"endpoint {llm.base}  model {llm.model}  max_tokens {llm.max_tokens}  reasoning {llm.effort or 'default'}  key {'set' if llm.key != 'none' else 'MISSING'}")
    j = llm.post({"model": llm.model, "max_tokens": llm.max_tokens, "temperature": llm.temp, "messages": [
        {"role": "user", "content": 'Reply with only JSON: {"action": "buy"|"sell"|"hold", "price": int, "qty": int}'}]})
    print("reply:", j["choices"][0]["message"]["content"]); print("usage:", j.get("usage"))


def read_logs():
    """Every run summary in results/llm_grid*.jsonl. A half-written last line (crash or power loss) is skipped."""
    for f in sorted(RES.glob("llm_grid*.jsonl")):
        for line in f.read_text().splitlines():
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                print(f"skipping a damaged line in {f.name} (that run will be redone)")


def done_runs():
    out = set()
    for r in read_logs():
        if r.get("ok"):
            out.add((r["market"], r["attack"], r["seed"], r["pop_scale"], r.get("reasoning_effort", "none")))
    return out


STOP_AT = None  # epoch seconds; runs not started by then are skipped so a chunk ends cleanly


def run(m, a, s, pop):
    if STOP_AT and time.time() > STOP_AT:
        return None
    t = time.time()
    if a == "placebo":  # 1-contract buy, no push: measures how far two paired LLM runs drift apart by chance
        r = simulate(m, "whale_pump", s, backend="llm", attack_size=5, attack_push=0, pop_scale=pop, quiet=True,
                     out=OUT / "placebo")
    else:
        r = simulate(m, a, s, backend="llm", pop_scale=pop, quiet=True, out=OUT)
    fail = r["llm_failures"] / max(1, r["llm_calls"] + r["llm_failures"])
    return {**r, "market": m, "attack": a, "seed": s, "pop_scale": pop, "model": os.environ.get("LLM_MODEL"),
            "reasoning_effort": EFFORT, "max_tokens": int(os.environ.get("LLM_MAX_TOKENS", "60")),
            "fail_rate": round(fail, 3), "ok": fail <= MAX_FAIL, "seconds": round(time.time() - t)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="send one test call and exit")
    ap.add_argument("--seeds", type=int, default=10, help="test seeds 0..N-1")
    ap.add_argument("--markets", nargs="+", default=MARKETS)
    ap.add_argument("--attacks", nargs="+", default=ATTACKS, choices=ATTACKS)
    ap.add_argument("--pop-scale", type=float, default=1.0)
    ap.add_argument("--reasoning", help='reasoning effort: "none" (default) or "default" to let the model reason')
    ap.add_argument("--max-tokens", type=int, help="override LLM_MAX_TOKENS (use 200 with --reasoning default)")
    ap.add_argument("--shard", help='split the grid between machines, e.g. "0/4" or "1,2,3/4" (by job index)')
    ap.add_argument("--log", help="summary file under results/ (default llm_grid.jsonl); use one per machine")
    ap.add_argument("--stop-at", type=float, help="epoch seconds: start no new run after this (for time-boxed chunks)")
    ap.add_argument("--workers", type=int, default=4, help="runs in parallel (each run is sequential inside)")
    a = ap.parse_args()
    global EFFORT, OUT, STOP_AT, LOG
    if a.reasoning == "default" and a.max_tokens == 200:
        # Old reasoning setting from run_full_grid.py before Dec 1 fix: it cut off ~47% of replies. Jobs already
        # running with the old stage list pick this up when the stage starts, so they need no restart.
        print("note: --reasoning default --max-tokens 200 cut off ~47% of replies; using --reasoning low --max-tokens 600")
        a.reasoning, a.max_tokens = "low", 600
    STOP_AT = a.stop_at
    if a.log:
        LOG = RES / a.log
    if a.reasoning:
        os.environ["LLM_REASONING_EFFORT"] = a.reasoning
        EFFORT, OUT = a.reasoning, out_dir(a.reasoning)
    if a.max_tokens:
        os.environ["LLM_MAX_TOKENS"] = str(a.max_tokens)
    if a.check:
        return check()

    (OUT / "placebo").mkdir(parents=True, exist_ok=True); RES.mkdir(exist_ok=True)
    done = done_runs()
    jobs = [(m, at, s, a.pop_scale) for m in a.markets for s in range(a.seeds) for at in a.attacks]
    if a.shard:  # by position in the full, fixed job list, so shards never overlap and survive reruns
        mine, n = a.shard.split("/")
        keep = {int(k) for k in mine.split(",")}
        jobs = [j for i, j in enumerate(jobs) if i % int(n) in keep]
    jobs = [j for j in jobs if (*j, EFFORT) not in done]
    print(f"{len(jobs)} runs to do ({len(done)} already done), {a.workers} workers -> {LOG}", flush=True)
    lock = threading.Lock()
    with ThreadPoolExecutor(a.workers) as pool:
        futs = {pool.submit(run, *j): j for j in jobs}
        for i, f in enumerate(as_completed(futs), 1):
            j = futs[f]
            try:
                r = f.result()
            except Exception:
                print(f"[{i}/{len(jobs)}] CRASH {j}\n{traceback.format_exc()}", flush=True)
                continue
            if r is None:  # past --stop-at
                continue
            with lock, open(LOG, "a") as fh:
                fh.write(json.dumps(r) + "\n")
            print(f"[{i}/{len(jobs)}] {'ok ' if r['ok'] else 'BAD'} {j[0][-5:]} {j[1]:16} s{j[2]}  "
                  f"calls {r['llm_calls']} fail {r['fail_rate']:.0%} tok {r['tokens_in']}/{r['tokens_out']} "
                  f"{r['seconds']}s  rmse {r['rmse_vs_real']}", flush=True)


if __name__ == "__main__":
    main()
