# Can Someone Fake the Crowd? A digital twin of a Kalshi market

DS 435 capstone. Team: Adam (sim builder), Sennet (data/eval), Gabe (framework/Kalshi audit), Prajit (ethics/integration).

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
python build_matrix.py        # draft scoring matrix -> deliverables/DS435_Scoring_Matrix_DRAFT.xlsx
python -m pytest -q           # 5 checks: matching, spoofs never fill, reproducibility, pump works, no outcome leak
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

- **LLM agents:** in a small pilot (Qwen 2.5 1.5B, one seed), a prompt-injection headline sent the busy contract from 35c to 95c, with 100% of orders being buys. Rule-based agents ignored it. See `LLM_PILOT.md`.

See `results/headline_chart.png` and `deliverables/slide_charts/`.

## LLM agents

`--backend llm` swaps the rule-based personas for an LLM, through any OpenAI-compatible endpoint (market makers stay algorithmic):

```bash
export LLM_BASE_URL=https://<your-endpoint>/v1   # Luminal, OpenRouter, vLLM, or local Ollama: http://localhost:11434/v1
export LLM_API_KEY=...
export LLM_MODEL=...
python twin.py --market KXHIGHNY-26NOV11-T66 --attack prompt_injection --backend llm --seed 0
python twin.py --market KXHIGHNY-26NOV11-B61.5 --attack fake_news --backend llm --pop-scale 0.25 --seed 0
```

The run summary prints the number of calls, failures and tokens, so cost per run = tokens x your price per token.

- **Your GPU:** with `ollama pull qwen2.5:7b` you can run the whole grid locally on the RTX 5070 for free.
- **Luminal API format:** I could not confirm it. If it is not OpenAI-compatible, only `LLM.decide` in `twin.py` needs changing.

`run_llm_pilot.sh` reproduces the CPU pilot. `pilot_report.py` writes `LLM_PILOT.md`.

## Files

| File | Purpose | Owner |
|---|---|---|
| `fetch_kalshi.py` | Real data pull with provenance | Adam (Sennet to review) |
| `twin.py` | Order book, agents, attacks, logging | Adam |
| `calibrate.py` | Liquidity calibration on calibration seeds | Adam |
| `analyze.py` | Experiment grid + metrics + chart | Adam / Sennet |
| `detector.py` | **Placeholder** surveillance detector | Sennet to replace or extend |
| `fairness.py` | **Placeholder** Fairlearn analysis | Prajit to replace or extend |
| `build_matrix.py` | **Draft** scoring matrix | Gabe to finalize scores and anchors |
| `test_twin.py` | Sanity checks | Adam |

## Known limitations

- **One event, two related contracts.** Calibration (Brier) is close to meaningless with n=1.
- **No historical order-book depth.** The book is built by the agents and is not replayed.
- **The bracket probability model is hand-built.** It is not a real forecast.
- **Rule-based agents are a stand-in for people.** LLM agents are a different stand-in, not the real thing either.
- **Demographics are synthetic.** The fairness results describe the simulation only.
