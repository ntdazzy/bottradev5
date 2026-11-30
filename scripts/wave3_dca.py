"""DCA study (lock 64): equal-lot add layers on top of the unchanged S1 V0 path.

The basket path (stop at SL, +2R measured from E1, H50 runner trailing, 24 h timeout) is the
V0 path of wave3_shortstop, replayed here with a subclass that also records the close price.
Add layers are resting levels between E1 and SL; they never move SL, +2R, the trailing or the
timeout, so every basket exits exactly when the V0 basket exits. Frozen modules are imported
read-only (wave3_clean_engine, wave3_clean_signals, wave3_shortstop).
"""
from dataclasses import dataclass, field
import heapq
import math
import numpy as np
import wave3_clean_engine as E
import wave3_clean_signals as S
import wave3_shortstop as W

VARIANTS = ("V0_NO_DCA", "D1_NEW_LOW", "D2_HALF", "D3_THIRDS")
MIN_ADD_R = .10
STRESSES = {"base": W.BASE, "combined": W.COMBINED, "abs_slip010": W.ABS010}


# ---------------------------------------------------------------- plan (decided at the E1 fill)

@dataclass(frozen=True)
class Add:
    level: float
    distance: float  # planned distance to SL in price units (> 0)


@dataclass(frozen=True)
class Plan:
    variant: str
    direction: int
    entry: float     # E1: executable fill incl. stress
    stop: float      # SL, shared by every layer
    risk: float      # R1 = |E1 - SL|
    adds: tuple      # Add, nearest to E1 first
    dropped: tuple   # raw levels dropped (< 0.10 R1 from E1, or not strictly between E1 and SL)

    @property
    def planned_sum(self):
        return self.risk + sum(a.distance for a in self.adds)


def raw_levels(variant, direction, entry, risk, newest_pivot):
    d = direction
    if variant == "V0_NO_DCA":
        return ()
    if variant == "D1_NEW_LOW":
        return (float(newest_pivot),)
    if variant == "D2_HALF":
        return (entry - d * .5 * risk,)
    if variant == "D3_THIRDS":
        return (entry - d * risk / 3, entry - d * 2 * risk / 3)
    raise ValueError(variant)


def make_plan(variant, direction, entry, stop, newest_pivot):
    """Add levels from E1 (fill), SL and the signal's newest same-side M5 pivot (no buffer)."""
    d = direction
    risk = d * (entry - stop)
    if risk <= 0:
        raise ValueError("non-positive R1")
    keep, drop = [], []
    for level in raw_levels(variant, d, entry, risk, newest_pivot):
        if d * (entry - level) >= MIN_ADD_R * risk and d * (level - stop) > 0:
            keep.append(Add(float(level), d * (level - stop)))
        else:
            drop.append(float(level))
    keep.sort(key=lambda a: d * (entry - a.level))
    return Plan(variant, d, float(entry), float(stop), float(risk), tuple(keep), tuple(drop))


def plan_for(variant, pos, newest_pivot):
    """Plan from an opened basket; R1 is exactly the basket's risk (the V0 stop distance)."""
    p = make_plan(variant, pos.direction, pos.entry, pos.initial_stop, newest_pivot)
    return Plan(p.variant, p.direction, p.entry, p.stop, pos.risk, p.adds, p.dropped)


# ---------------------------------------------------------------- basket = V0 H50 path

@dataclass
class Basket(W.FractionPosition):
    """V0 H50 position (fraction .5) that also records the price of its final close."""
    exit_price: float = math.nan

    def close(self, time_ms, price, status):
        if self.status == "ACTIVE":
            super().close(time_ms, price, status)
            self.exit_price = float(price)

    def v0_snapshot(self):
        s = self.snapshot()
        s.pop("exit_price")
        return s


def open_basket(direction, entry_ms, raw_entry, stop, stress=W.BASE):
    """Same arithmetic as wave3_shortstop.open_position (fraction .5)."""
    raw_risk = direction * (raw_entry - stop)
    if raw_risk <= 0:
        return None
    entry = raw_entry + direction * stress.entry_r * raw_risk + direction * stress.abs_slip
    risk = direction * (entry - stop)
    return Basket(direction, int(entry_ms), entry, stop, stress.exit_r + stress.abs_slip / risk, fraction=.5)


@dataclass
class AddFill:
    level: float
    status: str = "PENDING"   # FILLED, AMBIGUOUS (M1: same bar as +2R), NOT_REACHED, LATE (tick delay)
    touch_ms: int = -1
    fill_ms: int = -1
    price: float = math.nan   # executable fill incl. stress (also the candidate price when AMBIGUOUS)
    gap: bool = False         # filled at a quote beyond the level
    index: int = -1           # tick index of the fill quote (ticks) / M1 bar index


def add_slip(pos, stress):
    """Adverse slippage in price on every add fill: entry_r x R1 plus the absolute slip."""
    return stress.entry_r * pos.risk + stress.abs_slip


# ---------------------------------------------------------------- M1 simulator

def simulate_m1(pos, plan, bars, times, j, pivots, conservative=False, stress=W.BASE):
    """wave3_shortstop.simulate_m1 bar loop, unchanged for the basket, plus resting adds.

    Adds (BUY; SELL mirrored on Bid highs): only after the E1 quote (bar j open) and while +2R
    is not hit. Bar open Ask <= level -> fill at that open (gap fill). Otherwise Ask low (low +
    spread) <= level inside the bar -> fill at the level, except: same bar as +2R -> AMBIGUOUS
    (order unknown); same bar as the stop -> filled only if Ask reaches the level no later than
    Bid reaches SL (level - SL >= bar spread), else the stop came first and the add never fills.
    """
    d = pos.direction
    fills = [AddFill(a.level) for a in plan.adds]
    slip = add_slip(pos, stress)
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
        if i > j and pos.status == "ACTIVE" and pos.hit2_ms < 0:
            px = o + spread if d > 0 else o  # executable add price at the open
            for f in fills:
                if f.status == "PENDING" and d * (px - f.level) <= 0:
                    f.status, f.touch_ms, f.fill_ms, f.index = "FILLED", ms, ms, i
                    f.gap = d * (px - f.level) < 0
                    f.price = px + d * slip
        if pos.status == "ACTIVE":
            lo, hi = (l, h) if d > 0 else (l + spread, h + spread)
            stop_hit = lo <= pos.stop if d > 0 else hi >= pos.stop
            tp_hit = pos.hit2_ms < 0 and (hi >= pos.target if d > 0 else lo <= pos.target)
            event_ms = ms + 59999
            if pos.hit2_ms < 0:
                ext = l + spread if d > 0 else h  # executable extreme toward SL (Ask low / Bid high)
                for f in fills:
                    if f.status != "PENDING" or d * (ext - f.level) > 0:
                        continue
                    if stop_hit and tp_hit and not conservative:
                        kind = "AMBIGUOUS"          # basket itself is AMBIGUOUS (unresolved)
                    elif stop_hit:
                        kind = "FILLED" if d * (f.level - pos.stop) >= spread else None
                    elif tp_hit:
                        kind = "AMBIGUOUS"          # add vs +2R order unknown inside one M1 bar
                    else:
                        kind = "FILLED"
                    if kind:
                        f.status, f.touch_ms, f.fill_ms, f.index = kind, event_ms, event_ms, i
                        f.price = f.level + d * slip
            pos.observe(lo, hi)
            if stop_hit and tp_hit and not conservative:
                pos.status = "AMBIGUOUS"
                pos.exit_ms = event_ms
            elif stop_hit:
                pos.close(event_ms, pos.stop, "RUNNER_EXIT" if pos.hit2_ms >= 0 else "STOP")
            elif tp_hit:
                pos.partial(event_ms)
        if pos.status != "ACTIVE":
            break
    for f in fills:
        if f.status == "PENDING":
            f.status = "NOT_REACHED"
    return pos, fills


# ---------------------------------------------------------------- tick simulator

@dataclass
class TickPath:
    start: int      # E1 fill quote index
    k2: int         # quote index of the +2R partial (-1 none)
    kx: int         # quote index of the final close (-1 unresolved)


def tick_basket(direction, wanted_ms, stop, quotes, pivots, stress=W.BASE):
    """wave3_shortstop.simulate_ticks (fraction .5) with a Basket; also returns quote indices."""
    mid, half = W.tick_prices(quotes, stress)
    t = quotes["t"]
    start = int(np.searchsorted(t, wanted_ms + stress.delay_ms, side="left"))
    if start >= len(t):
        return None, None, "NO_QUOTE", mid, half
    pos = open_basket(direction, int(t[start]), float(mid[start] + direction * half[start]), stop, stress)
    if pos is None:
        return None, None, "NONPOSITIVE_RISK", mid, half
    d = direction
    prices = mid - d * half
    end = len(t)
    k = start
    k2 = kx = -1
    while k < end:
        ms, price = int(t[k]), float(prices[k])
        expired = ms >= pos.deadline
        if not expired:
            pos.trail(ms, pivots)
        gap = (k > start and ms - int(t[k-1]) > 60000) or (expired and ms - pos.deadline > 60000)
        before = pos.hit2_ms
        pos.quote(ms, price, gap=gap, after_deadline=expired)
        if before < 0 <= pos.hit2_ms:
            k2 = k
        if pos.status != "ACTIVE":
            kx = k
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
    return pos, TickPath(start, k2, kx), "OK", mid, half


def tick_adds(pos, plan, path, t, entry_px, stress=W.BASE):
    """First executable quote (Ask BUY / Bid SELL) at/beyond each level strictly after the E1
    quote and strictly before the +2R quote and the close quote. With a delay the fill is the
    first quote at/after touch + delay; it must still be strictly before those quotes (else LATE).
    Fill price = that quote's executable price (gap price if beyond the level) + adverse slip."""
    d = pos.direction
    end = path.kx if path.kx >= 0 else len(t)
    if path.k2 >= 0:
        end = min(end, path.k2)
    slip = add_slip(pos, stress)
    a = path.start + 1
    seg = entry_px[a:end] if end > a else entry_px[0:0]
    fills = []
    for add in plan.adds:
        f = AddFill(add.level)
        hit = np.flatnonzero(d * (seg - add.level) <= 0)
        if not len(hit):
            f.status = "NOT_REACHED"
        else:
            k = a + int(hit[0])
            kf = k if stress.delay_ms == 0 else int(np.searchsorted(t, int(t[k]) + stress.delay_ms, side="left"))
            f.touch_ms = int(t[k])
            if kf >= end:
                f.status = "LATE"
            else:
                px = float(entry_px[kf])
                f.status, f.fill_ms, f.index = "FILLED", int(t[kf]), kf
                f.gap = d * (px - add.level) < 0
                f.price = px + d * slip
        fills.append(f)
    return fills


def simulate_ticks(direction, wanted_ms, stop, quotes, pivots, variant, newest_pivot, stress=W.BASE):
    """Basket path + plan + add fills on real quotes. Returns (pos, plan, fills, path, reason)."""
    pos, path, reason, mid, half = tick_basket(direction, wanted_ms, stop, quotes, pivots, stress)
    if pos is None:
        return None, None, [], None, reason
    plan = plan_for(variant, pos, newest_pivot)
    entry_px = mid + direction * half
    return pos, plan, tick_adds(pos, plan, path, quotes["t"], entry_px, stress), path, reason


# ---------------------------------------------------------------- PnL accounting

@dataclass(frozen=True)
class Outcome:
    """Everything the money model needs from one resolved basket."""
    direction: int
    entry: float
    risk: float
    r: float             # V0 H50 R of the E1 layer (frozen arithmetic)
    exit_slip_r: float
    target: float
    exit_price: float
    hit2: bool
    hit2_ms: int
    exit_ms: int
    planned_sum: float
    candidates: tuple    # tuples of filled add prices; >1 only with M1 AMBIGUOUS adds (nested prefixes)


def outcome(pos, plan, fills):
    d = pos.direction
    sure = tuple(f.price for f in fills if f.status == "FILLED")
    amb = [f.price for f in fills if f.status == "AMBIGUOUS"]
    cands = tuple(sure + tuple(amb[:i]) for i in range(len(amb) + 1))
    return Outcome(d, pos.entry, pos.risk, pos.r, pos.exit_slip_r, pos.target,
                   pos.exit_price, pos.hit2_ms >= 0, pos.hit2_ms, pos.exit_ms, plan.planned_sum, cands)


def legs(o, f):
    """Per-unit PnL (price units) of a layer filled at f: (closed at +2R, closed at final exit)."""
    s = o.exit_slip_r * o.risk
    return o.direction * (o.target - f) - s, o.direction * (o.exit_price - f) - s


def basket_pnl(o, L, adds):
    """PnL (USC; 1 unit = 0.01 lot = 1 USC per 1.00 move) of L units per filled layer.

    T = L x filled layers. +2R hit: T == 1 closes whole at +2R; else floor(T/2) units close at
    +2R and the rest at the final exit. No +2R: all T units close at the final exit. The E1 layer
    uses the frozen V0 R so that a single layer equals round 62 exactly."""
    T = L * (1 + len(adds))
    if not o.hit2:
        return o.r * o.risk * L + L * sum(legs(o, f)[1] for f in adds)
    if T == 1:
        return (1.0 * (2 - o.exit_slip_r)) * o.risk * 1
    if L % 2 == 0:
        return o.r * o.risk * L + L * sum(.5 * a + .5 * b for a, b in (legs(o, f) for f in adds))
    k = T // 2  # L == 1: assignment-free sum over units
    fills = (o.entry,) + tuple(adds)
    return (o.direction * (k * o.target + (T - k) * o.exit_price - sum(fills))
            - T * o.exit_slip_r * o.risk)


def r_budget(o, adds):
    """Lot-free 'R of budget': PnL / (L x planned sum) with L even (H50 halves per layer)."""
    if not adds and o.planned_sum == o.risk:
        return o.r  # single layer: exactly the V0 R
    if o.hit2:
        extra = sum(.5 * a + .5 * b for a, b in (legs(o, f) for f in adds))
    else:
        extra = sum(legs(o, f)[1] for f in adds)
    return (o.r * o.risk + extra) / o.planned_sum


def resolve(o, chooser):
    """Candidate add set by lot-free R (min = conservative, max = optimistic). Money uses the
    same chooser on the actual PnL for its lot size."""
    return chooser(o.candidates, key=lambda c: r_budget(o, c))


def lot_layers(balance, risk_fraction, planned_sum):
    """Units of 0.01 per layer: floor(B / sum of planned distances); >=2 -> even; 1; 0 skip."""
    raw = math.floor(balance * risk_fraction / planned_sum + 1e-9) if balance > 0 else 0
    if raw >= 2:
        return raw, raw - raw % 2, "EVEN"
    if raw == 1:
        return 1, 1, "ONE"
    return 0, 0, "SKIP"


def money_sim(trades, risk_fraction, start=5000.0, chooser=min, months=None):
    """trades: selected rows in entry order with entry_ms, side, year, outcome (None = unresolved).
    Mirrors wave3_shortstop.money_sim: settle exits <= next entry, compounding on settled balance."""
    balance = peak = low = start
    max_dd = max_dd_pct = 0.0
    pending = []
    counts = {"considered": len(trades), "taken": 0, "even": 0, "one_unit": 0, "whole_0p01": 0, "skipped": 0,
              "unresolved": 0, "wins": 0, "losses": 0, "adds_filled": 0, "trades_with_add": 0}
    sides = {x: {"taken": 0, "skipped": 0, "unresolved": 0, "pnl_usc": 0.0, "wins": 0, "losses": 0}
             for x in ("BUY", "SELL")}
    years, units_used, r_money, events = {}, [], [], []

    def settle(until_ms):
        nonlocal balance, peak, low, max_dd, max_dd_pct
        while pending and pending[0][0] <= until_ms:
            ems, _, pnl, side, year = heapq.heappop(pending)
            balance += pnl
            sides[side]["pnl_usc"] += pnl
            years.setdefault(year, {"taken": 0, "pnl_usc": 0.0})["pnl_usc"] += pnl
            peak, low = max(peak, balance), min(low, balance)
            max_dd = max(max_dd, peak - balance)
            max_dd_pct = max(max_dd_pct, (peak - balance) / peak if peak > 0 else 0.0)
            events.append((ems, balance))

    for seq, r in enumerate(trades):
        settle(int(r["entry_ms"]))
        o = r["outcome"]
        if o is None:
            counts["unresolved"] += 1
            sides[r["side"]]["unresolved"] += 1
            continue
        _, L, mode = lot_layers(balance, risk_fraction, o.planned_sum)
        if mode == "SKIP":
            counts["skipped"] += 1
            sides[r["side"]]["skipped"] += 1
            continue
        adds = chooser(o.candidates, key=lambda c: basket_pnl(o, L, c))
        pnl = basket_pnl(o, L, adds)
        whole = o.hit2 and L * (1 + len(adds)) == 1
        exit_ms = o.hit2_ms if whole else o.exit_ms
        heapq.heappush(pending, (exit_ms, seq, pnl, r["side"], r["year"]))
        counts["taken"] += 1
        counts["even" if mode == "EVEN" else "one_unit"] += 1
        counts["whole_0p01"] += int(whole)
        counts["adds_filled"] += len(adds)
        counts["trades_with_add"] += int(len(adds) > 0)
        key = "wins" if pnl > 0 else "losses" if pnl < 0 else None
        if key:
            counts[key] += 1
            sides[r["side"]][key] += 1
        sides[r["side"]]["taken"] += 1
        years.setdefault(r["year"], {"taken": 0, "pnl_usc": 0.0})["taken"] += 1
        units_used.append(L)
        r_money.append(pnl / (balance * risk_fraction))
    settle(2 ** 62)
    out = {"risk_of_balance": risk_fraction, "start_usc": start, "final_usc": balance,
           "return_pct": (balance / start - 1) * 100, "peak_usc": peak, "min_usc": low,
           "max_dd_usc": max_dd, "max_dd_pct": max_dd_pct * 100, **counts,
           "units_per_layer_min": min(units_used) if units_used else None,
           "units_per_layer_median": float(np.median(units_used)) if units_used else None,
           "units_per_layer_max": max(units_used) if units_used else None,
           "sum_R_of_budget_money": float(sum(r_money)),
           "mean_R_of_budget_money": float(np.mean(r_money)) if r_money else None,
           "sides": sides, "years": dict(sorted(years.items()))}
    if months:
        out["monthly"] = monthly_path(events, months, start)
    return out


def month_bounds(first, last):
    """[(label, start_ms, end_ms)] for calendar months first..last ('YYYY-MM')."""
    y, m = map(int, first.split("-"))
    out = []
    while f"{y:04d}-{m:02d}" <= last:
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        out.append((f"{y:04d}-{m:02d}", S.pt(f"{y:04d}.{m:02d}.01 00:00:00") * 1000,
                    S.pt(f"{ny:04d}.{nm:02d}.01 00:00:00") * 1000))
        y, m = ny, nm
    return out


def monthly_path(events, months, start):
    """Settled balance at each month end and losing months (month-end below month-start)."""
    path, prev, losing, i = [], start, 0, 0
    bal = start
    for label, _, end in months:
        while i < len(events) and events[i][0] < end:
            bal = events[i][1]
            i += 1
        path.append({"month": label, "balance_usc": bal, "change_usc": bal - prev})
        losing += int(bal < prev - 1e-9)
        prev = bal
    return {"path": path, "losing_months": losing, "months": len(months)}
