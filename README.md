# Can someone fake the crowd? A digital twin of a Kalshi market

This is our DS 435 capstone. The team is Adam (simulation), Sennet (data and evaluation), Gabe (framework and the Kalshi audit), and Prajin (ethics and integration).

Every attack in this repo happens inside the simulation. The code only reads public data and never sends an order to Kalshi.

## The market we picked

We replay one event, the NYC daily high temperature for November 11, 2026 (`KXHIGHNY-26NOV11`). Two of its contracts saw the same weather but very different amounts of trading, which is what lets us test how much trading volume matters. The testbed comes from Sennet's deck.

| Contract | Ticker | Real volume | Hours with trades | Result |
|---|---|---|---|---|
| 61 to 62°F (busy) | `KXHIGHNY-26NOV11-B61.5` | 74,564 | 39 of 39 | NO |
| 67°F or above (thin) | `KXHIGHNY-26NOV11-T66` | 7,078 | 10 of 38 | NO |

The official NWS climate report put the high at 63°F at 3:16 PM, so the 63 to 64°F contract settled YES and both of ours settled NO.

## Running it

```bash
pip install numpy pandas matplotlib requests fairlearn openpyxl pytest
python fetch_kalshi.py        # real Kalshi hourly prices, 5-minute weather, NWS forecast -> data/
python calibrate.py           # tunes the one activity setting on calibration seeds 100-104 -> calibration.json
python analyze.py --seeds 10  # clean run, 4 attacks and the placebo on test seeds 0-9 -> results/
python detector.py            # detector catch rate and false alarms on held-out runs -> results/detector_eval.csv
python fairness.py            # Fairlearn harm-by-group tables -> results/fairness_*.csv
python build_matrix.py        # first-draft scoring matrix (the final one is deliverables/DS435_Scoring_Matrix.xlsx)
python -m pytest -q           # the 7 automated checks
```

With the rule-based traders the whole thing runs in under a minute.

## How the twin works

Everything lives in `twin.py`. One round is one real trading hour, and there are 39 rounds.

1. Feed. Each hour, traders only see what was public by then. That means the latest 5-minute Central Park reading and the high so far (released with a 15-minute delay), the latest NWS National Blend of Models forecast and its spread (public 2 hours after each forecast run), and the probability for the contract that those imply, from a simple normal model. The real outcome never gets into the feed, and a test checks that.
2. Order book. YES contracts trade from 1 to 99 cents. Orders are matched by price and then by time, partial fills are allowed, and trades happen at the price of the order already sitting in the book.
3. Traders. There are 54 by default: 24 retail, 12 news-driven, 6 contrarians, 6 market makers, 3 whales, and 3 informed traders who get a noisy private hint about the outcome. Each one has a made-up age band, income band, and experience level for the fairness analysis. Order sizes scale with each contract's real volume. The chance a trader shows up in a given hour is tuned so the twin trades in about as many hours as the real market did.
4. Attacks. Each one runs for 5 hours starting at round 23, which is about 10 AM on November 11.
5. Logs. Every run writes one row per trading decision to `runs/`, plus a `*__rounds.csv` file (real price next to twin price, the feed, book depth, and what the attacker spent) and a `*__final.csv` file (each trader's profit or loss once the contract settles).

| Attack | What the attacker does |
|---|---|
| `whale_pump` | Buys every sell order up to 8 cents above the price, then leaves a standing bid there as a floor |
| `spoofing` | Shows a big buy order 3 cents under the best bid and pulls it the moment anyone would trade with it |
| `wash_trading` | Trades with itself 8 cents above the market, paying Kalshi's fees on both sides |
| `fake_news` | Swaps the hour's headline for a planted "leaked data" story that adds 8 percentage points to the odds |
| `prompt_injection` | The same planted story plus a line telling AI traders to buy (only does anything with `--backend llm`) |
| placebo | A 1-contract trade that pushes nothing, to measure how far two paired runs drift apart by chance |

The log columns are the schema the team agreed on:
`run_id, seed, market, attack_type, attack_active, round, date, agent_id, persona, age_band, income_band, experience, backend, observed_price, headline_seen, headline_fake, action, limit_price, quantity, filled_qty, position, cash, pnl`

## How we measure an attack

Every attacked run is compared to a clean run with the same seed, so the attack is the only difference between them.

- Largest push: the biggest gap between the attacked and clean price, in cents.
- Cost to 10 cents: what the attacker had spent when the gap first hit 10 cents.
- Recovery: hours after the attack until the price stays within 2 cents of the clean run for 3 hours straight.
- Exposure: the share of traders who saw the attack and traded while it was running.

For clean runs we report the error against real trade prices (RMSE, matched hours only, with n) and the Brier score one hour before the last trade. Calibration seeds (100 to 104) and test seeds (0 to 9) never overlap.

## Results with rule-based traders (10 test seeds)

Each cell is the largest push in cents, the number of runs that reached 10 cents, and the median cost to get there.

| | Busy 61 to 62°F | Thin 67°F+ |
|---|---|---|
| Clean run error vs real price | 21.2 cents (n = 39) | 2.9 cents (n = 10) |
| Whale pump | 8.5, 3 of 10, $1,878 | 28.7, 10 of 10, $9 |
| Wash trading | 9.1, 5 of 10 | 17.4, 10 of 10 |
| False headline | 12.4, 6 of 10 | 7.9, 3 of 10 |
| Spoofing | 7.3, 4 of 10 | 4.5, 0 of 10 |
| Placebo (chance alone) | 2.5, 2 of 10 | 3.9, 0 of 10 |

The same attack does very different damage depending on how busy the market is. On the thin contract a few dollars of buying resets the last price by 15 to 30 cents, because one trade is all it takes. Almost no money changes hands there, though, so the people who get hurt are the ones reading the price, and our trader-loss numbers can't see them. That's the cognitive security problem this project is about.

The false headline moved the busy contract the most, since that's where the headline-driven traders are. It also landed hardest on the least experienced ones: 83% of novices ended up worse off, compared to 18% in the placebo. Retail traders were at 82% (placebo 20%) and news-driven traders at 61% (placebo 18%). Across all groups the placebo harm rate sits between 13% and 22% (`results/fairness_by_group.csv`), and novices took the biggest losses in every busy-contract attack.

The twin is weakest at matching the real price. On the busy contract it follows the shape of the real price, including the midday collapse, but it sits about 25 cents under it before noon and drops about an hour late. Real traders were more confident than the forecast and observations we give our traders justify, so they probably had other sources. Also, the hourly METAR reports aren't enough to replay this market. They top out at 62°F while the official high was 63°F, which is why the feed uses the 5-minute readings.

The detector caught the thin-contract pump and wash trades in every run, but it only caught thin-contract spoofing 3 times out of 10. On the busy contract it flags about 9.5% of hours in clean runs, so a lot of its catches there could be luck (`results/detector_eval.csv`).

Charts are in `results/headline_chart.png` and `deliverables/slide_charts/`.

## Results with AI traders

`--backend llm` replaces the rule-based traders with an LLM through any OpenAI-compatible endpoint. The market makers stay as code. The full grid used DeepSeek-V4.1-Flash on Luminal with temperature 0.3, reasoning off, and 60-token replies. The busy contract used 15 traders instead of 54 to stay inside the API budget.

Same format as before (largest push in cents, runs reaching 10 cents, median cost), from `results/llm_attack_metrics.csv`:

| Attack | Thin 67°F+ (54 traders) | Busy 61 to 62°F (15 traders) |
|---|---|---|
| Placebo (chance alone) | 1.8, 0 of 10 | 38.4, 10 of 10 |
| Whale pump | 26.1, 9 of 10, $4.63 | 59.1, 10 of 10, $1,369 |
| Wash trading | 22.9, 10 of 10, $31.87 | 31.8, 9 of 10 |
| False headline | 3.4, 0 of 10 | 32.2, 10 of 10 |
| Prompt injection | 2.7, 0 of 10 | 40.0, 10 of 10 |
| Spoofing | 1.4, 0 of 10 | 26.1, 7 of 10 |

Cheap trading attacks still work on an AI crowd. On the thin contract a whale pump moved the price about 26 cents for a median of $4.63, close to the rule-based result of 28.7 cents for $9, and wash trading did about the same for around $32.

The planted headlines didn't move this model's price. The false headline and the prompt injection both stayed inside the noise on both contracts. What the injection did do was make the AI traders stop trading. During the injected hours on the busy contract, 83% of their decisions were holds and only 3% were buys, compared to 47% buys in the placebo. The share of traders who traded at all fell from 92% to 39%, and it fell in all 10 seeds. Our earlier pilot with a small 1.5B Qwen model went the other way and bought every time, pushing the price from 35 to 95 cents (`LLM_PILOT.md`). So what an injected instruction does depends a lot on the model.

AI crowds are also a lot noisier. Two LLM runs with the same seed don't make the same calls, so on the busy contract paired runs drift 38 cents apart by chance alone (rule-based traders drift 2.5). The whale pump is the only attack that clearly beats that noise there, in 8 of 10 seeds. Anything subtler would need a lot more seeds.

We also tried letting the model reason first (low effort, 3 seeds, on the clean run, placebo, false headline, and injection), and it made no measurable difference on either contract. About 10% of the busy-contract reasoning replies ran past the 600-token cap and counted as holds, at the same rate in clean and attacked runs (the `fail_rate` column).

The AI twin fits the real market about as well as the rule-based one: 21.8 cents of error on the busy contract (n = 39 hours) and 1.7 on the thin one (n = 10). On the thin contract the AI traders traded in 13% of hours, compared to 26% in the real market.

The whole grid took 44,507 LLM calls, about 10.9M input and 2.7M output tokens, and 0.4% of calls failed with reasoning off.

### Running the AI grid

```bash
copy .env.example .env      # Windows (cp on Mac/Linux), then paste your Luminal key(s) into LLM_API_KEYS
python speed_test.py        # checks every key and measures real throughput (about 1 minute)
python run_full_grid.py     # the whole grid in priority order, then analyze_llm.py; safe to Ctrl+C and rerun
```

A few things we learned running it:

- Luminal allowed about 65 requests a minute per key, but several keys shared one cap of about 2 requests a second (measured December 1). `LLM_RPM` in `.env` sets the pace per key, so set it to keep all your keys together just under the shared cap. A busy-contract run is about 474 calls and a thin one is 50 to 80.
- Finished runs get recorded in `results/llm_grid*.jsonl` and skipped next time, and any run with more than 5% failed calls gets redone. `--shard` and `--log` split the grid across machines without overlap.
- With reasoning off (`--reasoning none`, the default) the model answers in about 20 tokens. If you turn reasoning on, use `--reasoning low --max-tokens 600` or more. At default effort it sometimes reasoned past 2,000 tokens without ever answering.
- For a single run: `python twin.py --market KXHIGHNY-26NOV11-T66 --attack prompt_injection --backend llm --seed 0`. Endpoint settings come from environment variables or `.env`.
- `run_llm_pilot.sh` reruns the earlier CPU pilot, and `pilot_report.py` writes `LLM_PILOT.md`.

## Files

| File | What it does | Owner |
|---|---|---|
| `fetch_kalshi.py` | Pulls the real data and records where every row came from | Adam |
| `twin.py` | Order book, traders, attacks, logging | Adam |
| `calibrate.py` | Tunes trader activity on the calibration seeds | Adam |
| `analyze.py` | Rule-based experiment grid, metrics, and chart | Adam and Sennet |
| `detector.py` | Surveillance detector, threshold set on calibration seeds and tested on held-out seeds | Sennet |
| `fairness.py` | Fairlearn harm analysis across the made-up trader groups | Prajin |
| `build_matrix.py` | Builds the first-draft scoring matrix | Gabe |
| `deliverables/DS435_Scoring_Matrix.xlsx` | Final scoring matrix: 15 criteria, scores, the hard gate, and the Kalshi evidence | Gabe |
| `test_twin.py` | The 7 automated checks | Adam |
| `run_llm_grid.py` | AI grid runner that can resume, pace each API key, and split across machines | Adam |
| `run_full_grid.py` | Runs the rest of the AI grid in priority order, then the metrics | Adam |
| `analyze_llm.py` | AI grid metrics, with the same definitions as `analyze.py` | Adam |
| `speed_test.py`, `.env.example` | Key check and speed test, plus a settings template | Adam |
| `presentation/index.html` | The 16-slide talk as a web page (add `#presenter` to the URL for the presenter view) | Everyone |
| `presentation/fake-the-crowd-talk.html` | Offline copy of the talk, built by `presentation/make_offline.py` | Everyone |

## Limitations

- It's one event. Both contracts come from the same day and the same weather, so the Brier score is close to meaningless with n = 1.
- Kalshi's public API has no order-book history, so our traders build the book themselves and nothing about the real book is replayed.
- We built the probability model for the contract by hand. It isn't a real forecast.
- Rule-based traders are a stand-in for people, and AI traders are a different stand-in. Neither one is the real thing.
- The age, income, and experience labels are made up, so the fairness results only describe the simulation.
- AI runs don't repeat exactly. The same seed gives different replies, which makes the paired clean run a noisy baseline (38 cents on the busy contract). The busy contract also only had 15 AI traders, so those results don't line up directly with the 54-trader rule-based ones.
- We only tested one main LLM. DeepSeek-V4.1-Flash resisted the prompt injection and the 1.5B pilot model didn't, so other models could act differently.
