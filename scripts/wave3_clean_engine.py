"""Frozen H70 mechanics shared by M1 approximation and real-quote research."""
from dataclasses import asdict, dataclass
from bisect import bisect_left, bisect_right
import numpy as np


@dataclass(frozen=True)
class Pivot:
    known: int  # seconds
    formed: int
    side: str
    level: float
    buffer: float


@dataclass(frozen=True)
class Stress:
    name: str = "base"
    delay_ms: int = 0
    entry_r: float = 0.0
    exit_r: float = 0.0
    spread_factor: float = 1.0


STRESSES = [Stress("base"), Stress("delay100", 100), Stress("delay250", 250),
            Stress("delay500", 500), Stress("entry002", entry_r=.02),
            Stress("entry005", entry_r=.05), Stress("exit002", exit_r=.02),
            Stress("exit005", exit_r=.05), Stress("spread125", spread_factor=1.25),
            Stress("spread150", spread_factor=1.5), Stress("combined", 500, .05, .05, 1.5)]


@dataclass
class Position:
    direction: int
    entry_ms: int
    entry: float
    initial_stop: float
    exit_slip_r: float = 0.0
    stop: float = 0.0
    hit2_ms: int = -1
    realized: float = 0.0
    remaining: float = 1.0
    status: str = "ACTIVE"
    exit_ms: int = 0
    r: float | None = None
    mfe: float = 0.0
    mae: float = 0.0
    pivot_cursor: int = 0
    rejected_pre_entry: int = 0
    trail_updates: int = 0

    def __post_init__(self):
        if self.stop == 0.0:
            self.stop = self.initial_stop
        if self.risk <= 0:
            raise ValueError("non-positive entry risk")

    @property
    def risk(self):
        return self.direction * (self.entry - self.initial_stop)

    @property
    def deadline(self):
        return self.entry_ms + 86400000

    @property
    def target(self):
        return self.entry + self.direction * 2 * self.risk

    def observe(self, lo, hi):
        a = self.direction * (lo - self.entry) / self.risk
        b = self.direction * (hi - self.entry) / self.risk
        self.mfe = max(self.mfe, a, b)
        self.mae = max(self.mae, -a, -b)

    def partial(self, time_ms):
        self.realized = .7 * (2 - self.exit_slip_r)
        self.remaining = .3
        self.hit2_ms = int(time_ms)

    def close(self, time_ms, price, status):
        self.r = self.realized + self.remaining * (
            self.direction * (price - self.entry) / self.risk - self.exit_slip_r)
        self.exit_ms = int(time_ms)
        self.status = status

    def trail(self, time_ms, pivots, require_formed=True):
        while self.pivot_cursor < len(pivots) and pivots[self.pivot_cursor].known * 1000 <= time_ms:
            p = pivots[self.pivot_cursor]
            self.pivot_cursor += 1
            if self.hit2_ms < 0 or p.known * 1000 <= self.hit2_ms:
                continue
            if p.side != ("L" if self.direction > 0 else "H"):
                continue
            if require_formed and p.formed * 1000 <= self.entry_ms:
                self.rejected_pre_entry += 1
                continue
            level = p.level - self.direction * p.buffer
            if self.direction * (level - self.stop) > 0:
                self.stop = level
                self.trail_updates += 1

    def quote(self, time_ms, price, gap=False, after_deadline=False):
        """Existing protective stop/partial precede timeout on this quote only."""
        self.observe(price, price)
        if self.direction * (price - self.stop) <= 0:
            crossed = self.direction * (price - self.stop) < -1e-10
            kind = "GAP_STOP" if crossed and gap else "RUNNER_EXIT" if self.hit2_ms >= 0 else "STOP"
            self.close(time_ms, price, kind)
            return
        if self.hit2_ms < 0 and self.direction * (price - self.target) >= 0:
            self.partial(time_ms)
        if after_deadline:
            self.close(time_ms, price, "TIMEOUT_GAP" if gap else "TIMEOUT")

    def snapshot(self):
        return asdict(self)


def local_pivots(pivots, known_times, start, end):
    return pivots[bisect_left(known_times, start):bisect_right(known_times, end)]


def missing_tick_minutes(times, quote_minutes, begin_seconds, end_ms):
    expected = np.asarray(times[bisect_left(times, begin_seconds):bisect_right(times, end_ms // 1000)],
                          dtype=np.int64) // 60
    return np.setdiff1d(expected, quote_minutes, assume_unique=True)


def simulate_m1(signal, bars, times, pivots, conservative=False, require_formed=True, trace=False):
    """M1 extremes are observed only at minute close. No future timeout extremes."""
    j = int(signal["m1_entry_idx"])
    d = 1 if signal["side"] == "BUY" else -1
    pos = Position(d, int(times[j]) * 1000, float(signal["entry"]), float(signal["stop"]))
    history = []
    for i in range(j, len(bars)):
        t, o, h, l, c, spread = bars[i]
        ms = int(t) * 1000
        price = o if d > 0 else o + spread
        at_deadline = ms >= pos.deadline
        if not at_deadline:
            pos.trail(ms, pivots, require_formed)
        gap = (i > j and t - times[i - 1] > 60) or (at_deadline and ms > pos.deadline)
        # Any opening price past a stop is an actual executable gap fill.
        gap = gap or d * (price - pos.stop) < -1e-10
        pos.quote(ms, price, gap=gap, after_deadline=at_deadline)
        if pos.status == "ACTIVE":
            lo, hi = (l, h) if d > 0 else (l + spread, h + spread)
            stop_hit = lo <= pos.stop if d > 0 else hi >= pos.stop
            tp_hit = pos.hit2_ms < 0 and (hi >= pos.target if d > 0 else lo <= pos.target)
            pos.observe(lo, hi)  # M1 excursion approximation, not exact tick ordering
            event_ms = ms + 59999
            if stop_hit and tp_hit and not conservative:
                pos.status = "AMBIGUOUS"
                pos.exit_ms = event_ms
            elif stop_hit:
                pos.close(event_ms, pos.stop, "RUNNER_EXIT" if pos.hit2_ms >= 0 else "STOP")
            elif tp_hit:
                pos.partial(event_ms)
        if trace:
            history.append((ms + 60000, pos.snapshot()))
        if pos.status != "ACTIVE":
            break
    return pos, history


def simulate_ticks(signal, quotes, pivots, stress=Stress(), until_ms=None, trace=False):
    """Vectorized first-hit search between causal pivot/timeout events, same Position."""
    t = quotes["t"]
    wanted = int(signal["entry_epoch"]) * 1000 + stress.delay_ms
    start = int(np.searchsorted(t, wanted, side="left"))
    if start >= len(t):
        return None, []
    mid = (quotes["bid"] + quotes["ask"]) / 2
    half = (quotes["ask"] - quotes["bid"]) * stress.spread_factor / 2
    d = 1 if signal["side"] == "BUY" else -1
    raw_entry = float(mid[start] + d * half[start])
    stop = float(signal["stop"])
    raw_risk = d * (raw_entry - stop)
    if raw_risk <= 0:
        return None, []
    entry = raw_entry + d * stress.entry_r * raw_risk
    pos = Position(d, int(t[start]), entry, stop, stress.exit_r)
    prices = mid - d * half
    end = len(t) if until_ms is None else int(np.searchsorted(t, until_ms, side="right"))
    history = []
    k = start
    while k < end:
        ms, price = int(t[k]), float(prices[k])
        expired = ms >= pos.deadline
        if not expired:
            pos.trail(ms, pivots)
        gap = (k > start and ms - int(t[k-1]) > 60000) or (expired and ms - pos.deadline > 60000)
        pos.quote(ms, price, gap=gap, after_deadline=expired)
        if trace:
            history.append((ms, pos.snapshot()))
        if pos.status != "ACTIVE":
            break
        # The next interval ends before a pivot can become known or the timeout quote.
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
    return pos, history


def result(signal, pos, times, mode, data_end_ms):
    deadline = pos.deadline if pos else int(signal["entry_epoch"]) * 1000 + 86400000
    status = pos.status if pos else "MISSING_TICK"
    if status == "ACTIVE":
        status = "OUTCOME_INCOMPLETE"
    release = pos.exit_ms if pos else 0
    if status in ("AMBIGUOUS", "OUTCOME_INCOMPLETE", "MISSING_TICK"):
        # Unknown path cannot make the next candidate available early.
        q = bisect_left(times, (deadline + 999) // 1000)
        release = int(times[q]) * 1000 + 59999 if q < len(times) else data_end_ms + 86400000
    return {"signal_id": signal["signal_id"], "side": signal["side"],
            "year": signal["year"], "month": signal["entry_time"][:7], "model": mode,
            "entry_ms": pos.entry_ms if pos else int(signal["entry_epoch"]) * 1000,
            "entry": pos.entry if pos else "", "status": status,
            "R": pos.r if pos and status not in ("AMBIGUOUS", "OUTCOME_INCOMPLETE", "MISSING_TICK") else "",
            "exit_ms": pos.exit_ms if pos else 0, "release_ms": release,
            "deadline_ms": deadline, "hit2": int(pos.hit2_ms >= 0) if pos else 0,
            "mfe": pos.mfe if pos else "", "mae": pos.mae if pos else "",
            "trail_updates": pos.trail_updates if pos else 0,
            "rejected_pre_entry": pos.rejected_pre_entry if pos else 0}


def select_baskets(rows, signals):
    selected, blocked, free = [], [], -1
    for r in sorted(rows, key=lambda x: (signals[x["signal_id"]]["entry_epoch"], x["signal_id"])):
        # Decisions cannot look ahead to their delayed future fill.
        if signals[r["signal_id"]]["entry_epoch"] * 1000 <= free:
            blocked.append(r["signal_id"])
            continue
        selected.append(r)
        free = r["release_ms"]
    return selected, blocked
