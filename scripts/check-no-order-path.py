"""Static dependency scan of NEW Multi code. Frozen S1 execution is not in scope."""
import argparse
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'local/botvang3-m1/workspace'
FORBIDDEN=re.compile(r'\b(?:OrderSend(?:Async)?|CTrade|PositionOpen|PositionClose|PositionModify|OrderOpen|OrderModify|OrderDelete|WebRequest|ShellExecute\w*)\b|#\s*(?:import|resource)\b')

def code_only(text):
    # Preserve quoted text while stripping comments (URLs/string literals may contain //).
    pattern=r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/'
    return re.sub(pattern,lambda m:'' if m.group(0).startswith(('//','/*')) else m.group(0),text)

def scan(entrypoints,workspace):
    workspace=Path(workspace).resolve();mql=workspace/'mql5';pending=list(map(Path,entrypoints));seen=set();guards={};issues=[];dependencies={}
    while pending:
        p=pending.pop().resolve()
        if p in seen:continue
        seen.add(p)
        if not p.is_relative_to(mql) or not p.is_file():issues.append({'file':str(p),'reason':'UNAPPROVED_DEPENDENCY'});continue
        rel=p.relative_to(mql).as_posix();text=code_only(p.read_text(encoding='utf-8-sig'))
        if 'wave3demo/' in rel.lower():issues.append({'file':rel,'reason':'EXECUTION_DEPENDENCY'})
        if FORBIDDEN.search(text):issues.append({'file':rel,'reason':'ORDER_OR_EXTERNAL_PATH'})
        is_new='/Multi/' in '/'+rel or '/StrategyS' in '/'+rel or p.name.startswith(('Multi','BotVang3'))
        if is_new:
            for macro,value in re.findall(r'^\s*#define\s+(\w+)([^\r\n]*)',text,re.M):
                if macro.startswith(('W3','WAVE3_')) or value.strip():issues.append({'file':rel,'reason':'MACRO_OVERRIDE_OR_ALIAS'})
            if re.search(r'\b(?:class|struct|enum)\s+(?:W3|WAVE3_)',text):issues.append({'file':rel,'reason':'FROZEN_NAME_REUSE'})
            if p.suffix=='.mqh':
                g=re.search(r'^\s*#ifndef\s+(BOTVANG_MULTI_\w+)\s*\n\s*#define\s+\1\s*$',text,re.M)
                if not g:issues.append({'file':rel,'reason':'MISSING_NEW_GUARD'})
                elif g[1] in guards:issues.append({'file':rel,'reason':'DUPLICATE_INCLUDE_GUARD'})
                else:guards[g[1]]=rel
        dependencies[p]=[]
        for bracket,name in re.findall(r'#include\s*([<"])([^>"]+)[>"]',text):
            name=name.replace('\\','/')
            target=mql/'Include'/name if bracket=='<' else p.parent/name
            dependencies[p].append(target.resolve())
            pending.append(target)
    # Controlled APIs may be used by Scripts only, never by the shadow EA.
    production=[Path(p).resolve() for p in entrypoints if 'experts' in [s.lower() for s in Path(p).parts]];visited=set()
    while production:
        p=production.pop()
        if p in visited:continue
        visited.add(p)
        if 'test' in [s.lower() for s in p.parts]:issues.append({'file':str(p),'reason':'TEST_DEPENDENCY_IN_EA'})
        production.extend(dependencies.get(p,[]))
    return {'passed':not issues,'files':len(seen),'issues':issues}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path);args=parser.parse_args()
    entries=list((WORK/'mql5/Scripts/BotVang').glob('Multi*.mq5'))+list((WORK/'mql5/Experts/BotVang').glob('BotVang3*.mq5'))
    result=scan(entries,WORK) if entries else {'passed':False,'files':0,'issues':[{'reason':'NO_ENTRYPOINT'}]}
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result,indent=2));raise SystemExit(0 if result['passed'] else 1)
