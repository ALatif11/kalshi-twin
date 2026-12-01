"""Run everything left in the LLM grid, in priority order, then compute the metrics. Safe to stop (Ctrl+C) and rerun:
finished runs are skipped.

  python run_full_grid.py
  python run_full_grid.py --shard 1,2/3 --log llm_grid_desktop.jsonl   # this machine does 2 of 3 slices

Order: thin main grid, thin reasoning comparison, liquid (quarter population) headline attacks, liquid reasoning
comparison, then liquid mechanical attacks last (so the most important runs finish first).
"""
import subprocess, sys

import run_llm_grid  # noqa: F401  (loads .env)
from twin import LLM

T, L = "KXHIGHNY-26NOV11-T66", "KXHIGHNY-26NOV11-B61.5"
INFO = ["none", "placebo", "fake_news", "prompt_injection"]
workers = str(3 * len(LLM().keys))  # enough requests in flight to keep every key busy
# "low" effort: ~180-330 output tokens per decision, always finishes. "default" reasoned 250-450 tokens and sometimes
# ran past 2,000 without answering; with a 200-token cap ~47% of its calls came back empty (measured Dec 1).
REASON = ["--reasoning", "low", "--max-tokens", "600"]
STAGES = [
    ("thin, all attacks", ["--seeds", "10", "--markets", T]),
    ("thin, reasoning on", REASON + ["--seeds", "3", "--markets", T, "--attacks", *INFO]),
    ("liquid, headline attacks", ["--seeds", "10", "--markets", L, "--pop-scale", "0.25", "--attacks", *INFO]),
    ("liquid, reasoning on", REASON + ["--seeds", "3", "--markets", L, "--pop-scale", "0.25", "--attacks", *INFO]),
    ("liquid, mechanical attacks", ["--seeds", "10", "--markets", L, "--pop-scale", "0.25",
                                    "--attacks", "whale_pump", "spoofing", "wash_trading"]),
]
extra = [x for x in sys.argv[1:] if x != "--no-metrics"]  # passed through to every stage, e.g. --shard 1,2/3
for title, args in STAGES:
    print(f"\n=== {title} ===", flush=True)
    subprocess.run([sys.executable, "run_llm_grid.py", "--workers", workers, *args, *extra], check=True)
if "--no-metrics" in sys.argv:
    sys.exit(0)
print("\n=== metrics ===", flush=True)
subprocess.run([sys.executable, "analyze_llm.py"], check=True)
print("\nDone. Results: results/llm_attack_metrics.csv, llm_attack_metrics_by_seed.csv, llm_clean_eval.csv")
