"""Round 47 only: frozen +1R actions layered on the clean H70 manager."""
from dataclasses import dataclass
import numpy as np
import wave3_clean_engine as E

VARIANTS = ('P0', 'P1', 'P2', 'P3')


@dataclass
class Position(E.Position):
    variant: str = 'P0'
    hit1_ms: int = -1
    partial1_R: float = 0.
    partial2_R: float = 0.
    exit_price: float = 0.
    ambiguity: str = ''

    @property
    def target1(self):
        return self.entry + self.direction * self.risk

    def protect(self, ms):
        self.hit1_ms = int(ms)
        if self.variant in ('P1', 'P2'):
            floor = self.entry + self.direction * self.risk * (.25 if self.variant == 'P2' else 0.)
            if self.direction * (floor - self.stop) > 0:
                self.stop = floor
        elif self.variant == 'P3':
            self.partial1_R = .25 * (1 - self.exit_slip_r)
            self.realized += self.partial1_R
            self.remaining = .75

    def partial(self, ms):
        if self.variant == 'P3':
            self.partial2_R = .525 * (2 - self.exit_slip_r)
            self.realized += self.partial2_R
            self.remaining = .225
            self.hit2_ms = int(ms)
        else:
            super().partial(ms)
            self.partial2_R = self.realized

    def close(self, ms, price, status):
        self.exit_price = float(price)
        super().close(ms, price, status)

    def quote(self, ms, price, gap=False, after_deadline=False):
        # A pre-existing stop has priority. No favorable assumed stop fills.
        if self.direction * (price - self.stop) > 0 and self.hit1_ms < 0:
            if self.direction * (price - self.target1) >= 0:
                self.protect(ms)
        super().quote(ms, price, gap=gap, after_deadline=after_deadline)


def simulate_m1(signal, bars, times, pivots, variant, trace=False):
    j = int(signal['m1_entry_idx']); d = 1 if signal['side'] == 'BUY' else -1
    p = Position(d, int(times[j])*1000, float(signal['entry']), float(signal['stop']), variant=variant)
    history = []
    for i in range(j, len(bars)):
        t, o, h, l, c, spread = bars[i]; ms = int(t)*1000
        price = o if d > 0 else o+spread
        expired = ms >= p.deadline
        if not expired: p.trail(ms, pivots)
        gap = (i > j and t-times[i-1] > 60) or (expired and ms > p.deadline)
        gap = gap or d*(price-p.stop) < -1e-10
        p.quote(ms, price, gap=gap, after_deadline=expired)
        if p.status == 'ACTIVE':
            lo, hi = (l, h) if d > 0 else (l+spread, h+spread)
            favorable, adverse = (hi, lo) if d > 0 else (lo, hi)
            stop_hit = d*(adverse-p.stop) <= 0
            hit1 = p.hit1_ms < 0 and d*(favorable-p.target1) >= 0
            hit2 = p.hit2_ms < 0 and d*(favorable-p.target) >= 0
            new_stop = p.entry+d*p.risk*(.25 if variant == 'P2' else 0.)
            event_ms = ms+59999
            reason = ''
            if stop_hit and hit2: reason = 'STOP_AND_2R'
            if variant != 'P0' and hit1:
                if stop_hit: reason = 'OLD_STOP_AND_1R'
                elif variant in ('P1', 'P2') and d*(adverse-new_stop) <= 0:
                    reason = 'NEW_STOP_AND_1R'
            p.observe(lo, hi)
            if reason:
                p.status = 'AMBIGUOUS'; p.exit_ms = event_ms; p.ambiguity = reason
            elif stop_hit:
                p.close(event_ms, p.stop, 'RUNNER_EXIT' if p.hit2_ms >= 0 else 'STOP')
            else:
                if hit1: p.protect(event_ms)
                if hit2: p.partial(event_ms)
        if trace: history.append((ms+60000, p.snapshot()))
        if p.status != 'ACTIVE': break
    return p, history


def simulate_ticks(signal, quotes, pivots, variant, stress=E.Stress(), until_ms=None, trace=False):
    """Skip only quote intervals without a stop, +1, +2, pivot or deadline event."""
    t = quotes['t']; wanted = int(signal['entry_epoch'])*1000+stress.delay_ms
    start = int(np.searchsorted(t, wanted, side='left'))
    end = len(t) if until_ms is None else int(np.searchsorted(t, until_ms, side='right'))
    if start >= end: return None, []
    mid = (quotes['bid']+quotes['ask'])/2
    half = (quotes['ask']-quotes['bid'])*stress.spread_factor/2
    d = 1 if signal['side'] == 'BUY' else -1
    raw_entry = float(mid[start]+d*half[start]); stop = float(signal['stop'])
    raw_risk = d*(raw_entry-stop)
    if raw_risk <= 0: return None, []
    p = Position(d, int(t[start]), raw_entry+d*stress.entry_r*raw_risk, stop,
                 stress.exit_r, variant=variant)
    prices = mid-d*half; history = []; k = start
    while k < end:
        ms, price = int(t[k]), float(prices[k]); expired = ms >= p.deadline
        if not expired: p.trail(ms, pivots)
        gap = (k > start and ms-int(t[k-1]) > 60000) or (expired and ms-p.deadline > 60000)
        p.quote(ms, price, gap=gap, after_deadline=expired)
        if trace: history.append((ms, p.snapshot()))
        if p.status != 'ACTIVE': break
        boundary = p.deadline
        if p.pivot_cursor < len(pivots): boundary = min(boundary, pivots[p.pivot_cursor].known*1000)
        bound = min(end, int(np.searchsorted(t, boundary, side='left')))
        a = k+1
        if a < bound:
            chunk = prices[a:bound]; hit = d*(chunk-p.stop) <= 0
            if p.hit1_ms < 0: hit |= d*(chunk-p.target1) >= 0
            if p.hit2_ms < 0: hit |= d*(chunk-p.target) >= 0
            found = np.flatnonzero(hit); nxt = a+int(found[0]) if len(found) else bound
            upto = min(nxt+1, bound)
            if upto > a: p.observe(float(np.min(prices[a:upto])), float(np.max(prices[a:upto])))
            k = nxt
        else: k = a
    return p, history


def row(signal, p, times, model, cutoff, variant, bars=None):
    r = E.result(signal, p, times, model, cutoff)
    r.update(variant=variant, hit1=int(p.hit1_ms >= 0) if p else 0,
             hit1_ms=p.hit1_ms if p else -1, hit2_ms=p.hit2_ms if p else -1,
             risk_price=p.risk if p else '', final_stop=p.stop if p else '',
             partial1_R=p.partial1_R if p else '', partial2_R=p.partial2_R if p else '',
             remaining=p.remaining if p else '', final_leg_R='', runner_R='', timeout_R='',
             ambiguity=p.ambiguity if p else '', mfe_lower='', mfe_upper='', mae_lower='', mae_upper='')
    if p and p.r is not None:
        r['final_leg_R'] = p.r-p.realized
        r['runner_R'] = r['final_leg_R'] if p.hit2_ms >= 0 else 0.
        r['timeout_R'] = p.r if p.status.startswith('TIMEOUT') else 0.
        assert abs(r['partial1_R']+r['partial2_R']+r['final_leg_R']-p.r) < 1e-9
        if bars is None:
            r.update(mfe_lower=p.mfe, mfe_upper=p.mfe, mae_lower=p.mae, mae_upper=p.mae)
        else:
            from wave3_loss_paths import m1_bounds
            b = m1_bounds(signal, p, bars, times)
            # Certain partials inside the final minute are also observed prices.
            lower = max(b['mfe_definite'], 2. if p.hit2_ms >= 0 else 1. if p.hit1_ms >= 0 else 0.)
            r.update(mfe_lower=lower, mfe_upper=max(lower, b['mfe_possible']),
                     mae_lower=b['mae_definite'], mae_upper=b['mae_possible'])
    r['hit1_possible'] = int(p.mfe >= 1-1e-10) if p else 0
    return r
