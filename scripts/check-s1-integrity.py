"""Read-only verification of the accepted S1 H50 baseline before/after Multi work."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LOCK=ROOT/'local/botvang3-m1/s1-integrity-lock.json'

def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''):digest.update(block)
    return digest.hexdigest()

def verify(lock):
    mismatches=[]
    for name,expected in lock['frozen_s1_paths'].items():
        path=Path(name)
        actual=sha(path) if path.is_file() else None
        if actual!=expected:mismatches.append(name)
    work=Path(lock['workspace']);repo=Path(lock['repository'])
    # The copied sources are inputs too: changes in a shadow checkout must be visible.
    copies=0
    for name,expected in lock['frozen_s1_paths'].items():
        p=Path(name)
        if p.is_relative_to(repo):
            rel=p.relative_to(repo)
            if rel.parts[0]=='mql5':
                copies+=1
                if not (work/rel).is_file() or sha(work/rel)!=expected:mismatches.append(str(work/rel))
    return {'passed':not mismatches,'baseline':lock['s1_baseline'],'checked_originals':len(lock['frozen_s1_paths']),
            'checked_copies':copies,'mismatches':mismatches}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path);args=parser.parse_args()
    result=verify(json.loads(LOCK.read_text(encoding='utf8')))
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        args.out.write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)
