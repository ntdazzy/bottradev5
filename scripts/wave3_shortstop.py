"""Short structural stop study (lock 62): V0-V3 decisions, H50/whole payouts, cent money model.

Frozen modules are imported read-only. M5 inputs (L2/H2, ATR14 M5, V0 stop) come from
wave3_clean_signals.build_signals; M1 pivots and ATR14 M1 reuse the same frozen helpers.
"""
from dataclasses import dataclass
import heapq
import math
import numpy as np
import wave3_clean_engine as E
import wave3_clean_signals as S

VARIANTS = ("V0_BASE", "V1_NEWEST_M5", "V2_M1_STOP", "V3_M1_CONFIRM")
TRADE_DECISIONS = ("ENTER", "FALLBACK_V1")
BUFFER = .10
WINDOW_SEC = 3600
DAY_MS = 86400000


@dataclass(frozen=True)
class Stress:
    """Frozen stress fields plus an absolute adverse price slippage on entry and every exit."""
    name: str = "base"
    delay_ms: int = 0
    entry_r: float = 0.0
    exit_r: float = 0.0
    spread_factor: float = 1.0
    abs_slip: float = 0.0


BASE = Stress("base")
COMBINED = Stress(**E.asdict(next(s for s in E.STRESSES if s.name == "combined")))
ABS010 = Stress("abs_slip010", abs_slip=.10)


@dataclass
class FractionPosition(E.Position):
    """Frozen Position with a configurable +2R fraction; 1.0 closes the whole position at +2R."""
    fraction: float = .5

    def partial(self, time_ms):
        self.realized = self.fraction * (2 - self.exit_slip_r)
        self.remaining = round(1 - self.fraction, 12)
        self.hit2_ms = int(time_ms)
        if self.remaining == 0:
            self.r, self.exit_ms, self.status = self.realized, int(time_ms), "TARGET_2R"

    def close(self, time_ms, price, status):
        if self.status == "ACTIVE":  # a whole position already closed at +2R stays closed
            super().close(time_ms, price, status)


def open_position(direction, entry_ms, raw_entry, stop, fraction, stress=BASE):
    raw_risk = direction * (raw_entry - stop)
    if raw_risk <= 0:
        return None
    entry = raw_entry + direction * stress.entry_r * raw_risk + direction * stress.abs_slip
    risk = direction * (entry - stop)
    return FractionPosition(direction, int(entry_ms), entry, stop,
                            stress.exit_r + stress.abs_slip / risk, fraction=fraction)


def simulate_m1(pos, bars, times, j, pivots, conservative=False):
    """Same bar logic as wave3_clean_engine.simulate_m1, for an already opened position."""
    d = pos.direction
    for i in range(j, len(bars)):
        t, o, h, l, c, spread = bars[i]
        ms = int(t) * 1000
        price = o if d > 0 else o + spread
        at_deadline = ms >= pos.deadline
        if not at_deadline:
            pos.trail(ms, pivots)
        gap = (i > j and t - times[i - 1] > 60) or (at_deadline and ms > pos.deadline)
        gap = gap or d * (price - pos.stop) < -1e-10
        pos.quote(ms, price, gap=gap, after_deadline=at_deadline)
        if pos.status == "ACTIVE":
            lo, hi = (l, h) if d > 0 else (l + spread, h + spread)
            stop_hit = lo <= pos.stop if d > 0 else hi >= pos.stop
            tp_hit = pos.hit2_ms < 0 and (hi >= pos.target if d > 0 else lo <= pos.target)
            pos.observe(lo, hi)
            event_ms = ms + 59999
            if stop_hit and tp_hit and not conservative:
                pos.status = "AMBIGUOUS"
                pos.exit_ms = event_ms
            elif stop_hit:
                pos.close(event_ms, pos.stop, "RUNNER_EXIT" if pos.hit2_ms >= 0 else "STOP")
            elif tp_hit:
                pos.partial(event_ms)
        if pos.status != "ACTIVE":
            break
    return pos


def tick_prices(quotes, stress):
    mid = (quotes["bid"] + quotes["ask"]) / 2
    half = (quotes["ask"] - quotes["bid"]) * stress.spread_factor / 2
    return mid, half


def tick_open(direction, wanted_ms, stop, quotes, fraction, stress, mid=None, half=None):
    """First quote at/after wanted time (+delay). Returns (position, start index, reason)."""
    t = quotes["t"]
    start = int(np.searchsorted(t, wanted_ms + stress.delay_ms, side="left"))
    if start >= len(t):
        return None, start, "NO_QUOTE"
    if mid is None:
        mid, half = tick_prices(quotes, stress)
    pos = open_position(direction, int(t[start]), float(mid[start] + direction * half[start]),
                        stop, fraction, stress)
    return pos, start, "OK" if pos else "NONPOSITIVE_RISK"


def simulate_ticks(direction, wanted_ms, stop, quotes, pivots, fraction, stress=BASE):
    """Same first-hit search as wave3_clean_engine.simulate_ticks with FractionPosition."""
    mid, half = tick_prices(quotes, stress)
    pos, start, reason = tick_open(direction, wanted_ms, stop, quotes, fraction, stress, mid, half)
    if pos is None:
        return None, reason
    t = quotes["t"]
    d = direction
    prices = mid - d * half
    end = len(t)
    k = start
    while k < end:
        ms, price = int(t[k]), float(prices[k])
        expired = ms >= pos.deadline
        if not expired:
            pos.trail(ms, pivots)
        gap = (k > start and ms - int(t[k-1]) > 60000) or (expired and ms - pos.deadline > 60000)
        pos.quote(ms, price, gap=gap, after_deadline=expired)
        if pos.status != "ACTIVE":
            break
        boundary = pos.deadline
        if pos.pivot_cursor < len(pivots):
            boundary = min(boundary, pivots[pos.pivot_cursor].known * 1000)
        bound = min(end, int(np.searchsorted(t, boundary, side="left")))
        a = k + 1
        if a < bound:
            chunk = prices[a:bound]
            hit = d * (chunk - pos.stop) <= 0
            if pos.hit2_ms < 0:
                hit |= d * (chunk - pos.target) >= 0
            found = np.flatnonzero(hit)
            nxt = a + int(found[0]) if len(found) else bound
            upto = min(nxt + 1, bound)
            if upto > a:
                pos.observe(float(np.min(prices[a:upto])), float(np.max(prices[a:upto])))
            k = nxt
        else:
            k = a
    return pos, "OK"


# ---------------------------------------------------------------- M1 structure

@dataclass(frozen=True)
class M1Context:
    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    spr: np.ndarray
    atr: np.ndarray
    low_idx: np.ndarray   # M1 pivot lows, n=3, ascending bar index
    high_idx: np.ndarray
    low_t: np.ndarray     # formation (open) times of those pivots
    high_t: np.ndarray

    @classmethod
    def build(cls, bars):
        a = np.asarray(bars, dtype=float)
        t = a[:, 0].astype(np.int64)
        atr = np.asarray(S.indicators(bars)[3], dtype=float)
        ph, pl = S.pivot_flags(bars, 3)
        lows, highs = np.flatnonzero(pl), np.flatnonzero(ph)
        return cls(t, a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5], atr, lows, highs, t[lows], t[highs])

    def pivots(self, buy):
        return (self.low_idx, self.low_t) if buy else (self.high_idx, self.high_t)

    def level(self, i, buy):
        return float(self.l[i] if buy else self.h[i])

    def known(self, i):
        """Close of the 3rd right M1 bar."""
        return int(self.t[i + 3]) + 60

    def pivot_stop(self, i, buy):
        buf = BUFFER * float(self.atr[i + 3])
        return self.level(i, buy) - buf if buy else self.level(i, buy) + buf


@dataclass(frozen=True)
class Decision:
    variant: str
    decision: str            # ENTER, FALLBACK_V1, INVALID_RISK, STRUCTURE_BROKEN, WINDOW_EXPIRED, NO_FILL
    decision_ms: int
    entry_epoch: int = 0     # open time of the first M1 bar at/after the decision (seconds)
    entry: float = math.nan  # M1 decision price: open (+spread for BUY)
    stop: float = math.nan
    spread: float = math.nan
    stop_source: str = ""
    stop_pivot_time: int = 0
    stop_pivot_known: int = 0

    @property
    def trade(self):
        return self.decision in TRADE_DECISIONS


def direction(s):
    return 1 if s["side"] == "BUY" else -1


def valid_risk(entry, stop, spread, d):
    return d * (entry - stop) > max(1e-9, spread * 0.25)


def v1_stop(s):
    ref, atr = float(s["last_pivot"]), float(s["atr14"])
    return ref - 0.10 * atr if s["side"] == "BUY" else ref + 0.10 * atr


def decide_v0(s):
    return Decision("V0_BASE", "ENTER", S.pt(s["known_time"]) * 1000, int(s["entry_epoch"]),
                    float(s["entry"]), float(s["stop"]), float(s["spread"]), "M5_PREVIOUS_SAME")


def decide_v1(s):
    stop, entry, spread = v1_stop(s), float(s["entry"]), float(s["spread"])
    kind = "ENTER" if valid_risk(entry, stop, spread, direction(s)) else "INVALID_RISK"
    return Decision("V1_NEWEST_M5", kind, S.pt(s["known_time"]) * 1000, int(s["entry_epoch"]),
                    entry, stop, spread, "M5_NEWEST_SAME", S.pt(s["pivot_time"]), S.pt(s["known_time"]))


def decide_v2(s, ctx):
    buy, d = s["side"] == "BUY", direction(s)
    T = S.pt(s["known_time"])
    entry, spread = float(s["entry"]), float(s["spread"])
    piv, formed = ctx.pivots(buy)
    first = int(np.searchsorted(formed, S.pt(s["pivot_time"]), side="left"))
    last = int(np.searchsorted(formed, T, side="left"))  # known <= T implies formed < T
    for i in reversed(piv[first:last].tolist()):
        if ctx.known(i) > T:
            continue
        stop = ctx.pivot_stop(i, buy)
        if valid_risk(entry, stop, spread, d):
            return Decision("V2_M1_STOP", "ENTER", T * 1000, int(s["entry_epoch"]), entry, stop, spread,
                            "M1_PIVOT", int(ctx.t[i]), ctx.known(i))
    stop = v1_stop(s)
    kind = "FALLBACK_V1" if valid_risk(entry, stop, spread, d) else "INVALID_RISK"
    return Decision("V2_M1_STOP", kind, T * 1000, int(s["entry_epoch"]), entry, stop, spread,
                    "M5_NEWEST_SAME", S.pt(s["pivot_time"]), T)


def decide_v3(s, ctx):
    buy, d = s["side"] == "BUY", direction(s)
    T = S.pt(s["known_time"])
    s1 = v1_stop(s)
    n = len(ctx.t)
    first = int(np.searchsorted(ctx.t, T, side="left"))
    piv, formed = ctx.pivots(buy)
    ptr = int(np.searchsorted(formed, T, side="left"))  # formed at/after T
    pl = None
    b = first
    while b < n and int(ctx.t[b]) + 60 <= T + WINDOW_SEC:
        close = int(ctx.t[b]) + 60
        broken = ctx.l[b] <= s1 if buy else ctx.h[b] + ctx.spr[b] >= s1
        if broken:
            return Decision("V3_M1_CONFIRM", "STRUCTURE_BROKEN", close * 1000)
        while ptr < len(piv) and ctx.known(int(piv[ptr])) < close:
            i = int(piv[ptr])
            ptr += 1
            if (ctx.level(i, buy) > s1) if buy else (ctx.level(i, buy) < s1):
                pl = i
        if pl is not None:
            if buy:
                fired = ctx.c[b] > float(np.max(ctx.h[first:pl + 1]))
            else:
                fired = ctx.c[b] < float(np.min(ctx.l[first:pl + 1]))
            if fired:
                j = int(np.searchsorted(ctx.t, close, side="left"))
                if j >= n:
                    return Decision("V3_M1_CONFIRM", "NO_FILL", close * 1000)
                spread = float(ctx.spr[j])
                entry = float(ctx.o[j]) + spread if buy else float(ctx.o[j])
                stop = ctx.pivot_stop(pl, buy)
                kind = "ENTER" if valid_risk(entry, stop, spread, d) else "INVALID_RISK"
                return Decision("V3_M1_CONFIRM", kind, close * 1000, int(ctx.t[j]), entry, stop, spread,
                                "M1_PIVOT", int(ctx.t[pl]), ctx.known(pl))
        b += 1
    return Decision("V3_M1_CONFIRM", "WINDOW_EXPIRED", (T + WINDOW_SEC) * 1000)


def decide_all(s, ctx):
    return {"V0_BASE": decide_v0(s), "V1_NEWEST_M5": decide_v1(s),
            "V2_M1_STOP": decide_v2(s, ctx), "V3_M1_CONFIRM": decide_v3(s, ctx)}


# ---------------------------------------------------------------- cent money model

def lot_units(balance, risk_fraction, stop_distance):
    """Units of 0.01 lot: (raw, used, mode). 1 unit = 1 USC per 1.00 price move."""
    raw = math.floor(balance * risk_fraction / stop_distance + 1e-9) if balance > 0 else 0
    if raw >= 2:
        return raw, raw - raw % 2, "H50"
    if raw == 1:
        return 1, 1, "WHOLE_2R"
    return 0, 0, "SKIP"


def money_sim(trades, risk_fraction, start=5000.0):
    """trades: selected rows in entry order with entry_ms, R_H50, R_whole2R, exit_ms, exit_ms_whole2R,
    stop_distance, side, year. Unresolved rows (empty R) occupy nothing extra and earn nothing."""
    balance = peak = low = start
    max_dd = max_dd_pct = 0.0
    pending = []  # (exit_ms, seq, pnl, side, year)
    counts = {"considered": len(trades), "taken": 0, "h50": 0, "whole_0p01": 0, "skipped": 0,
              "unresolved": 0, "wins": 0, "losses": 0}
    sides = {x: {"taken": 0, "h50": 0, "whole_0p01": 0, "skipped": 0, "unresolved": 0, "pnl_usc": 0.0}
             for x in ("BUY", "SELL")}
    years, units_used = {}, []

    def settle(until_ms):
        nonlocal balance, peak, low, max_dd, max_dd_pct
        while pending and pending[0][0] <= until_ms:
            _, _, pnl, side, year = heapq.heappop(pending)
            balance += pnl
            sides[side]["pnl_usc"] += pnl
            years.setdefault(year, {"taken": 0, "pnl_usc": 0.0})["pnl_usc"] += pnl
            peak, low = max(peak, balance), min(low, balance)
            max_dd = max(max_dd, peak - balance)
            max_dd_pct = max(max_dd_pct, (peak - balance) / peak if peak > 0 else 0.0)

    for seq, r in enumerate(trades):
        settle(int(r["entry_ms"]))
        if r["R_H50"] == "":
            counts["unresolved"] += 1
            sides[r["side"]]["unresolved"] += 1
            continue
        _, units, mode = lot_units(balance, risk_fraction, float(r["stop_distance"]))
        if mode == "SKIP":
            counts["skipped"] += 1
            sides[r["side"]]["skipped"] += 1
            continue
        whole = mode == "WHOLE_2R"
        R = float(r["R_whole2R"] if whole else r["R_H50"])
        pnl = R * float(r["stop_distance"]) * units
        exit_ms = int(r["exit_ms_whole2R"] if whole else r["exit_ms"])
        heapq.heappush(pending, (exit_ms, seq, pnl, r["side"], r["year"]))
        counts["taken"] += 1
        counts["whole_0p01" if whole else "h50"] += 1
        if pnl > 0:
            counts["wins"] += 1
        elif pnl < 0:
            counts["losses"] += 1
        sides[r["side"]]["taken"] += 1
        sides[r["side"]]["whole_0p01" if whole else "h50"] += 1
        years.setdefault(r["year"], {"taken": 0, "pnl_usc": 0.0})["taken"] += 1
        units_used.append(units)
    settle(2 ** 62)
    return {"risk_of_balance": risk_fraction, "start_usc": start, "final_usc": balance,
            "return_pct": (balance / start - 1) * 100, "peak_usc": peak, "min_usc": low,
            "max_dd_usc": max_dd, "max_dd_pct": max_dd_pct * 100, **counts,
            "units_min": min(units_used) if units_used else None,
            "units_median": float(np.median(units_used)) if units_used else None,
            "units_max": max(units_used) if units_used else None,
            "sides": sides, "years": dict(sorted(years.items()))}
