"""Tests for lock 64 DCA study: add levels, fills, ordering, sizing, H50 split, hand PnL,
V0 equality with the verified round-62 code, and POISON tests on future bars/quotes."""
import importlib.util
import time
import unittest
from bisect import bisect_right
from collections import Counter
from pathlib import Path
import numpy as np
import wave3_clean_engine as E
import wave3_clean_signals as S
import wave3_shortstop as W
import wave3_dca as X

ROOT = Path(__file__).resolve().parents[1]
DTYPE = np.dtype([("t", "<i8"), ("bid", "<f8"), ("ask", "<f8")])
T0 = 1700000100 - 1700000100 % 300


def load_driver():
    spec = importlib.util.spec_from_file_location("dca_driver", ROOT / "scripts/research-wave3-dca.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def bars_from(rows, start=T0, step=60):
    """rows: (open, high, low, close, spread) Bid prices; one bar per minute."""
    return [(start + step * k, o, h, l, c, sp) for k, (o, h, l, c, sp) in enumerate(rows)]


def mirror(bars, x=100.0):
    return [(t, 2 * x - o, 2 * x - l, 2 * x - h, 2 * x - c, sp) for t, o, h, l, c, sp in bars]


def run_m1(bars, variant, side="BUY", entry=None, stop=None, pivot=None, stress=W.BASE, pivots=(), conservative=False):
    d = 1 if side == "BUY" else -1
    times = [b[0] for b in bars]
    entry = (bars[0][1] + (bars[0][5] if d > 0 else 0)) if entry is None else entry
    pos = X.open_basket(d, times[0] * 1000, entry, stop, stress)
    plan = X.plan_for(variant, pos, pivot if pivot is not None else entry)
    pos, fills = X.simulate_m1(pos, plan, bars, times, 0, list(pivots), conservative, stress)
    return pos, plan, fills


def quotes(rows, step=1000):
    q = np.empty(len(rows), dtype=DTYPE)
    q["t"] = [step * k if len(r) == 2 else r[0] for k, r in enumerate(rows)]
    q["bid"] = [r[-2] for r in rows]
    q["ask"] = [r[-1] for r in rows]
    return q


# ---------------------------------------------------------------- plan

class Plans(unittest.TestCase):
    def levels(self, variant, side, pivot=None, entry=100.0, stop=None):
        d = 1 if side == "BUY" else -1
        stop = entry - d * 10.0 if stop is None else stop
        return X.make_plan(variant, d, entry, stop, entry if pivot is None else pivot)

    def test_buy_sell_levels(self):
        for side in ("BUY", "SELL"):
            d = 1 if side == "BUY" else -1
            self.assertEqual(self.levels("V0_NO_DCA", side).adds, ())
            self.assertAlmostEqual(self.levels("V0_NO_DCA", side).planned_sum, 10.0)
            p = self.levels("D2_HALF", side)
            self.assertEqual([a.level for a in p.adds], [100 - d * 5.0])
            self.assertAlmostEqual(p.planned_sum, 15.0)
            p = self.levels("D3_THIRDS", side)
            self.assertEqual(len(p.adds), 2)
            self.assertAlmostEqual(p.adds[0].level, 100 - d * 10 / 3)  # nearest to E1 first
            self.assertAlmostEqual(p.adds[1].level, 100 - d * 20 / 3)
            self.assertAlmostEqual(p.adds[0].distance, 20 / 3)
            self.assertAlmostEqual(p.planned_sum, 20.0)
            p = self.levels("D1_NEW_LOW", side, pivot=100 - d * 3.0)  # newest pivot price, no buffer
            self.assertEqual([a.level for a in p.adds], [100 - d * 3.0])
            self.assertAlmostEqual(p.planned_sum, 17.0)

    def test_d1_dropped_adds(self):
        for side in ("BUY", "SELL"):
            d = 1 if side == "BUY" else -1
            near = self.levels("D1_NEW_LOW", side, pivot=100 - d * .5)    # 0.05 R1 < 0.10 R1
            self.assertEqual((near.adds, near.dropped), ((), (100 - d * .5,)))
            self.assertAlmostEqual(near.planned_sum, 10.0)                 # sized like V0
            edge = self.levels("D1_NEW_LOW", side, pivot=100 - d * 1.0)    # exactly 0.10 R1: kept
            self.assertEqual(len(edge.adds), 1)
            wrong = self.levels("D1_NEW_LOW", side, pivot=100 + d * 1.0)   # on the wrong side of E1
            self.assertEqual(wrong.adds, ())
            beyond = self.levels("D1_NEW_LOW", side, pivot=100 - d * 11.0)  # beyond SL
            self.assertEqual(beyond.adds, ())

    def test_plan_uses_stressed_fill(self):
        pos = X.open_basket(1, 0, 100.0, 90.0, W.ABS010)
        p = X.plan_for("D2_HALF", pos, 0)
        self.assertAlmostEqual(pos.entry, 100.1)
        self.assertEqual(p.risk, pos.risk)
        self.assertAlmostEqual(p.adds[0].level, 100.1 - .5 * 10.1)
        self.assertAlmostEqual(p.planned_sum, 1.5 * 10.1)


# ---------------------------------------------------------------- M1 fills and ordering

# BUY: E1 100 (bar 0 open, spread 0), SL 90, target 120, D2 level 95.
BASE_ROWS = [(100, 101, 99.5, 100.5, 0), (99, 99.5, 94, 96, 0), (96, 121, 95.5, 119, 0),
             (110, 111, 89, 89.5, 0)]


class M1Fills(unittest.TestCase):
    def test_fill_at_level_then_target_then_runner(self):
        for side in ("BUY", "SELL"):
            d = 1 if side == "BUY" else -1
            bars = bars_from(BASE_ROWS) if d > 0 else mirror(bars_from(BASE_ROWS))
            pos, plan, f = run_m1(bars, "D2_HALF", side, stop=100 - d * 10.0)
            self.assertEqual((f[0].status, f[0].gap, f[0].fill_ms), ("FILLED", False, (T0 + 60) * 1000 + 59999))
            self.assertAlmostEqual(f[0].price, 100 - d * 5.0)
            self.assertEqual((pos.status, pos.hit2_ms), ("RUNNER_EXIT", (T0 + 120) * 1000 + 59999))
            self.assertAlmostEqual(pos.exit_price, 100 - d * 10.0)
            o = X.outcome(pos, plan, f)
            # L=2: 2 units at +2R (120), 2 at the runner exit (90); fills 100 and 95 -> +30
            self.assertAlmostEqual(X.basket_pnl(o, 2, o.candidates[0]), 30.0)
            self.assertAlmostEqual(X.r_budget(o, o.candidates[0]), 1.0)

    def test_gap_fill_at_open(self):
        rows = list(BASE_ROWS)
        rows[1] = (94, 96, 93.5, 95, 0)  # opens below the level
        for side in ("BUY", "SELL"):
            d = 1 if side == "BUY" else -1
            bars = bars_from(rows) if d > 0 else mirror(bars_from(rows))
            _, _, f = run_m1(bars, "D2_HALF", side, stop=100 - d * 10.0)
            self.assertEqual((f[0].status, f[0].gap, f[0].fill_ms), ("FILLED", True, (T0 + 60) * 1000))
            self.assertAlmostEqual(f[0].price, 100 - d * 6.0)

    def test_buy_uses_ask_low_and_sell_bid_high(self):
        rows = list(BASE_ROWS)
        rows[0] = (99.7, 101, 99.5, 100.5, .3)       # E1 = Ask 100.0
        rows[1] = (98.7, 99.0, 94.8, 96, .3)          # Bid low 94.8 <= 95 but Ask low 95.1 > 95
        _, _, f = run_m1(bars_from(rows), "D2_HALF", stop=90.0)
        self.assertEqual(f[0].status, "NOT_REACHED")
        rows[1] = (98.7, 99.0, 94.6, 96, .3)          # Ask low 94.9 -> fill at the level
        _, _, f = run_m1(bars_from(rows), "D2_HALF", stop=90.0)
        self.assertEqual(f[0].status, "FILLED")
        self.assertAlmostEqual(f[0].price, 95.0)
        # SELL: E1 = Bid open; add on Bid high (no spread added)
        sell = [(100, 100.5, 99.5, 100, .3), (101, 104.9, 100.5, 103, .3), (103, 104.0, 102, 103, .3)]
        _, _, f = run_m1(bars_from(sell), "D2_HALF", "SELL", stop=110.0)
        self.assertEqual(f[0].status, "NOT_REACHED")  # Ask high 105.2 but Bid high 104.9 < 105
        sell[1] = (101, 105.0, 100.5, 103, .3)
        _, _, f = run_m1(bars_from(sell), "D2_HALF", "SELL", stop=110.0)
        self.assertEqual(f[0].status, "FILLED")

    def test_no_fill_on_entry_quote(self):
        rows = [(94, 101, 93, 100, 0), (100, 100.5, 99.5, 100, 0)]
        pos, plan, f = run_m1(bars_from(rows), "D2_HALF", entry=100.0, stop=90.0)
        # the entry bar's range may fill; its open is the E1 quote and never fills an add
        self.assertEqual((f[0].status, f[0].fill_ms), ("FILLED", T0 * 1000 + 59999))
        self.assertAlmostEqual(f[0].price, 95.0)

    def test_no_fill_after_target(self):
        rows = [(100, 101, 99.5, 100.5, 0), (101, 121, 100.5, 119, 0), (110, 111, 94, 96, 0),
                (96, 97, 89, 89.5, 0)]
        for side in ("BUY", "SELL"):
            d = 1 if side == "BUY" else -1
            bars = bars_from(rows) if d > 0 else mirror(bars_from(rows))
            pos, _, f = run_m1(bars, "D2_HALF", side, stop=100 - d * 10.0)
            self.assertEqual((pos.status, f[0].status), ("RUNNER_EXIT", "NOT_REACHED"))

    def test_no_fill_on_stop_gap_or_after_stop(self):
        rows = [(100, 101, 99.5, 100.5, 0), (89, 89.5, 85, 86, 0), (86, 90, 80, 85, 0)]
        for side in ("BUY", "SELL"):
            d = 1 if side == "BUY" else -1
            bars = bars_from(rows) if d > 0 else mirror(bars_from(rows))
            pos, _, f = run_m1(bars, "D2_HALF", side, stop=100 - d * 10.0)
            self.assertEqual((pos.status, f[0].status), ("GAP_STOP", "NOT_REACHED"))

    def test_no_fill_after_timeout(self):
        bars = bars_from([(100, 101, 99.5, 100.5, 0)]) + [(T0 + 86400 + 60, 94, 95, 93, 94, 0),
                                                          (T0 + 86400 + 120, 94, 95, 93, 94, 0)]
        pos, _, f = run_m1(bars, "D2_HALF", stop=90.0)
        self.assertEqual((pos.status, f[0].status), ("TIMEOUT_GAP", "NOT_REACHED"))
        self.assertAlmostEqual(pos.exit_price, 94.0)

    def test_same_bar_add_and_stop(self):
        # Ask must reach the level no later than Bid reaches SL: level - SL >= spread.
        rows = [(99.7, 101, 99.5, 100.5, .3), (98.7, 99.0, 89.0, 89.5, .3)]
        pos, plan, f = run_m1(bars_from(rows), "D2_HALF", stop=90.0)   # level 95 - SL 90 = 5 >= .3
        self.assertEqual((pos.status, f[0].status, f[0].fill_ms), ("STOP", "FILLED", (T0 + 60) * 1000 + 59999))
        o = X.outcome(pos, plan, f)
        self.assertAlmostEqual(X.r_budget(o, o.candidates[0]), -1.0)   # whole budget lost at SL
        self.assertAlmostEqual(X.basket_pnl(o, 2, o.candidates[0]), -30.0)
        pos, plan, f = run_m1(bars_from(rows), "D1_NEW_LOW", stop=90.0, pivot=90.2)  # 0.2 < spread .3
        self.assertEqual((pos.status, f[0].status), ("STOP", "NOT_REACHED"))
        sell = [(100, 100.5, 99.5, 100, .3), (101, 111, 100.5, 110.5, .3)]
        pos, _, f = run_m1(bars_from(sell), "D2_HALF", "SELL", stop=110.0)
        self.assertEqual((pos.status, f[0].status), ("STOP", "FILLED"))
        pos, _, f = run_m1(bars_from(sell), "D1_NEW_LOW", "SELL", stop=110.0, pivot=109.8)
        self.assertEqual((pos.status, f[0].status), ("STOP", "NOT_REACHED"))

    def test_same_bar_add_and_target_is_ambiguous(self):
        rows = [(100, 101, 99.5, 100.5, 0), (99, 121, 93, 119, 0), (119, 119.5, 89, 90, 0)]
        for side in ("BUY", "SELL"):
            d = 1 if side == "BUY" else -1
            bars = bars_from(rows) if d > 0 else mirror(bars_from(rows))
            pos, plan, f = run_m1(bars, "D3_THIRDS", side, stop=100 - d * 10.0)
            self.assertEqual([x.status for x in f], ["AMBIGUOUS", "AMBIGUOUS"])
            o = X.outcome(pos, plan, f)
            self.assertEqual(len(o.candidates), 3)  # none, add1, add1+add2 (nested)
            lo, hi = X.r_budget(o, X.resolve(o, min)), X.r_budget(o, X.resolve(o, max))
            self.assertLess(lo, hi)
            self.assertAlmostEqual(lo, (.5 * 2 - .5) * 10 / 20)  # both adds would earn: none filled is worst
            self.assertAlmostEqual(hi, 1.25)

    def test_conservative_both_hit_fills_then_stops(self):
        rows = [(100, 101, 99.5, 100.5, 0), (99, 121, 89, 100, 0)]
        pos, _, f = run_m1(bars_from(rows), "D2_HALF", stop=90.0)
        self.assertEqual((pos.status, f[0].status), ("AMBIGUOUS", "AMBIGUOUS"))
        pos, _, f = run_m1(bars_from(rows), "D2_HALF", stop=90.0, conservative=True)
        self.assertEqual((pos.status, f[0].status), ("STOP", "FILLED"))

    def test_add_fill_slippage(self):
        _, _, f = run_m1(bars_from(BASE_ROWS), "D2_HALF", stop=90.0, stress=W.ABS010)
        self.assertAlmostEqual(f[0].level, 100.1 - .5 * 10.1)
        self.assertAlmostEqual(f[0].price, 100.1 - .5 * 10.1 + .1)


# ---------------------------------------------------------------- tick fills

class TickFills(unittest.TestCase):
    """Quarter prices keep mid +/- half exact. BUY: E1 = Ask 100.25, SL 90.25, R1 10, D2 level 95.25."""

    def run_q(self, rows, variant="D2_HALF", stress=W.BASE, side="BUY", stop=90.25, pivot=None):
        d = 1 if side == "BUY" else -1
        q = quotes(rows)
        return X.simulate_ticks(d, 0, stop, q, [], variant, pivot or 0.0, stress)

    def test_fill_at_level_and_gap(self):
        pos, plan, f, path, _ = self.run_q([(99.75, 100.25), (97.75, 98.25), (94.75, 95.25), (95.75, 96.25),
                                            (90.75, 91.25), (90.0, 90.5)])
        self.assertEqual(plan.adds[0].level, 95.25)
        self.assertEqual((f[0].status, f[0].index, f[0].gap, f[0].price), ("FILLED", 2, False, 95.25))
        self.assertEqual((pos.status, path.kx), ("STOP", 5))
        pos, plan, f, path, _ = self.run_q([(99.75, 100.25), (97.75, 98.25), (94.5, 95.0), (90.0, 90.5)])
        self.assertEqual((f[0].status, f[0].gap, f[0].price), ("FILLED", True, 95.0))
        o = X.outcome(pos, plan, f)
        self.assertAlmostEqual(X.basket_pnl(o, 2, o.candidates[0]), 2 * (90.0 - 100.25) + 2 * (90.0 - 95.0))

    def test_sell_uses_bid(self):
        pos, plan, f, path, _ = self.run_q([(100.0, 100.5), (104.5, 105.0), (105.0, 105.5), (110.0, 110.5)],
                                           side="SELL", stop=110.0)
        self.assertEqual(plan.adds[0].level, 105.0)
        self.assertEqual((f[0].status, f[0].index), ("FILLED", 2))   # Bid 105.0 >= level 105 (Ask 105.0 at k=1 is not)
        self.assertEqual(pos.status, "STOP")

    def test_same_tick_as_stop_no_fill(self):
        pos, _, f, path, _ = self.run_q([(99.75, 100.25), (97.75, 98.25), (89.75, 90.25)])
        self.assertEqual((pos.status, path.kx, f[0].status), ("STOP", 2, "NOT_REACHED"))

    def test_no_fill_after_target_or_timeout(self):
        pos, _, f, path, _ = self.run_q([(99.75, 100.25), (120.25, 120.75), (94.0, 94.5), (89.75, 90.25)])
        self.assertEqual((path.k2, pos.status, f[0].status), (1, "RUNNER_EXIT", "NOT_REACHED"))
        rows = [(0, 99.75, 100.25), (1000, 97.75, 98.25), (86400000, 94.0, 94.5), (86401000, 94.0, 94.5)]
        pos, _, f, path, _ = self.run_q(rows)
        self.assertEqual((pos.status, path.kx, f[0].status), ("TIMEOUT_GAP", 2, "NOT_REACHED"))

    def test_delay_fill_and_late(self):
        st = W.Stress("delay", delay_ms=500)
        rows = [(0, 99.75, 100.25), (1000, 99.75, 100.25), (2000, 94.75, 95.25), (2400, 94.0, 94.5),
                (2600, 95.5, 96.0), (3000, 96.0, 96.5), (4000, 89.75, 90.25)]
        pos, _, f, path, _ = self.run_q(rows, stress=st)
        self.assertEqual(pos.entry_ms, 1000)   # E1 also delayed: first quote at/after 500 ms
        self.assertEqual((f[0].status, f[0].touch_ms, f[0].fill_ms, f[0].price), ("FILLED", 2000, 2600, 96.0))
        rows = [(0, 99.75, 100.25), (1000, 99.75, 100.25), (2000, 94.75, 95.25), (2300, 89.75, 90.25), (2600, 89.0, 89.5)]
        pos, _, f, path, _ = self.run_q(rows, stress=st)
        self.assertEqual((pos.status, f[0].status), ("STOP", "LATE"))

    def test_combined_stress_slippage(self):
        pos, plan, f, _, _ = self.run_q([(0, 99.9, 100.1), (1000, 99.9, 100.1), (2000, 94.0, 94.2), (3000, 94.0, 94.2),
                                         (4000, 89.0, 89.2)], stress=W.COMBINED, stop=90.0)
        R1 = pos.risk
        self.assertAlmostEqual(pos.entry, 100.15 + .05 * (100.15 - 90))
        self.assertEqual((f[0].status, f[0].fill_ms), ("FILLED", 3000))
        self.assertAlmostEqual(f[0].price, 94.1 + .15 + .05 * R1)
        self.assertEqual(pos.status, "STOP")


# ---------------------------------------------------------------- sizing, split, PnL

class Money(unittest.TestCase):
    def test_lot_layers_and_even_rounding(self):
        for planned, raw, used, mode in ((15, 16, 16, "EVEN"), (17, 14, 14, "EVEN"), (20, 12, 12, "EVEN"),
                                         (70, 3, 2, "EVEN"), (50, 5, 4, "EVEN"), (200, 1, 1, "ONE"), (300, 0, 0, "SKIP")):
            self.assertEqual(X.lot_layers(5000, .05, planned), (raw, used, mode))
        for bal in (37.0, 512.3, 5000.0, 123456.7):
            for stop in (.7, 3.3, 13.2, 33.0, 250.0):
                a, b = X.lot_layers(bal, .1, stop), W.lot_units(bal, .1, stop)
                self.assertEqual(a[:2], b[:2])

    @staticmethod
    def outcome(hit2=True, exit_price=105.0, slip=0.0, entry=100.0, d=1):
        risk = 10.0
        target = entry + d * 2 * risk
        r = (.5 * (2 - slip) + .5 * (d * (exit_price - entry) / risk - slip)) if hit2 else d * (exit_price - entry) / risk - slip
        return X.Outcome(d, entry, risk, r, slip, target, exit_price, hit2, 5 if hit2 else -1, 9, 20.0, ((),))

    def test_t_split_odd_even(self):
        o = self.outcome()
        adds = (100 - 10 / 3, 100 - 20 / 3)
        self.assertAlmostEqual(X.basket_pnl(o, 1, ()), 20.0)                  # T=1: whole at +2R
        self.assertAlmostEqual(X.basket_pnl(o, 1, adds[:1]), 120 + 105 - 100 - adds[0])            # T=2: 1+1
        self.assertAlmostEqual(X.basket_pnl(o, 1, adds), 120 + 2 * 105 - 100 - sum(adds))           # T=3: 1 at +2R, 2 runner
        self.assertAlmostEqual(X.basket_pnl(o, 1, adds), 40.0)
        self.assertAlmostEqual(X.basket_pnl(o, 2, adds), 3 * 120 + 3 * 105 - 2 * (100 + sum(adds)))  # T=6: 3+3
        self.assertAlmostEqual(X.basket_pnl(o, 2, (95.0,)), 60.0)

    def test_stop_and_slippage(self):
        o = self.outcome(hit2=False, exit_price=90.0)
        self.assertAlmostEqual(X.basket_pnl(o, 2, (100 - 10 / 3, 100 - 20 / 3)), -40.0)  # = -L x planned sum
        self.assertAlmostEqual(X.r_budget(o, (100 - 10 / 3, 100 - 20 / 3)), -1.0)
        s = self.outcome(slip=.05)  # 0.5 price per unit at every exit
        self.assertAlmostEqual(X.basket_pnl(s, 2, (95.0,)), 60.0 - 4 * .5)
        self.assertAlmostEqual(X.basket_pnl(s, 1, (95.0,)), 30.0 - 2 * .5)
        self.assertAlmostEqual(X.basket_pnl(s, 1, ()), 20.0 - .5)
        sell = self.outcome(d=-1, exit_price=95.0)
        self.assertAlmostEqual(X.basket_pnl(sell, 2, (105.0,)), 60.0)
        self.assertAlmostEqual(X.basket_pnl(sell, 1, (105.0,)), 30.0)

    def test_v0_money_equals_round62_model(self):
        rng = np.random.default_rng(64)
        rows_w, rows_x = [], []
        t = 0
        for k in range(300):
            d = 1 if rng.random() < .5 else -1
            risk = float(rng.uniform(1, 400))
            hit2 = rng.random() < .4
            exit_price = 100 + d * risk * float(rng.uniform(-1, 4))
            slip = float(rng.choice([0, .05]))
            target = 100 + d * 2 * risk
            r = (.5 * (2 - slip) + .5 * (d * (exit_price - 100) / risk - slip)) if hit2 else d * (exit_price - 100) / risk - slip
            entry_ms, exit_ms, hit2_ms = t, t + 50, t + 20 if hit2 else -1
            t += 100
            side, year = ("BUY" if d > 0 else "SELL"), "2026"
            whole = (1.0 * (2 - slip)) if hit2 else r
            rows_w.append(dict(entry_ms=entry_ms, exit_ms=exit_ms, exit_ms_whole2R=hit2_ms if hit2 else exit_ms,
                               R_H50=r, R_whole2R=whole, stop_distance=risk, side=side, year=year))
            rows_x.append(dict(entry_ms=entry_ms, side=side, year=year, outcome=X.Outcome(
                d, 100.0, risk, r, slip, target, exit_price, hit2, hit2_ms, exit_ms, risk, ((),))))
        for risk in (.05, .10):
            a, b = W.money_sim(rows_w, risk), X.money_sim(rows_x, risk)
            for k in ("final_usc", "min_usc", "max_dd_pct", "taken", "skipped", "wins", "losses"):
                self.assertEqual(a[k], b[k], k)
            self.assertEqual((a["h50"], a["whole_0p01"]), (b["even"], b["one_unit"]))
            self.assertGreater(a["whole_0p01"] + a["skipped"], 0)


# ---------------------------------------------------------------- V0 equality (synthetic)

class V0Equality(unittest.TestCase):
    def test_m1_basket_equals_verified_path(self):
        rng = np.random.default_rng(1)
        for trial in range(40):
            side = "BUY" if trial % 2 else "SELL"
            d = 1 if side == "BUY" else -1
            p = 100 + np.cumsum(rng.normal(0, .4, 1700))
            rows = [(p[k], max(p[k], p[k + 1]) + .2, min(p[k], p[k + 1]) - .2, p[k + 1], .05) for k in range(1600)]
            bars = bars_from(rows)
            times = [b[0] for b in bars]
            piv = [E.Pivot(T0 + 600 * k, T0 + 600 * k - 300, "L" if k % 2 else "H", 100 + rng.normal(0, 2), .1)
                   for k in range(1, 150)]
            entry = bars[0][1] + (bars[0][5] if d > 0 else 0)
            stop = entry - d * float(rng.uniform(1, 4))
            for st in (W.BASE, W.ABS010):
                for cons in (False, True):
                    ref = W.simulate_m1(W.open_position(d, T0 * 1000, entry, stop, .5, st), bars, times, 0, piv, cons)
                    for v in X.VARIANTS:
                        pos = X.open_basket(d, T0 * 1000, entry, stop, st)
                        plan = X.plan_for(v, pos, entry - d * float(rng.uniform(0, 3)))
                        pos, _ = X.simulate_m1(pos, plan, bars, times, 0, piv, cons, st)
                        self.assertEqual(pos.v0_snapshot(), ref.snapshot())

    def test_tick_basket_equals_verified_path(self):
        rng = np.random.default_rng(2)
        for side in ("BUY", "SELL"):
            d = 1 if side == "BUY" else -1
            for trial in range(10):
                prices = 100 + np.cumsum(rng.normal(0, .08, 3000))
                q = np.empty(len(prices), dtype=DTYPE)
                q["t"] = np.arange(len(prices)) * 40000
                q["bid"], q["ask"] = prices - .1, prices + .1
                piv = [E.Pivot(600, 300, "L", 100.5, .1), E.Pivot(1800, 1500, "H", 99.5, .1)]
                for st in (W.BASE, W.COMBINED, W.ABS010):
                    ref, _ = W.simulate_ticks(d, 0, 100 - d * 1.0, q, piv, .5, st)
                    for v in X.VARIANTS:
                        pos, plan, fills, path, _ = X.simulate_ticks(d, 0, 100 - d * 1.0, q, piv, v, 100 - d * .4, st)
                        self.assertEqual(pos.v0_snapshot(), ref.snapshot())
                        o = X.outcome(pos, plan, fills)
                        if v == "V0_NO_DCA":
                            self.assertEqual(X.r_budget(o, ()), ref.r)
                            self.assertEqual(plan.planned_sum, ref.risk)

    def test_synthetic_tick_poison(self):
        driver = load_driver()
        rng = np.random.default_rng(3)
        n = Counter()
        for side in ("BUY", "SELL"):
            d = 1 if side == "BUY" else -1
            for trial in range(15):
                prices = 100 + np.cumsum(rng.normal(-d * .01, .08, 4000))
                q = np.empty(len(prices), dtype=DTYPE)
                q["t"] = np.arange(len(prices)) * 30000
                q["bid"], q["ask"] = prices - .1, prices + .1
                piv = [E.Pivot(60 * k, 60 * k - 30, "L" if k % 2 else "H", 100 + rng.normal(0, 1), .1) for k in range(1, 900)]
                s = {"signal_id": f"syn{trial}", "side": side, "last_pivot": 100 - d * .5}
                dec = W.Decision("V0_BASE", "ENTER", 0, 0, 100.0, 100 - d * 2.0, .2)
                for v in X.VARIANTS[1:]:
                    clean = X.simulate_ticks(d, 0, dec.stop, q, piv, v, s["last_pivot"], W.BASE)
                    driver.poison_ticks(s, dec, W.BASE, q, piv, v, clean, n)
        self.assertGreater(n["ADD1"], 5)
        self.assertGreater(n["EXIT"], 20)


# ---------------------------------------------------------------- real data: V0 equality and POISON

class RealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        driver = load_driver()
        cls.bars, cls.times, cls.cand, cls.pivots = driver.load()
        cls.kt = [p.known for p in cls.pivots]

    def basket(self, s, v, stress=W.BASE, bars=None, times=None, j=None, trail=None):
        dec = W.decide_v0(s)
        d = W.direction(s)
        bars = self.bars if bars is None else bars
        times = self.times if times is None else times
        j = int(s["m1_entry_idx"]) if j is None else j
        pos = X.open_basket(d, dec.entry_epoch * 1000, dec.entry, dec.stop, stress)
        plan = X.plan_for(v, pos, s["last_pivot"])
        pos, fills = X.simulate_m1(pos, plan, bars, times, j, trail, stress=stress)
        return pos, plan, fills

    def trail(self, s):
        e = int(s["entry_epoch"])
        return E.local_pivots(self.pivots, self.kt, e, e + 5 * 86400)

    def test_real_m1_baskets_equal_v0(self):
        n = Counter()
        for s in self.cand:
            dec, d, j, trail = W.decide_v0(s), W.direction(s), int(s["m1_entry_idx"]), self.trail(s)
            for st in (W.BASE, W.ABS010):
                ref = W.simulate_m1(W.open_position(d, dec.entry_epoch * 1000, dec.entry, dec.stop, .5, st),
                                    self.bars, self.times, j, trail)
                for v in X.VARIANTS:
                    pos, plan, fills = self.basket(s, v, st, trail=trail)
                    self.assertEqual(pos.v0_snapshot(), ref.snapshot(), (s["signal_id"], v, st.name))
                    if v == "V0_NO_DCA" and ref.r is not None:
                        self.assertEqual(X.r_budget(X.outcome(pos, plan, fills), ()), ref.r)
                    n[(v, st.name)] += 1
        self.assertEqual(n[("D3_THIRDS", "base")], len(self.cand))

    @staticmethod
    def where(times, ms):
        i = bisect_right(times, ms // 1000) - 1
        return i, 0 if ms == times[i] * 1000 else 1

    def test_poison_future_m1_bars(self):
        """After each decision point (E1 fill, each add fill, +2R, close) every later bar value and
        every later-known pivot is replaced; all decisions up to that point must be unchanged."""
        started = time.perf_counter()
        seen = Counter()
        for n_sig, s in enumerate(self.cand):
            j, trail = int(s["m1_entry_idx"]), self.trail(s)
            for v in X.VARIANTS[1:]:
                pos, plan, fills = self.basket(s, v, trail=trail)
                if pos.status == "ACTIVE":
                    continue
                last = self.where(self.times, pos.exit_ms)[0]
                win = self.bars[j:last + 3]
                wt = [b[0] for b in win]
                p0, plan0, f0 = self.basket(s, v, bars=win, times=wt, j=0, trail=trail)
                self.assertEqual((p0.v0_snapshot(), plan0), (pos.v0_snapshot(), plan))
                events = [("E1", pos.entry_ms)] + [(f"ADD{i + 1}", f.fill_ms) for i, f in enumerate(fills)
                                                   if f.status in ("FILLED", "AMBIGUOUS")]
                events += [("TP2", pos.hit2_ms)] if pos.hit2_ms >= 0 else []
                events += [("EXIT", pos.exit_ms)]
                for k, (name, ms) in enumerate(events):
                    fac = (1.3, .7)[(k + n_sig) % 2]
                    i, ph = self.where(wt, ms)
                    bad = win[:i]
                    t, o, h, l, c, sp = win[i]
                    bad.append(win[i] if ph else (t, o, h * fac, l * fac, c * fac, sp))
                    bad += [(t2, o2 * fac, h2 * fac * 1.01, l2 * fac * .99, c2 * fac, sp2 * 3)
                            for t2, o2, h2, l2, c2, sp2 in win[i + 1:]]
                    piv = [p if p.known * 1000 <= ms else E.Pivot(p.known, p.formed, p.side, p.level * fac, p.buffer * 3)
                           for p in trail]
                    p2, plan2, f2 = self.basket(s, v, bars=bad, times=wt, j=0, trail=piv)
                    self.assertEqual(plan2, plan)
                    for a, b in zip(fills, f2):
                        if a.status in ("FILLED", "AMBIGUOUS") and a.fill_ms <= ms:
                            self.assertEqual((b.status, b.fill_ms, b.price), (a.status, a.fill_ms, a.price), (s["signal_id"], v, name))
                        elif b.status in ("FILLED", "AMBIGUOUS"):
                            self.assertGreater(b.fill_ms, ms, (s["signal_id"], v, name))
                    if 0 <= pos.hit2_ms <= ms:
                        self.assertEqual(p2.hit2_ms, pos.hit2_ms)
                    else:
                        self.assertTrue(p2.hit2_ms < 0 or p2.hit2_ms > ms)
                    if pos.exit_ms <= ms:
                        self.assertEqual((p2.exit_ms, p2.status, p2.r, p2.exit_price),
                                         (pos.exit_ms, pos.status, pos.r, pos.exit_price))
                    seen[name] += 1
        self.assertGreater(seen["ADD1"], 300)
        self.assertGreater(seen["ADD2"], 50)
        print("\nPOISON M1 events", dict(seen), "seconds", round(time.perf_counter() - started))


if __name__ == "__main__":
    unittest.main(verbosity=2)
