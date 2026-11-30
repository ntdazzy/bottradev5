"""Causal/execution regression tests; no terminal or trading access."""
import unittest
import numpy as np
from wave3_clean_engine import Position, Pivot, Stress, simulate_m1, simulate_ticks, result, select_baskets, missing_tick_minutes
import wave3_clean_signals as S

DTYPE = np.dtype([("t", "<i8"), ("bid", "<f8"), ("ask", "<f8")])


def signal(side="BUY"):
    return dict(signal_id=side, side=side, entry=100., stop=99. if side=="BUY" else 101.,
                m1_entry_idx=0, entry_epoch=0, entry_time="1970.01.01 00:00:00", year="1970")


class Mechanics(unittest.TestCase):
    def test_frozen_m4_boundaries(self):
        r=dict(rsi_dir=65,ema_aligned=1,bb_pos_dir=.8,bb_width_atr=4.5)
        self.assertTrue(S.m4(r))
        for key,value in (("rsi_dir",64.999),("ema_aligned",0),("bb_pos_dir",.79999),("bb_width_atr",4.49999)):
            self.assertFalse(S.m4({**r,key:value}))

    def run_bars(self, bars, **kw):
        return simulate_m1(signal(), bars, [r[0] for r in bars], [], **kw)[0]

    def test_timeout_never_reads_future_high_low(self):
        p=self.run_bars([(0,100,100,100,100,0),(86340,100,100,100,100,0),(86400,100.4,110,90,101,0)])
        self.assertEqual(p.status,"TIMEOUT"); self.assertAlmostEqual(p.r,.4)

    def test_timeout_after_weekend(self):
        p=self.run_bars([(0,100,100,100,100,0),(200000,100.4,110,90,101,0)])
        self.assertEqual(p.status,"TIMEOUT_GAP"); self.assertAlmostEqual(p.r,.4)

    def test_gap_stop_uses_actual_open(self):
        p=self.run_bars([(0,100,100,100,100,0),(200000,98.4,110,90,101,0)])
        self.assertEqual(p.status,"GAP_STOP"); self.assertAlmostEqual(p.r,-1.6)

    def test_same_minute_is_ambiguous(self):
        p=self.run_bars([(0,100,103,98,101,0)])
        self.assertEqual(p.status,"AMBIGUOUS"); self.assertIsNone(p.r)

    def test_separate_conservative_result(self):
        p=self.run_bars([(0,100,103,98,101,0)],conservative=True)
        self.assertEqual(p.status,"STOP"); self.assertEqual(p.r,-1)

    def test_incomplete_is_not_timeout(self):
        bars=[(0,100,100.2,99.8,100,0)]
        p=self.run_bars(bars)
        r=result(signal(),p,[0],"M1",60000)
        self.assertEqual(r["status"],"OUTCOME_INCOMPLETE"); self.assertEqual(r["R"],"")

    def test_missing_tick_detects_observed_minute_not_market_closure(self):
        times=[0,60,120,3600]
        self.assertEqual(missing_tick_minutes(times,np.array([0,2,60]),0,3600000).tolist(),[1])
        self.assertEqual(missing_tick_minutes(times,np.array([0,1,2,60]),0,3600000).tolist(),[])

    def test_missing_tick_does_not_invent_ohlc_result(self):
        p,_=simulate_ticks(signal(),np.empty(0,dtype=DTYPE),[])
        r=result(signal(),p,[0,86400],"TICK",86460000)
        self.assertEqual(r["status"],"MISSING_TICK"); self.assertEqual(r["R"],"")
        self.assertGreaterEqual(r["release_ms"],86400000)

    def test_partial_exactly_at_deadline_closes_runner_now(self):
        p=self.run_bars([(0,100,100,100,100,0),(86340,100,100,100,100,0),(86400,102.5,110,90,101,0)])
        self.assertEqual(p.status,"TIMEOUT"); self.assertAlmostEqual(p.r,2.15)

    def test_runner_formation_confirmation_and_no_loosen(self):
        p=Position(1,100000,100,99); p.partial(101000)
        piv=[Pivot(120,90,"L",101,0),Pivot(130,110,"L",100.5,.1),Pivot(140,120,"L",99,.1)]
        p.trail(125000,piv); self.assertEqual(p.stop,99); self.assertEqual(p.rejected_pre_entry,1)
        p.trail(129000,piv); self.assertEqual(p.stop,99)
        p.trail(130000,piv); self.assertAlmostEqual(p.stop,100.4)
        p.trail(150000,piv); self.assertAlmostEqual(p.stop,100.4)

    def test_runner_not_active_before_partial(self):
        p=Position(1,0,100,99); p.trail(200000,[Pivot(200,100,"L",101,0)])
        self.assertEqual(p.stop,99)

    def test_pivot_requires_three_closed_right_bars(self):
        bars=[(i*300,100,110 if i==3 else 101,99,100,0,i,i) for i in range(7)]
        ev,_=S.events_m5(bars,[])
        self.assertIn((2100,0,3,"H",110),ev)
        self.assertFalse(S.events_m5(bars[:6],[])[0])

    def test_bid_ask_and_tick_order(self):
        q=np.array([(0,99.8,100),(100,102.2,102.4),(200,98.8,99)],dtype=DTYPE)
        p,_=simulate_ticks(signal(),q,[])
        self.assertGreater(p.r,1); self.assertEqual(p.hit2_ms,100)
        q=np.array([(0,99.8,100),(100,98.8,99),(200,102.2,102.4)],dtype=DTYPE)
        p,_=simulate_ticks(signal(),q,[])
        self.assertLess(p.r,-1); self.assertEqual(p.hit2_ms,-1)

    def test_tick_deadline_based_on_delayed_fill(self):
        q=np.array([(0,99.8,100),(250,99.8,100),(86400000,100.4,100.6),(86400250,100.3,100.5)],dtype=DTYPE)
        p,_=simulate_ticks(signal(),q,[],Stress("d250",250))
        self.assertEqual(p.deadline,86400250); self.assertEqual(p.exit_ms,86400250)

    def test_tick_partial_at_deadline_and_exit_slip(self):
        q=np.array([(0,99.8,100),(86399999,99.8,100),(86400000,102.5,102.7)],dtype=DTYPE)
        p,_=simulate_ticks(signal(),q,[],Stress("exit",exit_r=.05))
        self.assertEqual(p.status,"TIMEOUT"); self.assertAlmostEqual(p.r,2.10)

    def test_buy_sell_mirror(self):
        q=np.array([(0,99.8,100),(100,102.2,102.4),(86400000,101,101.2)],dtype=DTYPE)
        b,_=simulate_ticks(signal(),q,[])
        mirror=q.copy(); mirror["bid"]=200-q["ask"]; mirror["ask"]=200-q["bid"]
        s,_=simulate_ticks(signal("SELL"),mirror,[])
        self.assertEqual(b.status,s.status); self.assertAlmostEqual(b.r,s.r)

    def test_one_basket_both_directions(self):
        sm={"a":{"entry_epoch":0},"b":{"entry_epoch":1},"c":{"entry_epoch":2}}
        rows=[dict(signal_id="a",release_ms=1000),dict(signal_id="b",release_ms=2000),dict(signal_id="c",release_ms=3000)]
        chosen,blocked=select_baskets(rows,sm)
        self.assertEqual([r["signal_id"] for r in chosen],["a","c"]); self.assertEqual(blocked,["b"])

    def test_restart_roundtrip(self):
        p=Position(1,0,100,99); p.partial(1000)
        restored=Position(**p.snapshot())
        piv=[Pivot(20,10,"L",100.6,.1)]
        for x in [p,restored]: x.trail(20000,piv); x.quote(21000,100.4)
        self.assertEqual(p.snapshot(),restored.snapshot())

    def test_m1_prefix_every_bar_state(self):
        bars=[(0,100,100.2,99.8,100,0),(60,100,102.2,100,102,0),(120,102,103,101,102,0),(86400,102,110,90,102,0)]
        times=[r[0] for r in bars]
        _,full=simulate_m1(signal(),bars,times,[],trace=True)
        for i in range(1,len(bars)+1):
            _,pre=simulate_m1(signal(),bars[:i],times[:i],[],trace=True)
            self.assertEqual(pre,full[:len(pre)])

    def test_vector_tick_search_matches_each_quote(self):
        rng=np.random.default_rng(43)
        for side in ("BUY","SELL"):
            for trial in range(12):
                prices=100+np.cumsum(rng.normal(0,.08,1500)); prices[0]=100
                q=np.empty(len(prices),dtype=DTYPE)
                q["t"]=np.arange(len(prices))*60000
                q["bid"]=prices-.1; q["ask"]=prices+.1
                s=signal(side); d=1 if side=="BUY" else -1
                piv=[Pivot(600,300,"L",100.5,.1),Pivot(1800,1500,"H",99.5,.1)]
                fast,_=simulate_ticks(s,q,piv)
                entry=float(q["ask"][0] if d>0 else q["bid"][0])
                slow=Position(d,0,entry,float(s["stop"]))
                for x in q:
                    ms=int(x["t"]); expired=ms>=slow.deadline
                    if not expired: slow.trail(ms,piv)
                    slow.quote(ms,float(x["bid"] if d>0 else x["ask"]),after_deadline=expired)
                    if slow.status!="ACTIVE": break
                self.assertEqual(fast.status,slow.status)
                self.assertEqual(fast.exit_ms,slow.exit_ms)
                for key in ("r","mfe","mae","stop"):
                    self.assertAlmostEqual(getattr(fast,key),getattr(slow,key),places=10)


if __name__=="__main__":
    unittest.main(verbosity=2)
