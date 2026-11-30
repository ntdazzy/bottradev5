#ifndef WAVE3_SESSION_MQH
#define WAVE3_SESSION_MQH
#include "State.mqh"

class W3Session
  {
private:
   int m_raw;
   string m_seed;
   bool m_started;
   long m_seen_minute;
   long m_checkpoint_minute,m_checkpoint_writes;
   bool Fail(const string event,const string detail)
     { status=event; healthy=false; W3Error("Session",event,detail);journal.Warning(event,detail,true,"ERROR"); return false; }
   bool WaitFor(const string event,const string detail)
     { if(status!=event){W3Error("Session",event,detail);journal.Warning(event,detail);}status=event;return false; }
public:
   W3Engine engine;
   W3Journal journal;
   W3State state;
   bool healthy;
   string status;
   W3Session() { m_raw=INVALID_HANDLE; m_started=false; healthy=true; status="STARTING"; m_seen_minute=-1; m_checkpoint_minute=-1;m_checkpoint_writes=0; }
   bool Checkpoint()
     {
      if(!state.Save(engine)) return WaitFor("WAITING_STATE_WRITE",state.folder);
      m_checkpoint_minute=state.last_raw_ms/60000;m_checkpoint_writes=journal.writes;status="OBSERVING";return true;
     }
   bool RefreshBars(const long through_ms)
     {
      int n=ArraySize(engine.series.m1); if(n==0) return Fail("NO_SEED_BARS",m_seed);
      long next=engine.series.m1[n-1].t+60,last=(through_ms/60000)*60-60;
      if(next>last) return true;
      // During a session break the requested wall-clock range can contain no
      // bars (CopyRates then returns 4401). Bound it by a real, closed bar.
      MqlRates recent[];ArraySetAsSeries(recent,false);ResetLastError();
      int recent_count=CopyRates(W3_SYMBOL,PERIOD_M1,0,2,recent);long available=0;
      if(recent_count<=0) return WaitFor("WAITING_BAR_HISTORY",(string)next);
      for(int i=0;i<recent_count;i++) if(((long)recent[i].time+60)*1000<=through_ms) available=MathMax(available,(long)recent[i].time);
      if(available==0) return WaitFor("WAITING_BAR_HISTORY",(string)next);
      last=MathMin(last,available);if(next>last) return true;
      MqlRates rates[]; ArraySetAsSeries(rates,false); ResetLastError();
      int count=CopyRates(W3_SYMBOL,PERIOD_M1,(datetime)next,(datetime)last,rates);
      if(count<0) return WaitFor("WAITING_BAR_HISTORY",(string)next);
      if(count==0) return WaitFor("WAITING_BAR_HISTORY",(string)next);
      W3Bar added[]; ArrayResize(added,count);int used=0;double point=SymbolInfoDouble(W3_SYMBOL,SYMBOL_POINT);
      for(int i=0;i<count;i++)
        {
         if((long)rates[i].time<next || ((long)rates[i].time+60)*1000>through_ms) continue;
         W3Bar b; b.t=(long)rates[i].time;b.o=rates[i].open;b.h=rates[i].high;b.l=rates[i].low;b.c=rates[i].close;
         b.volume=(double)rates[i].tick_volume;b.spread=rates[i].spread*point;
         if(b.t<=engine.series.m1[ArraySize(engine.series.m1)-1].t) return Fail("BAR_ORDER",(string)b.t);
         engine.series.Add(b);added[used++]=b;
        }
      if(used>0)
        {
         int f=FileOpen(state.folder+"\\bars_m1.bin",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ);
         if(f==INVALID_HANDLE) return Fail("BAR_CACHE_OPEN",state.folder);
         FileSeek(f,0,SEEK_END);uint written=FileWriteArray(f,added,0,used);FileFlush(f);FileClose(f);
         if(written!=(uint)used) return Fail("BAR_CACHE_WRITE",state.folder);
        }
      return true;
     }
   bool Coverage(const W3Quote &q)
     {
      long minute=(q.t/60000)*60;
      long expected=m_seen_minute<0?(state.start_ms/60000+1)*60:m_seen_minute+60;
      if(m_seen_minute>=0 && minute<=m_seen_minute) return true;
      int i=engine.series.FirstM1(expected);
      if(i<ArraySize(engine.series.m1) && engine.series.m1[i].t<minute)
         return Fail("MISSING_TICK",W3T(engine.series.m1[i].t));
      m_seen_minute=minute;return true;
     }
   bool Start(const string folder,const string seed,const long start_ms,const bool native_history=true,const bool global_owner=true)
     {
      m_seed=seed;healthy=true;engine.Reset();m_seen_minute=-1;
      if(!OBSERVE_ONLY || WAVE3_OBSERVE_ONLY!=1) return Fail("OBSERVE_GUARD",folder);
      if(!state.Open(folder,seed,start_ms,global_owner)) return Fail("STATE_OPEN",folder);
      if(!engine.series.Load(seed)) return Fail("SEED_LOAD",seed);
      if(FileIsExist(folder+"\\bars_m1.bin",FILE_COMMON) && !engine.series.Load(folder+"\\bars_m1.bin",true)) return Fail("BAR_CACHE_LOAD",folder);
      if(native_history && !RefreshBars(state.start_ms)) return false;
      if(!journal.Init(folder)) return Fail("JOURNAL_OPEN",folder);
      engine.Warm(state.start_ms,journal);
      m_raw=FileOpen(folder+"\\quotes.bin",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ);
      if(m_raw==INVALID_HANDLE || FileSize(m_raw)%24!=0) return Fail("RAW_CACHE_INVALID",folder);
      long count=(long)(FileSize(m_raw)/24),saved=state.processed;
      if(saved>count) return Fail("RAW_CACHE_TRUNCATED",folder);
      if(saved==0 && state.restored && W3Fingerprint(engine)!=state.checkpoint) return Fail("RESTART_STATE_MISMATCH","warm state");
      W3Quote batch[];ArrayResize(batch,65536);long done=0;state.last_raw_ms=0;state.same_ms_count=0;
      while(done<count)
        {
         uint got=FileReadArray(m_raw,batch,0,(uint)MathMin(65536,count-done));if(got==0) return Fail("RAW_CACHE_READ",folder);
         for(uint i=0;i<got;i++)
           {
            W3Quote q=batch[i];if(!W3ValidQuote(q) || (done>0 && q.t<state.last_raw_ms)) return Fail("RAW_QUOTE_ORDER",folder);
            if(!Coverage(q)) return false;
            journal.QuoteContext(q,state.last_raw_ms,true);engine.Quote(q,journal);done++;
            if(q.t==state.last_raw_ms) state.same_ms_count++;else { state.last_raw_ms=q.t;state.same_ms_count=1; }
            if(done==saved && state.restored && W3Fingerprint(engine)!=state.checkpoint) return Fail("RESTART_STATE_MISMATCH",(string)saved);
           }
        }
      state.processed=count;FileSeek(m_raw,0,SEEK_END);m_started=true;
      healthy=engine.healthy && journal.healthy && Checkpoint();if(!healthy) status="STATE_FAILED";
      return healthy;
     }
   bool Feed(const W3Quote &q)
     {
      if(!healthy || !m_started || !W3ValidQuote(q)) return false;
      if(q.t<state.start_ms) return true;
      if(state.last_raw_ms>q.t) return Fail("QUOTE_ORDER",(string)q.t);
      if(!Coverage(q)) return false;
      if(FileWriteStruct(m_raw,q)!=24) return Fail("RAW_CACHE_WRITE",state.folder);
      FileFlush(m_raw);
      journal.QuoteContext(q,state.last_raw_ms,false);engine.Quote(q,journal);state.processed++;
      if(q.t==state.last_raw_ms) state.same_ms_count++;else { state.last_raw_ms=q.t;state.same_ms_count=1; }
      healthy=engine.healthy && journal.healthy;return healthy;
     }
   bool Ingest(const W3Quote &quotes[],const long begin)
     {
      long skip=state.last_raw_ms==begin?state.same_ms_count:0;
      int count=ArraySize(quotes),prefix=0;
      while(prefix<count && quotes[prefix].t==begin) prefix++;
      if(prefix<skip) return Fail("TICK_HISTORY_CHANGED",(string)begin);
      if(skip>0)
        {
         W3Quote tail[];ArrayResize(tail,(int)skip);
         FileSeek(m_raw,-24*skip,SEEK_END);uint read=FileReadArray(m_raw,tail,0,(int)skip);
         FileSeek(m_raw,0,SEEK_END);
         if(read!=(uint)skip) return Fail("RAW_TAIL_READ",(string)begin);
         for(int i=0;i<(int)skip;i++)
            if(tail[i].t!=quotes[i].t || tail[i].bid!=quotes[i].bid || tail[i].ask!=quotes[i].ask)
               return Fail("TICK_HISTORY_CHANGED",(string)begin);
        }
      for(int i=(int)skip;i<count;i++) if(!Feed(quotes[i])) return false;
      return true;
     }
   bool Pump()
     {
      if(!healthy || !m_started) return false;
      // A temporarily locked checkpoint must succeed before accepting more quotes.
      if(!state.healthy && !Checkpoint()) return false;
      MqlTick latest;if(!SymbolInfoTick(W3_SYMBOL,latest) || latest.bid<=0 || latest.ask<latest.bid) return WaitFor("NO_PRICE",W3_SYMBOL);
      long begin=state.last_raw_ms>0?state.last_raw_ms:state.start_ms;
      if(latest.time_msc<begin){ status="WAITING_NEW_QUOTE";return true; }
      if(!RefreshBars(latest.time_msc)) return false;
      MqlTick ticks[];ResetLastError();int count=CopyTicksRange(W3_SYMBOL,ticks,COPY_TICKS_ALL,(ulong)begin,(ulong)latest.time_msc);int error=GetLastError();
      if(count<0 || error!=0) return WaitFor("WAITING_TICK_HISTORY",(string)begin);
      W3Quote valid[];ArrayResize(valid,count);int used=0;
      for(int i=0;i<count;i++)
        {
         W3Quote q;q.t=ticks[i].time_msc;q.bid=ticks[i].bid;q.ask=ticks[i].ask;
         if(!W3ValidQuote(q)) continue;
         valid[used++]=q;
        }
      ArrayResize(valid,used);
      if(!Ingest(valid,begin)) return false;
      // Quotes are flushed before decisions. JSON is a replay checkpoint, not the
      // sole record: save each observed minute or journal event, and on shutdown.
      if(state.last_raw_ms/60000!=m_checkpoint_minute || journal.writes!=m_checkpoint_writes) return Checkpoint();
      status="OBSERVING";return true;
     }
   void Close()
     {
      if(m_started && healthy) Checkpoint();
      if(m_raw!=INVALID_HANDLE) FileClose(m_raw);m_raw=INVALID_HANDLE;
      journal.Close();state.Close();m_started=false;
     }
  };
#endif
