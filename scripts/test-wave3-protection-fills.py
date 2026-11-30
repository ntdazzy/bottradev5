"""Additional user-requested actual fill and reporting-accounting checks."""
import unittest
import numpy as np
import wave3_protection_fills as F

DTYPE=np.dtype([('t','<i8'),('bid','<f8'),('ask','<f8')])


def row(variant='P0',side='BUY',stress='base'):
    p3=variant=='P3';slip=F.STRESSES[stress].exit_r
    p1=.25*(1-slip) if p3 else 0.;p2=(.525 if p3 else .7)*(2-slip)
    remain=.225 if p3 else .3;last=remain*(-1-slip)
    return dict(signal_id='s',variant=variant,side=side,stress=stress,model='REAL_TICK',
        R=p1+p2+last,entry=100.,risk_price=1.,entry_ms=0,exit_ms=100,
        hit1_ms=10,hit2_ms=20,partial1_R=p1,partial2_R=p2,final_leg_R=last,
        runner_R=last,remaining=remain,status='STOP',selected=1)


class FillTests(unittest.TestCase):
    def test_target_gap_uses_actual_bid_and_ask(self):
        q=np.array([(10,101.4,101.6),(20,102.7,102.9)],dtype=DTYPE)
        p=row();price,kind=F.tick_price(p,2,20,q)
        self.assertEqual(price,102.7);self.assertEqual(kind,'REAL_BID_ASK')
        m=q.copy();m['bid']=200-q['ask'];m['ask']=200-q['bid']
        s=row(side='SELL');sell,_=F.tick_price(s,2,20,m)
        self.assertAlmostEqual(sell,97.3)

    def test_p3_quantity_math_and_actual_profit_gap(self):
        p=row('P3');out,events=F.reprice(p,lambda level,ms:({1:101.4,2:102.7}[level],'REAL_BID_ASK'))
        self.assertAlmostEqual(out['R'],.25*1.4+.525*2.7-.225)
        self.assertEqual(out['final_leg_R'],p['final_leg_R']);self.assertEqual(len(events),2)

    def test_exit_cost_not_double_charged(self):
        p=row('P3',stress='exit005');out,_=F.reprice(p,lambda level,ms:({1:101.4,2:102.7}[level],'REAL_BID_ASK'))
        self.assertAlmostEqual(out['R'],.25*1.4+.525*2.7-.225-.05)

    def test_tied_ticks_first_qualifying_quote_only(self):
        q=np.array([(20,101.9,102.1),(20,102.1,102.3),(20,103,103.2)],dtype=DTYPE)
        self.assertEqual(F.tick_price(row(),2,20,q)[0],102.1)

    def test_prefix_future_quotes_cannot_improve_partial_price(self):
        q=np.array([(20,102.1,102.3),(21,120,120.2)],dtype=DTYPE)
        self.assertEqual(F.tick_price(row(),2,20,q),F.tick_price(row(),2,20,q[:1]))

    def test_missing_event_quote_is_error_not_target_fallback(self):
        with self.assertRaises(AssertionError):F.tick_price(row(),2,20,np.empty(0,dtype=DTYPE))

    def test_spread_stress_uses_exit_side(self):
        q=np.array([(20,102.2,102.6)],dtype=DTYPE)
        price,kind=F.tick_price(row(stress='spread150'),2,20,q)
        self.assertAlmostEqual(price,102.1);self.assertEqual(kind,'STRESSED_BID_ASK')

    def test_m1_gap_open_is_actual_open_no_future_extremes(self):
        p=row();p['model']='M1_APPROX'
        bars=[(0,100,101,99,100,0),(60,102.7,120,80,90,.2)]
        self.assertEqual(F.m1_price(p,2,60000,bars,[0,60]),(102.7,'M1_OPEN_APPROX_SPREAD'))
        self.assertEqual(F.m1_price(p,2,59999,bars,[0,60]),(102.,'M1_INTRAMINUTE_APPROX'))

    def test_unknown_outcome_never_fabricated(self):
        p=row();p['R']='';p['status']='AMBIGUOUS'
        def fail(*args):raise AssertionError('Must not price an unknown result')
        out,events=F.reprice(p,fail);self.assertEqual(out['R'],'');self.assertEqual(events,[])

    def test_timeout_uses_same_quote_for_partial_and_remaining(self):
        p=row();p['hit2_ms']=p['exit_ms']=86400000;p['status']='TIMEOUT'
        p['final_leg_R']=.3*2.7;p['R']=1.4+p['final_leg_R']
        out,_=F.reprice(p,lambda level,ms:(102.7,'REAL_BID_ASK'))
        self.assertAlmostEqual(out['R'],2.7);self.assertAlmostEqual(out['timeout_R'],2.7)


if __name__=='__main__':unittest.main(verbosity=2)
