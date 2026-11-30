"""Budget, staging and causal mechanics; no broker or trading access."""
import unittest
import numpy as np
import wave3_staged as S
import wave3_clean_engine as E

DTYPE=np.dtype([('t','<i8'),('bid','<f8'),('ask','<f8')])


def signal(stage='E2',side='BUY',start=0):
    return dict(signal_id=f'{stage}-{side}',setup_id=side,variant=stage,side=side,entry=100.,
        stop=99. if side=='BUY' else 101.,entry_epoch=start,entry_time='1970.01.01 00:00:00',
        year='1970',m1_entry_idx=0,prior_same_time='old',prev_same_pivot=99.1 if side=='BUY' else 100.9)


class StagedTests(unittest.TestCase):
    def test_budget_all_fractions(self):
        for f in (.2,.3,.4,.5):
            b=S.Basket(1,0,100,99,f,'E2');b.add(300000,100.4)
            self.assertTrue(b.added);self.assertAlmostEqual(b.funded,1)
            self.assertLessEqual(b.max_planned_risk,1+1e-12)
            self.assertAlmostEqual(sum(x.quantity*(x.price-99) for x in b.legs),1)

    def test_early_only_loss_is_fraction_not_one(self):
        b=S.Basket(1,0,100,99,.3,'E2');b.quote(1000,99)
        self.assertAlmostEqual(sum(x.realized for x in b.legs),-.3)

    def test_entry_weighting_is_quantity_not_risk_weight(self):
        b=S.Basket(1,0,100,99,.3,'E2');b.add(300000,100.5)
        expected=(.3*100+(.7/1.5)*100.5)/(.3+.7/1.5)
        self.assertAlmostEqual(b.pos.entry,expected)
        self.assertNotAlmostEqual(b.pos.entry,.3*100+.7*100.5,places=4)

    def test_stop_and_timeout_not_reset(self):
        b=S.Basket(1,123,100,99,.2,'E2');b.add(300000,100.4)
        self.assertEqual(b.pos.initial_stop,99);self.assertEqual(b.pos.stop,99)
        self.assertEqual(b.pos.deadline,86400123)

    def test_too_far_and_boundary(self):
        b=S.Basket(1,0,100,99,.3,'E2');b.add(300000,100.50001)
        self.assertFalse(b.added);self.assertEqual(b.events[-1]['code'],'SKIP_E3_TOO_FAR')
        c=S.Basket(1,0,100,99,.3,'E2');c.add(300000,100.5);self.assertTrue(c.added)

    def test_no_add_after_partial(self):
        b=S.Basket(1,0,100,99,.3,'E2');b.quote(100,102);b.add(300000,100.4)
        self.assertFalse(b.added);self.assertEqual(b.events[-1]['code'],'SKIP_E3_H70_STARTED')

    def test_add_cannot_recycle_realized_profit_or_repeat(self):
        b=S.Basket(1,0,100,99,.4,'E2');b.add(300000,100.2);b.add(300001,100.3)
        self.assertEqual(len(b.legs),2);self.assertAlmostEqual(b.funded,1)

    def test_leg_contributions_reconcile_h70(self):
        b=S.Basket(1,0,100,99,.3,'E2');b.add(300000,100.4)
        target=b.pos.target;b.quote(400000,target);b.quote(86400000,101,expired=True)
        self.assertAlmostEqual(sum(x.realized for x in b.legs),b.pos.r)
        self.assertEqual(b.pos.remaining,.3)

    def test_gap_loss_not_clamped_to_budget(self):
        b=S.Basket(1,0,100,99,.5,'E2');b.add(300000,100.4);b.quote(500000,98,gap=True)
        self.assertLess(sum(x.realized for x in b.legs),-1)
        self.assertLessEqual(b.max_planned_risk,1+1e-12)

    def test_timeout_does_not_add_or_read_future_bar(self):
        s=signal();add=signal('E3',start=86400)
        bars=[(0,100,100,100,100,0),(86400,100.2,120,80,110,0)]
        b,_=S.simulate_m1(s,bars,[0,86400],[],.3,add)
        self.assertFalse(b.added);self.assertAlmostEqual(b.pos.r,.2)

    def test_ambiguous_and_incomplete(self):
        b,_=S.simulate_m1(signal(),[(0,100,103,98,100,0)],[0],[],.3)
        self.assertEqual(b.pos.status,'AMBIGUOUS')
        b,_=S.simulate_m1(signal(),[(0,100,100,100,100,0)],[0],[],.3)
        r=S.result(signal(),b,[0],'M1',60000,'S30')
        self.assertEqual(r['status'],'OUTCOME_INCOMPLETE');self.assertEqual(r['R'],'')

    def test_future_e3_cannot_change_early_prefix(self):
        q=np.array([(0,99.8,100),(60000,100.1,100.3),(300000,100.2,100.4),(86400000,101,101.2)],dtype=DTYPE)
        a=signal('E3',start=300)
        x,_=S.simulate_ticks(signal(),q,[],.3,a,until_ms=60000)
        y,_=S.simulate_ticks(signal(),q[:2],[],.3,None)
        self.assertEqual(x.snapshot(),y.snapshot())

    def test_no_future_quote_in_add(self):
        q=np.array([(0,99.8,100),(299999,98.8,99),(300000,100.2,100.4)],dtype=DTYPE)
        b,_=S.simulate_ticks(signal(),q,[],.3,signal('E3',start=300))
        self.assertFalse(b.added);self.assertAlmostEqual(sum(x.realized for x in b.legs),-.36)

    def test_delay_applies_to_both_fills(self):
        q=np.array([(0,99.8,100),(250,99.8,100),(300000,100.2,100.4),(300250,100.25,100.45),(86400250,101,101.2)],dtype=DTYPE)
        b,_=S.simulate_ticks(signal(),q,[],.3,signal('E3',start=300),E.Stress('d250',250))
        self.assertEqual([x.time_ms for x in b.legs],[250,300250]);self.assertEqual(b.pos.exit_ms,86400250)

    def test_sell_mirror(self):
        q=np.array([(0,99.8,100),(300000,100.2,100.4),(600000,103,103.2),(86400000,101,101.2)],dtype=DTYPE)
        b,_=S.simulate_ticks(signal(),q,[],.3,signal('E3',start=300))
        m=q.copy();m['bid']=200-q['ask'];m['ask']=200-q['bid']
        s,_=S.simulate_ticks(signal(side='SELL'),m,[],.3,signal('E3','SELL',300))
        self.assertEqual(b.pos.status,s.pos.status)
        self.assertAlmostEqual(sum(x.realized for x in b.legs),sum(x.realized for x in s.legs))

    def test_s0_matches_parent_with_stress(self):
        q=np.array([(0,99.8,100),(250,99.8,100),(500,99.8,100),(300000,100.2,100.4),(600000,103,103.2),(86401000,101,101.2)],dtype=DTYPE)
        for stress in E.STRESSES:
            p,_=E.simulate_ticks(signal('E3'),q,[],stress)
            b,_=S.simulate_ticks(signal('E3'),q,[],1,None,stress)
            self.assertEqual(p.status,b.pos.status);self.assertEqual(p.exit_ms,b.pos.exit_ms)
            self.assertAlmostEqual(p.r,sum(x.realized for x in b.legs))

    def test_one_basket_does_not_peek_at_later_e3(self):
        rows=[dict(signal_id='early',start_stage='E2',setup_id='a',release_ms=3000),
              dict(signal_id='other',start_stage='E2',setup_id='b',release_ms=1500),
              dict(signal_id='confirmed',start_stage='E3',setup_id='a',release_ms=6000),
              dict(signal_id='fallback',start_stage='E3',setup_id='c',release_ms=8000)]
        sm={(r['start_stage'],r['signal_id']):{'entry_epoch':t} for r,t in zip(rows,[0,1,4,5])}
        selected,_=S.select(rows,sm)
        self.assertEqual([r['signal_id'] for r in selected],['early','fallback'])


if __name__=='__main__':unittest.main(verbosity=2)
