"""Field-by-field parity with explicit missing/extra/duplicate failures."""
import argparse
import csv
import json
from pathlib import Path
import math


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))


def compare(expected,actual,keys,atol=1e-8,rtol=1e-10):
    a={};b={};duplicates=[]
    for label,rows,dest in [('python',expected,a),('mql5',actual,b)]:
        for row in rows:
            key=tuple(row[k] for k in keys)
            if key in dest:duplicates.append(dict(source=label,key=key))
            dest[key]=row
    diffs=[];matched=0
    for key in sorted(a.keys()&b.keys()):
        bad=False
        for col,value in a[key].items():
            av=b[key].get(col,'<MISSING_FIELD>')
            if av==value:continue
            numeric=False
            try:
                x,y=float(value),float(av)
                numeric=math.isfinite(x) and math.isfinite(y) and abs(x-y)<=atol+rtol*max(abs(x),abs(y))
                # Discrete decisions, IDs and millisecond timestamps must match exactly.
                if col.endswith('_ms') or col.endswith('_time') or col.endswith('_known') or col.endswith('_formed') or col in ('selected','canonical','family_a','family_b','b2','v2') or col.endswith('_pass'):
                    numeric=x==y
            except ValueError:pass
            if not numeric:diffs.append(dict(key='|'.join(key),field=col,python=value,mql5=av));bad=True
        if not bad:matched+=1
    return dict(matched=matched,mismatched=len(a.keys()&b.keys())-matched,missing_mql5=['|'.join(x) for x in sorted(a.keys()-b.keys())],
        missing_python=['|'.join(x) for x in sorted(b.keys()-a.keys())],duplicates=duplicates,field_differences=diffs,
        expected=len(a),actual=len(b),percent=100*matched/len(a) if a else None)


def run(python,mql5,out):
    out.mkdir(parents=True,exist_ok=True);report={};all_diffs=[]
    for table,key in [('signals','signal_id'),('baskets','signal_id'),('events','event_id')]:
        expected=read(python/(table+'.csv'));actual=read(mql5/(table+'.csv'))
        if table=='signals':actual=[r for r in actual if r.get('canonical')=='1']
        r=compare(expected,actual,[key]);diffs=r.pop('field_differences');report[table]=r
        all_diffs.extend(dict(table=table,**d) for d in diffs)
    passed=all(r['mismatched']==0 and not r['missing_mql5'] and not r['missing_python'] and not r['duplicates'] for r in report.values())
    report['passed']=passed;report['atol']=1e-8;report['rtol']=1e-10
    (out/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    with (out/'field_differences.csv').open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['table','key','field','python','mql5'],delimiter=';');writer.writeheader();writer.writerows(all_diffs)
    print(json.dumps({k:{kk:vv for kk,vv in v.items() if kk not in ['missing_python','missing_mql5','duplicates']} if isinstance(v,dict) else v for k,v in report.items()},indent=2))
    if not passed:raise SystemExit(1)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--python',type=Path,required=True);parser.add_argument('--mql5',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();run(args.python,args.mql5,args.out)
