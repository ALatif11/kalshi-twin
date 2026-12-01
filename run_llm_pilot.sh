#!/usr/bin/env bash
# LLM pilot: 1 seed, clean + false headline + prompt injection, thin (full population) then liquid (1/4 population).
# Needs an OpenAI-compatible endpoint in LLM_BASE_URL / LLM_MODEL (default: local llama.cpp server on :8080).
export LLM_BASE_URL=${LLM_BASE_URL:-http://localhost:8080/v1} LLM_MODEL=${LLM_MODEL:-qwen2.5-1.5b} LLM_TEMPERATURE=${LLM_TEMPERATURE:-0.3}
cd "$(dirname "$0")"; mkdir -p results; : > results/llm_pilot.jsonl
for spec in "KXHIGHNY-26NOV11-T66 1.0" "KXHIGHNY-26NOV11-B61.5 0.25"; do
  set -- $spec
  for atk in none fake_news prompt_injection; do
    python3 -c "
import json, time, sys; from twin import simulate
t=time.time(); r=simulate('$1','$atk',0,backend='llm',pop_scale=$2,quiet=True)
r.update(pop_scale=$2, seconds=round(time.time()-t)); print(json.dumps(r)); sys.stdout.flush()" >> results/llm_pilot.jsonl
    # matching rule-based run with the same population, for comparison
    python3 -c "
import json; from twin import simulate
from pathlib import Path
r=simulate('$1','$atk',0,backend='mock',pop_scale=$2,quiet=True,out=Path('runs/pop$2'))
r.update(pop_scale=$2); print(json.dumps(r))" >> results/llm_pilot.jsonl
  done
done
echo DONE >> results/llm_pilot.jsonl
