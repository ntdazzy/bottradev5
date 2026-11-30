import unittest
from datetime import datetime,timezone
import numpy as np
import wave3_loss_features as F
import wave3_loss_paths as P
import wave3_clean_engine as E
import wave3_clean_signals as S


def epoch(s):return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())


class LossDiagnosticsTests(unittest.TestCase):
    def test_dst_london_new_york(self):
        self.assertEqual(F.session(epoch('2023-01-04T12:00:00'))['london_utc_offset'],0)
        self.assertEqual(F.session(epoch('2023-07-04T12:00:00'))['london_utc_offset'],1)
        self.assertEqual(F.session(epoch('2023-03-20T12:00:00'))['new_york_utc_offset'],-4)
        self.assertEqual(F.session(epoch('2023-03-20T12:00:00'))['london_utc_offset'],0)
        self.assertEqual(F.session(epoch('2023-11-06T12:00:00'))['new_york_utc_offset'],-5)

    def test_sessions_and_rollover(self):
        self.assertEqual(F.session(epoch('2024-07-02T03:00:00'))['session'],'ASIA')
        self.assertEqual(F.session(epoch('2024-07-02T13:00:00'))['session'],'OVERLAP')
        self.assertEqual(F.session(epoch('2024-07-02T21:00:00'))['session'],'ROLLOVER')
        self.assertEqual(F.session(epoch('2024-01-02T22:00:00'))['session'],'ROLLOVER')

    def bars(self):
        highs=[102,103,104,110,104,103,102,111,111,109,111,112]
        closes=[100,101,102,108,102,101,100,109,109,107,109,111]
        return [(i*900,c,h,c-1,c,0.) for i,(h,c) in enumerate(zip(highs,closes))]

    def test_obstacle_known_after_three_right_closed(self):
        ob=F.Obstacles(self.bars(),900)
        a=ob.measure(6299,'BUY',105,5,1);self.assertEqual(a['state'],'NONE')
        b=ob.measure(6300,'BUY',105,5,1);self.assertEqual(b['level'],110);self.assertEqual(b['level_known'],6300)

    def test_touches_are_closed_retest_episodes_and_level_invalidates(self):
        ob=F.Obstacles(self.bars(),900)
        a=ob.measure(7200,'BUY',105,5,1);self.assertEqual(a['touches'],1)
        a=ob.measure(8100,'BUY',105,5,1);self.assertEqual(a['touches'],1)
        a=ob.measure(9900,'BUY',105,5,1);self.assertEqual(a['touches'],2)
        a=ob.measure(10800,'BUY',105,5,1);self.assertEqual(a['state'],'NONE')

    def test_future_obstacle_mutation_cannot_change_known_state(self):
        bars=self.bars();other=bars[:7]+[(x[0],200,300,1,200,0) for x in bars[7:]]
        self.assertEqual(F.Obstacles(bars,900).measure(6300,'BUY',105,5,1),F.Obstacles(other,900).measure(6300,'BUY',105,5,1))

    def test_volume_aggregation_no_future_minutes(self):
        m1=[(i*60,100,101,99,100,0) for i in range(10)];m5=S.resample(m1,300)
        a=F.volume_m5(m5,np.arange(1,11,dtype=float))
        self.assertEqual(a.tolist(),[15,40])
        b=F.volume_m5(m5,np.array([1,2,3,4,5,100,200,300,400,500],float))
        self.assertEqual(a[0],b[0])

    def test_exit_minute_mfe_is_not_certain(self):
        s={'m1_entry_idx':0};p=E.Position(1,0,100,99);p.close(119999,99,'STOP')
        bars=[(0,100,100.2,99.5,100,0),(60,100.1,101.5,98.5,100,0)]
        r=P.m1_bounds(s,p,bars,[0,60])
        self.assertAlmostEqual(r['mfe_definite'],.2);self.assertAlmostEqual(r['mfe_possible'],1.5)
        self.assertAlmostEqual(r['mae_definite'],1);self.assertAlmostEqual(r['mae_possible'],1.5)

    def test_timeout_does_not_read_minute_extremes(self):
        s={'m1_entry_idx':0};p=E.Position(1,0,100,99);p.close(86400000,100.1,'TIMEOUT')
        r=P.m1_bounds(s,p,[(0,100,100.2,99.5,100,0),(86400,100.1,120,80,100,0)],[0,86400])
        self.assertAlmostEqual(r['mfe_definite'],.2);self.assertEqual(r['mfe_definite'],r['mfe_possible'])

    def test_tick_path_stops_at_first_trigger_inside_same_millisecond(self):
        q=np.array([(0,100,100.1),(1000,99,99.1),(1000,110,110.1)],dtype=[('t','<i8'),('bid','<f8'),('ask','<f8')])
        p=E.Position(1,0,100.1,99);p.quote(0,100);p.quote(1000,99)
        r=P.tick_path(p,q);self.assertEqual(r['mfe_definite'],0)


if __name__=='__main__':unittest.main(verbosity=2)
