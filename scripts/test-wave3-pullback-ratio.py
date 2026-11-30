"""Formula/boundaries/invalids and causal feature regression tests for round 48."""
import unittest
import math
import importlib.util
from pathlib import Path
import wave3_pullback_ratio as P
import wave3_clean_signals as S

spec=importlib.util.spec_from_file_location('ratio_analysis',Path(__file__).with_name('analyze-wave3-pullback-ratio.py'))
A=importlib.util.module_from_spec(spec);spec.loader.exec_module(A)


class PullbackTests(unittest.TestCase):
    def test_formula_is_extension_not_whole_impulse(self):
        r=P.ratio(100,110,103,4)
        self.assertEqual(r['extension'],10);self.assertEqual(r['depth'],7)
        self.assertEqual(r['ratio'],.7);self.assertEqual(r['bin'],'B2')

    def test_every_exact_boundary(self):
        for value,label in ((.125,'B0'),(.25,'B1'),(.5,'B2'),(1,'B3'),(1.5,'B4'),(2,'B4')):
            self.assertEqual(P.ratio(0,16,16-value*16,1)['bin'],label)

    def test_both_sides_of_every_boundary(self):
        for i,value in enumerate(P.EDGES):
            self.assertEqual(P.ratio(0,16,16-(value-1e-7)*16,1)['bin'],'B'+str(i))
            self.assertEqual(P.ratio(0,16,16-(value+1e-7)*16,1)['bin'],'B'+str(i+1))

    def test_denominator_invalid_never_repaired(self):
        for h1 in (10,11):
            r=P.ratio(h1,10,9,1)
            self.assertEqual(r['bin'],'INVALID');self.assertEqual(r['invalid_reason'],'NONPOSITIVE_DENOMINATOR')

    def test_nonfinite_inputs(self):
        for x in (math.nan,math.inf,-math.inf):self.assertEqual(P.ratio(x,10,9,1)['bin'],'INVALID')

    def test_report46_nonstandard_eligibility_preserved(self):
        for l2,count,reason in ((11,2,'NONPOSITIVE_PULLBACK_DEPTH'),(10,2,'NONPOSITIVE_PULLBACK_DEPTH'),(9,0,'NONPOSITIVE_PULLBACK_DURATION')):
            r=P.ratio(8,10,l2,count);self.assertEqual(r['bin'],'INVALID');self.assertEqual(r['invalid_reason'],reason)

    def test_tiny_positive_denominator_not_clamped(self):
        r=P.ratio(10,10.001,9,2)
        self.assertEqual(r['bin'],'B4');self.assertGreater(r['ratio'],1000)

    def fixture(self):
        bars=[(i*300,100,110,90,100,0) for i in range(12)]
        events=[(1200,0,0,'H',100),(1500,0,1,'L',90),
                (1800,0,2,'H',110),(2100,0,3,'L',103)]
        s=dict(signal_id=f'BUY|{S.ft(900)}|{S.ft(2100)}',side='BUY',known_time=S.ft(2100),entry_epoch=2100,year='1970',entry_time=S.ft(2100))
        return bars,events,s

    def test_feature_stays_at_original_confirmation(self):
        bars,events,s=self.fixture();a=P.from_events(events,bars,[s])
        b=P.from_events(events+[(2400,0,4,'L',95),(2700,0,5,'H',200)],bars,[s])
        self.assertEqual(a,b);self.assertEqual(a[0]['ratio'],.7)
        self.assertLessEqual(a[0]['feature_known_time'],s['entry_epoch'])

    def test_unconfirmed_signal_is_not_created(self):
        bars,events,s=self.fixture()
        with self.assertRaises(AssertionError):P.from_events(events[:-1],bars,[s])

    def test_entry_before_anchor_confirmation_is_rejected(self):
        bars,events,s=self.fixture();s['entry_epoch']=2099
        with self.assertRaises(AssertionError):P.from_events(events,bars,[s])

    def test_outcomes_and_execution_cannot_change_ratio(self):
        bars,events,s=self.fixture();a=P.from_events(events,bars,[s])
        s.update(R=-999,MFE=999,MAE=999,entry=9000,spread=50)
        self.assertEqual(a,P.from_events(events,bars,[s]))

    def observations(self):
        values=[-1.,2.,-1.,.5]
        return [dict(signal_id=str(i),entry_ms=i*86400000,year='2023',R=v,status='TIMEOUT',
            bin='B2' if i%2==0 else 'B1',initial_stop=0,hit1_definite=int(v>=1),hit1_possible=int(v>=1),
            hit2=0,mfe_lower=max(0,v),mfe_upper=max(0,v),mae_lower=max(0,-v),mae_upper=max(0,-v),
            partial_R=0,runner_R=0,nonpartial_stop_R=0,nonpartial_timeout_R=v,timeout_R=v) for i,v in enumerate(values)]

    def test_empty_bin_is_not_zero_expectancy(self):
        r=A.stats([]);self.assertEqual(r['n'],0);self.assertIsNone(r['mean_R']);self.assertIsNone(r['initial_stop_rate'])

    def test_summary_components_and_chronological_drawdown(self):
        r=A.stats(self.observations())
        self.assertAlmostEqual(r['sum_R'],.5);self.assertEqual(r['closed_trade_DD_R'],1.)
        self.assertEqual(r['timeout_R'],r['sum_R']);self.assertEqual(r['median_R'],-.25)
        self.assertIsNone(r['mean_without_top5'])

    def test_groups_do_not_silently_remove_invalid_from_all_buy(self):
        rows=self.observations()+[dict(bin='INVALID')]
        self.assertEqual(len(A.group(rows,'ALL_BUY')),5)
        self.assertEqual(len(A.group(rows,'VALID_NON_B2')),2)

    def test_date_block_resampling_is_reproducible(self):
        rows=self.observations();a=A.group(rows,'B2');b=A.group(rows,'B1')
        self.assertEqual(A.bootstrap(a,b),A.bootstrap(a,b))


if __name__=='__main__':unittest.main(verbosity=2)
