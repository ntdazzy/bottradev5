"""Use the actual version-3 recovery evidence to test activation rejection paths."""
import copy
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('qualify',ROOT/'scripts/prepare-wave3-demo-enable.py')
Q=importlib.util.module_from_spec(spec)
spec.loader.exec_module(Q)
CANDIDATE=Q.read(ROOT/'local/wave3-h50-57/candidate-build.json')
EVIDENCE=Q.COMMON/'Wave3/demo_live_tests/h50_57_v1'

class QualificationTest(unittest.TestCase):
    def test_exact_build_passes(self):
        _,cases,files=Q.verify(EVIDENCE,CANDIDATE['source_hash'])
        self.assertEqual(len(cases),4)
        self.assertEqual(len(files),15)
    def rejects(self,name,field,value):
        original=Q.read
        def changed(path):
            data=copy.deepcopy(original(path))
            if path.name==name:data[field]=value
            return data
        with patch.object(Q,'read',side_effect=changed):
            with self.assertRaises(AssertionError):Q.verify(EVIDENCE,CANDIDATE['source_hash'])
    def test_old_version_rejected(self):self.rejects('A_before.json','version','WAVE3-SETUP1-DEMO-2')
    def test_wrong_source_rejected(self):self.rejects('C_after.json','source_hash','0'*64)
    def test_changed_volume_rejected(self):self.rejects('D_after.json','volume',.07)
    def test_wrong_account_rejected(self):self.rejects('B_after.json','account_key','other')
    def test_tester_is_not_live_recovery(self):self.rejects('A_after.json','tester',1)
    def test_failed_case_rejected(self):self.rejects('cleanup.json','passed',False)

if __name__=='__main__':unittest.main(verbosity=2)
