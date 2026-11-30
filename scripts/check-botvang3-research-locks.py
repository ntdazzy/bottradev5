"""Verify preregistered S2/S3 rules and source data, without reading outcomes."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LOCKS=['60-s2-v1-lock.json','61-s3-v1-lock.json']


def sha(path):
    value=hashlib.sha256()
    with path.open('rb') as stream:
        for part in iter(lambda:stream.read(4*1024*1024),b''):value.update(part)
    return value.hexdigest()


def verify(root=ROOT):
    errors=[];versions=[];checked=set()
    for name in LOCKS:
        path=root/'docs/research'/name
        if not path.is_file() or not path.with_suffix('.sha256').is_file():
            errors.append('MISSING_LOCK:'+name);continue
        if sha(path)!=path.with_suffix('.sha256').read_text().strip():
            errors.append('LOCK_CHANGED:'+name);continue
        lock=json.loads(path.read_text(encoding='utf8'));versions.append(lock['version'])
        if lock['mode']!='SHADOW' or lock['planned_risk_R']!=1 or lock['management_common']['dca']:
            errors.append('UNSAFE_MODE:'+name)
        for source_key in ['spec','source_audit']:
            if source_key in lock:
                source=root/lock[source_key]
                if not source.is_file() or sha(source)!=lock[source_key+'_sha256']:
                    errors.append('SPEC_CHANGED:'+lock[source_key])
        for source,expected in lock['inputs'].items():
            if (source,expected) in checked:continue
            checked.add((source,expected))
            if not Path(source).is_file() or sha(Path(source))!=expected:
                errors.append('INPUT_CHANGED:'+Path(source).name)
    return {'passed':not errors,'errors':errors,'versions':versions,'input_files_checked':len(checked),'strategy_outcomes_opened':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path);args=parser.parse_args()
    result=verify()
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result,indent=2));raise SystemExit(0 if result['passed'] else 1)
