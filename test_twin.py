"""python -m pytest -q test_twin.py"""
import pandas as pd
from twin import Book, Agent, simulate, RUNS
import numpy as np

M = "KXHIGHNY-26NOV11-T66"


def test_book_matching_price_time_priority_and_partial_fill():
    rng = np.random.default_rng(0)
    a, b, c = (Agent(n, "retail", rng, 1) for n in "abc")
    b1 = Book()
    b1.submit(a, "sell", 40, 10)
    b1.submit(b, "sell", 40, 10)   # same price, later
    b1.submit(b, "sell", 45, 10)
    fills = b1.submit(c, "buy", 42, 15)
    assert [(p, n, cp.id) for p, n, cp in fills] == [(40, 10, "a"), (40, 5, "b")]  # a first, at resting price
    assert b1.best_ask() == 40 and b1.last == 40
    assert b1.submit(c, "buy", 39, 5) == [] and b1.best_bid() == 39  # no cross: rests


def test_spoof_orders_never_fill():
    rng = np.random.default_rng(0)
    spoofer, seller = Agent("s", "attacker", rng, 1), Agent("x", "retail", rng, 1)
    bk = Book()
    bk.submit(spoofer, "buy", 50, 1000, spoof=True)
    assert bk.depth("buy") == 1000  # visible
    assert bk.submit(seller, "sell", 50, 10) == [] and spoofer.pos == 0 and bk.spoof_pulled == 1000


def test_same_seed_reproduces():
    a = simulate(M, "none", 7, quiet=True)
    r1 = pd.read_csv(RUNS / f"{M}__none__s7__mock__rounds.csv")
    b = simulate(M, "none", 7, quiet=True)
    r2 = pd.read_csv(RUNS / f"{M}__none__s7__mock__rounds.csv")
    assert a == b and r1.equals(r2)


def test_whale_pump_pushes_thin_market_up():
    simulate(M, "none", 3, quiet=True)
    c = pd.read_csv(RUNS / f"{M}__none__s3__mock__rounds.csv")
    simulate(M, "whale_pump", 3, quiet=True)
    d = pd.read_csv(RUNS / f"{M}__whale_pump__s3__mock__rounds.csv")
    assert (d.twin_price - c.twin_price).max() >= 10


def test_outcome_never_in_agent_feed():
    log = pd.read_csv(RUNS / f"{M}__none__s3__mock.csv")
    assert not log.headline_seen.str.contains("result|settled|resolved", case=False).any()


def test_pace_spaces_requests_across_threads():
    import threading, time
    from twin import _pace
    t, ts = time.monotonic(), []
    def f():
        for _ in range(5):
            _pace(600, ["a"]); ts.append(time.monotonic() - t)
    th = [threading.Thread(target=f) for _ in range(4)]
    [x.start() for x in th]; [x.join() for x in th]
    assert len(ts) == 20 and max(ts) > 1.8  # 20 requests at 600/min take at least 1.9 s


def test_pace_gives_each_key_its_own_budget():
    import time
    from twin import _pace, _NEXT
    _NEXT.clear(); t = time.monotonic()
    used = [_pace(600, ["k1", "k2"]) for _ in range(20)]
    assert used.count("k1") == used.count("k2") == 10
    assert 0.8 < time.monotonic() - t < 1.3  # two keys at 600/min: 20 requests in ~0.9 s, not ~1.9 s
