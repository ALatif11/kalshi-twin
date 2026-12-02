# Team handoff (updated Dec 2)

The current handoff, with each person's tasks and step-by-step guides, is the Claude Doc **"Can Someone Fake the Crowd? Team Handoff"** (ask Adam for the link). This file is the short version for the repo.

## Status

| Piece | Where | Status |
|---|---|---|
| Digital twin, 5 attacks + placebo, rule-based results (10 seeds) | `twin.py`, `analyze.py`, `results/` | Done |
| LLM-agent grid (DeepSeek-V4.1-Flash on Luminal, 140 runs + 24 reasoning runs) | `run_full_grid.py`, `analyze_llm.py`, `results/llm_*.csv` | Done Dec 2; findings in the README |
| Presentation (16 slides, presenter view) | `presentation/index.html` | Done, slide 11 has the full LLM result; slide 13 waits on Gabe |
| Offline presentation (one file, no wifi needed) | `presentation/fake-the-crowd-talk.html`; rebuild with `python presentation/make_offline.py` | Done; one press per slide, builds play by themselves |
| Report draft | Claude Doc "Can Someone Fake the Crowd? Report Draft" | LLM section updated Dec 2; ethics and integration with Prajin |
| Detector | `detector.py` | Placeholder for Sennet |
| Fairness | `fairness.py` | Placeholder for Prajin, synthetic demographics |
| Scoring matrix | `deliverables/DS435_Scoring_Matrix_DRAFT.xlsx` | Draft for Gabe |

## The LLM result everyone should know

The pilot's "prompt injection sends the price from 35c to 95c" came from a 1.5B model. With DeepSeek-V4.1-Flash the injection did not pump the price: the traders mostly froze (83% holds, 3% buys during the attack, against 47% buys in the placebo). Cheap trading attacks still worked on the LLM crowd (thin contract: about 26 pts for a median $4.63). Do not quote the 35c to 95c figure as the study's result.

## Numbers to quote

Use the README's results tables (rule-based and LLM) and these checked figures:

- Busy contract, false headline, rule-based: 82% of retail (placebo 20%), 61% of news-driven (18%), 83% of novices (18%), 39% of experts (20%) end up worse off.
- Detector false alarms: 9.5% per clean hour on the busy contract; the 6.8 to 9.1% in `detector_eval.csv` attack rows are false alarms outside the attack window in attacked runs.

## Per person

- **Sennet:** check `fetch_kalshi.py` against your pull (hourly gives 24 observations, 5-minute 288; your deck said 54); replace or extend `detector.py`, keeping the held-out evaluation.
- **Gabe:** finish the scores and anchors in the matrix, decide the thin-market hard fail, read Kalshi's full privacy policy; send the six slide-13 scores to Adam.
- **Prajin:** demographics (keep the same number of options per list, or every result shifts), ethics and limitations in your voice, final report integration.
- **Adam:** fill slide 13 when Gabe's scores arrive; share the docs and the repo.

## Rerun everything

```bash
python fetch_kalshi.py && python calibrate.py && python analyze.py --seeds 10 && python detector.py && python fairness.py && python build_matrix.py && python -m pytest -q
```

The LLM grid needs a Luminal key: see the README, "LLM agents".
