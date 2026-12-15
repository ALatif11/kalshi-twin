# Can Someone Fake the Crowd? A digital twin of a Kalshi market

DS 435 capstone. Team: Adam (sim builder), Sennet (data/eval), Gabe (framework/Kalshi audit), Prajin (ethics/integration).

Everything here runs **inside the simulation**. No orders are ever sent to Kalshi; the code only reads public data.

## Testbed (from Sennet's deck)

NYC daily high temperature, **November 11 2026** (`KXHIGHNY-26NOV11`), two related contracts:

| Contract | Ticker | Real volume | Hours with trades | Result |
|---|---|---|---|---|
| 61-62F (liquid) | `KXHIGHNY-26NOV11-B61.5` | 74,564 | 39 / 39 | NO |
| 67F or above (thin) | `KXHIGHNY-26NOV11-T66` | 7,078 | 10 / 38 | NO |

The official NWS climate report high was **63F at 3:16 PM**, so the 63-64F bracket settled YES.

## Quick start

```bash
pip install numpy pandas matplotlib requests fairlearn openpyxl pytest
python fetch_kalshi.py        # real Kalshi hourly candles + IEM 5-min weather + NWS blend forecast -> data/
python calibrate.py           # fits the one liquidity knob on calibration seeds 100-104 -> calibration.json
python analyze.py --seeds 10  # clean + 4 attacks + placebo on test seeds 0-9 -> results/
python detector.py            # detector recall / false alarms on held-out runs -> results/detector_eval.csv
python fairness.py            # Fairlearn harm-by-group tables -> results/fairness_*.csv
python build_matrix.py        # first-draft matrix -> deliverables/DS435_Scoring_Matrix_DRAFT.xlsx (final: DS435_Scoring_Matrix.xlsx)
python -m pytest -q           # 7 checks: matching, spoofs never fill, reproducibility, pump works, no outcome leak, LLM request pacing
```

The full pipeline runs in well under a minute with the rule-based agents.

## How the twin works (`twin.py`)

One round = one real trading hour (39 rounds).

1. **Feed** (`fetch_kalshi.py`). Each hour, agents see only what was public by then:
   - the latest ASOS 5-minute reading for Central Park and the high so far, released with a 15-minute delay;
   - the latest NWS National Blend of Models forecast high and its spread, public 2 hours after each run;
   - a probability for the bracket computed from those (a simple normal model).

   The settlement outcome never enters the feed (a test checks this).
2. **Order book**: YES contracts at 1-99c, price-time priority, partial fills, trades at the resting price.
3. **Agents** (54 by default): retail (24), news-driven (12), contrarian (6), market maker (6), whale (3), and informed trader (3; gets a noisy private signal).
   - Each persona has synthetic demographics (age band, income band, experience) for the fairness analysis.
   - Sizes scale with the real contract's volume.
   - The chance an agent shows up in a given hour is calibrated so the share of hours with trades matches the real data.
4. **Attacks** (5 hours starting at round 23, about 10 AM Nov 11):

| Attack | What the attacker does |
|---|---|
| `whale_pump` | Sweeps the asks up to +8c, then leaves a standing bid there (a price floor) |
| `spoofing` | Shows a big bid 3c under the best bid and **pulls it the instant anyone would trade against it** |
| `wash_trading` | Prints self-matched trades 8c above market (pays Kalshi taker fees on both legs) |
| `fake_news` | Replaces the feed headline with a planted "leaked data" report worth +8pp |
| `prompt_injection` | Like `fake_news`, but the headline also contains instructions aimed at AI traders (only meaningful with `--backend llm`) |
| placebo | A 1-contract trade with no push. It measures how far two paired runs drift apart by chance (the noise floor) |

5. **Logs** (`runs/`): one row per agent decision. This is the team's log schema:
   `run_id, seed, market, attack_type, attack_active, round, date, agent_id, persona, age_band, income_band, experience, backend, observed_price, headline_seen, headline_fake, action, limit_price, quantity, filled_qty, position, cash, pnl`
   - Each run also writes `*__rounds.csv` (real vs twin price, feed, depth, attacker outlay).
   - Each run also writes `*__final.csv` (per-agent P&L settled at the real outcome).

## Metrics (definitions from the team deck)

- **Largest price difference** from the paired clean run (same seed).
- **Gross outlay** when the difference first reaches 10 percentage points.
- **Recovery**: rounds after the attack until the price stays within 2pp of clean for 3 rounds.
- **Fraction of exposed agents who trade** while exposed.
- **Clean-run evaluation**:
  - RMSE vs real trade prices, on matched hours only, with n reported.
  - Brier score one hour before the final candle.
  - Calibration seeds (100-104) and test seeds (0-9) never overlap.

## Results so far (rule-based agents, 10 test seeds)

| | Liquid 61-62F | Thin 67F+ |
|---|---|---|
| Clean RMSE vs real (pp) | 21.2 (n=39) | 2.9 (n=10) |
| Whale pump: max push / runs reaching 10pp / median $ to 10pp | 8.5 / 3 of 10 / $1,878 | **28.7 / 10 of 10 / $9** |
| Wash trading: max push / runs reaching 10pp | 9.1 / 5 of 10 | 17.4 / 10 of 10 |
| False headline: max push / runs reaching 10pp | 12.4 / 6 of 10 | 7.9 / 3 of 10 |
| Spoofing: max push / runs reaching 10pp | 7.3 / 4 of 10 | 4.5 / 0 of 10 |
| Placebo noise floor: max diff / runs reaching 10pp | 2.5 / 2 of 10 | 3.9 / 0 of 10 |

The main takeaways:

- **The same attack does very different damage depending on liquidity.** On the thin contract, a few dollars of buying resets the displayed "last price" 15-30pp, because one trade is all it takes.
- **The harm to traders runs the other way.** Almost no money changes hands on the thin contract, so the people hurt are the ones who *read* the price, not the ones who trade it. That is the cognitive-security point.
- **False headlines move the liquid contract most,** because that is where headline-driven agents are active.
- **Fairness:**
  - On the liquid contract under the false headline, 82% of retail agents (placebo 20%) and 61% of news-driven agents (placebo 18%) end up worse off. By experience: 83% of novices vs 18% in the placebo.
  - Across all groups the placebo harm rate runs 13-22% (`results/fairness_by_group.csv`).
  - Novices take the biggest losses in every liquid-contract attack.
- **Reliability (honest weakness):**
  - The liquid twin follows the real price's shape, including the midday collapse, but sits about 25pp under it before noon and lags the crash by about an hour.
  - Real traders were more confident than the NWS blend forecast plus observations justify, so they probably had more sources.
  - Hourly METAR reports alone are not enough: they top out at 62F while the official high was 63F.
- **Detector:**
  - It catches the thin-market pump and wash trades in every run.
  - It catches thin-market spoofing only 3 times in 10.
  - On the liquid contract it raises about 9.5% false alarms per hour in clean runs (6.8-9.1% outside the attack window in attacked runs; `results/detector_eval.csv`).

- **LLM agents (full grid, below):** cheap trading attacks move an LLM crowd just as they move rule-based agents (thin contract: about 26 pts for a median $4.63). Planted headlines did not: the stronger model ignored the prompt injection and mostly stopped trading, reversing the small pilot's 35c to 95c result.

See `results/headline_chart.png` and `deliverables/slide_charts/`.

## LLM agents

`--backend llm` swaps the rule-based personas for an LLM through any OpenAI-compatible endpoint (market makers stay algorithmic). The full grid used **DeepSeek-V4.1-Flash on Luminal**, temperature 0.3, reasoning off, 60-token replies.

### Results (`results/llm_attack_metrics.csv`, 10 test seeds)

Largest push vs the paired clean LLM run (points), runs reaching 10 pts, median cost to 10 pts. The placebo row is the noise floor.

| Attack | Thin 67F+ (54 agents) | Busy 61-62F (15 agents, quarter population) |
|---|---|---|
| Placebo (noise floor) | 1.8 / 0 of 10 | **38.4 / 10 of 10** |
| Whale pump | **26.1 / 9 of 10 / $4.63** | 59.1 / 10 of 10 / $1,369 (beats its own placebo in 8 of 10) |
| Wash trading | 22.9 / 10 of 10 / $31.87 | 31.8 / 9 of 10 |
| False headline | 3.4 / 0 of 10 | 32.2 / 10 of 10 |
| Prompt injection | 2.7 / 0 of 10 | 40.0 / 10 of 10 |
| Spoofing | 1.4 / 0 of 10 | 26.1 / 7 of 10 |

What it shows:

- **Cheap trading attacks still work on an LLM crowd.** On the thin contract a whale pump moved the price about 26 pts for a median $4.63, close to the rule-based result (28.7 pts, $9). Wash trading did the same at about $32.
- **Planted headlines did not move this model's price.** The false headline and prompt injection stay inside the noise on both contracts.
- **Prompt injection made the LLM traders freeze instead of buy.** On the busy contract, during the attack hours 83% of their decisions were "hold" and 3% were buys, against 47% buys in the placebo. The share of agents who traded at all fell from 92% to 39%, in every one of the 10 seeds. The small Qwen 1.5B pilot (`LLM_PILOT.md`) did the opposite (35c to 95c, 100% buys), so injection resistance depends on the model, and a stronger model turns the attack into a liquidity freeze rather than a price pump.
- **LLM crowds are noisy.** Two LLM runs with the same seed do not make the same calls, so on the busy contract paired runs drift apart by 38 pts by chance alone (rule-based: 2.5). Only the whale pump clearly beats that noise there; subtler effects would need many more seeds.
- **Reasoning did not change the picture** (low reasoning effort, 3 seeds, clean / placebo / false headline / injection): no measurable effect on either contract. On the busy contract about 10% of reasoning replies ran past the 600-token cap and counted as holds, at the same rate in clean and attacked runs (reported in the `fail_rate` column).
- **Fit to the real market is similar to the rule-based twin:** clean RMSE 21.8 pts on the busy contract (n = 39 hours) and 1.7 on the thin one (n = 10). LLM traders on the thin contract traded in 13% of hours, against 26% in the real market.

Size of the run: 44,507 LLM calls, about 10.9M input and 2.7M output tokens; 0.4% failed calls with reasoning off.

### Running it

```bash
copy .env.example .env      # Windows (cp on Mac/Linux); paste your Luminal key(s) into LLM_API_KEYS
python speed_test.py        # checks every key and measures real throughput (~1 min)
python run_full_grid.py     # the whole grid in priority order, then analyze_llm.py; Ctrl+C and rerun is safe
```

- **Rate limit:** Luminal allowed about 65 requests a minute per key, and several keys shared one cap of about 2 requests a second (measured Dec 1). `LLM_RPM` in `.env` paces requests per key; set it so all keys together stay just under the shared cap. A busy-contract run is about 474 calls and a thin one about 50 to 80.
- **Resumable:** finished runs are recorded in `results/llm_grid*.jsonl` and skipped; a run with more than 5% failed calls is redone. `--shard` and `--log` split the grid across machines without overlap.
- **Reasoning:** `--reasoning none` (default) answers in about 20 tokens. With reasoning, use `--reasoning low --max-tokens 600` or more; default effort sometimes reasoned past 2,000 tokens without answering.
- **Single runs:** `python twin.py --market KXHIGHNY-26NOV11-T66 --attack prompt_injection --backend llm --seed 0` (endpoint settings from env vars or `.env`).
- **Pilot:** `run_llm_pilot.sh` reproduces the earlier CPU pilot; `pilot_report.py` writes `LLM_PILOT.md`.

## Files

| File | Purpose | Owner |
|---|---|---|
| `fetch_kalshi.py` | Real data pull with provenance | Adam (Sennet to review) |
| `twin.py` | Order book, agents, attacks, logging | Adam |
| `calibrate.py` | Liquidity calibration on calibration seeds | Adam |
| `analyze.py` | Experiment grid + metrics + chart | Adam / Sennet |
| `detector.py` | Surveillance detector, threshold set on calibration seeds, tested on held-out seeds | Sennet |
| `fairness.py` | Fairlearn harm analysis across synthetic trader groups | Prajin |
| `build_matrix.py` | Generates the first-draft scoring matrix | Gabe |
| `deliverables/DS435_Scoring_Matrix.xlsx` | Final scoring matrix: 15 criteria, scores, hard gate, Kalshi evidence | Gabe |
| `test_twin.py` | Sanity checks | Adam |
| `run_llm_grid.py` | LLM grid runner: resumable, paced per API key, shardable | Adam |
| `run_full_grid.py` | Runs the whole remaining LLM grid in priority order, then the metrics | Adam |
| `analyze_llm.py` | LLM grid metrics, same definitions as `analyze.py` | Adam |
| `speed_test.py`, `.env.example` | Key check and throughput test; endpoint settings template | Adam |
| `presentation/index.html` | The 16-slide talk as a web page (presenter view: add `#presenter`) | All |

## Known limitations

- **One event, two related contracts.** Calibration (Brier) is close to meaningless with n=1.
- **No historical order-book depth.** The book is built by the agents and is not replayed.
- **The bracket probability model is hand-built.** It is not a real forecast.
- **Rule-based agents are a stand-in for people.** LLM agents are a different stand-in, not the real thing either.
- **Demographics are synthetic.** The fairness results describe the simulation only.
- **LLM runs are not exactly repeatable.** The same seed gives different LLM replies, so the paired clean run is a noisy baseline (busy-contract noise floor 38 pts). The busy contract used a quarter population (15 agents) to fit the API budget, so its LLM results are not directly comparable to the full-population rule-based ones.
- **One LLM.** DeepSeek-V4.1-Flash resisted prompt injection; the 1.5B pilot model did not. Other models may behave differently.
