import csv
import importlib.util
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

spec = importlib.util.spec_from_file_location('parity', Path(__file__).with_name('compare-s1-shadow-parity.py'))
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)


class ParityTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.base, self.shadow = self.root / 'base', self.root / 'shadow'
        signal = {'schema': 'fixture', 'signal_id': 'BUY|test', 'side': 'BUY', 'known_time': '1000',
                  'entry_ms': '1000123', 'selected': '1', 'canonical': '1', 'END': 'END'}
        for prefix in ('h1', 'h2', 'l1', 'l2', 'stop'):
            signal[prefix + '_formed'], signal[prefix + '_known'] = '100', '500'
        basket = {'signal_id': signal['signal_id'], 'side': 'BUY', 'R': '1.25', 'END': 'END'}
        event = {'signal_id': signal['signal_id'], 'event': 'TP2', 'END': 'END'}
        for root in (self.base, self.shadow):
            folder = root / 'simulation'
            folder.mkdir(parents=True)
            for name, item in [('signals.csv', signal), ('baskets.csv', basket), ('events.csv', event)]:
                self.write(folder / name, [item])
            (folder / 'quotes.bin').write_bytes(bytes(24 * 3))
            (folder / 'bars_m1.bin').write_bytes(bytes(56 * 3))
            (folder / 'state.json').write_text(json.dumps({'schema': 'fixture', 'symbol': 'XAUUSDm', 'seed_sha256': 'same',
                'start_ms': 1, 'last_raw_ms': 100, 'same_ms_count': 1, 'fingerprint': 'same', 'basket': {}, 'processed_quotes': 3, 'complete': True}))
        for original, shared in [('signals.csv', 'signals.csv'), ('baskets.csv', 'positions.csv'), ('events.csv', 'events.csv')]:
            items = P.rows(self.shadow / 'simulation' / original)
            self.write(self.shadow / 'shared' / shared, [dict(strategy_id='S1_WAVE3_FROZEN',
                       strategy_version='WAVE3-SETUP1-DEMO-4-H50', setup_id='S1|' + x['signal_id'], **x) for x in items])

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def write(path, items):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('w', encoding='utf8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(items[0]), delimiter=';')
            writer.writeheader()
            writer.writerows(items)

    def result(self):
        return P.compare(self.base, self.shadow)

    def test_identical_passes(self):
        self.assertTrue(self.result()['passed'])

    def test_changed_payoff_fails(self):
        path = self.shadow / 'simulation/baskets.csv'
        items = P.rows(path)
        items[0]['R'] = '1.4'
        self.write(path, items)
        self.assertFalse(self.result()['passed'])

    def test_missing_tick_fails(self):
        (self.shadow / 'simulation/quotes.bin').write_bytes(b'different')
        self.assertFalse(self.result()['passed'])

    def test_duplicate_shared_signal_fails(self):
        path = self.shadow / 'shared/signals.csv'
        items = P.rows(path)
        self.write(path, items * 2)
        self.assertFalse(self.result()['passed'])

    def test_wrong_strategy_fails(self):
        path = self.shadow / 'shared/signals.csv'
        items = P.rows(path)
        items[0]['strategy_id'] = 'S2_WAVE3_NEXT'
        self.write(path, items)
        self.assertFalse(self.result()['passed'])

    def test_wrong_state_fails(self):
        (self.shadow / 'simulation/state.json').write_text('{"fingerprint":"wrong"}')
        self.assertFalse(self.result()['passed'])

    def test_drawdown_starts_at_zero(self):
        self.assertEqual(P.stats([{'R': '-1'}, {'R': '2'}, {'R': '-3'}])['drawdown_R'], 3)

    def test_two_incomplete_states_do_not_pass(self):
        for root in (self.base, self.shadow):
            (root / 'simulation/state.json').write_text('{"complete":false}')
        self.assertFalse(self.result()['passed'])

    @unittest.skipUnless(P.os.name == 'nt', 'Windows terminal guard')
    def test_active_test_terminal_blocks_comparison(self):
        with patch.object(P.subprocess, 'run') as run:
            run.return_value.stdout = '1\n'
            with self.assertRaisesRegex(RuntimeError, 'TEST_STILL_RUNNING'):
                P.require_idle_test_terminal()


if __name__ == '__main__':
    unittest.main(verbosity=2)
