"""Round 49 formula, volume aggregation, exact bins and read-boundary tests."""
import unittest
import importlib.util
from pathlib import Path
import numpy as np
import wave3_breakout_volume as F
import wave3_clean_signals as S

spec=importlib.util.spec_from_file_location('volume_analysis',Path(__file__).with_name('analyze-wave3-breakout-volume.py'))
A=importlib.util.module_from_spec(spec);spec.loader.exec_module(A)


class BreakoutVolumeTests(unittest.TestCase):
    def test_ratio_uses_exact_previous20_and_excludes_current(self):
        vol=np.array([9999.]+[100.]*20+[150.,9000.])
        r=F.volume_ratio(vol,21)
        self.assertEqual(r['reference_count'],20);self.assertEqual(r['reference_mean'],100)
        self.assertEqual(r['break_tick_volume_ratio'],1.5);self.assertEqual(r['bin'],'V4')

    def test_aggregation_is_bar_tick_volume_not_raw_quotes(self):
        bars=[(i*60,100,101,99,100,0) for i in range(10)]
        m5=S.resample(bars,300);volumes=np.arange(1,11,dtype=float)
        self.assertEqual(F.OLD.volume_m5(m5,volumes).tolist(),[15,40])

    def test_aggregation_does_not_interpolate_missing_minutes(self):
        bars=[(0,100,101,99,100,0),(120,100,101,99,100,0),(300,100,101,99,100,0)]
        self.assertEqual(F.OLD.volume_m5(S.resample(bars,300),np.array([5.,7.,11.])).tolist(),[12,11])

    def test_aggregation_missing_value_marks_entire_m5(self):
        bars=[(i*60,100,101,99,100,0) for i in range(10)]
        vol=np.ones(10);vol[2]=np.nan
        got=F.OLD.volume_m5(S.resample(bars,300),vol)
        self.assertTrue(np.isnan(got[0]));self.assertEqual(got[1],5)

    def test_all_exact_boundaries_and_neighbors(self):
        for i,edge in enumerate(F.EDGES):
            self.assertEqual(F.label(edge-1e-10),'V'+str(i))
            self.assertEqual(F.label(edge),'V'+str(i+1))
            self.assertEqual(F.label(edge+1e-10),'V'+str(i+1))

    def test_insufficient_reference_volume(self):
        self.assertEqual(F.volume_ratio(np.ones(20),19)['bin'],'MISSING')

    def test_missing_reference_or_breakout_volume(self):
        for index in (0,19,20):
            v=np.ones(21);v[index]=np.nan
            self.assertEqual(F.volume_ratio(v,20)['bin'],'MISSING')

    def test_nonpositive_denominator_is_not_repaired(self):
        v=np.zeros(21);v[-1]=100
        self.assertEqual(F.volume_ratio(v,20)['missing_reason'],'NONPOSITIVE_REFERENCE_MEAN')

    def test_zero_current_volume_preserves_source_semantics(self):
        v=np.ones(21);v[-1]=0
        self.assertEqual(F.volume_ratio(v,20)['break_tick_volume_ratio'],0)
        self.assertEqual(F.volume_ratio(v,20)['bin'],'V0')

    def test_future_volume_cannot_change_ratio(self):
        v=np.arange(1,26,dtype=float)
        self.assertEqual(F.volume_ratio(v,20),F.volume_ratio(v[:21],20))
        changed=v.copy();changed[21:]=1e9
        self.assertEqual(F.volume_ratio(v,20),F.volume_ratio(changed,20))

    def fixture(self):
        bars=[(i*300,100,101,99,100,0) for i in range(35)]
        bars[24]=(7200,100,105,99,101,0)
        # L1 known before H1, H2 after first break, L2 known at 9900.
        anchors=((6900,0,19,'L',95),(9900,0,29,'L',100),
                 (7200,0,20,'H',103),(9300,0,27,'H',110))
        signal=dict(signal_id='s',side='BUY',known_time=S.ft(9900),entry_epoch=9900,year='1970',entry_time=S.ft(9900))
        return bars,anchors,signal

    def test_first_wick_break_keeps_original_definition(self):
        bars,a,s=self.fixture();times=[x[0] for x in bars]
        k=F.breakout_index(bars,times,a[0],a[2],a[3],9900)
        self.assertEqual(k,24)
        row=F.from_anchors(s,bars,np.ones(35)*100,np.ones(35),a)
        self.assertEqual(row['break_closed_outside'],0)
        self.assertEqual(row['break_tick_volume_ratio'],1)
        self.assertLessEqual(row['reference_last_close'],S.pt(row['break_time']))
        self.assertLessEqual(row['feature_known_time'],9900)

    def test_unclosed_breakout_is_unavailable(self):
        bars,a,s=self.fixture();times=[x[0] for x in bars]
        self.assertIsNone(F.breakout_index(bars,times,a[0],a[2],a[3],7499))
        self.assertEqual(F.breakout_index(bars,times,a[0],a[2],a[3],7500),24)

    def test_future_anchor_is_rejected(self):
        bars,a,s=self.fixture();s['entry_epoch']=9899
        with self.assertRaises(AssertionError):F.from_anchors(s,bars,np.ones(35),np.ones(35),a)

    def test_feature_prefix_and_future_prices(self):
        bars,a,s=self.fixture();vol=np.arange(1,36,dtype=float);atr=np.ones(35)
        full=F.from_anchors(s,bars,vol,atr,a)
        pre=F.from_anchors(s,bars[:33],vol[:33],atr[:33],a)
        self.assertEqual(full,pre)
        bars[33:]=[(x[0],1,1e8,0,1e7,0) for x in bars[33:]];vol[33:]=1e9
        self.assertEqual(full,F.from_anchors(s,bars,vol,atr,a))

    def test_comparison_groups_preserve_missing_only_in_all_buy(self):
        rows=[dict(bin=v) for v in F.BINS]
        self.assertEqual(len(A.group(rows,'ALL_BUY')),6)
        self.assertEqual([r['bin'] for r in A.group(rows,'VALID_NON_V2')],['V0','V1','V3','V4'])
        self.assertEqual(len(A.group(rows,'LOW_V0_V1')),2)

    def test_shape_missing_is_not_replaced_by_zero(self):
        result=A.shape_stats([{'x':'2'},{'x':'4'},{'x':''}],'x')
        self.assertEqual(result['valid'],2);self.assertEqual(result['missing'],1)
        self.assertEqual(result['mean'],3);self.assertEqual(result['median'],3)

    def test_empty_bin_has_no_expectancy(self):
        result=A.A.stats([])
        self.assertIsNone(result['mean_R']);self.assertIsNone(result['median_R'])

    def test_previous_volume_bars_can_include_zero_without_interpolation(self):
        v=np.array([0.]*10+[100.]*10+[100.])
        self.assertEqual(F.volume_ratio(v,20)['reference_mean'],50.)
        self.assertEqual(F.volume_ratio(v,20)['break_tick_volume_ratio'],2.)


if __name__=='__main__':unittest.main(verbosity=2)
