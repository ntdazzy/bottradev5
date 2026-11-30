"""Two fills share one frozen H70 Position; reported PnL uses a fixed 1R budget."""
from dataclasses import dataclass, asdict
import numpy as np
import wave3_clean_engine as E


@dataclass
class Leg:
    label: str
    time_ms: int
    price: float
    allocation: float
    quantity: float
    realized: float = 0.


class Basket:
    def __init__(self, direction, time_ms, price, stop, fraction, label, stress=E.Stress()):
        self.pos=E.Position(direction,int(time_ms),price,stop,stress.exit_r)
        self.stress=stress
        self.legs=[Leg(label,int(time_ms),price,fraction,fraction/self.pos.risk)]
        self.fraction=fraction
        self.first_price=price
        self.first_distance=self.pos.risk
        self.events=[dict(time_ms=int(time_ms),code='OPEN_'+label)]
        self.add_attempted=False
        self.added=False
        self.add_price=None
        self.mfe=0.
        self.mae=0.
        self.last_ms=int(time_ms)
        self.risk_seconds=0.
        self.max_planned_risk=fraction

    @property
    def funded(self):return sum(x.allocation for x in self.legs)

    def event(self,time_ms,code):
        self.events.append(dict(time_ms=int(time_ms),code=code))

    def equity(self,price):
        return sum(x.realized+self.pos.remaining*x.quantity*self.pos.direction*(price-x.price) for x in self.legs)

    def observe(self,low,high):
        values=(self.equity(low),self.equity(high))
        self.mfe=max(self.mfe,*values)
        self.mae=max(self.mae,*(-x for x in values))

    def accrue(self,time_ms):
        self.risk_seconds+=(int(time_ms)-self.last_ms)/1000*self.funded*self.pos.remaining
        self.last_ms=int(time_ms)

    def record_partial(self,target):
        px=target-self.pos.direction*self.stress.exit_r*self.pos.risk
        for leg in self.legs:leg.realized+=.7*leg.quantity*self.pos.direction*(px-leg.price)

    def record_exit(self,price):
        px=price-self.pos.direction*self.stress.exit_r*self.pos.risk
        for leg in self.legs:leg.realized+=self.pos.remaining*leg.quantity*self.pos.direction*(px-leg.price)
        total=sum(x.realized for x in self.legs)
        assert abs(total-self.pos.r*self.funded)<1e-8,(total,self.pos.r,self.funded)

    def quote(self,time_ms,price,gap=False,expired=False):
        self.accrue(time_ms);self.observe(price,price)
        before=self.pos.hit2_ms;target=self.pos.target
        self.pos.quote(time_ms,price,gap=gap,after_deadline=expired)
        if before<0 and self.pos.hit2_ms>=0:self.record_partial(target)
        if self.pos.status!='ACTIVE':self.record_exit(price)

    def bar(self,time_ms,low,high,conservative=False):
        p=self.pos
        self.observe(low,high)
        stop_hit=low<=p.stop if p.direction>0 else high>=p.stop
        target_hit=p.hit2_ms<0 and (high>=p.target if p.direction>0 else low<=p.target)
        p.observe(low,high)
        if stop_hit and target_hit and not conservative:
            p.status='AMBIGUOUS';p.exit_ms=int(time_ms);self.accrue(time_ms)
        elif stop_hit:
            self.accrue(time_ms);p.close(time_ms,p.stop,'RUNNER_EXIT' if p.hit2_ms>=0 else 'STOP');self.record_exit(p.stop)
        elif target_hit:
            self.accrue(time_ms);target=p.target;p.partial(time_ms);self.record_partial(target)

    def add(self,time_ms,raw_entry,too_far=.5,anchor_matches=True):
        if self.add_attempted:return
        self.add_attempted=True
        p=self.pos
        if p.status!='ACTIVE' or time_ms>=p.deadline:return
        if p.hit2_ms>=0:self.event(time_ms,'SKIP_E3_H70_STARTED');return
        if not anchor_matches:self.event(time_ms,'SKIP_E3_ANCHOR_CHANGED');return
        distance=p.direction*(raw_entry-p.initial_stop)
        price=raw_entry+p.direction*self.stress.entry_r*distance
        distance=p.direction*(price-p.initial_stop)
        if distance<=0:self.event(time_ms,'SKIP_E3_NO_RISK_DISTANCE');return
        if p.direction*(price-self.first_price)>too_far*self.first_distance+1e-12:
            self.event(time_ms,'SKIP_E3_TOO_FAR');return
        self.accrue(time_ms)
        allocation=1-self.fraction
        leg=Leg('E3',int(time_ms),price,allocation,allocation/distance)
        self.legs.append(leg)
        total_qty=sum(x.quantity for x in self.legs)
        p.entry=sum(x.quantity*x.price for x in self.legs)/total_qty
        risk=sum(x.quantity*p.direction*(x.price-p.initial_stop) for x in self.legs)
        assert risk<=1+1e-10 and abs(risk-1)<1e-10,risk
        self.max_planned_risk=max(self.max_planned_risk,risk)
        self.added=True;self.add_price=price
        self.event(time_ms,'ADD_E3')

    def snapshot(self):
        return dict(position=self.pos.snapshot(),legs=[asdict(x) for x in self.legs],events=self.events.copy(),
                    added=self.added,add_attempted=self.add_attempted,mfe=self.mfe,mae=self.mae,
                    risk_seconds=self.risk_seconds,max_planned_risk=self.max_planned_risk)


def first_basket(signal,time_ms,raw,allocation,label,stress):
    d=1 if signal['side']=='BUY' else -1;stop=float(signal['stop'])
    distance=d*(raw-stop)
    if distance<=0:return None
    price=raw+d*stress.entry_r*distance
    return Basket(d,time_ms,price,stop,allocation,label,stress)


def add_matches(first,add_signal):
    return (first['prior_same_time']==add_signal['prior_same_time']
            and abs(float(first['prev_same_pivot'])-float(add_signal['prev_same_pivot']))<1e-9)


def simulate_m1(signal,bars,times,pivots,fraction=1.,add_signal=None,trace=False,conservative=False):
    j=int(signal['m1_entry_idx']);label=signal['variant'];d=1 if signal['side']=='BUY' else -1
    b=first_basket(signal,times[j]*1000,float(signal['entry']),fraction,label,E.Stress())
    history=[];add_ms=add_signal['entry_epoch']*1000 if add_signal else None
    for i in range(j,len(bars)):
        t,o,h,l,c,spread=bars[i];ms=int(t)*1000
        expired=ms>=b.pos.deadline
        if not expired:b.pos.trail(ms,pivots)
        price=o if d>0 else o+spread
        gap=(i>j and t-times[i-1]>60) or (expired and ms>b.pos.deadline) or d*(price-b.pos.stop)<-1e-10
        b.quote(ms,price,gap,expired)
        if b.pos.status=='ACTIVE' and add_ms is not None and ms>=add_ms:
            b.add(ms,o+spread if d>0 else o,anchor_matches=add_matches(signal,add_signal))
            b.observe(price,price)
        if b.pos.status=='ACTIVE':
            low,high=(l,h) if d>0 else (l+spread,h+spread)
            b.bar(ms+59999,low,high,conservative)
        if trace:history.append((ms+60000,b.snapshot()))
        if b.pos.status!='ACTIVE':break
    return b,history


def simulate_ticks(signal,quotes,pivots,fraction=1.,add_signal=None,stress=E.Stress(),until_ms=None,trace=False):
    t=quotes['t'];start=int(np.searchsorted(t,signal['entry_epoch']*1000+stress.delay_ms))
    if start>=len(t):return None,[]
    mid=(quotes['bid']+quotes['ask'])/2;half=(quotes['ask']-quotes['bid'])*stress.spread_factor/2
    d=1 if signal['side']=='BUY' else -1
    b=first_basket(signal,int(t[start]),float(mid[start]+d*half[start]),fraction,signal['variant'],stress)
    if b is None:return None,[]
    prices=mid-d*half;entries=mid+d*half
    add_ms=add_signal['entry_epoch']*1000+stress.delay_ms if add_signal else None
    end=len(t) if until_ms is None else int(np.searchsorted(t,until_ms,side='right'))
    k=start;history=[]
    while k<end:
        ms,price=int(t[k]),float(prices[k]);p=b.pos;expired=ms>=p.deadline
        if not expired:p.trail(ms,pivots)
        gap=(k>start and ms-int(t[k-1])>60000) or (expired and ms-p.deadline>60000)
        b.quote(ms,price,gap,expired)
        if p.status=='ACTIVE' and add_ms is not None and ms>=add_ms:
            b.add(ms,float(entries[k]),anchor_matches=add_matches(signal,add_signal))
            b.observe(price,price)
        if trace:history.append((ms,b.snapshot()))
        if p.status!='ACTIVE':break
        boundary=p.deadline
        if p.pivot_cursor<len(pivots):boundary=min(boundary,pivots[p.pivot_cursor].known*1000)
        if add_ms is not None and not b.add_attempted:boundary=min(boundary,add_ms)
        bound=min(end,int(np.searchsorted(t,boundary,side='left')));a=k+1
        if a<bound:
            chunk=prices[a:bound];hit=d*(chunk-p.stop)<=0
            if p.hit2_ms<0:hit|=d*(chunk-p.target)>=0
            found=np.flatnonzero(hit);nxt=a+int(found[0]) if len(found) else bound
            upto=min(nxt+1,bound)
            if upto>a:
                lo=float(np.min(prices[a:upto]));hi=float(np.max(prices[a:upto]))
                b.observe(lo,hi);p.observe(lo,hi)
            k=nxt
        else:k=a
    return b,history


def result(signal,basket,times,model,end_ms,variant):
    p=basket.pos if basket else None
    row=E.result(signal,p,times,model,end_ms)
    resolved=row['R']!=''
    legs=basket.legs if basket else []
    if resolved:row['R']=sum(x.realized for x in legs)
    if basket:
        last=p.exit_ms if p.exit_ms else min(end_ms,p.deadline)
        funded_seconds=basket.risk_seconds+max(0,last-basket.last_ms)/1000*basket.funded*p.remaining
        duration=max(1,(last-p.entry_ms)/1000)
    else:funded_seconds=duration=0.
    row.update(variant=variant,setup_id=signal['setup_id'],start_stage=signal['variant'],
        e2_R=sum(x.realized for x in legs if x.label=='E2') if resolved else '',
        e3_R=sum(x.realized for x in legs if x.label=='E3') if resolved else '',
        added=int(basket.added) if basket else 0,
        allocated_risk=basket.funded if basket else 0.,max_planned_risk=basket.max_planned_risk if basket else 0.,
        qty=sum(x.quantity for x in legs),risk_hours=funded_seconds/3600,
        average_funded_risk=funded_seconds/duration if duration else 0.,
        mfe=basket.mfe if basket else '',mae=basket.mae if basket else '',
        average_entry=p.entry if p else '',entry_improvement=(p.direction*(basket.add_price-p.entry)) if basket and basket.added else '',
        initial_stop=int(resolved and p.hit2_ms<0 and p.status in ('STOP','GAP_STOP')),
        event_codes='|'.join(e['code'] for e in basket.events) if basket else '',
        partial_R=basket.funded*p.realized if resolved else '',
        runner_R=(row['R']-basket.funded*p.realized) if resolved and p.hit2_ms>=0 else 0.)
    if resolved:assert abs(row['e2_R']+row['e3_R']-row['R'])<1e-10
    return row


def select(rows,signals):
    selected,events=[],[];free=-1;used_early=set()
    for r in sorted(rows,key=lambda x:(signals[(x['start_stage'],x['signal_id'])]['entry_epoch'],x['start_stage'],x['signal_id'])):
        s=signals[(r['start_stage'],r['signal_id'])];ms=s['entry_epoch']*1000
        if r['start_stage']=='E3' and r['setup_id'] in used_early:
            events.append(dict(signal_id=r['signal_id'],time_ms=ms,code='E2_SETUP_ALREADY_USED'));continue
        if ms<=free:
            events.append(dict(signal_id=r['signal_id'],time_ms=ms,code='ACTIVE_BASKET'));continue
        selected.append(r);free=int(r['release_ms'])
        if r['start_stage']=='E2':used_early.add(r['setup_id'])
    return selected,events
