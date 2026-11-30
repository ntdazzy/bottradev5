"""Compare new generic MQL frames against the unchanged Python reference.

Synthetic data only: this does not open any strategy outcome.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import wave3_clean_signals as S
from wave3_next_regime import Regime,PricePivot,atr_percentile


def compare(folder):
    start = S.pt('2026.01.01 00:00:00')
    raw = []
    for i in range(16000):
        o = 100 + .01 * i + 2 * math.sin(.17 * i) + 8 * math.sin(.005 * i)
        c = o + .1 * math.cos(.13 * i)
        raw.append((start + i * 60, o, max(o, c) + .3, min(o, c) - .2, c, .1))
    summary = {}
    errors = []
    for seconds in (300, 900, 3600):
        bars = [b for b in S.resample(raw, seconds) if b[0] + seconds <= start + len(raw) * 60]
        h, low, close, atr, ema20, ema50, rsi = S.indicators(bars)
        mid, upper, lower = S.bb20(close)
        with (folder / f'frame_{seconds}.csv').open(encoding='utf-8-sig') as f:
            actual = list(csv.DictReader(f, delimiter=';'))
        if len(actual) != len(bars):
            errors.append(f'BAR_COUNT:{seconds}')
        maximum = 0.0
        for i, (b, row) in enumerate(zip(bars, actual)):
            expected = dict(t=b[0], o=b[1], h=b[2], l=b[3], c=b[4], volume=sum(10+j%3 for j in range(b[6], b[7]+1)),
                            spread=b[5], known_ms=(b[0]+seconds)*1000, atr=atr[i], ema20=ema20[i], ema50=ema50[i],
                            rsi=rsi[i], bb_low=lower[i], bb_high=upper[i], bb_width=upper[i]-lower[i],
                            bb_pos=(close[i]-lower[i])/max(upper[i]-lower[i], 1e-9))
            for field, value in expected.items():
                got = float(row[field]) if row[field] else math.nan
                if math.isnan(value):
                    valid = math.isnan(got)
                else:
                    delta = abs(got-value)
                    maximum = max(maximum, delta)
                    valid = math.isclose(got, value, rel_tol=1e-10, abs_tol=1e-7)
                if not valid:
                    errors.append(f'BAR_FIELD:{seconds}:{i}:{field}')
                    break
        ph, pl = S.pivot_flags(bars, 3)
        expected = []
        for i in range(3, len(bars)-3):
            order = S.both_order(bars[i], raw) if ph[i] and pl[i] else ('H',) if ph[i] else ('L',) if pl[i] else ()
            for rank, side in enumerate(order or ()):
                expected.append(dict(index=i, kind=1 if side=='H' else -1, rank=rank, formed_at=bars[i][0]*1000,
                                     known_at=(bars[i+3][0]+seconds)*1000, price=bars[i][2 if side=='H' else 3], atr=atr[i+3]))
        with (folder / f'pivots_{seconds}.csv').open(encoding='utf-8-sig') as f:
            pivots = list(csv.DictReader(f, delimiter=';'))
        if len(expected) != len(pivots):
            errors.append(f'PIVOT_COUNT:{seconds}')
        for i, (a, b) in enumerate(zip(expected, pivots)):
            for field, value in a.items():
                got = float(b[field])
                if (got != value if field not in ('price','atr') else not math.isclose(got, value, rel_tol=1e-10, abs_tol=1e-7)):
                    errors.append(f'PIVOT_FIELD:{seconds}:{i}:{field}')
        summary[str(seconds)] = {'bars':len(bars), 'pivots':len(pivots), 'max_numeric_delta':maximum}
        if seconds == 900:
            with (folder/'regime.csv').open(encoding='utf-8-sig') as f:
                states=list(csv.DictReader(f,delimiter=';'))
            if len(states)!=len(bars):errors.append('REGIME_COUNT')
            grouped={}
            for item in expected:
                grouped.setdefault(item['index']+3,[]).append(PricePivot(item['kind'],item['price'],item['formed_at'],item['known_at']))
            model=Regime()
            for i,(b,row) in enumerate(zip(bars,states)):
                result=model.closed(i,b[4],(b[0]+900)*1000,grouped.get(i,[]),atr_percentile(atr,close,i))
                for field,value in result.items():
                    got=row[field]
                    same=(got=='' if value is None else got==value if isinstance(value,str) else
                          math.isclose(float(got),value,rel_tol=1e-10,abs_tol=1e-7))
                    if not same:errors.append(f'REGIME_FIELD:{i}:{field}')
            summary['900']['regime_states']=len(states)
    return {'passed':not errors,'errors':errors,'synthetic_minutes':len(raw),'frames':summary,'strategy_outcomes_opened':False}


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--folder',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    result=compare(args.folder)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)
