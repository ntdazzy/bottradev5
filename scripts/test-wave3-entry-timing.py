"""Early-entry causality tests; final pivots are never an E1/E2 prerequisite."""
import unittest
import importlib.util
from pathlib import Path
import numpy as np
import wave3_entry_timing as T
import wave3_clean_signals as S
import wave3_clean_engine as E


def series(highs,lows):
    return [(i*300,(h+l)/2,h,l,(h+l)/2,0,i,i) for i,(h,l) in enumerate(zip(highs,lows))]


class TimingTests(unittest.TestCase):
    def driver(self):
        path=Path(__file__).with_name('research-wave3-entry-timing.py')
        spec=importlib.util.spec_from_file_location('timing_test_driver',path)
        driver=importlib.util.module_from_spec(spec);spec.loader.exec_module(driver)
        return driver

    def test_prefix_expired_ambiguity_releases_basket(self):
        driver=self.driver()
        rows=[dict(signal_id='a',status='AMBIGUOUS',exit_ms=10,release_ms=1000),
              dict(signal_id='b',status='STOP',exit_ms=3000,release_ms=3000)]
        signals={'a':{'entry_epoch':0},'b':{'entry_epoch':2}}
        selected=driver.select_prefix_baskets(rows,signals,4)
        self.assertEqual([r['signal_id'] for r in selected],['a','b'])
        self.assertEqual([r['signal_id'] for r in driver.select_prefix_baskets(rows,signals,1)],['a'])

    def test_scalar_prefix_comparison_keeps_tolerance_and_rejects_real_change(self):
        driver=self.driver()
        a=[dict(signal_id='a',value=1.,optional=float('nan'),side='BUY')]
        b=[dict(signal_id='a',value=1.+1e-10,optional=float('nan'),side='BUY')]
        self.assertEqual(driver.compare_prefix_signals(a,b),driver.D.compare_signals(a,b))
        b[0]['value']=1.001
        with self.assertRaises(AssertionError):driver.compare_prefix_signals(a,b)
        with self.assertRaises(AssertionError):driver.D.compare_signals(a,b)

    def test_break_diagnostic_does_not_use_timeout_minute_future(self):
        driver=self.driver()
        s=dict(signal_id='BUY',setup_id='BUY',side='BUY',year='1970',entry_time='1970.01.01 00:00:00',
               entry_epoch=0,m1_entry_idx=0,m5_pivot_idx=0,variant='E1',candidate_status='EARLY_UNCONFIRMED',
               prev_same_pivot=99.1,risk_price=1,atr14=1)
        pos=E.Position(1,0,100,99);pos.close(86400000,100.5,'TIMEOUT')
        bars=[(0,100,100.2,99.8,100,0),(86400,100.5,110,90,100,0)]
        r=driver.augment(s,pos,[0,86400],series([102]*4,[98]*4),'M1',bars=bars)
        self.assertEqual(r['break_structure'],0)
        self.assertEqual(r['R'],.5)

    def test_early_candidate_that_never_confirms(self):
        b=series([20]*7,[12,11,10,9,10,8,10])
        self.assertEqual(T.candidate_sides(b,[],3,1),["L"])
        self.assertEqual(T.candidate_sides(b,[],3,2),[])
        self.assertEqual(T.candidate_sides(b,[],3,3),[])

    def test_two_right_bars_can_fail_on_third(self):
        b=series([20]*7,[12,11,10,9,10,11,8])
        self.assertEqual(T.candidate_sides(b,[],3,2),["L"])
        self.assertEqual(T.candidate_sides(b,[],3,3),[])

    def test_future_changes_cannot_change_e1(self):
        b=series([20]*7,[12,11,10,9,10,11,12])
        c=series([20]*7,[12,11,10,9,10,-100,-200])
        self.assertEqual(T.candidate_sides(b,[],3,1),T.candidate_sides(c,[],3,1))
        self.assertNotEqual(T.candidate_sides(b,[],3,3),T.candidate_sides(c,[],3,3))

    def test_provisional_does_not_pollute_confirmed_state(self):
        state=T.Structure()
        for x in [(100,0,0,"L",10),(200,0,1,"H",20),(300,0,2,"L",12),(400,0,3,"H",23)]:
            state.accept(x)
        before=(state.view.copy(),state.highs.copy(),state.lows.copy())
        tmp=state.provisional((500,0,4,"L",14))
        self.assertEqual(tmp.lows[-1][4],14)
        self.assertEqual((state.view,state.highs,state.lows),before)

    def test_candidate_replacement_matches_family_b_rules(self):
        state=T.Structure()
        for x in [(100,0,0,"L",10),(200,0,1,"H",20),(300,0,2,"L",12),(400,0,3,"H",23),(500,0,4,"L",15)]:
            state.accept(x)
        self.assertIsNone(state.provisional((600,0,5,"L",16)))
        self.assertEqual(state.provisional((600,0,5,"L",14)).lows[-2][4],12)

    def test_sell_mirror(self):
        b=series([20]*7,[12,11,10,9,10,11,12])
        mirrored=series([40-x[3] for x in b],[40-x[2] for x in b])
        for k in (1,2,3):
            self.assertEqual(T.candidate_sides(b,[],3,k),["L"])
            self.assertEqual(T.candidate_sides(mirrored,[],3,k),["H"])

    def test_left_three_required_and_equal_right_rejected(self):
        b=series([20]*7,[12,11,10,9,9,11,12])
        self.assertEqual(T.candidate_sides(b,[],2,1),[])
        self.assertEqual(T.candidate_sides(b,[],3,1),[])

    def test_full_e3_and_prefix_all_variants_on_synthetic_history(self):
        rng=np.random.default_rng(44)
        c=200+np.cumsum(rng.normal(0,2,480)); h=c+rng.uniform(.1,1,480);l=c-rng.uniform(.1,1,480)
        bars=[]
        for i in range(len(c)):
            for k in range(5):bars.append((i*300+k*60,c[i],h[i],l[i],c[i],.1))
        b=S.resample(bars,300);full=T.build(bars,b)
        expected,_=S.build_signals(bars,b)
        self.assertEqual({r['signal_id'] for r in full if r['variant']=='E3'}, {r['signal_id'] for r in expected})
        self.assertTrue(any(r['variant']=='E1' for r in full))
        for cut in (25000,67000,100000):
            pre=[r for r in bars if r[0]<=cut]
            pb=[r for r in S.resample(pre,300) if r[0]+300<=cut]
            result=T.build(pre,pb)
            expected=[r for r in full if r['decision_epoch']<=cut and r['entry_epoch']<=cut]
            self.assertEqual(result,expected)
            self.assertTrue(all(r['prior_same_known']<=r['decision_epoch'] and r['prior_opposite_known']<=r['decision_epoch'] for r in result))


if __name__=="__main__":unittest.main(verbosity=2)
