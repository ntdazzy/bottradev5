"""Tests for lock 63: filter predicates, trading-day frequency, month-end money path, F4 == round-62 V0 set."""
import calendar
import importlib.util
import itertools
import unittest
from pathlib import Path
import wave3_clean_signals as S
import wave3_shortstop as W

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("filter_loosen", ROOT / "scripts/research-wave3-filter-loosen.py")
F = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(F)


def ep(day, hh=0, mm=0):
    return calendar.timegm((int(day[:4]), int(day[5:7]), int(day[8:10]), hh, mm, 0))


def sig(rsi=70.0, ema=1, pos=.9, width=5.0, fam=1, side="BUY"):
    return {"signal_id": f"{side}|{rsi}|{ema}|{pos}|{width}|{fam}", "side": side, "family_B": fam,
            "rsi_dir": rsi, "ema_aligned": ema, "bb_pos_dir": pos, "bb_width_atr": width}


class Predicates(unittest.TestCase):
    PASS = {"rsi": 65.0, "ema": 1, "pos": .80, "width": 4.50}     # exact thresholds pass (>=)
    FAIL = {"rsi": 64.999, "ema": 0, "pos": .7999, "width": 4.4999}

    def test_each_variant_requires_exactly_its_gates(self):
        names = ("rsi", "ema", "pos", "width")
        gate = {"rsi": "rsi", "ema": "ema", "pos": "bb_pos", "width": "bb_width"}
        for combo in itertools.product((True, False), repeat=4):
            kw = {n: (self.PASS if ok else self.FAIL)[n] for n, ok in zip(names, combo)}
            s = sig(**kw)
            ok = {gate[n]: c for n, c in zip(names, combo)}
            self.assertEqual(F.gates(s), ok)
            for v in F.VARIANTS:
                self.assertEqual(F.passes(s, v), all(ok[g] for g in F.REQUIRED[v]), (v, kw))
            self.assertEqual(F.passes(s, "F4_M4"), S.m4(s), kw)   # F4 is the frozen M4 gate
            self.assertTrue(F.passes(s, "F0_NONE"))

    def test_requirements_are_the_lock_definitions(self):
        self.assertEqual(F.REQUIRED, {"F4_M4": ("rsi", "ema", "bb_pos", "bb_width"),
                                      "F3_NO_WIDTH": ("rsi", "ema", "bb_pos"), "F2_RSI_EMA": ("rsi", "ema"),
                                      "F1_RSI": ("rsi",), "F0_NONE": ()})
        self.assertEqual((F.RSI_MIN, F.BB_POS_MIN, F.BB_WIDTH_MIN), (65.0, .80, 4.50))

    def test_family_b_required_and_strings_parse(self):
        rows = [sig(), sig(fam=0), sig(rsi=60.0), sig(width=3.0), sig(pos=.5), sig(ema=0)]
        got = {v: len(F.candidates(rows, v)) for v in F.VARIANTS}
        self.assertEqual(got, {"F4_M4": 1, "F3_NO_WIDTH": 2, "F2_RSI_EMA": 3, "F1_RSI": 4, "F0_NONE": 5})
        csv_like = {k: str(x) for k, x in sig().items()}  # values read back from CSV are strings
        self.assertTrue(all(F.passes(csv_like, v) for v in F.VARIANTS))
        self.assertFalse(F.passes(sig(rsi=float("nan")), "F1_RSI"))


class Frequency(unittest.TestCase):
    def setUp(self):
        # 2026-01-01 Thu: no bars (holiday). 01-03 Sat: none. 01-04 Sun: evening bars. 01-10/11: weekend.
        bar_days = ["2026-01-02", "2026-01-04", "2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08",
                    "2026-01-09", "2026-01-12"]
        self.times = sorted(ep(d, h) for d in bar_days for h in ((23,) if d == "2026-01-04" else (0, 12, 23)))
        self.days = F.trading_days(self.times)

    def test_trading_days_are_mon_fri_with_data(self):
        self.assertEqual(self.days, ["2026-01-02", "2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08",
                                     "2026-01-09", "2026-01-12"])

    def test_counts_and_longest_gap(self):
        rows = [{"entry_epoch": ep(d, h)} for d, h in (("2026-01-02", 1), ("2026-01-04", 23),
                                                       ("2026-01-07", 1), ("2026-01-07", 15))]
        f = F.frequency(rows, self.days, "2026-01-01", "2026-01-12")
        self.assertEqual((f["trading_days"], f["trades"], f["trades_on_sat_sun_or_no_data_day"]), (7, 4, 1))
        self.assertEqual((f["days_with_trade"], f["max_trades_one_day"]), (2, 2))
        self.assertAlmostEqual(f["trades_per_trading_day"], 4 / 7)
        self.assertAlmostEqual(f["pct_days_with_trade"], 200 / 7)
        # gaps: 01-05..01-06 (2 days) and 01-08, 01-09, 01-12 (3 trading days across the weekend)
        self.assertEqual((f["longest_no_trade_run_days"], f["longest_run_from"], f["longest_run_to"]),
                         (3, "2026-01-08", "2026-01-12"))

    def test_period_bounds_and_empty(self):
        rows = [{"entry_epoch": ep("2026-01-02", 1)}, {"entry_epoch": ep("2026-01-12", 1)}]
        f = F.frequency(rows, self.days, "2026-01-05", "2026-01-09")
        self.assertEqual((f["trading_days"], f["trades"], f["days_with_trade"]), (5, 0, 0))
        self.assertEqual((f["longest_no_trade_run_days"], f["longest_run_from"], f["longest_run_to"]),
                         (5, "2026-01-05", "2026-01-09"))
        f = F.frequency(rows, self.days, "2026-01-02", "2026-01-12")
        self.assertEqual((f["trades"], f["days_with_trade"], f["longest_no_trade_run_days"]), (2, 2, 5))


class MoneyPath(unittest.TestCase):
    def test_month_end_balances_match_money_sim(self):
        base = dict(side="BUY", year="2026")
        trades = [dict(base, entry_ms=ep("2026-01-10") * 1000, exit_ms=ep("2026-01-20") * 1000,
                       exit_ms_whole2R=ep("2026-01-15") * 1000, R_H50=1.0, R_whole2R=2.0, stop_distance=50.0),
                  dict(base, entry_ms=ep("2026-02-05") * 1000, exit_ms=ep("2026-03-02") * 1000,
                       exit_ms_whole2R=ep("2026-03-02") * 1000, R_H50=-1.0, R_whole2R=-1.0, stop_distance=52.0),
                  dict(base, entry_ms=ep("2026-03-10") * 1000, exit_ms=0, exit_ms_whole2R=0, R_H50="",
                       R_whole2R="", stop_distance="")]
        m = F.money_path(trades, .05, F.month_keys("2026-01-01", "2026-03-31"))
        ref = W.money_sim(trades, .05)
        self.assertEqual(m["final_usc"], ref["final_usc"])
        # Jan: floor(5000*.05/50)=5 -> 4 units, +200. Feb: no exit. Mar: floor(5200*.05/52)=5 -> 4, -208.
        self.assertEqual({k: x["end_usc"] for k, x in m["months"].items()},
                         {"2026-01": 5200.0, "2026-02": 5200.0, "2026-03": 4992.0})
        self.assertEqual((m["losing_months"], m["months_total"], m["unresolved"]), (1, 3, 1))
        self.assertEqual((m["final_usd"], m["min_usd"]), (49.92, 49.92))

    def test_month_keys_cross_year(self):
        self.assertEqual(F.month_keys("2025-11-01", "2026-02-28"), ["2025-11", "2025-12", "2026-01", "2026-02"])
        self.assertEqual(F.month_end_ms("2025-12"), ep("2026-01-01") * 1000)


class RealData(unittest.TestCase):
    """F4 must select exactly the round-62 V0 candidates; F0 must be the raw Family B count."""

    @classmethod
    def setUpClass(cls):
        F.verify()
        cls.bars, cls.times, cls.sig, cls.fam, cls.flags, _, _ = F.load_family_b()

    def test_f4_equals_round62_v0_candidates(self):
        f4 = {s["signal_id"] for s in F.candidates(self.sig, "F4_M4")}
        frozen = {s["signal_id"] for s in self.sig if s["family_B"] and S.m4(s)}
        m1_62 = {r["signal_id"] for r in F.D.read(F.REF62 / "m1_decisions.csv") if r["variant"] == "V0_BASE"}
        tick_62 = {r["signal_id"] for r in F.D.read(F.REF62 / "tick_decisions.csv") if r["variant"] == "V0_BASE"}
        self.assertEqual(len(f4), 1065)
        self.assertEqual(f4, frozen)
        self.assertEqual(f4, m1_62)
        self.assertEqual({s["signal_id"] for s in F.candidates(self.sig, "F4_M4") if s["year"] == "2026"}, tick_62)

    def test_f0_count_and_nesting(self):
        self.assertEqual(len(F.candidates(self.sig, "F0_NONE")), F.RAW_F0_REFERENCE)
        sets = [{s["signal_id"] for s in F.candidates(self.sig, v)} for v in F.VARIANTS]
        for a, b in zip(sets, sets[1:]):
            self.assertTrue(a <= b)

    def test_real_trading_days(self):
        days = F.trading_days(self.times)
        self.assertTrue(all(F.datetime.strptime(d, "%Y-%m-%d").weekday() < 5 for d in days))
        self.assertGreater(len([d for d in days if d.startswith("2025")]), 250)


if __name__ == "__main__":
    unittest.main(verbosity=2)
