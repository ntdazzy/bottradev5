import importlib.util
from pathlib import Path
import unittest
import re

ROOT = Path(__file__).resolve().parents[1]


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / filename)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


P = load('probes', 'prepare-botvang3-api-probes.py')
S = load('static', 'check-no-order-path.py')


class ProbesTest(unittest.TestCase):
    def test_generated_files_exact(self):
        generated, info = P.expected()
        self.assertEqual(len(info['sources']), 2)
        for name, text in generated.items():
            self.assertEqual((P.OUTPUT / name).read_bytes(), text.encode())

    def test_session_body_roundtrip_is_sealed_source(self):
        generated, _ = P.expected()
        body = generated['SessionProbe.generated.mqh']
        body = body[body.index('class Bv3SessionProbe'):body.rindex('#endif')].strip()
        for new, old in [('Bv3SessionProbe', 'W3Session'), ('Bv3ApiRates', 'CopyRates'),
                         ('Bv3ApiTicks', 'CopyTicksRange'), ('Bv3ApiLatest', 'SymbolInfoTick'),
                         ('Bv3ApiPoint', 'SymbolInfoDouble')]:
            body = re.sub(r'\b' + new + r'\b', old, body)
        raw = (ROOT / 'mql5/Include/BotVang/Wave3/Session.mqh').read_text()
        self.assertEqual(body, raw[raw.index('class W3Session'):raw.rindex('#endif')].strip())

    def test_runtime_refresh_roundtrip_is_sealed_source(self):
        generated, _ = P.expected()
        body = P.method(generated['RuntimeBarsProbe.generated.mqh'], 'virtual bool RefreshBars')
        body = body.replace('Bv3ApiRates(', 'CopyRates(').replace('Bv3ApiPoint(', 'SymbolInfoDouble(')
        raw = (ROOT / 'mql5/Include/BotVang/Wave3Demo/Runtime.mqh').read_text()
        self.assertEqual(body, P.method(raw, 'virtual bool RefreshBars'))

    def test_current_ea_never_reaches_probe(self):
        path = P.WORK / 'mql5/Experts/BotVang/BotVang3Shadow.mq5'
        self.assertTrue(S.scan([path], P.WORK)['passed'])

    def test_probe_is_valid_for_script_only(self):
        path = P.WORK / 'mql5/Scripts/BotVang/MultiApiFailureTest.mq5'
        self.assertTrue(S.scan([path], P.WORK)['passed'])

    def test_ea_cannot_import_test_fixture(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / 'mql5/Experts/BotVang/BotVang3Test.mq5'
            helper = root / 'mql5/Include/BotVang/Multi/Test/Probe.mqh'
            script.parent.mkdir(parents=True)
            helper.parent.mkdir(parents=True)
            script.write_text('#include <BotVang/Multi/Test/Probe.mqh>\n')
            helper.write_text('#ifndef BOTVANG_MULTI_PROBE\n#define BOTVANG_MULTI_PROBE\n#endif\n')
            self.assertIn('TEST_DEPENDENCY_IN_EA', [x['reason'] for x in S.scan([script], root)['issues']])


if __name__ == '__main__':
    unittest.main(verbosity=2)
