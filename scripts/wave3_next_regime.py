"""Independent research reference for S2 v1; the running bot remains MQL5."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class PricePivot:
    kind: int
    price: float
    formed_at: int
    known_at: int


def atr_percentile(atr, close, index):
    if index < 960:
        return None
    if any(not math.isfinite(float(atr[j])) or atr[j] < 0 or not math.isfinite(float(close[j])) or close[j] <= 0
           for j in range(index-960, index+1)):
        return None
    current = float(atr[index]/close[index])
    previous = [float(atr[j]/close[j]) for j in range(index-960, index)]
    return (sum(x < current for x in previous)+.5*sum(x == current for x in previous))/960


class Regime:
    def __init__(self):
        self.highs, self.lows = [], []
        self.last = self.protected = None
        self.protected_direction = 0
        self.protected_alive = False
        self.base, self.reason = 0, 'STARTING'
        self.index, self.known = -1, 0
        self.candidate = self.streak = self.age = 0
        self.break_after = 0
        self.broken = {1: 0, -1: 0}
        self.view = None

    def _accept(self, p):
        if self.last and p.known_at < self.last.known_at:
            return
        replace = self.last is not None and p.kind == self.last.kind
        if replace and (p.price-self.last.price)*p.kind < 0:
            return
        target = self.highs if p.kind == 1 else self.lows
        if replace:
            target[-1] = p
        else:
            target.append(p)
            if len(target) > 2:
                target.pop(0)
        self.last = p

    def _break(self, direction, known):
        self.break_after = self.broken[direction] = known
        self.base, self.reason = 4, 'PROTECTED_BREAK'
        self.streak = self.candidate = 0
        self.protected_alive = False

    def _structure(self, close, known):
        if self.protected_alive and (close-self.protected.price)*self.protected_direction < 0:
            self._break(self.protected_direction, known)
            return
        if len(self.highs) < 2 or len(self.lows) < 2:
            self.base, self.streak, self.reason = 0, 0, 'STRUCTURE_HISTORY_MISSING'
            return
        changes = (self.highs[1].price-self.highs[0].price, self.lows[1].price-self.lows[0].price)
        direction = 1 if all(x > 0 for x in changes) else -1 if all(x < 0 for x in changes) else 0
        if direction == 0:
            self.streak = self.streak+1 if self.candidate == 0 else 1
            self.candidate = 0
            self.base = 3 if self.streak >= 2 else 4
            self.reason = 'NO_DIRECTIONAL_STRUCTURE'
            return
        anchor = (self.lows if direction == 1 else self.highs)[-1]
        broken = (close-anchor.price)*direction < 0
        if broken and anchor.known_at > self.broken[direction]:
            self._break(direction, known)
            return
        if broken or anchor.known_at <= self.broken[direction] or (self.break_after and self.last.known_at <= self.break_after):
            self.base, self.streak, self.candidate, self.reason = 4, 0, 0, 'WAIT_FRESH_STRUCTURE'
            return
        self.streak = self.streak+1 if self.candidate == direction else 1
        self.candidate = direction
        if self.streak < 2:
            self.base, self.reason = 4, 'WAIT_SECOND_CLOSED_BAR'
            return
        self.base, self.reason, self.break_after = (1 if direction == 1 else 2), 'CONFIRMED_STRUCTURE', 0
        if not self.protected_alive or self.protected_direction != direction or (anchor.price-self.protected.price)*direction > 0:
            self.protected, self.protected_direction, self.protected_alive = anchor, direction, True

    def closed(self, index, close, known, events, percentile):
        if index == self.index:
            return self.view
        if index < self.index or known < self.known or known <= 0 or not math.isfinite(close) or close <= 0:
            raise ValueError('REGIME_INPUT_ORDER')
        if any(p.kind not in (-1, 1) or p.formed_at <= 0 or p.known_at < p.formed_at+3600000 or
               p.known_at > known or not math.isfinite(p.price) or p.price <= 0 for p in events):
            raise ValueError('REGIME_PIVOT_NOT_KNOWN')
        for p in events:
            self._accept(p)
        self._structure(close, known)
        self.index, self.known = index, known
        self.age = self.age+1 if self.base == 4 else 0
        state, reason = self.base, self.reason
        if percentile is None or not math.isfinite(percentile) or not 0 <= percentile <= 1:
            state, volatility, reason = 0, 'UNKNOWN', 'VOLATILITY_HISTORY_MISSING'
        elif percentile >= .95:
            state, volatility, reason = 5, 'EXTREME', 'ATR_EXTREME'
        else:
            volatility = 'LOW' if percentile < .25 else 'NORMAL' if percentile < .75 else 'HIGH'
        self.view = dict(state=state, direction=1 if state == 1 else -1 if state == 2 else 0, known_at=known,
                         transition_age=self.age, confidence=min(self.streak, 2)/2,
                         protected_price=self.protected.price if self.protected_alive else None,
                         atr_percentile=percentile, reason=reason, volatility=volatility)
        return self.view
