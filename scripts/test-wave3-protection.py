"""Round 47 order, accounting and causality regression tests."""
import json
import importlib.util
from pathlib import Path
import unittest
import numpy as np
import wave3_clean_engine as E
import wave3_protection as P

DTYPE = np.dtype([('t', '<i8'), ('bid', '<f8'), ('ask', '<f8')])


def signal(side='BUY'):
    return dict(signal_id=side, side=side, entry=100., stop=99. if side == 'BUY' else 101.,
                m1_entry_idx=0, entry_epoch=0, entry_time='1970.01.01 00:00:00', year='1970')


def quotes(points):
    return np.array([(t, x, x) for t, x in points], dtype=DTYPE)


class ProtectionTests(unittest.TestCase):
    def test_be_and_lock_use_first_executable_stop_price(self):
        q = quotes([(0,100),(10,101),(20,100.2),(30,99.8)])
        p,_ = P.simulate_ticks(signal(),q,[],'P1')
        self.assertAlmostEqual(p.r,-.2); self.assertEqual(p.exit_ms,30)
        p,_ = P.simulate_ticks(signal(),q,[],'P2')
        self.assertAlmostEqual(p.r,.2); self.assertEqual(p.exit_ms,20)

    def test_partial25_then_initial_stop(self):
        p,_ = P.simulate_ticks(signal(),quotes([(0,100),(10,101),(20,99)]),[],'P3')
        self.assertAlmostEqual(p.r,-.5); self.assertEqual(p.remaining,.75)

    def test_partial25_h70_exact_original_risk_accounting(self):
        p,_ = P.simulate_ticks(signal(),quotes([(0,100),(10,101),(20,102),(30,99)]),[],'P3')
        self.assertAlmostEqual(p.partial1_R,.25); self.assertAlmostEqual(p.partial2_R,1.05)
        self.assertEqual(p.remaining,.225); self.assertAlmostEqual(p.r,1.075)

    def test_exit_slip_charged_on_each_quantity_once(self):
        q = quotes([(0,100),(10,101),(20,102),(30,99)])
        p,_ = P.simulate_ticks(signal(),q,[],'P3',E.Stress('x',exit_r=.05))
        self.assertAlmostEqual(p.r,1.025)

    def test_gap_crossing_both_profit_levels_and_deadline(self):
        for v, expected in [('P0',2.3),('P1',2.3),('P2',2.3),('P3',1.975)]:
            p,_ = P.simulate_ticks(signal(),quotes([(0,100),(86400000,103)]),[],v)
            self.assertTrue(p.status.startswith('TIMEOUT')); self.assertAlmostEqual(p.r,expected)
            self.assertEqual(p.hit1_ms,86400000); self.assertEqual(p.hit2_ms,86400000)

    def test_protected_gap_stop_fills_actual_price(self):
        p,_ = P.simulate_ticks(signal(),quotes([(0,100),(10,101),(90000,98.5)]),[],'P1')
        self.assertEqual(p.status,'GAP_STOP'); self.assertAlmostEqual(p.r,-1.5)

    def test_m1_activation_new_stop_order_is_ambiguous(self):
        bars = [(0,100,101.1,99.5,101,0)]
        for v in ('P1','P2'):
            p,_ = P.simulate_m1(signal(),bars,[0],[],v)
            self.assertEqual(p.status,'AMBIGUOUS'); self.assertEqual(p.ambiguity,'NEW_STOP_AND_1R')
        p,_ = P.simulate_m1(signal(),bars,[0],[],'P3')
        self.assertEqual(p.status,'ACTIVE'); self.assertEqual(p.hit1_ms,59999)

    def test_m1_old_stop_and_first_partial_is_ambiguous(self):
        p,_ = P.simulate_m1(signal(),[(0,100,101.1,98.9,100,0)],[0],[],'P3')
        self.assertEqual(p.status,'AMBIGUOUS'); self.assertIsNone(p.r)

    def test_m1_activation_at_open_has_known_order(self):
        bars = [(0,100,100,100,100,0),(60,101,101.1,99.5,100,0)]
        p,_ = P.simulate_m1(signal(),bars,[0,60],[],'P1')
        self.assertEqual(p.status,'STOP'); self.assertEqual(p.r,0)

    def test_timeout_no_future_extremes_and_end_is_incomplete(self):
        for v in P.VARIANTS:
            bars = [(0,100,100.2,99.8,100,0),(86340,100,100,100,100,0),(86400,100.4,120,80,100,0)]
            p,_ = P.simulate_m1(signal(),bars,[0,86340,86400],[],v)
            self.assertEqual(p.status,'TIMEOUT'); self.assertAlmostEqual(p.r,.4)
            self.assertEqual(p.hit1_ms,-1)
            p,_ = P.simulate_m1(signal(),bars[:1],[0],[],v)
            self.assertEqual(E.result(signal(),p,[0],'M1',60000)['status'],'OUTCOME_INCOMPLETE')

    def test_runner_never_loosen_protected_floor_and_requires_formation(self):
        p = P.Position(1,100000,100,99,variant='P2'); p.quote(101000,101); p.quote(102000,102)
        piv = [E.Pivot(110,90,'L',101,.1),E.Pivot(120,105,'L',100,.1),E.Pivot(130,110,'L',101,.1)]
        p.trail(119000,piv); self.assertEqual(p.stop,100.25); self.assertEqual(p.rejected_pre_entry,1)
        p.trail(125000,piv); self.assertEqual(p.stop,100.25)
        p.trail(130000,piv); self.assertAlmostEqual(p.stop,100.9)

    def test_restart_continues_all_actions_without_double_partial(self):
        for v in P.VARIANTS:
            p = P.Position(1,0,100,99,variant=v); p.quote(1000,101)
            q = P.Position(**json.loads(json.dumps(p.snapshot())))
            for x in (p,q): x.quote(2000,102); x.quote(3000,99.8)
            self.assertEqual(p.snapshot(),q.snapshot())

    def test_buy_sell_mirror_all_variants_and_stresses(self):
        q = np.array([(0,99.9,100.1),(500,99.9,100.1),(1000,101.5,101.7),
                      (2000,102.6,102.8),(3000,99.7,99.9)],dtype=DTYPE)
        mirror = q.copy(); mirror['bid']=200-q['ask']; mirror['ask']=200-q['bid']
        for v in P.VARIANTS:
            for stress in E.STRESSES:
                b,_ = P.simulate_ticks(signal(),q,[],v,stress)
                s,_ = P.simulate_ticks(signal('SELL'),mirror,[],v,stress)
                self.assertEqual(b.status,s.status); self.assertAlmostEqual(b.r,s.r)

    def test_p0_matches_parent_and_vector_matches_each_quote(self):
        rng = np.random.default_rng(47)
        for side in ('BUY','SELL'):
            for trial in range(8):
                prices = 100+np.cumsum(rng.normal(0,.12,1600)); prices[0]=100
                q = quotes(zip(np.arange(1600)*60000,prices))
                piv = [E.Pivot(1800,1200,'L',100.5,.1),E.Pivot(2400,1800,'H',99.5,.1)]
                for v in P.VARIANTS:
                    fast,_ = P.simulate_ticks(signal(side),q,piv,v)
                    slow = P.Position(1 if side=='BUY' else -1,0,100,signal(side)['stop'],variant=v)
                    for x in q:
                        ms=int(x['t']); expired=ms>=slow.deadline
                        if not expired: slow.trail(ms,piv)
                        slow.quote(ms,float(x['bid']),after_deadline=expired)
                        if slow.status!='ACTIVE': break
                    self.assertEqual(fast.snapshot(),slow.snapshot())
                    if v=='P0':
                        old,_=E.simulate_ticks(signal(side),q,piv)
                        for key in old.snapshot(): self.assertEqual(getattr(fast,key),getattr(old,key))

    def test_prefix_entire_bar_history_each_variant(self):
        bars=[(0,100,100.5,99.8,100.5,0),(60,100.7,101.1,100.5,101,0),
              (120,101.1,102.1,101,102,0),(180,102,103,101.5,102,0),(86400,102,110,90,100,0)]
        times=[b[0] for b in bars]
        for v in P.VARIANTS:
            _,full=P.simulate_m1(signal(),bars,times,[],v,trace=True)
            for n in range(1,len(bars)+1):
                _,pre=P.simulate_m1(signal(),bars[:n],times[:n],[],v,trace=True)
                self.assertEqual(pre,full[:len(pre)])

    def test_tied_tick_timestamps_keep_source_order(self):
        for path, expected in [([(0,100),(10,101),(10,100)],0), ([(0,100),(10,100),(10,101)],None)]:
            p,_=P.simulate_ticks(signal(),quotes(path),[],'P1')
            self.assertEqual(p.r,expected)

    def test_prefix_does_not_keep_expired_ambiguous_basket_forever(self):
        spec=importlib.util.spec_from_file_location('protection_driver',Path(__file__).with_name('research-wave3-protection.py'))
        driver=importlib.util.module_from_spec(spec);spec.loader.exec_module(driver)
        rows=[dict(signal_id='a',status='AMBIGUOUS',exit_ms=59999,release_ms=86459999),
              dict(signal_id='b',status='STOP',exit_ms=86600000,release_ms=86600000)]
        sm={'a':{'entry_epoch':0},'b':{'entry_epoch':86500}}
        self.assertEqual([r['signal_id'] for r in driver.portfolio_prefix(rows,sm,86500000)],['a','b'])


if __name__ == '__main__': unittest.main(verbosity=2)
