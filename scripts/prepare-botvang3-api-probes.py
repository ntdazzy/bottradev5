"""Mechanical, test-only API injection into sealed source; never edits S1.

No macros, production dependency changes or hand-maintained algorithm copies.
The generated class names and API calls are the only substitutions.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'local/botvang3-m1/workspace'
OUTPUT = WORK / 'mql5/Include/BotVang/Multi/Test'


def method(text, signature):
    start = text.index(signature)
    brace = text.index('{', start)
    depth = 0
    for match in re.finditer(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|[{}]', text[brace:]):
        if match[0] == '{':
            depth += 1
        elif match[0] == '}':
            depth -= 1
            if depth == 0:
                return text[start:brace + match.end()]
    raise ValueError('Unbalanced sealed method')


def substitute(text):
    for source, replacement in [('CopyRates', 'Bv3ApiRates'), ('CopyTicksRange', 'Bv3ApiTicks'),
                                ('SymbolInfoTick', 'Bv3ApiLatest'), ('SymbolInfoDouble', 'Bv3ApiPoint')]:
        text = re.sub(r'\b' + source + r'(?=\s*\()', replacement, text)
    return text


def expected():
    session = ROOT / 'mql5/Include/BotVang/Wave3/Session.mqh'
    runtime = ROOT / 'mql5/Include/BotVang/Wave3Demo/Runtime.mqh'
    original = session.read_text(encoding='utf8')
    body = original[original.index('class W3Session'):original.rindex('#endif')].strip()
    body = re.sub(r'\bW3Session\b', 'Bv3SessionProbe', body)
    refresh = method(runtime.read_text(encoding='utf8'), 'virtual bool RefreshBars')
    prefix = '#include "ApiFixture.mqh"\n#include "../../Wave3/State.mqh"\n'
    generated = {
        'SessionProbe.generated.mqh': '#ifndef BOTVANG_MULTI_SESSION_PROBE_MQH\n#define BOTVANG_MULTI_SESSION_PROBE_MQH\n' + prefix + substitute(body) + '\n#endif\n',
        'RuntimeBarsProbe.generated.mqh': '#ifndef BOTVANG_MULTI_RUNTIME_BARS_PROBE_MQH\n#define BOTVANG_MULTI_RUNTIME_BARS_PROBE_MQH\n' + prefix + '''class Bv3RuntimeBarsProbe
  {
private:
   bool Fail(const string code,const string detail){healthy=false;status=code;return false;}
public:
   W3Engine engine;
   W3State sim_state;
   bool healthy;
   string status;
   Bv3RuntimeBarsProbe(){healthy=true;status="STARTING";}
   ''' + substitute(refresh) + '\n  };\n#endif\n',
    }
    info = {'purpose': 'TEST_ONLY_SOURCE_EQUIVALENT_API_INJECTION_NOT_A_BROKER_OUTAGE',
            'sources': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in (session, runtime)},
            'substitutions': ['class/constructor W3Session -> Bv3SessionProbe',
                              'CopyRates/CopyTicksRange/SymbolInfoTick/SymbolInfoDouble -> controlled test APIs'],
            'generated': {name: hashlib.sha256(text.encode()).hexdigest() for name, text in generated.items()}}
    return generated, info


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    generated, info = expected()
    if args.check:
        for name, text in generated.items():
            if not (OUTPUT / name).is_file() or (OUTPUT / name).read_bytes() != text.encode():
                raise SystemExit('STALE_OR_EDITED_PROBE: ' + name)
    else:
        OUTPUT.mkdir(parents=True, exist_ok=True)
        for name, text in generated.items():
            (OUTPUT / name).write_bytes(text.encode())
        (ROOT / 'local/botvang3-m1/m2-api-probes.json').write_text(json.dumps(info, indent=2), encoding='utf8')
    print(json.dumps({'passed': True, 'generated_files': len(generated), 'check_only': args.check}))
