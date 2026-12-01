"""Pull real data for a replay, with provenance on every row.

  python fetch_kalshi.py                      # default: NYC high-temp event, Nov 11 2026 (Sennet's testbed)
  python fetch_kalshi.py --event KXHIGHNY-26NOV11 --tickers KXHIGHNY-26NOV11-B61.5 KXHIGHNY-26NOV11-T66

For each ticker writes data/<TICKER>_meta.json and data/<TICKER>_replay.csv (one row per hour):
  ts, time, close (blank if no trade that hour), traded, volume, signal, headline, source_url, fetched_at
`signal` and `headline` are what agents see: built only from weather observations released by that time
(IEM ASOS 5-minute data, 15-minute delay)
and the NWS National Blend of Models forecast (public 2 h after each run). Settlement outcomes never enter the feed.
"""
import argparse, csv, json, math, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

API = "https://api.elections.kalshi.com/trade-api/v2"
IEM_MOS = "https://mesonet.agron.iastate.edu/cgi-bin/request/mos.py"
IEM1MIN = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos1min.py"
DATA = Path(__file__).parent / "data"
ET = ZoneInfo("America/New_York")
DELAY = timedelta(minutes=15)  # assumed release delay for each observation


def get(url, **params):
    for wait in (1, 2, 4, 8, 16):
        r = requests.get(url, params=params, timeout=30)
        if r.status_code != 429:
            break
        time.sleep(wait)  # Kalshi rate limit
    r.raise_for_status()
    return r


def ts(iso):
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def bracket(m):
    """(lo, hi) in whole degrees F that make YES true. Kalshi: floor/cap strikes on the market object."""
    lo, hi = m.get("floor_strike"), m.get("cap_strike")
    st = m.get("strike_type")
    if st == "between": return float(lo), float(hi)
    if st == "greater": return float(lo) + 1, 200.0   # "67 or above" has floor 66
    if st == "less": return -100.0, float(hi) - 1     # "58 or below" has cap 59
    raise ValueError(f"unknown strike type {st}")


def p_in_bracket(lo, hi, high_so_far, latest, hours_to_peak, fc_high, fc_sd):
    """Probability the day's high lands in [lo, hi] given what is public at that hour.
    Final high = max(high so far, X), X ~ Normal(mu, sd):
      before ~9 am: mu = NBM forecast high
      after: mu = max(NBM forecast high, latest reading + rough warming until ~3 pm)
      sd = NBM spread, shrinking as the afternoon peak gets closer.
    ponytail: hand-built model; good enough to drive agents, not a weather forecast."""
    if latest is None:
        mu, sd, floor = fc_high, fc_sd, -100.0
    elif hours_to_peak > 6:  # before ~9 am: overnight readings say little, lean on the forecast
        mu, sd, floor = fc_high, fc_sd, high_so_far
    elif hours_to_peak > 0:
        mu = max(fc_high, latest + 0.8 * hours_to_peak)
        sd, floor = max(0.7, fc_sd * min(1.0, hours_to_peak / 8)), high_so_far
    else:  # past the usual peak: the high is mostly locked in
        mu, sd, floor = latest, 0.7, high_so_far
    cdf = lambda x: 0.5 * (1 + math.erf((x - mu) / (sd * math.sqrt(2))))
    a, b = lo - 0.5, hi + 0.5
    if floor > b: return 0.005
    if floor >= a: return max(0.005, min(0.995, cdf(b)))
    return max(0.005, min(0.995, cdf(b) - cdf(a)))


def fetch_forecast(station, day):
    """NWS National Blend of Models max-temp forecast (txn) and spread (xnd) for the climate day,
    each run assumed public 2 hours after its run time."""
    end_utc = datetime.combine(day + timedelta(days=1), datetime.min.time(), timezone.utc)
    r = get(IEM_MOS, station="K" + station, model="NBS", format="csv",
            sts=(end_utc - timedelta(days=3)).strftime("%Y-%m-%dT%H:%MZ"), ets=(end_utc - timedelta(hours=4)).strftime("%Y-%m-%dT%H:%MZ"))
    runs = []
    for row in csv.DictReader(r.text.splitlines()):
        if row["ftime"].startswith(end_utc.strftime("%Y-%m-%d %H")) and row["txn"]:
            rt = datetime.strptime(row["runtime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            runs.append({"public": rt + timedelta(hours=2), "high": float(row["txn"]), "sd": float(row["xnd"] or 2)})
    with open(DATA / f"forecast_NBM_{station}_{day}.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["public_utc", "fc_high_f", "fc_sd_f", "source_url"])
        for x in runs: w.writerow([x["public"].isoformat(), x["high"], x["sd"], r.url])
    return runs, r.url


def fetch_weather(station, day):
    """5-minute ASOS readings. Hourly METARs are NOT enough: on Nov 11 2026 they peak at 62F while the
    official NWS climate report high was 63F (3:16 PM), which is what settled the market."""
    start = datetime.combine(day, datetime.min.time(), ET).astimezone(timezone.utc)
    r = get(IEM1MIN, station=station, vars="tmpf", sample="5min", what="download", tz="America/New_York",
            sts=start.strftime("%Y-%m-%dT%H:%MZ"), ets=(start + timedelta(days=1)).strftime("%Y-%m-%dT%H:%MZ"))
    obs = []
    for row in csv.DictReader(r.text.splitlines()):
        if row["tmpf"] in ("M", ""): continue
        t = datetime.strptime(row["valid(America/New_York)"], "%Y-%m-%d %H:%M").replace(tzinfo=ET)
        if t.date() == day:
            obs.append({"valid": t, "tmpf": float(row["tmpf"])})
    DATA.mkdir(exist_ok=True)
    with open(DATA / f"weather_{station}_{day}.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["valid_local", "tmpf", "source_url"])
        for o in obs: w.writerow([o["valid"].isoformat(), o["tmpf"], r.url])
    return obs, r.url


def fetch(event, tickers, station):
    fetched_at = datetime.now(timezone.utc).isoformat()
    day = datetime.strptime(event.split("-")[1], "%y%b%d").date()
    obs, wurl = fetch_weather(station, day)
    fc, furl = fetch_forecast(station, day)
    print(f"{event}: {len(obs)} weather obs, {len(fc)} NBM forecast runs for {station}")
    for t in tickers:
        r = get(f"{API}/markets/{t}"); m = r.json()["market"]
        series = m["event_ticker"].split("-")[0]
        lo, hi = bracket(m)
        cr = get(f"{API}/series/{series}/markets/{t}/candlesticks", start_ts=ts(m["open_time"]),
                 end_ts=ts(m["close_time"]), period_interval=60)
        rows = []
        for c in cr.json()["candlesticks"]:
            end = datetime.fromtimestamp(c["end_period_ts"], timezone.utc).astimezone(ET)
            seen = [o for o in obs if o["valid"] + DELAY <= end]
            f_now = [x for x in fc if x["public"] <= end] or fc[:1]
            fh, fsd = f_now[-1]["high"], f_now[-1]["sd"]
            fc_txt = f"NWS blend forecast high {fh:.0f}F (+/-{fsd:.0f})"
            if seen:
                hsf, last = max(o["tmpf"] for o in seen), seen[-1]
                hrs = (datetime.combine(day, datetime.min.time(), ET) + timedelta(hours=15) - end).total_seconds() / 3600
                sig = p_in_bracket(lo, hi, hsf, last["tmpf"], hrs, fh, fsd)
                head = f"{last['valid']:%I:%M %p}: {station} {last['tmpf']:.0f}F, high so far {hsf:.0f}F; {fc_txt}"
            else:
                sig = p_in_bracket(lo, hi, None, None, None, fh, fsd)
                head = f"No {day:%b %d} observations yet; {fc_txt}"
            close = c["price"].get("close_dollars")
            vol = float(c.get("volume_fp") or 0)
            rows.append({"ts": c["end_period_ts"], "time": end.strftime("%Y-%m-%d %H:%M"),
                         "close": float(close) if close and vol > 0 else "", "traded": int(vol > 0), "volume": vol,
                         "signal": round(100 * sig, 2), "headline": head, "source_url": cr.url, "fetched_at": fetched_at})
        with open(DATA / f"{t}_replay.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        meta = {k: m.get(k) for k in ("ticker", "event_ticker", "title", "yes_sub_title", "result", "open_time",
                                       "close_time", "volume_fp", "rules_primary")}
        meta.update(bracket_f=[lo, hi], weather_station=station, weather_source=wurl, obs_delay_min=15,
                    forecast_source=furl, source_url=r.url, fetched_at=fetched_at, n_rounds=len(rows),
                    n_traded=sum(x["traded"] for x in rows))
        (DATA / f"{t}_meta.json").write_text(json.dumps(meta, indent=2))
        print(f"  {t} ({m.get('yes_sub_title')}): {len(rows)} hours, {meta['n_traded']} with trades, result={m['result']}")
        time.sleep(0.2)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", default="KXHIGHNY-26NOV11")
    ap.add_argument("--tickers", nargs="+", default=["KXHIGHNY-26NOV11-B61.5", "KXHIGHNY-26NOV11-T66"])
    ap.add_argument("--station", default="NYC", help="IEM ASOS station (NYC = Central Park)")
    a = ap.parse_args()
    fetch(a.event, a.tickers, a.station)
