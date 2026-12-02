"""Check every Luminal key in .env, then measure real throughput for ~1 minute.

  python speed_test.py              # 60 s test
  python speed_test.py --seconds 30

Tells you whether each key has its own rate limit (full speed-up) or the keys share one account-wide limit.
"""
import argparse, threading, time
from collections import Counter

import requests

import run_llm_grid  # noqa: F401  (loads .env and the grid defaults)
from twin import LLM, _pace


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=60)
    a = ap.parse_args()
    llm = LLM()
    keys = llm.keys
    if not keys or any(k.startswith("PASTE_KEY") or k == "none" for k in keys):
        raise SystemExit("Put your real keys in .env first (LLM_API_KEYS=key1,key2,...). See .env.example.")
    name = {k: f"key {i + 1} (...{k[-4:]})" for i, k in enumerate(keys)}
    url = f"{llm.base}/chat/completions"
    body = {"model": llm.model, "max_tokens": 20, "temperature": 0, "reasoning_effort": "none",
            "messages": [{"role": "user", "content": 'Reply with only JSON: {"action": "hold", "price": 50, "qty": 1}'}]}

    print(f"endpoint {llm.base}  model {llm.model}  {len(keys)} keys  pacing {llm.rpm or 'off'} req/min per key\n")
    bad = []
    for k in keys:  # 1) does each key work at all?
        try:
            r = requests.post(url, json=body, headers={"Authorization": f"Bearer {k}"}, timeout=60)
            msg = "ok" if r.ok else f"HTTP {r.status_code}: {r.text[:120]}"
        except requests.RequestException as e:
            msg = f"error: {e}"
        print(f"  {name[k]:22} {msg}")
        if msg != "ok" and "429" not in msg:
            bad.append(k)
    if bad:
        raise SystemExit("\nFix or remove the failing keys above, then rerun.")

    rpm = llm.rpm or 60
    print(f"\nSending paced requests on all keys for {a.seconds} s ...")
    time.sleep(2)
    stats, lock, stop = Counter(), threading.Lock(), time.time() + a.seconds

    def worker():
        s = requests.Session()
        while time.time() < stop:
            k = _pace(rpm, keys)
            try:
                code = s.post(url, json=body, headers={"Authorization": f"Bearer {k}"}, timeout=60).status_code
            except requests.RequestException:
                code = "error"
            with lock:
                stats[(k, code)] += 1

    th = [threading.Thread(target=worker, daemon=True) for _ in range(3 * len(keys))]
    t0 = time.time()
    [t.start() for t in th]; [t.join() for t in th]
    dt = time.time() - t0

    ok = sum(v for (k, c), v in stats.items() if c == 200)
    limited = sum(v for (k, c), v in stats.items() if c == 429)
    for k in keys:
        print(f"  {name[k]:22} ok {stats[(k, 200)]:4}   rate-limited {stats[(k, 429)]:4}   other "
              f"{sum(v for (kk, c), v in stats.items() if kk == k and c not in (200, 429)):3}")
    rate, target = ok / dt, len(keys) * rpm / 60
    print(f"\n{ok} ok calls in {dt:.0f} s = {rate:.1f} calls/s (the most this pacing allows is {target:.1f}/s); "
          f"{limited} rate-limited")
    if rate >= 0.8 * target and limited <= 0.02 * max(1, ok):
        print("RESULT: each key has its own limit. Full speed-up. Go ahead: python run_full_grid.py")
    elif rate <= 1.5:
        print("RESULT: the keys share ONE limit (about 1 call/s total). Extra keys do not help; tell Claude.")
    else:
        print("RESULT: partial speed-up. Lower LLM_RPM in .env (e.g. 45) and rerun this test, or tell Claude the numbers.")


if __name__ == "__main__":
    main()
