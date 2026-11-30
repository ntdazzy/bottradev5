"""Round 48 BUY feature only. No outcome or execution inputs."""
from bisect import bisect_right
import math
import wave3_clean_signals as S
from wave3_entry_timing import Structure

BINS=('B0','B1','B2','B3','B4','INVALID')
EDGES=(.25,.50,1.,1.50)


def ratio(h1,h2,l2,pullback_bars):
    if not all(math.isfinite(x) for x in (h1,h2,l2,pullback_bars)):
        return dict(extension='',depth='',ratio='',bin='INVALID',invalid_reason='NONFINITE_INPUT')
    extension=h2-h1;depth=h2-l2
    raw=depth/extension if extension>0 else None
    reason=''
    if extension<=0:reason='NONPOSITIVE_DENOMINATOR'
    elif not math.isfinite(raw):reason='NONFINITE_RATIO'
    elif depth<=0:reason='NONPOSITIVE_PULLBACK_DEPTH'
    elif pullback_bars<=0:reason='NONPOSITIVE_PULLBACK_DURATION'
    label='INVALID' if reason else 'B'+str(bisect_right(EDGES,raw))
    return dict(extension=extension,depth=depth,ratio=raw if raw is not None and math.isfinite(raw) else '',bin=label,invalid_reason=reason)


def from_anchors(s,m5,anchors):
    l1,l2,h1,h2=anchors
    known=max(x[0] for x in anchors)
    signal_known=S.pt(s['known_time'])
    if known>signal_known or signal_known>s['entry_epoch']:
        raise AssertionError(('ANCHOR_NOT_KNOWN',s['signal_id']))
    count=l2[2]-h2[2]
    return dict(signal_id=s['signal_id'],side='BUY',year=s['year'],month=s['entry_time'][:7],
        known_time=signal_known,entry_epoch=s['entry_epoch'],feature_known_time=known,
        H1=h1[4],H2=h2[4],L1=l1[4],L2=l2[4],
        H1_formed=m5[h1[2]][0],H2_formed=m5[h2[2]][0],L2_formed=m5[l2[2]][0],
        H1_known=h1[0],H2_known=h2[0],L2_known=l2[0],pullback_bars=count,
        **ratio(h1[4],h2[4],l2[4],count))


def from_events(events,m5,signals):
    needed={s['signal_id']:s for s in signals}
    if any(s['side']!='BUY' for s in signals):raise ValueError('Round 48 is BUY only')
    state=Structure();rows={}
    for ev in events:
        if not state.accept(ev) or ev[3]!='L':continue
        ident=f'BUY|{S.ft(m5[ev[2]][0])}|{S.ft(ev[0])}'
        if ident not in needed:continue
        if len(state.lows)<2 or len(state.highs)<2:raise AssertionError('Missing Family B anchors')
        anchors=(state.lows[-2],state.lows[-1],state.highs[-2],state.highs[-1])
        rows[ident]=from_anchors(needed[ident],m5,anchors)
    if set(rows)!=set(needed):raise AssertionError(('MISSING_FEATURE',set(needed)-set(rows)))
    return [rows[s['signal_id']] for s in signals]


def build(m1,m5,signals):
    events,_=S.events_m5(m5,m1)
    return from_events(events,m5,signals)
