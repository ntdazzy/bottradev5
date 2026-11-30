"""Immutable seed and Python reference exports for the MQL5 observer."""
import argparse
from bisect import bisect_left
import importlib.util
import json
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import wave3_clean_signals as S
import wave3_clean_engine as E
import wave3_loss_features as L
import wave3_protection as P
from wave3_entry_timing import Structure

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('clean',ROOT/'scripts/research-wave3-clean.py')
D=importlib.util.module_from_spec(spec);spec.loader.exec_module(D)
COMMON=D.COMMON.parent.parent
SCHEMA='WAVE3-SETUP1-OBSERVE-1'
BAR_DTYPE=np.dtype([('t','<i8'),('o','<f8'),('h','<f8'),('l','<f8'),('c','<f8'),('volume','<f8'),('spread','<f8')])


def check_reference():
    lock=json.loads((ROOT/'docs/research/50-wave3-setup1-freeze-lock.json').read_text(encoding='utf8'))
    for name,h in lock['reference_sha256'].items():assert D.sha(ROOT/name)==h,name


def fixtures(out):
    """Real quotes crossing entry/partial/runner, plus a past-only native-EA seed."""
    check_reference();out.mkdir(parents=True,exist_ok=True)
    folder=COMMON/'Wave3/observer'
    seed=np.memmap(folder/'seed_m1.bin',dtype=BAR_DTYPE,mode='r')
    before=S.pt('2026.01.04 00:00:00')
    prefix=seed[:int(np.searchsorted(seed['t'],before))]
    path=folder/'seed_m1_pre20260104.bin'
    if path.exists():assert np.array_equal(prefix,np.memmap(path,dtype=BAR_DTYPE,mode='r'))
    else:prefix.tofile(path)
    begin=S.pt('2026.01.04 23:40:00')*1000;end=S.pt('2026.01.05 23:52:00')*1000
    quotes,missing=D.tick_window(D.COMMON,begin,end);assert not missing
    qpath=folder/'restart_quotes.bin'
    if qpath.exists():assert np.array_equal(quotes,np.memmap(qpath,dtype=D.DTYPE,mode='r'))
    else:quotes.tofile(qpath)
    meta=dict(start_ms=begin,end_ms=end,quotes=len(quotes),sha256=D.sha(qpath),
        prefix_seed=str(path),prefix_records=len(prefix),prefix_sha256=D.sha(path))
    manifest=out/'fixtures.json'
    if manifest.exists():assert json.loads(manifest.read_text(encoding='utf8'))==meta
    else:D.save_json(manifest,meta)
    print(json.dumps(meta,indent=2))


def native_window(out,session,reference):
    """Scope a fresh observation session; do not invent pre-start trades/events."""
    check_reference();out.mkdir(parents=True,exist_ok=True)
    if (out/'signals.csv').exists():raise RuntimeError('Golden output exists')
    state=json.loads((session/'state.json').read_text(encoding='utf-8-sig'))
    begin=state['start_ms'];end=state['last_raw_ms']
    signals=D.read(reference/'signals.csv')
    selected=[r for r in signals if int(r['known_time'])*1000>begin and int(r['entry_ms'])<=end]
    allowed={r['signal_id'] for r in selected}
    baskets=[r for r in D.read(reference/'baskets.csv') if r['signal_id'] in allowed and int(r['exit_ms'])<=end]
    events=[r for r in D.read(reference/'events.csv') if r['signal_id'] in allowed and int(r['time_ms'])<=end]
    D.write(out/'signals.csv',selected);D.write(out/'baskets.csv',baskets);D.write(out/'events.csv',events)
    # The native test starts with past bars only; independently verify new closed bars.
    seed=np.memmap(COMMON/'Wave3/observer/seed_m1.bin',dtype=BAR_DTYPE,mode='r')
    added=np.memmap(session/'bars_m1.bin',dtype=BAR_DTYPE,mode='r')
    indices=np.searchsorted(seed['t'],added['t']);assert np.all(indices<len(seed))
    differences={field:int(np.sum(added[field]!=seed[field][indices])) for field in BAR_DTYPE.names}
    scope=dict(start_ms=begin,until_ms=end,processed_quotes=state['processed_quotes'],
        warmup_policy='known_time <= start is initialization; no pre-start simulated basket is opened',
        prestart_signals_in_quote_window=[r['signal_id'] for r in signals if begin<=int(r['entry_ms'])<=end and int(r['known_time'])*1000<=begin],
        excluded_prestart_events=[r['event_id'] for r in D.read(reference/'events.csv') if begin<=int(r['time_ms'])<=end and r['signal_id'] not in allowed],
        native_closed_bars=len(added),native_bar_differences=differences,
        input_sha256={str(session/name):D.sha(session/name) for name in ['state.json','quotes.bin','bars_m1.bin']})
    D.save_json(out/'scope.json',scope)
    print(json.dumps(scope,indent=2))


def signal_rows(bars,times,m5,signals,volumes,selected):
    h,l,c,atr,e20,e50,rsi=S.indicators(m5);_,upper,lower=S.bb20(c)
    mv=L.volume_m5(m5,volumes);mt=[b[0] for b in m5]
    sm={s['signal_id']:s for s in signals};state=Structure();out=[]
    events,_=S.events_m5(m5,bars)
    for ev in events:
        if not state.accept(ev):continue
        known,rank,i,kind,price=ev;side='BUY' if kind=='L' else 'SELL';ident=f'{side}|{S.ft(m5[i][0])}|{S.ft(known)}'
        if ident not in sm:continue
        s=sm[ident];ci=i+3;j=s['m1_entry_idx'];d=1 if side=='BUY' else -1
        high=state.highs;low=state.lows
        anchors={'h1':high[-2] if len(high)>=2 else None,'h2':high[-1] if high else None,
                 'l1':low[-2] if len(low)>=2 else None,'l2':low[-1] if low else None}
        stop=anchors['l1' if side=='BUY' else 'h1']
        rp=bool(s['rsi_dir']>=65);ep=bool(s['ema_aligned']);bp=bool(s['bb_pos_dir']>=.8);wp=bool(s['bb_width_atr']>=4.5)
        reason='NO_STRUCTURE' if not s['family_B'] else '|'.join(x for x,passed in [('RSI_LOW',rp),('EMA_NOT_ALIGNED',ep),('BB_POSITION_LOW',bp),('BB_WIDTH_LOW',wp)] if not passed)
        if not reason:reason='PASS' if ident in selected else 'ACTIVE_BASKET'
        row=dict(signal_id=ident,side=side,known_time=known,entry_ms=times[j]*1000,entry=s['entry'],sl=s['stop'],risk=s['risk_price'],
            canonical=1,family_a=1,family_b=s['family_B'],waves=s['wave_count'],opposite_waves=s['opp_wave_count'],
            rsi=rsi[ci],rsi_dir=s['rsi_dir'],ema20=e20[ci],ema50=e50[ci],bb_low=lower[ci],bb_high=upper[ci],
            bb_width=upper[ci]-lower[ci],bb_pos=(c[ci]-lower[ci])/max(upper[ci]-lower[ci],1e-9),bb_dir=s['bb_pos_dir'],atr=atr[ci],
            rsi_pass=int(rp),ema_pass=int(ep),bb_pass=int(bp),width_pass=int(wp))
        for name,pivot in anchors.items():
            row[name]=pivot[4] if pivot else '';row[name+'_formed']=m5[pivot[2]][0] if pivot else 0;row[name+'_known']=pivot[0] if pivot else 0
        row.update(stop_pivot=f'{stop[3]}|{S.ft(m5[stop[2]][0])}|{S.ft(stop[0])}',stop_formed=m5[stop[2]][0],stop_known=stop[0],
            pullback_ratio='',b2=0,pullback_status='NOT_BUY',breakout_ratio='',v2=0,volume_status='NOT_BUY')
        if side=='BUY':
            row.update(pullback_status='INVALID_STRUCTURE',volume_status='MISSING_BREAKOUT')
            if all(anchors.values()):
                l1,l2,h1,h2=anchors['l1'],anchors['l2'],anchors['h1'],anchors['h2']
                extension=h2[4]-h1[4];depth=h2[4]-l2[4]
                ratio=depth/extension if extension>0 else ''
                row['pullback_ratio']=ratio
                if extension>0 and depth>0 and l2[2]>h2[2]:row.update(pullback_status='NORMAL',b2=int(.5<=ratio<1))
                start=max(l1[2]+1,bisect_left(mt,h1[0]-300))
                k=next((x for x in range(start,h2[2]+1) if mt[x]+300<=known and mt[x]+300>=h1[0] and h[x]>h1[4]),None)
                if k is not None:
                    row['volume_status']='MISSING_VOLUME';before=mv[k-20:k] if k>=20 else []
                    if len(before)==20 and np.isfinite(before).all() and np.mean(before)>0 and np.isfinite(mv[k]):
                        ratio=float(mv[k]/np.mean(before));row.update(breakout_ratio=ratio,volume_status='PRESENT',v2=int(.75<=ratio<1.25))
        row.update(bid=bars[j][1],ask=bars[j][1]+bars[j][5],spread=bars[j][5],decision_ms=times[j]*1000,selected=int(ident in selected),reason=reason)
        out.append(row)
    assert len(out)==len(signals)
    return out


def prepare(out):
    check_reference();out.mkdir(parents=True,exist_ok=True)
    if (out/'signals.csv').exists():raise RuntimeError('Golden output exists')
    bars,times,m5,signals,pivots,_=D.load_source();vol=L.load_volumes(times)
    folder=COMMON/'Wave3/observer';folder.mkdir(parents=True,exist_ok=True)
    seed=folder/'seed_m1.bin'
    data=np.empty(len(bars),dtype=BAR_DTYPE)
    for i,b in enumerate(bars):data[i]=(b[0],b[1],b[2],b[3],b[4],vol[i],b[5])
    if seed.exists():
        existing=np.memmap(seed,dtype=BAR_DTYPE,mode='r');assert np.array_equal(data,existing),'Seed changed'
    else:data.tofile(seed)
    meta=dict(schema=SCHEMA,record_bytes=56,records=len(data),first_epoch=int(data['t'][0]),last_epoch=int(data['t'][-1]),sha256=D.sha(seed),timezone='UTC')
    (folder/'seed_m1.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    cand=[s for s in signals if s['family_B'] and S.m4(s)];sm={s['signal_id']:s for s in cand}
    parent=D.read(ROOT/'local/wave3-clean-20261002-final/m1_results.csv');chosen={r['signal_id'] for r in parent if r['selected']=='1'}
    D.write(out/'signals.csv',signal_rows(bars,times,m5,signals,vol,chosen))
    kt=[p.known for p in pivots];baskets=[];events=[]
    for s in cand:
        if s['signal_id'] not in chosen:continue
        trail=E.local_pivots(pivots,kt,s['entry_epoch'],s['entry_epoch']+5*86400)
        pos,history=P.simulate_m1(s,bars,times,trail,'P0',trace=True)
        r=next(r for r in parent if r['signal_id']==s['signal_id'])
        assert abs(pos.r-float(r['R']))<1e-9 and pos.exit_ms==int(r['exit_ms'])
        baskets.append(dict(signal_id=s['signal_id'],side=s['side'],entry_ms=pos.entry_ms,entry=pos.entry,initial_stop=pos.initial_stop,
            risk=pos.risk,deadline_ms=pos.deadline,hit1_ms=pos.hit1_ms,hit2_ms=pos.hit2_ms,exit_ms=pos.exit_ms,status=pos.status,
            R=pos.r,remaining=pos.remaining,realized=pos.realized,final_stop=pos.stop,mfe=pos.mfe,mae=pos.mae,
            trail_updates=pos.trail_updates,rejected_pre_entry=pos.rejected_pre_entry,release_ms=pos.exit_ms))
        for event,ms,price in [('ENTRY',pos.entry_ms,pos.entry),('HIT1',pos.hit1_ms,pos.entry+pos.direction*pos.risk),
                               ('TP2',pos.hit2_ms,pos.target),('RUNNER_ACTIVE',pos.hit2_ms,pos.target),('EXIT',pos.exit_ms,pos.exit_price)]:
            if ms>=0:events.append(dict(event_id=s['signal_id']+'|'+event,signal_id=s['signal_id'],event=event,time_ms=ms,price=price))
        # Parent trailing consumes pivots at minute open; record each monotone update.
        stop=pos.initial_stop
        for pivot in trail:
            when=bisect_left(times,pivot.known)
            if when>=len(times):continue
            ms=times[when]*1000
            if pos.hit2_ms<0 or pivot.known*1000<=pos.hit2_ms or pivot.formed*1000<=pos.entry_ms or ms>=pos.deadline or ms>pos.exit_ms:continue
            if pivot.side!=('L' if pos.direction>0 else 'H'):continue
            level=pivot.level-pos.direction*pivot.buffer
            if pos.direction*(level-stop)>0:
                stop=level;pid=f'{pivot.side}|{S.ft(pivot.formed)}|{S.ft(pivot.known)}'
                events.append(dict(event_id=s['signal_id']+'|RUNNER_STOP|'+pid,signal_id=s['signal_id'],event='RUNNER_STOP',time_ms=ms,price=level))
    D.write(out/'baskets.csv',baskets);D.write(out/'events.csv',events)
    D.save_json(out/'manifest.json',dict(seed=meta,source={p:D.sha(ROOT/p) for p in ['scripts/wave3_clean_signals.py','scripts/wave3_clean_engine.py','scripts/prepare-wave3-observer.py']},
        signals=len(signals),selected=len(baskets),events=len(events),core_retuned=False))
    print('GOLDEN_M1',len(signals),len(baskets),'seed',seed,flush=True)


def ticks(out):
    check_reference();out.mkdir(parents=True,exist_ok=True)
    if (out/'signals.csv').exists():raise RuntimeError('Golden output exists')
    bars,times,m5,signals,pivots,_=D.load_source();vol=L.load_volumes(times)
    first=S.pt('2026.01.01 00:00:00');cutoff=(times[-1]+60)*1000-1
    old=[r for r in D.read(ROOT/'local/wave3-clean-20261002-final/tick_results.csv') if r['model']=='REAL_TICK_base']
    chosen={r['signal_id'] for r in old if r['selected']=='1'}
    candidates=[s for s in signals if s['year']=='2026'];sm={s['signal_id']:s for s in candidates}
    rows=signal_rows(bars,times,m5,signals,vol,chosen);rows=[r for r in rows if r['known_time']>=first]
    day_cache=None;quotes=None
    for r in rows:
        day=datetime.fromtimestamp(sm[r['signal_id']]['entry_epoch'],timezone.utc).strftime('%Y%m%d')
        if day!=day_cache:
            quotes=np.memmap(D.COMMON/(day+'.bin'),mode='r',dtype=D.DTYPE);day_cache=day
        i=int(np.searchsorted(quotes['t'],sm[r['signal_id']]['entry_epoch']*1000))
        assert i<len(quotes),'No entry quote in source day'
        q=quotes[i];entry=float(q['ask'] if r['side']=='BUY' else q['bid']);d=1 if r['side']=='BUY' else -1
        r.update(entry_ms=int(q['t']),entry=entry,risk=d*(entry-r['sl']),bid=float(q['bid']),ask=float(q['ask']),spread=float(q['ask']-q['bid']))
    D.write(out/'signals.csv',rows)
    baskets=[];events=[];kt=[p.known for p in pivots]
    for ix,r in enumerate(x for x in old if x['selected']=='1'):
        s=sm[r['signal_id']];begin=s['entry_epoch']*1000;end=min(begin+5*86400000,cutoff)
        q,missing=D.tick_window(D.COMMON,begin,end);assert not missing
        trail=E.local_pivots(pivots,kt,begin//1000,end//1000)
        pos,_=P.simulate_ticks(s,q,trail,'P0')
        assert abs(pos.r-float(r['R']))<1e-8 and pos.exit_ms==int(r['exit_ms'])
        baskets.append(dict(signal_id=s['signal_id'],side=s['side'],entry_ms=pos.entry_ms,entry=pos.entry,initial_stop=pos.initial_stop,
            risk=pos.risk,deadline_ms=pos.deadline,hit1_ms=pos.hit1_ms,hit2_ms=pos.hit2_ms,exit_ms=pos.exit_ms,status=pos.status,
            R=pos.r,remaining=pos.remaining,realized=pos.realized,final_stop=pos.stop,mfe=pos.mfe,mae=pos.mae,
            trail_updates=pos.trail_updates,rejected_pre_entry=pos.rejected_pre_entry,release_ms=pos.exit_ms))
        for event,ms,price in [('ENTRY',pos.entry_ms,pos.entry),('HIT1',pos.hit1_ms,pos.entry+pos.direction*pos.risk),
                              ('TP2',pos.hit2_ms,pos.target),('RUNNER_ACTIVE',pos.hit2_ms,pos.target),('EXIT',pos.exit_ms,pos.exit_price)]:
            if ms>=0:events.append(dict(event_id=s['signal_id']+'|'+event,signal_id=s['signal_id'],event=event,time_ms=ms,price=price))
        stop=pos.initial_stop
        for pivot in trail:
            j=int(np.searchsorted(q['t'],pivot.known*1000))
            if j>=len(q):continue
            ms=int(q['t'][j])
            if pos.hit2_ms<0 or pivot.known*1000<=pos.hit2_ms or pivot.formed*1000<=pos.entry_ms or ms>=pos.deadline or ms>pos.exit_ms:continue
            if pivot.side!=('L' if pos.direction>0 else 'H'):continue
            level=pivot.level-pos.direction*pivot.buffer
            if pos.direction*(level-stop)>0:
                stop=level;pid=f'{pivot.side}|{S.ft(pivot.formed)}|{S.ft(pivot.known)}'
                events.append(dict(event_id=s['signal_id']+'|RUNNER_STOP|'+pid,signal_id=s['signal_id'],event='RUNNER_STOP',time_ms=ms,price=level))
        if (ix+1)%30==0:print('GOLDEN_TICK',ix+1,'/',len(chosen),flush=True)
    D.write(out/'baskets.csv',baskets);D.write(out/'events.csv',events)
    days=sorted(p.stem for p in D.COMMON.glob('*.bin') if p.stem.isdigit() and len(p.stem)==8 and '20260101'<=p.stem<='20260929')
    (COMMON/'Wave3/observer/tick_days.txt').write_text('\n'.join(days)+'\n',encoding='utf8')
    D.save_json(out/'manifest.json',dict(signals=len(rows),selected=len(baskets),events=len(events),from_ms=first*1000,until_ms=cutoff,
        tick_days=days,source={p:D.sha(ROOT/p) for p in ['scripts/wave3_clean_signals.py','scripts/wave3_clean_engine.py','scripts/prepare-wave3-observer.py']}))
    print('GOLDEN_TICK_DONE',len(rows),len(baskets),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,default=ROOT/'local/wave3-observer-50/python_m1')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--ticks',action='store_true');mode.add_argument('--fixtures',action='store_true')
    mode.add_argument('--native-window',type=Path)
    parser.add_argument('--reference-dir',type=Path,default=ROOT/'local/wave3-observer-50/python_tick');args=parser.parse_args()
    if args.native_window:native_window(args.out,args.native_window,args.reference_dir)
    else:(fixtures if args.fixtures else ticks if args.ticks else prepare)(args.out)
