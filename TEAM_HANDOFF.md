# Team handoff (updated Dec 2)

The current handoff, with each person's tasks and step-by-step guides, is the Claude Doc **"Can Someone Fake the Crowd? Team Handoff"** (ask Adam for the link). This file is the short version for the repo.

## Status

| Piece | Where | Status |
|---|---|---|
| Digital twin, 5 attacks + placebo, rule-based results (10 seeds) | `twin.py`, `analyze.py`, `results/` | Done |
| LLM-agent grid (DeepSeek-V4.1-Flash on Luminal, 140 runs + 24 reasoning runs) | `run_full_grid.py`, `analyze_llm.py`, `results/llm_*.csv` | Done Dec 2; findings in the README |
| Presentation (16 slides, presenter view) | `presentation/index.html` | Done: all 16 slides final, including the rubric scores (slide 13) |
| Offline presentation (one file, no wifi needed) | `presentation/fake-the-crowd-talk.html`; rebuild with `python presentation/make_offline.py` | Done; one press per slide, builds play by themselves |
| Report draft | Claude Doc "Can Someone Fake the Crowd? Report Draft" | LLM section updated Dec 2; ethics and integration with Prajin |
| Detector | `detector.py` | Placeholder for Sennet |
| Fairness | `fairness.py` | Placeholder for Prajin, synthetic demographics |
| Scoring matrix | `deliverables/DS435_Scoring_Matrix.xlsx` | Final (Gabe, Dec 2): overall liquid 2.95, thin 3.47 but a hard fail, Kalshi 3.22 |

## The LLM result everyone should know

The pilot's "prompt injection sends the price from 35c to 95c" came from a 1.5B model. With DeepSeek-V4.1-Flash the injection did not pump the price: the traders mostly froze (83% holds, 3% buys during the attack, against 47% buys in the placebo). Cheap trading attacks still worked on the LLM crowd (thin contract: about 26 pts for a median $4.63). Do not quote the 35c to 95c figure as the study's result.

## Numbers to quote

Use the README's results tables (rule-based and LLM) and these checked figures:

- Busy contract, false headline, rule-based: 82% of retail (placebo 20%), 61% of news-driven (18%), 83% of novices (18%), 39% of experts (20%) end up worse off.
- Detector false alarms: 9.5% per clean hour on the busy contract; the 6.8 to 9.1% in `detector_eval.csv` attack rows are false alarms outside the attack window in attacked runs.

## Per person

- **Sennet:** check `fetch_kalshi.py` against your pull (hourly gives 24 observations, 5-minute 288; your deck said 54); replace or extend `detector.py`, keeping the held-out evaluation.
- **Gabe:** scores and hard fail done and on slide 13; check the report's related-work section.
- **Prajin:** demographics (keep the same number of options per list, or every result shifts), ethics and limitations in your voice, final report integration.
- **Adam:** rebuild the offline file after any slide change (`python presentation/make_offline.py`); share the docs and the repo.

## Rerun everything

```bash
python fetch_kalshi.py && python calibrate.py && python analyze.py --seeds 10 && python detector.py && python fairness.py && python build_matrix.py && python -m pytest -q
```

The LLM grid needs a Luminal key: see the README, "LLM agents".
