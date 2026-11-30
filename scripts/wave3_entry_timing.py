"""Causal early candidates; confirmed structure and management remain n=3."""
from bisect import bisect_left
import numpy as np
import wave3_clean_signals as S


class Structure:
    def __init__(self):
        self.view, self.highs, self.lows = [], [], []

    def accept(self, event):
        known, rank, idx, side, price = event
        arr = self.highs if side == "H" else self.lows
        if not self.view or self.view[-1][3] != side:
            self.view.append(event)
            arr.append(event)
            return True
        better = price >= self.view[-1][4] if side == "H" else price <= self.view[-1][4]
        if better:
            self.view[-1] = event
            arr[-1] = event
        return better

    def provisional(self, event):
        # Only the last two pivots are required for Family B and the old stop anchor.
        copy = Structure()
        copy.view = self.view[-1:].copy()
        copy.highs = self.highs[-2:].copy()
        copy.lows = self.lows[-2:].copy()
        return copy if copy.accept(event) else None


def candidate_sides(m5, m1, idx, right):
    if idx < 3 or idx + right >= len(m5):
        return []
    h, l = m5[idx][2:4]
    ph = all(h >= m5[idx-k][2] for k in (1,2,3)) and all(h > m5[idx+k][2] for k in range(1,right+1))
    pl = all(l <= m5[idx-k][3] for k in (1,2,3)) and all(l < m5[idx+k][3] for k in range(1,right+1))
    if ph and pl:
        return list(S.both_order(m5[idx],m1) or [])
    return ["H"] if ph else ["L"] if pl else []


def build(m1, m5):
    h,l,c,atr,e20,e50,rsi = S.indicators(m5)
    _,upper,lower = S.bb20(c)
    times = [b[0] for b in m1]
    state = Structure()
    rows = []

    def emit(event, right, current):
        known,rank,pidx,side,price = event
        buy = side == "L"
        same,opp = (current.lows,current.highs) if buy else (current.highs,current.lows)
        if len(same)<2 or not (same[-1][4]>same[-2][4] if buy else same[-1][4]<same[-2][4]):
            return
        ci = pidx+right
        if not np.isfinite(rsi[ci]) or not np.isfinite(upper[ci]): return
        j = bisect_left(times,known)
        if j>=len(m1): return
        spread=m1[j][5];entry=m1[j][1]+spread if buy else m1[j][1]
        anchor=same[-2];stop=anchor[4]-.10*atr[ci] if buy else anchor[4]+.10*atr[ci]
        risk=entry-stop if buy else stop-entry
        if risk<=max(1e-9,spread*.25): return
        oc=S.mono_count(opp,buy);sc=S.mono_count(same,buy)
        pct=(c[ci]-lower[ci])/max(upper[ci]-lower[ci],1e-9)
        direction="BUY" if buy else "SELL"
        signal_id=f"{direction}|{S.ft(m5[pidx][0])}|{S.ft(known)}"
        rows.append(dict(signal_id=signal_id,setup_id=f"{direction}|{S.ft(m5[pidx][0])}",
            variant=f"E{right}",candidate_status="CONFIRMED_N3" if right==3 else "EARLY_UNCONFIRMED",
            side=direction,year=S.ft(known)[:4],month=S.ft(known)[:7],pivot_time=S.ft(m5[pidx][0]),
            known_time=S.ft(known),entry_time=S.ft(times[j]),entry_epoch=times[j],decision_epoch=known,
            m1_entry_idx=j,m5_pivot_idx=pidx,m5_confirm_idx=ci,m5_confirm_time=S.ft(known),
            wave_count=sc,opp_wave_count=oc,family_A=1,family_B=int(oc>=2),
            entry=entry,stop=stop,risk_price=risk,spread=spread,atr14=atr[ci],
            last_pivot=price,prev_same_pivot=anchor[4],prior_same_time=S.ft(m5[anchor[2]][0]),
            prior_same_known=anchor[0],prior_opposite=opp[-1][4] if opp else float("nan"),
            prior_opposite_time=S.ft(m5[opp[-1][2]][0]) if opp else "",
            prior_opposite_known=opp[-1][0] if opp else 0,
            prior_opposite_prev_known=opp[-2][0] if len(opp)>=2 else 0,
            rsi_dir=rsi[ci] if buy else 100-rsi[ci],
            ema_aligned=int(c[ci]>e20[ci]>e50[ci]) if buy else int(c[ci]<e20[ci]<e50[ci]),
            ema_stretch_atr=(c[ci]-e20[ci])/atr[ci] if buy else (e20[ci]-c[ci])/atr[ci],
            bb_pos_dir=pct if buy else 1-pct,bb_width_atr=(upper[ci]-lower[ci])/max(atr[ci],1e-9),
            entry_gap_sec=times[j]-known))

    for ci in range(4,len(m5)):
        known=m5[ci][0]+300
        # Confirmed n=3 history is updated only at its actual confirmation close.
        idx=ci-3
        for rank,side in enumerate(candidate_sides(m5,m1,idx,3)):
            event=(known,rank,idx,side,m5[idx][2] if side=="H" else m5[idx][3])
            if state.accept(event): emit(event,3,state)
        for right in (1,2):
            idx=ci-right
            for rank,side in enumerate(candidate_sides(m5,m1,idx,right)):
                event=(known,rank,idx,side,m5[idx][2] if side=="H" else m5[idx][3])
                temporary=state.provisional(event)
                if temporary is not None: emit(event,right,temporary)
    return sorted(rows,key=lambda r:(r["known_time"],r["variant"],r["signal_id"]))


def candidates(rows):
    return [s for s in rows if s["family_B"] and S.m4(s)]
