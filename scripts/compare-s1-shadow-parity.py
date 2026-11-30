"""Compare the sealed H50 simulation and its shadow adapter, not broker fills."""
import argparse
import csv
import hashlib
import json
import os
import subprocess
from pathlib import Path


def require_idle_test_terminal():
    """Never compare files while the isolated terminal is still appending."""
    if os.name != 'nt':
        return
    terminal = Path(__file__).resolve().parents[1] / 'local/wave3-demo-55/terminal/terminal64.exe'
    literal = str(terminal).replace("'", "''")
    command = "@(Get-Process terminal64 -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq '" + literal + "'}).Count"
    result = subprocess.run(['powershell', '-NoProfile', '-Command', command], capture_output=True, text=True, check=True)
    if result.stdout.strip() != '0':
        raise RuntimeError('TEST_STILL_RUNNING: wait for the isolated terminal to finish')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter=';'))


def stats(items):
    values = [float(x['R']) for x in items if x['R'] not in ('', 'NA', 'null')]
    total = peak = dd = 0.0
    for value in values:
        total += value
        peak = max(peak, total)
        dd = max(dd, peak - total)
    return {'n': len(values), 'total_R': total, 'mean_R': total / len(values) if values else None, 'drawdown_R': dd}


def compare(baseline, shadow):
    base, trial = Path(baseline) / 'simulation', Path(shadow) / 'simulation'
    errors, files, data = [], {}, {}
    for name in ('signals.csv', 'events.csv', 'baskets.csv', 'quotes.bin', 'bars_m1.bin'):
        a, b = base / name, trial / name
        if not a.is_file() or not b.is_file():
            errors.append('MISSING_FILE:' + name)
            continue
        hashes = [digest(a), digest(b)]
        files[name] = {'equal': hashes[0] == hashes[1], 'sha256': hashes}
        if hashes[0] != hashes[1]:
            errors.append('CONTENT_MISMATCH:' + name)
        if name.endswith('.csv'):
            data[name] = rows(b)
    a = json.loads((base / 'state.json').read_text(encoding='utf-8-sig'))
    b = json.loads((trial / 'state.json').read_text(encoding='utf-8-sig'))
    fields = ('schema', 'symbol', 'seed_sha256', 'start_ms', 'processed_quotes', 'last_raw_ms',
              'same_ms_count', 'fingerprint', 'basket', 'complete')
    for label, state, folder in (('baseline', a, base), ('shadow', b, trial)):
        if any(key not in state for key in fields) or state.get('complete') is not True:
            errors.append('INVALID_STATE:' + label)
        elif (folder / 'quotes.bin').stat().st_size != state['processed_quotes'] * 24:
            errors.append('INCOMPLETE_QUOTES:' + label)
    state_diff = [key for key in fields if a.get(key) != b.get(key)]
    if state_diff:
        errors.append('STATE_MISMATCH:' + ','.join(state_diff))
    shared_counts = {}
    for original, shared in (('signals.csv', 'signals.csv'), ('baskets.csv', 'positions.csv'), ('events.csv', 'events.csv')):
        path = Path(shadow) / 'shared' / shared
        if not path.is_file():
            errors.append('SHARED_MISSING:' + shared)
            continue
        mapped, source = rows(path), data.get(original, [])
        shared_counts[shared] = len(mapped)
        if len(mapped) != len(source):
            errors.append('SHARED_COUNT:' + shared)
        for index, (raw, item) in enumerate(zip(source, mapped)):
            identity = (item.pop('strategy_id', None), item.pop('strategy_version', None), item.pop('setup_id', None))
            expected = ('S1_WAVE3_FROZEN', 'WAVE3-SETUP1-DEMO-4-H50', 'S1|' + raw['signal_id'])
            if identity != expected or item != raw:
                errors.append(f'SHARED_MAPPING:{shared}:{index}')
                break
    signals = data.get('signals.csv', [])
    for index, signal in enumerate(signals):
        decision = int(signal['entry_ms'])
        if int(signal['known_time']) * 1000 > decision:
            errors.append(f'LOOKAHEAD:{index}')
        if signal['selected'] == '1':
            for prefix in ('h1', 'h2', 'l1', 'l2', 'stop'):
                if not 0 < int(signal[prefix + '_formed']) <= int(signal[prefix + '_known']) <= decision / 1000:
                    errors.append(f'PIVOT_TIME:{index}:{prefix}')
    baskets = data.get('baskets.csv', [])
    return {'passed': not errors, 'errors': errors, 'comparison': 'SIMULATION_H50_NOT_BROKER_EXECUTION',
            'files': files, 'state_differences': state_diff, 'processed_quotes': b.get('processed_quotes'),
            'signals': len(signals), 'canonical': sum(x['canonical'] == '1' for x in signals),
            'selected': sum(x['selected'] == '1' for x in signals), 'events': len(data.get('events.csv', [])),
            'shared_rows': shared_counts, 'statistics': {side: stats([x for x in baskets if side == 'ALL' or x['side'] == side])
                                                        for side in ('ALL', 'BUY', 'SELL')}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--shadow', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    require_idle_test_terminal()
    result = compare(args.baseline, args.shadow)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding='utf8')
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['passed'] else 1)
