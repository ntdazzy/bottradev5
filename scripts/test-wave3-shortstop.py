"""Tests for lock 62 short-stop study: synthetic mechanics plus a real-data POISON test."""
import importlib.util
import math
import time
import unittest
from pathlib import Path
import numpy as np
import wave3_clean_engine as E
import wave3_clean_signals as S
import wave3_shortstop as W

ROOT = Path(__file__).resolve().parents[1]
DTYPE = np.dtype([("t", "<i8"), ("bid", "<f8"), ("ask", "<f8")])
T0 = 1700000100 - 1700000100 % 300  # M5-aligned epoch


def bars_from(rows, start, spread=0.0):
    """rows: (low, high, close); open = mid of the bar."""
    return [(start + 60 * k, (l + h) / 2, h, l, c, spread) for k, (l, h, c) in enumerate(rows)]


def mirror(bars, x=200.0):
    return [(t, 2 * x - o, 2 * x - l, 2 * x - h, 2 * x - c, sp) for t, o, h, l, c, sp in bars]


def signal(side, T, pivot_time, entry, spread, last_pivot, atr14, entry_epoch=None):
    d = 1 if side == "BUY" else -1
    return {"signal_id": f"{side}|test", "side": side, "year": S.ft(T)[:4], "known_time": S.ft(T),
            "entry_time": S.ft(entry_epoch or T), "entry_epoch": entry_epoch or T, "pivot_time": S.ft(pivot_time),
            "entry": entry, "spread": spread, "last_pivot": last_pivot, "atr14": atr14,
            "stop": last_pivot - d * 5.0, "risk_price": 5.0}


# V3 BUY scenario (spread 0): PL1 at k=4, PL2 at k=9; bars k=0..2 are before T (k=3 is at T).
V3_ROWS = [(100.5, 101.0, 100.8), (100.4, 101.0, 100.7), (100.3, 101.0, 100.6),
           (100.0, 101.0, 100.5),  # T
           (99.0, 100.2, 99.5),    # PL1
           (99.6, 100.4, 100.0), (99.8, 101.8, 100.9), (99.9, 100.8, 100.6),  # PL1 known at close of k=7
           (99.7, 100.5, 100.0), (99.5, 100.3, 99.8),  # PL2 at k=9
           (99.6, 100.4, 100.2), (99.8, 100.6, 100.4), (99.9, 100.8, 100.7),  # PL2 known at close of k=12
           (100.2, 101.6, 101.5),  # > BL1=101.0 but < BL2=101.8: no trigger
           (101.0, 102.2, 102.0),  # trigger
           (101.8, 102.6, 102.4), (102.0, 102.8, 102.5)]
V3_T = T0 + 180


class Pivots(unittest.TestCase):
    def setUp(self):
        lows = [9.5, 9.4, 9.3, 9.2, 9.0, 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 9.7]
        self.bars = bars_from([(x, x + 1, x + .5) for x in lows], T0)
        self.ctx = W.M1Context.build(self.bars)

    def test_known_time_is_close_of_third_right_bar(self):
        self.assertEqual(self.ctx.low_idx.tolist(), [4])
        self.assertEqual(self.ctx.known(4), self.bars[7][0] + 60)

    def test_v2_uses_m1_pivot_only_once_known(self):
        known = self.bars[7][0] + 60
        for T, expect in ((known - 60, "FALLBACK_V1"), (known, "ENTER")):
            entry = self.bars[(T - T0) // 60][1]
            s = signal("BUY", T, T0, entry, 0.0, 8.0, 1.0)
            d = W.decide_v2(s, self.ctx)
            self.assertEqual(d.decision, expect)
        self.assertAlmostEqual(d.stop, 9.0 - .1 * self.ctx.atr[7])
        self.assertEqual(d.stop_pivot_time, self.bars[4][0])
        self.assertEqual(d.stop_pivot_known, known)

    def test_m1_pivot_must_form_at_or_after_l2_m5_bar(self):
        T = self.bars[10][0]
        s = signal("BUY", T, self.bars[5][0], self.bars[10][1], 0.0, 8.0, 1.0)
        self.assertEqual(W.decide_v2(s, self.ctx).decision, "FALLBACK_V1")


class StopConstruction(unittest.TestCase):
    def check_side(self, bars, side, x=None):
        ctx = W.M1Context.build(bars)
        T = V3_T + 13 * 60  # after PL1 and PL2 are both known
        k = (T - T0) // 60
        entry = bars[k][1]
        lp = 98.0 if x is None else 2 * x - 98.0
        s = signal(side, T, V3_T, entry, 0.0, lp, 2.0)
        v1, v2 = W.decide_v1(s), W.decide_v2(s, ctx)
        d = 1 if side == "BUY" else -1
        self.assertAlmostEqual(v1.stop, lp - d * .2)
        self.assertEqual(v1.decision, "ENTER")
        level = 99.5 if x is None else 2 * x - 99.5   # newest M1 pivot (PL2/PH2)
        self.assertEqual(v2.decision, "ENTER")
        self.assertAlmostEqual(v2.stop, level - d * .1 * ctx.atr[12])
        self.assertEqual(v2.stop_pivot_time, bars[9][0])
        # Newest pivot leaves too little risk -> older pivot; then V1 fallback; then INVALID_RISK.
        tight = dict(s, entry=level - d * .1 * ctx.atr[12] + d * .01, spread=.2)
        older = W.decide_v2(tight, ctx)
        self.assertEqual(older.stop_pivot_time, bars[4][0])
        none = dict(s, entry=(99.0 if x is None else 2 * x - 99.0) - d * .1 * ctx.atr[7] + d * .01, spread=.2)
        self.assertEqual(W.decide_v2(none, ctx).decision, "FALLBACK_V1")
        bad = dict(none, entry=lp - d * .2 + d * .01)
        self.assertEqual(W.decide_v2(bad, ctx).decision, "INVALID_RISK")
        self.assertEqual(W.decide_v1(bad).decision, "INVALID_RISK")

    def test_buy(self):
        self.check_side(bars_from(V3_ROWS, T0), "BUY")

    def test_sell_mirror(self):
        self.check_side(mirror(bars_from(V3_ROWS, T0)), "SELL", 200.0)


class V3Confirm(unittest.TestCase):
    def decide(self, rows, side="BUY", last_pivot=96.0, spread=0.0, x=200.0):
        bars = bars_from(rows, T0, spread)
        if side == "SELL":
            bars = mirror(bars, x)
            last_pivot = 2 * x - last_pivot
        ctx = W.M1Context.build(bars)
        s = signal(side, V3_T, V3_T - 900, bars[3][1], spread, last_pivot, 10.0)
        return W.decide_v3(s, ctx), ctx, bars

    def test_trigger_uses_latest_pivot_and_recomputed_level(self):
        for side in ("BUY", "SELL"):
            d, ctx, bars = self.decide(V3_ROWS, side)
            self.assertEqual(d.decision, "ENTER")
            self.assertEqual(d.decision_ms, (bars[14][0] + 60) * 1000)
            self.assertEqual(d.entry_epoch, bars[15][0])
            self.assertAlmostEqual(d.entry, bars[15][1])
            self.assertEqual(d.stop_pivot_time, bars[9][0])
            sign = 1 if side == "BUY" else -1
            level = 99.5 if side == "BUY" else 300.5
            self.assertAlmostEqual(d.stop, level - sign * .1 * ctx.atr[12])

    def test_no_trigger_on_bar_that_confirms_pivot(self):
        rows = list(V3_ROWS)
        rows[7] = (99.9, 101.4, 101.3)  # PL1 confirmed by this bar and it closes > BL1=101.0
        d, _, bars = self.decide(rows)
        self.assertGreater(d.decision_ms, (bars[7][0] + 60) * 1000)
        rows[8] = (99.95, 101.5, 101.2)  # next bar closes above BL1 -> trigger on it
        d, _, bars = self.decide(rows)
        self.assertEqual((d.decision, d.decision_ms, d.stop_pivot_time), ("ENTER", (bars[8][0] + 60) * 1000, bars[4][0]))

    def test_structure_broken(self):
        rows = list(V3_ROWS)
        rows[5] = (94.9, 100.4, 100.0)  # low <= V1 stop 95.0
        for side in ("BUY", "SELL"):
            d, _, bars = self.decide(rows, side)
            self.assertEqual((d.decision, d.decision_ms), ("STRUCTURE_BROKEN", (bars[5][0] + 60) * 1000))

    def test_sell_break_uses_ask_high(self):
        rows = list(V3_ROWS)
        rows[5] = (95.15, 100.4, 100.0)  # mirrored high 304.85 < 305, but + spread 0.2 >= 305
        d, _, bars = self.decide(rows, "SELL", spread=.2)
        self.assertEqual((d.decision, d.decision_ms), ("STRUCTURE_BROKEN", (bars[5][0] + 60) * 1000))
        d, _, _ = self.decide(rows, "BUY", spread=.2)
        self.assertEqual(d.decision, "ENTER")

    def test_window_expired_and_boundary(self):
        flat = V3_ROWS[:13] + [(100.0, 100.8, 100.4)] * 60
        for side in ("BUY", "SELL"):
            d, _, _ = self.decide(flat, side)
            self.assertEqual((d.decision, d.decision_ms), ("WINDOW_EXPIRED", (V3_T + 3600) * 1000))
        last = 3 + 59  # bar opening at T+3540 closes exactly at T+3600
        edge = list(flat)
        edge[last] = (100.5, 102.0, 101.9)
        d, _, bars = self.decide(edge)
        self.assertEqual((d.decision, d.decision_ms), ("ENTER", (V3_T + 3600) * 1000))
        late = list(flat)
        late[last + 1] = (100.5, 102.0, 101.9)
        self.assertEqual(self.decide(late)[0].decision, "WINDOW_EXPIRED")


class Payouts(unittest.TestCase):
    def path(self, fraction, stress=W.BASE, side="BUY"):
        # +2R reached on bar 1, runner stopped at the initial stop on bar 2.
        rows = [(0, 100.1, 100.2, 99.9, 100.1, 0), (60, 100.1, 102.5, 100.0, 102.4, 0),
                (120, 102.4, 102.4, 98.5, 98.6, 0)]
        if side == "SELL":
            rows = mirror(rows)
        times = [r[0] for r in rows]
        d = 1 if side == "BUY" else -1
        entry = rows[0][1]
        pos = W.open_position(d, 0, entry, entry - d * 1.0, fraction, stress)
        return W.simulate_m1(pos, rows, times, 0, [])

    def test_fraction_half_whole_and_frozen_h70(self):
        for side in ("BUY", "SELL"):
            h50, whole, h70 = self.path(.5, side=side), self.path(1., side=side), self.path(.7, side=side)
            self.assertAlmostEqual(h50.r, .5 * 2 - .5)
            self.assertAlmostEqual(h70.r, .7 * 2 - .3)
            self.assertEqual((whole.status, whole.r, whole.exit_ms), ("TARGET_2R", 2.0, 60 * 1000 + 59999))
            self.assertEqual(h50.hit2_ms, whole.hit2_ms)
            frozen = E.Position(1, 0, 100, 99)
            mine = W.FractionPosition(1, 0, 100, 99, fraction=.7)
            for p in (frozen, mine):
                p.partial(5)
                p.close(9, 103.3, "RUNNER_EXIT")
            self.assertEqual(frozen.r, mine.r)

    def test_whole_closed_at_partial_ignores_deadline_close(self):
        p = W.FractionPosition(1, 0, 100, 99, fraction=1.0)
        p.quote(86400000, 102.0, after_deadline=True)
        self.assertEqual((p.status, p.r, p.exit_ms), ("TARGET_2R", 2.0, 86400000))

    def test_abs_slippage_price_units(self):
        for side in ("BUY", "SELL"):
            p = self.path(.5, W.ABS010, side)
            d = 1 if side == "BUY" else -1
            self.assertAlmostEqual(p.entry, 100.1 + d * .1 if side == "BUY" else 2 * 200 - 100.1 + d * .1)
            self.assertAlmostEqual(p.risk, 1.1)
            self.assertAlmostEqual(p.exit_slip_r, .1 / 1.1)
            self.assertAlmostEqual(p.r, .5 * (2 - .1 / 1.1) + .5 * (-1.0 - .1 / 1.1))
            whole = self.path(1., W.ABS010, side)
            self.assertAlmostEqual(whole.r, 2 - .1 / 1.1)

    def test_abs_stop_only(self):
        q = np.array([(0, 99.9, 100.0), (1000, 98.9, 99.0)], dtype=DTYPE)
        p, _ = W.simulate_ticks(1, 0, 99.0, q, [], .5, W.ABS010)
        self.assertEqual(p.status, "STOP")
        self.assertAlmostEqual(p.r, (98.9 - 100.1) / 1.1 - .1 / 1.1)

    def test_tick_engine_matches_frozen_at_h70(self):
        rng = np.random.default_rng(62)
        for side in ("BUY", "SELL"):
            d = 1 if side == "BUY" else -1
            for trial in range(10):
                prices = 100 + np.cumsum(rng.normal(0, .08, 3000))
                q = np.empty(len(prices), dtype=DTYPE)
                q["t"] = np.arange(len(prices)) * 40000
                q["bid"], q["ask"] = prices - .1, prices + .1
                piv = [E.Pivot(600, 300, "L", 100.5, .1), E.Pivot(1800, 1500, "H", 99.5, .1)]
                sig = dict(signal_id="x", side=side, stop=100 - d * 1.0, entry_epoch=0)
                for stress in (E.STRESSES[0], E.STRESSES[-1]):
                    a, _ = E.simulate_ticks(sig, q, piv, stress)
                    b, _ = W.simulate_ticks(d, 0, 100 - d * 1.0, q, piv, .7, W.Stress(**E.asdict(stress)))
                    snap = b.snapshot()
                    snap.pop("fraction")
                    self.assertEqual(a.snapshot(), snap)


class Money(unittest.TestCase):
    def test_lot_rounding(self):
        # balance 5000 x 5% = 250 USC budget
        for stop, raw, used, mode in ((300, 0, 0, "SKIP"), (200, 1, 1, "WHOLE_2R"), (125, 2, 2, "H50"),
                                      (80, 3, 2, "H50"), (50, 5, 4, "H50")):
            self.assertEqual(W.lot_units(5000, .05, stop), (raw, used, mode))

    def test_money_uses_whole_payout_for_one_unit(self):
        base = dict(side="BUY", year="2026", R_H50=1.5, R_whole2R=2.0)
        trades = [dict(base, entry_ms=0, exit_ms=50, exit_ms_whole2R=10, stop_distance=200.0),   # 1 unit
                  dict(base, entry_ms=100, exit_ms=150, exit_ms_whole2R=120, stop_distance=40.0),  # floor(5400*.05/40)=6
                  dict(base, entry_ms=200, exit_ms=250, exit_ms_whole2R=220, stop_distance=1e6, R_H50=-1, R_whole2R=-1)]
        m = W.money_sim(trades, .05)
        self.assertAlmostEqual(m["final_usc"], 5000 + 2.0 * 200 + 1.5 * 40 * 6)
        self.assertEqual((m["taken"], m["whole_0p01"], m["h50"], m["skipped"]), (2, 1, 1, 1))


class RealData(unittest.TestCase):
    """POISON: every M1 bar after the decision is replaced; decisions must not move."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("clean_driver", ROOT / "scripts/research-wave3-clean.py")
        D = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(D)
        cls.bars, cls.times, _, sig, cls.pivots, _ = D.load_source()
        cls.cand = [s for s in sig if s["family_B"] and S.m4(s)]
        cls.ctx = W.M1Context.build(cls.bars)

    @staticmethod
    def fields(d):
        return tuple(None if isinstance(x, float) and math.isnan(x) else x for x in
                     (d.variant, d.decision, d.decision_ms, d.entry_epoch, d.entry, d.stop, d.spread,
                      d.stop_source, d.stop_pivot_time, d.stop_pivot_known))

    def assert_same(self, a, b, tol=0.0):
        fa, fb = self.fields(a), self.fields(b)
        for x, y in zip(fa, fb):
            if isinstance(x, float) and isinstance(y, float):
                self.assertLessEqual(abs(x - y), tol, (fa, fb))
            else:
                self.assertEqual(x, y, (fa, fb))

    @staticmethod
    def poison(window, k, keep_open, factor):
        out = window[:k]
        for n, (t, o, h, l, c, sp) in enumerate(window[k:]):
            f = factor * (1 + .01 * ((n * 7) % 5 - 2))
            out.append((t, o, h * f, l * f, c * f, sp) if n == 0 and keep_open else (t, o * f, h * f, l * f, c * f, sp * 3))
        return out

    def test_poison_future_m1_bars(self):
        started = time.perf_counter()
        times, seen = self.times, {"BUY": 0, "SELL": 0}
        kinds = {v: {} for v in W.VARIANTS}
        intermediate = 0
        for s in self.cand:
            prod = W.decide_all(s, self.ctx)
            T = S.pt(s["known_time"])
            j = int(s["m1_entry_idx"])
            v3 = prod["V3_M1_CONFIRM"]
            tdec = v3.decision_ms // 1000
            f3 = int(np.searchsorted(times, tdec, side="left"))
            a, b = max(0, j - 3000), min(len(times), max(j, f3) + 1500)
            window = self.bars[a:b]
            clean = W.M1Context.build(window)
            for v, d in W.decide_all(s, clean).items():
                self.assert_same(d, prod[v], 1e-9)
            # V0/V1/V2: decision at T, fill quote = open of bar j; everything after it is poisoned.
            for factor in (1.3, .7):
                ctx = W.M1Context.build(self.poison(window, j - a, True, factor))
                self.assert_same(W.decide_v1(s), prod["V1_NEWEST_M5"], 1e-9)
                self.assert_same(W.decide_v2(s, ctx), W.decide_v2(s, clean))
                if v3.entry_epoch:  # trigger: keep the fill quote, poison the rest
                    ctx3 = W.M1Context.build(self.poison(window, f3 - a, True, factor))
                else:  # cancel: poison every bar from the cancel time
                    ctx3 = W.M1Context.build(self.poison(window, f3 - a, False, factor))
                self.assert_same(W.decide_v3(s, ctx3), W.decide_v3(s, clean))
            # Prefix: poison from a mid-window minute; no decision may appear at or before it.
            if tdec - T >= 120:
                tau = T + ((tdec - T) // 120) * 60
                k = int(np.searchsorted(times, tau, side="left"))
                for factor in (1.3, .7):
                    early = W.decide_v3(s, W.M1Context.build(self.poison(window, k - a, False, factor)))
                    self.assertGreater(early.decision_ms, tau * 1000, (s["signal_id"], tau))
                intermediate += 1
            seen[s["side"]] += 1
            for v, d in prod.items():
                kinds[v][d.decision] = kinds[v].get(d.decision, 0) + 1
        self.assertGreaterEqual(sum(seen.values()), 200)
        self.assertTrue(seen["BUY"] and seen["SELL"])
        print("\nPOISON candidates", seen, "decisions", kinds, "V3 prefix cuts", intermediate,
              "seconds", round(time.perf_counter() - started))

    def test_m1_engine_matches_frozen_at_h70(self):
        kt = [p.known for p in self.pivots]
        for s in self.cand:
            j = int(s["m1_entry_idx"])
            trail = E.local_pivots(self.pivots, kt, s["entry_epoch"], s["entry_epoch"] + 5 * 86400)
            for conservative in (False, True):
                a, _ = E.simulate_m1(s, self.bars, self.times, trail, conservative=conservative)
                pos = W.open_position(W.direction(s), self.times[j] * 1000, float(s["entry"]), float(s["stop"]), .7)
                b = W.simulate_m1(pos, self.bars, self.times, j, trail, conservative).snapshot()
                b.pop("fraction")
                self.assertEqual(a.snapshot(), b, s["signal_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
