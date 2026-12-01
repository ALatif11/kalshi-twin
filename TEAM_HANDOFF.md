# Team handoff (written Nov 28)

Adam's part (the simulation) is built and running on Sennet's testbed: NYC high temperature, Nov 11 2026, contracts B61.5 and T66. To get each of you unblocked, I also drafted placeholder versions of your parts. **Replace or rework them; don't submit them as-is.**

## What exists now

| Piece | Where | Status |
|---|---|---|
| Data pull (Kalshi hourly, IEM 5-min temps, NBM forecast) | `fetch_kalshi.py`, `data/` | Done, provenance on every row |
| Digital twin + 4 attacks + placebo | `twin.py` | Done, 5 tests pass |
| Calibration (seeds 100-104) / test grid (seeds 0-9) | `calibrate.py`, `analyze.py`, `results/` | Done |
| Detector | `detector.py` | PLACEHOLDER for Sennet |
| Fairness (Fairlearn) | `fairness.py` | PLACEHOLDER for Prajit |
| Scoring matrix | `deliverables/DS435_Scoring_Matrix_DRAFT.xlsx` | DRAFT for Gabe |
| Report draft | Claude Doc "Can Someone Fake the Crowd? Report Draft" | Draft, sections tagged by owner |
| Bonus website | Published artifact "Can Someone Fake the Crowd?" | Draft |
| LLM agent pilot | `run_llm_pilot.sh`, `LLM_PILOT.md` | Small CPU pilot done: prompt injection pushed the busy contract 35c to 95c. Full runs need Luminal or Adam's GPU |

## Per person

**Sennet (data/eval)**
- Your deck's definitions are implemented exactly. These include:
  - max difference vs. the paired clean run;
  - outlay at the first 10 pp;
  - recovery = within 2 pp for 3 rounds;
  - fraction of exposed agents who traded;
  - RMSE on matched timestamps with n;
  - Brier one hour before the final candle;
  - separate calibration and test seeds.
- Check `fetch_kalshi.py` against your own pull. One thing to reconcile: your deck says 54 weather observations. Hourly METARs give 24 and the 5-minute feed gives 288.
  - **The hourly feed alone is wrong for this event.** Hourly reports peak at 62F, but the official NWS climate high was 63F (3:16 PM), and the 5-minute data shows 63F from 1:10 PM.
  - That is when the real 61-62F price collapsed.
- `detector.py` is a stand-in. Swap in your design and keep the held-out evaluation. Note the liquid-contract false alarm rate (9.5%/hour) in whatever you present.

**Gabe (framework)**
- The rubric thresholds in the matrix are my first pass.
  - Check them against NIST AI RMF and change the anchors. Formula-driven scores update when the Results tab changes.
  - Decide whether thin markets need a hard gate (e.g., auto-fail when the cost to move 10 pp is under $100). Averaging hides that the thin contract is the most manipulable one.
- Kalshi evidence is in the "Kalshi Evidence" tab (CFTC advisory, enforcement cases, KYC/surveillance page, data storage page).
  - Please read Kalshi's full privacy policy before scoring privacy and encryption; I only read the help-center summary.

**Prajit (ethics/integration)**
- The persona demographics in `twin.py` (`DEMOGRAPHICS`) are made up by me. Replace them with your persona spec if you have one, then rerun `analyze.py` and `fairness.py`.
- The fairness finding so far: on the liquid contract under the false headline, 83% of novice agents are harmed vs. ~18% in the placebo.
  - The thin contract shows almost no trader harm even though its price moves 29 pp. That is the cognitive-security point: the harm lands on people who read the price.
- The ethics and limitations sections in the report are drafts in plain language. Rewrite them in your voice.

## Notes on Sennet's deck

- **Name typo:** the title slide says "Prajin"; it should be "Prajit".
- **No visuals:** the deck is all text right now. Three charts are ready to drop in:
  - `results/headline_chart.png`
  - the attack bar chart in the report
  - the harm-by-experience chart in the report
- **Motivation:** the motivation slide should say why a *weather* contract is a cognitive-security case. The price is read as a public forecast, and the testbed is clean because it has an external ground-truth feed. Election contracts are the high-stakes version; weather is the measurable one.
- **Rubric slide:** it lists dimensions but no measurable criteria or scores, and the assignment explicitly asks for those. The scoring matrix now has them.
- **Brier:** say plainly that the Brier score is near 0 for both the twin and the real market an hour before close, so it tells us almost nothing with one event.
- **Sources:** add Rasooly & Rozzi (2025), a field experiment on 817 Manifold markets that is directly relevant, and Hanson & Oprea (2009).

## Rerun everything

```bash
python fetch_kalshi.py && python calibrate.py && python analyze.py --seeds 10 && python detector.py && python fairness.py && python build_matrix.py && python -m pytest -q
```
