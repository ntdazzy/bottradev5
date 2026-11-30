#ifndef WAVE3_DEMO_CENT10_RUNTIME_MQH
#define WAVE3_DEMO_CENT10_RUNTIME_MQH
#include "Manager.mqh"

// Side by side with H50: both runtimes take this lock in Wave3/State.mqh (same literal there).
// CENT10 checks it before opening any broker state, so a start while H50 (or another Wave3
// runtime) runs fails without writing to the CENT10 state or journal.
const string W3_DEMO_OWNER_LOCK="Wave3\\forward\\XAUUSDm.owner";
bool W3DemoOwnerFree(const string path)
  {
   int f=FileOpen(path,FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(f==INVALID_HANDLE) return false;
   FileClose(f);return true;
  }

// Quote adapter only. The frozen engine is called unchanged. Bars() is
// idempotent at the same quote time, allowing confirmed events to be copied
// before Quote() consumes them.
class W3DemoRuntime
  {
private:
   int m_raw;
   long m_seen_minute,m_checkpoint_minute,m_checkpoint_writes,m_admit_from;
   bool m_started,m_connected;
   W3Signal m_selected[];
   W3Quote m_selected_quotes[];
   bool Fail(const string code,const string detail)
     {
      healthy=false;status=code;W3DemoAction a;W3NoAction(a);W3Quote q;ZeroMemory(q);W3BrokerQuote(q);
      execution.journal.Event("RUNTIME|"+code+"|"+(string)W3DemoNow(),code,execution.state,a,q,EMPTY_VALUE,0,0,0,detail);return false;
     }
   bool Coverage(const W3Quote &q)
     {
      long minute=(q.t/60000)*60,expected=m_seen_minute<0?(sim_state.start_ms/60000+1)*60:m_seen_minute+60;
      if(m_seen_minute>=0 && minute<=m_seen_minute) return true;
      int i=engine.series.FirstM1(expected);
      if(i<ArraySize(engine.series.m1) && engine.series.m1[i].t<minute) return Fail("DATA_UNCERTAIN",W3T(engine.series.m1[i].t));
      m_seen_minute=minute;return true;
     }
   void SimEvent(const string name,const W3Basket &p,const W3Quote &q)
     {
      W3DemoState view;W3DemoReset(view);view.signal_id=p.signal_id;view.side=p.side;view.risk_price=p.risk;
      W3DemoAction a;W3NoAction(a);a.kind=name=="SIM_ENTRY"?ACT_ENTRY:ACT_EXIT;a.price=name=="SIM_ENTRY"?p.entry:(p.side>0?q.bid:q.ask);a.sl=p.initial_stop;a.volume=1;
      execution.journal.Event(name+"|"+p.signal_id,name,view,a,q,a.price,0,0,0,p.r_valid?"R="+W3D(p.r):"");
     }
   bool Apply(const W3Quote &q,const bool restoring)
     {
      if(!W3ValidQuote(q) || q.t<sim_state.last_raw_ms) return Fail("QUOTE_ORDER","invalid quote");
      if(!Coverage(q)) return false;
      W3Basket before=engine.manager.p;
      engine.Bars(q,sim_journal);
      W3Signal confirmed[];int count=ArraySize(engine.pending);ArrayResize(confirmed,count);
      for(int i=0;i<count;i++) confirmed[i]=engine.pending[i];
      engine.Quote(q,sim_journal);
      for(int i=0;i<count;i++)
        {
         W3Signal signal=confirmed[i];W3Pivot p=signal.side>0?signal.l2:signal.h2;execution.AddPivot(p);
         if(engine.manager.p.signal_id==signal.id && engine.manager.p.entry_ms==q.t)
           {
            SimEvent("SIM_ENTRY",engine.manager.p,q);
            if(!restoring)
              {int n=ArraySize(m_selected);ArrayResize(m_selected,n+1);ArrayResize(m_selected_quotes,n+1);m_selected[n]=signal;m_selected_quotes[n]=q;}
           }
        }
      if(engine.manager.p.r_valid && !engine.manager.p.active && engine.manager.p.exit_ms==q.t &&
         (before.active || engine.manager.p.entry_ms==q.t)) SimEvent("SIM_EXIT",engine.manager.p,q);
      execution.Touch(q);
      sim_state.processed++;
      if(q.t==sim_state.last_raw_ms) sim_state.same_ms_count++;else {sim_state.last_raw_ms=q.t;sim_state.same_ms_count=1;}
       return engine.healthy && sim_journal.healthy && execution.healthy && execution.journal.healthy;
     }
public:
   W3Engine engine;
   W3Journal sim_journal;
   W3State sim_state;
   W3DemoManager execution;
   bool healthy;
   string status;
   W3DemoRuntime(){m_raw=INVALID_HANDLE;m_seen_minute=-1;m_started=false;healthy=true;status="STARTING";m_checkpoint_minute=-1;m_checkpoint_writes=0;m_admit_from=0;m_connected=false;}
    virtual bool RefreshBars(const long through)
     {
      int n=ArraySize(engine.series.m1);if(n==0) return Fail("NO_HISTORY","seed is empty");
      long next=engine.series.m1[n-1].t+60,last=(through/60000)*60-60;if(next>last) return true;
      MqlRates recent[];ArraySetAsSeries(recent,false);
      int got=CopyRates(W3_SYMBOL,PERIOD_M1,0,2,recent);long available=0;
      if(got<=0){status="WAITING_HISTORY";return false;}
      for(int i=0;i<got;i++) if(((long)recent[i].time+60)*1000<=through) available=MathMax(available,(long)recent[i].time);
      last=MathMin(last,available);if(next>last) return true;
      MqlRates rates[];ArraySetAsSeries(rates,false);got=CopyRates(W3_SYMBOL,PERIOD_M1,(datetime)next,(datetime)last,rates);
      if(got<=0){status="WAITING_HISTORY";return false;}
      W3Bar bars[];ArrayResize(bars,got);int used=0;
      for(int i=0;i<got;i++)
        {
         W3Bar b;b.t=(long)rates[i].time;if(b.t<next || (b.t+60)*1000>through) continue;
         b.o=rates[i].open;b.h=rates[i].high;b.l=rates[i].low;b.c=rates[i].close;b.volume=(double)rates[i].tick_volume;b.spread=rates[i].spread*SymbolInfoDouble(W3_SYMBOL,SYMBOL_POINT);
         if(b.t<=engine.series.m1[ArraySize(engine.series.m1)-1].t) return Fail("BAR_ORDER",(string)b.t);
         engine.series.Add(b);bars[used++]=b;
        }
      if(used>0)
        {
         int f=FileOpen(sim_state.folder+"\\bars_m1.bin",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ);
         if(f==INVALID_HANDLE) return Fail("BAR_WRITE_FAILED",sim_state.folder);
         FileSeek(f,0,SEEK_END);uint written=FileWriteArray(f,bars,0,used);FileFlush(f);FileClose(f);
         if(written!=(uint)used) return Fail("BAR_WRITE_FAILED",sim_state.folder);
        }
      return true;
     }
   bool Checkpoint()
     {
      if(!sim_state.Save(engine)){status="WAITING_STATE_WRITE";return false;}
      m_checkpoint_minute=sim_state.last_raw_ms/60000;m_checkpoint_writes=sim_journal.writes;return true;
     }
   bool Start(const string folder,const string seed,const W3ExecutionMode mode,const double risk,const int maximum_per_day)
     {
      if(_Symbol!=W3_SYMBOL) return false;
      if(!MQLInfoInteger(MQL_TESTER) && TimeTradeServer()>0 && MathAbs((long)TimeTradeServer()-(long)TimeGMT())>60) return false;
      if(!MQLInfoInteger(MQL_TESTER) && !W3DemoOwnerFree(W3_DEMO_OWNER_LOCK))
        {status="OWNER_LOCK_HELD";Print("[WAVE3_DEMO][OWNER_LOCK_HELD] H50 or another Wave3 runtime owns XAUUSDm; no CENT10 state opened");return false;}
      if(!execution.Start(folder+"\\broker",mode,risk,maximum_per_day)) return false;
      sim_state.run_version=W3_DEMO_VERSION;sim_state.build_id="E3_M4_P0_H50_SIM_CENT10";
      long start=W3DemoNow();
      if(!sim_state.Open(folder+"\\simulation",seed,start,!MQLInfoInteger(MQL_TESTER))) return Fail("SIM_STATE_FAILED",folder);
      engine.Reset();engine.manager.half_exit=true;
      if(!engine.series.Load(seed)) return Fail("SEED_FAILED",seed);
      if(FileIsExist(sim_state.folder+"\\bars_m1.bin",FILE_COMMON) && !engine.series.Load(sim_state.folder+"\\bars_m1.bin",true)) return Fail("BAR_CACHE_FAILED",folder);
      if(!RefreshBars(sim_state.start_ms) || !sim_journal.Init(sim_state.folder)) return false;
      engine.Warm(sim_state.start_ms,sim_journal);
      m_raw=FileOpen(sim_state.folder+"\\quotes.bin",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ);
      if(m_raw==INVALID_HANDLE || FileSize(m_raw)%24!=0) return Fail("QUOTE_CACHE_FAILED",folder);
      long total=(long)(FileSize(m_raw)/24),saved=sim_state.processed;
      if(saved>total) return Fail("QUOTE_CACHE_TRUNCATED",folder);
      if(saved==0 && sim_state.restored && W3Fingerprint(engine)!=sim_state.checkpoint) return Fail("SIM_RESTORE_MISMATCH","warm state");
      sim_state.processed=0;sim_state.last_raw_ms=0;sim_state.same_ms_count=0;
      W3Quote batch[];ArrayResize(batch,65536);
      while(sim_state.processed<total)
        {
         uint n=FileReadArray(m_raw,batch,0,(uint)MathMin(65536,total-sim_state.processed));if(n==0) return Fail("QUOTE_CACHE_READ",folder);
         for(uint i=0;i<n;i++)
           {
            if(!Apply(batch[i],true)) return false;
            if(sim_state.processed==saved && sim_state.restored && W3Fingerprint(engine)!=sim_state.checkpoint) return Fail("SIM_RESTORE_MISMATCH",(string)saved);
           }
        }
      FileSeek(m_raw,0,SEEK_END);m_started=true;m_admit_from=W3DemoNow();m_connected=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
      healthy=Checkpoint();status=healthy?"READY":"WAITING_STATE_WRITE";return healthy;
     }
   bool Pump()
     {
       if(!m_started) return false;
       if(!healthy){execution.Process(false);return false;}
      bool connected=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
      if(connected!=m_connected)
        {
         W3DemoAction a;W3NoAction(a);W3Quote q;ZeroMemory(q);W3BrokerQuote(q);
         execution.journal.Event("CONNECTION|"+(string)W3DemoNow(),connected?"CONNECTION_RESTORED":"NO_CONNECTION",execution.state,a,q,EMPTY_VALUE,0,0,0,"new entry requires a post-reconnect signal");
        }
      if(connected && !m_connected) m_admit_from=W3DemoNow();
      m_connected=connected;
      if(!connected){status="NO_CONNECTION";return false;}
      W3Quote latest;if(!W3BrokerQuote(latest)) return false;
      execution.Reconcile(latest);
      if(!sim_state.healthy && !Checkpoint()){execution.Process(false);return false;}
       if(!RefreshBars(latest.t)){execution.Process(false);return false;}
      long begin=sim_state.last_raw_ms>0?sim_state.last_raw_ms:sim_state.start_ms;
      if(latest.t<begin){execution.Process();status="READY";return true;}
       MqlTick ticks[];ResetLastError();int count=ReadTicks(ticks,begin,latest.t);
       if(count<0 || GetLastError()!=0){status="WAITING_TICKS";execution.Process(false);return false;}
      W3Quote quotes[];ArrayResize(quotes,count);int used=0;
      for(int i=0;i<count;i++){W3Quote q;q.t=ticks[i].time_msc;q.bid=ticks[i].bid;q.ask=ticks[i].ask;if(W3ValidQuote(q)) quotes[used++]=q;}
      long skip=sim_state.last_raw_ms==begin?sim_state.same_ms_count:0;int prefix=0;
      while(prefix<used && quotes[prefix].t==begin) prefix++;
      if(prefix<skip) return Fail("TICK_HISTORY_CHANGED",(string)begin);
      if(skip>0)
        {
         W3Quote tail[];ArrayResize(tail,(int)skip);FileSeek(m_raw,-24*skip,SEEK_END);
         uint read=FileReadArray(m_raw,tail,0,(int)skip);FileSeek(m_raw,0,SEEK_END);
         if(read!=(uint)skip) return Fail("QUOTE_CACHE_TAIL",(string)begin);
         for(int i=0;i<(int)skip;i++) if(tail[i].t!=quotes[i].t || tail[i].bid!=quotes[i].bid || tail[i].ask!=quotes[i].ask) return Fail("TICK_HISTORY_CHANGED",(string)begin);
        }
      ArrayResize(m_selected,0);ArrayResize(m_selected_quotes,0);
      for(int i=(int)skip;i<used;i++)
        {
         if(quotes[i].t<sim_state.start_ms) continue;
         if(FileWriteStruct(m_raw,quotes[i])!=24) return Fail("QUOTE_WRITE_FAILED",sim_state.folder);
         FileFlush(m_raw);if(!Apply(quotes[i],false)){healthy=false;return false;}
        }
      if(sim_state.last_raw_ms/60000!=m_checkpoint_minute || sim_journal.writes!=m_checkpoint_writes) if(!Checkpoint()) return false;
      execution.Process();
      for(int i=0;i<ArraySize(m_selected);i++)
        {
         bool live_setup=engine.manager.p.active && engine.manager.p.signal_id==m_selected[i].id;
         execution.Submit(m_selected[i],m_selected_quotes[i],healthy && live_setup,m_admit_from);
        }
       healthy=engine.healthy && sim_journal.healthy && execution.healthy && execution.journal.healthy && execution.store.healthy;
      status=healthy?"READY":"DATA_OR_STATE_ERROR";return healthy;
     }
    virtual int ReadTicks(MqlTick &ticks[],const long begin,const long end)
      {return CopyTicksRange(W3_SYMBOL,ticks,COPY_TICKS_ALL,(ulong)begin,(ulong)end);}
    void Close()
     {
      if(m_started && healthy) Checkpoint();
      if(m_raw!=INVALID_HANDLE) FileClose(m_raw);m_raw=INVALID_HANDLE;
      sim_journal.Close();sim_state.Close();execution.Close();m_started=false;
     }
  };
#endif
