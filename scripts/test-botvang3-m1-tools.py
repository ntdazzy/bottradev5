import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
def module(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/file)
    item=importlib.util.module_from_spec(spec);spec.loader.exec_module(item);return item
S=module('multi_scan','check-no-order-path.py')
I=module('s1_integrity','check-s1-integrity.py')

class StaticGuardTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.path=self.root/'mql5/Scripts/BotVang/MultiSelfTest.mq5';self.path.parent.mkdir(parents=True)
    def tearDown(self):self.temp.cleanup()
    def scan(self,text):self.path.write_text(text,encoding='utf8');return S.scan([self.path],self.root)
    def test_safe_contract_passes(self):self.assertTrue(self.scan('void OnStart() {}')['passed'])
    def test_direct_send_blocks(self):self.assertFalse(self.scan('void OnStart(){OrderSend(a,b);}')['passed'])
    def test_alias_cannot_hide_send(self):self.assertFalse(self.scan('#define DO OrderSend\nvoid OnStart(){DO(a,b);}')['passed'])
    def test_frozen_macro_override_blocks(self):self.assertFalse(self.scan('#define WAVE3_OBSERVE_ONLY 0\nvoid OnStart() {}')['passed'])
    def test_dynamic_external_path_blocks(self):self.assertFalse(self.scan('#import "helper.dll"\nvoid OnStart(){}')['passed'])
    def test_missing_include_is_not_pass(self):self.assertFalse(self.scan('#include <Trade/Trade.mqh>\nvoid OnStart(){}')['passed'])
    def test_execution_module_cannot_hide_in_dependency(self):
        p=self.root/'mql5/Include/BotVang/Wave3Demo/Types.mqh';p.parent.mkdir(parents=True);p.write_text('// no direct call yet')
        self.assertFalse(self.scan('#include <BotVang/Wave3Demo/Types.mqh>\nvoid OnStart(){}')['passed'])
    def test_duplicate_guards_block(self):
        base=self.root/'mql5/Include/BotVang/Multi';base.mkdir(parents=True)
        for name in ['A','B']:(base/(name+'.mqh')).write_text('#ifndef BOTVANG_MULTI_SAME\n#define BOTVANG_MULTI_SAME\n#endif\n')
        self.assertFalse(self.scan('#include <BotVang/Multi/A.mqh>\n#include <BotVang/Multi/B.mqh>\nvoid OnStart(){}')['passed'])
    def test_real_s1_and_copies_unchanged(self):
        self.assertTrue(I.verify(json.loads(I.LOCK.read_text()))['passed'])
    def test_integrity_detects_changed_file(self):
        p=self.root/'fixture.mqh';p.write_text('before');digest=I.sha(p)
        lock={'s1_baseline':'fixture','frozen_s1_paths':{str(p):digest},'workspace':str(self.root/'workspace'),'repository':str(self.root/'repo')}
        self.assertTrue(I.verify(lock)['passed']);p.write_text('after');self.assertFalse(I.verify(lock)['passed'])

if __name__=='__main__':unittest.main(verbosity=2)
