"""Reproduce frozen E3, build causal entry features, and measure post-trade paths."""
import argparse
import importlib.util
import json
import time
from bisect import bisect_right
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import wave3_clean_signals as S
import wave3_clean_engine as E
import wave3_loss_features as F
import wave3_loss_paths as P

ROOT=Path(__file__).resolve().parents[1]
sp=importlib.util.spec_from_file_location('clean',ROOT/'scripts/research-wave3-clean.py')
D=importlib.util.module_from_spec(sp);sp.loader.exec_module(D)
LOCK=ROOT/'docs/research/46-wave3-loss-root-cause-lock.json'
SHA='76aec9f2b9d0c988a14650eed61eab5d8ad305fbb9e12c7639ea4ca9f76c1bcc'
OLD=ROOT/'local/wave3-clean-20261002-final'
OUT=ROOT/'local/wave3-loss-20261003'


def load():
    if D.sha(LOCK)!=SHA:raise RuntimeError('Loss diagnostic lock changed')
    return D.load_source()


def specs_from_rows(signals,rows,times,m1):
    sm={s['signal_id']:s for s in signals};out=[]
    for r in rows:
        s=sm[r['signal_id']];j=int(s['m1_entry_idx'])
        out.append(dict(signal_id=s['signal_id'],side=s['side'],entry_epoch=times[j],
            feature_entry_price=m1[j][1],quote_model='BID_OPEN_PROXY',stop=s['stop'],signal_known_epoch=S.pt(s['known_time'])))
    return out


def prepare(out):
    if out.exists():raise RuntimeError('Output exists; choose a fresh run')
    out.mkdir(parents=True);started=time.perf_counter()
    m1,times,m5,signals,pivots,_=load();cand=[s for s in signals if s['family_B'] and S.m4(s)]
    sm={s['signal_id']:s for s in cand};kt=[p.known for p in pivots];rows=[];positions={}
    for s in cand:
        trail=E.local_pivots(pivots,kt,s['entry_epoch'],s['entry_epoch']+5*86400)
        p,_=E.simulate_m1(s,m1,times,trail)
        rows.append(E.result(s,p,times,'M1_APPROX',(times[-1]+60)*1000));positions[s['signal_id']]=p
    selected,_=E.select_baskets(rows,sm)
    old={r['signal_id']:r for r in D.read(OLD/'m1_results.csv') if r['selected']=='1'}
    assert {r['signal_id'] for r in selected}==set(old)
    paths=[]
    for r in selected:
        assert r['status']==old[r['signal_id']]['status'] and abs(float(r['R'])-float(old[r['signal_id']]['R']))<1e-10
        s=sm[r['signal_id']];p=positions[r['signal_id']]
        paths.append(P.outcome(s,p,P.m1_bounds(s,p,m1,times),'M1_APPROX'))
    specs=specs_from_rows(cand,selected,times,m1)
    volumes=F.load_volumes(times);features=F.build(m1,m5,volumes,specs)
    D.write(out/'entry_specs.csv',specs);D.write(out/'features_m1.csv',features);D.write(out/'outcomes_m1.csv',paths)
    D.write(out/'baseline_selected.csv',[dict(r,selected=1) for r in selected])
    D.save_json(out/'manifest.json',dict(lock_sha256=SHA,baseline_n=len(selected),M4_candidates=len(cand),baseline_exact=True,
        parent_engine_sha256=D.sha(ROOT/'scripts/wave3_clean_engine.py'),parent_signal_sha256=D.sha(ROOT/'scripts/wave3_clean_signals.py'),
        MASTER_sha256=D.sha(ROOT/'docs/WAVE3_MASTER_SPEC.md'),source_data={p.name:D.sha(p) for p in (S.F1,S.F2)},
        feature_source_sha256=D.sha(ROOT/'scripts/wave3_loss_features.py'),seconds=time.perf_counter()-started))
    print('PREPARE_PASS',len(selected),'exact baseline trades',len(features),'feature rows','seconds',round(time.perf_counter()-started),flush=True)


def tick(out):
    if (out/'tick_validation.json').exists():raise RuntimeError('Tick evidence exists')
    started=time.perf_counter();m1,times,m5,signals,pivots,_=load();sm={s['signal_id']:s for s in signals}
    selected=[sm[r['signal_id']] for r in D.read(out/'baseline_selected.csv') if r['year']=='2026']
    old={r['signal_id']:r for r in D.read(OLD/'tick_results.csv') if r['model']=='REAL_TICK_base' and r['selected']=='1'}
    assert {s['signal_id'] for s in selected}==set(old)
    kt=[p.known for p in pivots];end_data=(times[-1]+60)*1000-1
    paths=[];specs=[];missing=[]
    for i,s in enumerate(selected):
        begin=s['entry_epoch']*1000;end=min(begin+5*86400000,end_data)
        q,bad_days=D.tick_window(D.COMMON,begin,end)
        trail=E.local_pivots(pivots,kt,begin//1000,end//1000)
        p,_=E.simulate_ticks(s,q,trail)
        if p is None:missing.append(dict(signal_id=s['signal_id'],reason='MISSING_TICK'));continue
        mm=E.missing_tick_minutes(times,np.unique(q['t']//60000),s['entry_epoch'],p.exit_ms or end)
        if len(mm) or p.status=='ACTIVE':missing.append(dict(signal_id=s['signal_id'],reason='MISSING_OR_INCOMPLETE'));continue
        assert abs(p.r-float(old[s['signal_id']]['R']))<1e-9 and p.status==old[s['signal_id']]['status']
        path=P.outcome(s,p,P.tick_path(p,q),'REAL_TICK');paths.append(path)
        specs.append(dict(signal_id=s['signal_id'],side=s['side'],entry_epoch=p.entry_ms//1000,
            feature_entry_price=p.entry,quote_model='REAL_TICK',stop=s['stop'],signal_known_epoch=S.pt(s['known_time'])))
        if (i+1)%25==0:print('TICK_PATH',i+1,'/',len(selected),flush=True)
    features=F.build(m1,m5,F.load_volumes(times),specs)
    D.write(out/'features_tick.csv',features);D.write(out/'outcomes_tick.csv',paths)
    D.write(out/'missing_tick.csv',missing)
    D.save_json(out/'tick_validation.json',dict(passed=not missing,selected=len(selected),resolved=len(paths),missing=missing,
        exact_parent_result=True,seconds=time.perf_counter()-started))
    print('TICK_PASS',len(paths),'missing',len(missing),flush=True)


def compare(a,b):
    aa={r['signal_id']:r for r in a};bb={r['signal_id']:r for r in b}
    if set(aa)!=set(bb):raise AssertionError('feature identity mismatch')
    count=0
    for key,row in bb.items():
        for col,value in row.items():
            if col not in aa[key]:raise AssertionError(('missing feature',col))
            x=aa[key][col]
            if isinstance(value,(float,int)):
                if not np.isclose(float(x),value,rtol=0,atol=1e-9,equal_nan=True):raise AssertionError((key,col,x,value))
            elif str(x)!=str(value):raise AssertionError((key,col,x,value))
            count+=1
    return count


def audit(out):
    if (out/'feature_audit.json').exists():raise RuntimeError('Audit evidence exists')
    started=time.perf_counter();m1,times,m5,signals,_,_=load();vol=F.load_volumes(times)
    rows=D.read(out/'entry_specs.csv')
    for r in rows:r['entry_epoch']=int(r['entry_epoch']);r['signal_known_epoch']=int(r['signal_known_epoch'])
    full=F.build(m1,m5,vol,rows)
    # Fresh full feature output must also match the first run, column by column.
    compare(D.read(out/'features_m1.csv'),full)
    cuts=[int(datetime(y,m,1,tzinfo=timezone.utc).timestamp()) for y in range(2023,2027) for m in (1,4,7,10)]
    cuts=[t for t in cuts if times[0]<t<times[-1]]
    cuts += [int(r['entry_epoch']) for r in rows[::max(1,len(rows)//8)]]+[times[-1]]
    cuts=sorted(set(cuts));directory=out/'feature_prefix';directory.mkdir(exist_ok=True)
    signature={str(p.resolve().relative_to(ROOT)):D.sha(p) for p in (Path(__file__),ROOT/'scripts/wave3_loss_features.py',LOCK,out/'entry_specs.csv')}
    evidence=[];fields=0
    for cut in cuts:
        path=directory/f'{cut}.json'
        if path.exists():
            saved=json.loads(path.read_text(encoding='utf-8'))
            if saved['signature']!=signature:raise RuntimeError('Prefix source changed')
            evidence.append(saved['result']);fields+=saved['fields'];continue
        stop=bisect_right(times,cut);pre=m1[:stop];pb=[b for b in S.resample(pre,300) if b[0]+300<=cut]
        needed=[s for s in rows if s['entry_epoch']<=cut]
        if needed:
            got=F.build(pre,pb,vol[:stop],needed);expected=[r for r in full if r['entry_epoch']<=cut]
            count=compare(got,expected)
        else:count=0
        record=dict(cut=S.ft(cut),trades=len(needed),passed=True);fields+=count;evidence.append(record)
        D.save_json(path,dict(signature=signature,result=record,fields=count))
        print('FEATURE_PREFIX',S.ft(cut),len(needed),'PASS',flush=True)
    # Replace suffix OHLC and tick volume. The entry quote is supplied separately and frozen.
    for cut in cuts[6::max(1,len(cuts)//3)]:
        k=bisect_right(times,cut-1);modified=m1[:k]+[(x[0],x[1]*2,x[2]*3,x[3]*.1,x[4]*2,x[5]*10) for x in m1[k:k+100]]
        mv=np.concatenate((vol[:k],np.full(min(100,len(m1)-k),1e9)))
        needed=[s for s in rows if s['entry_epoch']<=cut]
        got=F.build(modified,S.resample(modified,300),mv,needed)
        compare(got,[r for r in full if r['entry_epoch']<=cut])
    D.save_json(out/'feature_audit.json',dict(passed=True,cuts=evidence,feature_fields=fields,physical_prefix=True,
        future_poison_pass=True,seconds=time.perf_counter()-started))
    print('FEATURE_AUDIT_PASS',len(cuts),fields,flush=True)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['prepare','tick','audit']);parser.add_argument('--out',type=Path,default=OUT)
    args=parser.parse_args()
    {'prepare':prepare,'tick':tick,'audit':audit}[args.mode](args.out)


if __name__=='__main__':main()
