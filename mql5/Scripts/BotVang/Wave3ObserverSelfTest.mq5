#property script_show_inputs
#include <BotVang/Wave3/Session.mqh>
input string InpSeed="Wave3\\observer\\seed_m1.bin";
input string InpFolder="Wave3\\observer_tests_v1";
input bool InpPrefix=true;
input bool InpCloseTerminal=false;
int passed=0,failed=0;
long prefix_states=0;
void Check(const bool condition,const string name)
  { if(condition) passed++;else { failed++;Print("[WAVE3_TEST] FAIL ",name); } }
bool Near(const double a,const double b) { return MathAbs(a-b)<1e-10; }
W3Quote Quote(const int side,const long t,const double exit_price)
  { W3Quote q;q.t=t;q.bid=exit_price-(side<0?.1:0);q.ask=exit_price+(side>0?.1:0);return q; }
void StartPosition(W3Manager &m,W3Journal &log,const int side,const long time)
  {
   W3Signal s;ZeroMemory(s);s.id="test";s.side=side;s.sl=100-side*10;
   W3Quote q;q.t=time;q.bid=side>0?99.9:100;q.ask=side>0?100:100.1;m.Enter(s,q,log);
  }
void ManagementTests()
  {
   W3Journal log;W3Manager m;long time=(long)D'2026.01.01 00:00:00'*1000;
   for(int side=-1;side<=1;side+=2)
     {
      StartPosition(m,log,side,time);W3Quote q=Quote(side,time+1000,100+side*10);
      m.Quote(q,log);Check(m.p.hit1_ms==q.t && Near(m.p.stop,100-side*10) && Near(m.p.remaining,1),"P0 +1R unchanged "+(string)side);
      q=Quote(side,time+2000,100+side*20.4);m.Quote(q,log);
      Check(m.p.hit2_ms==q.t && Near(m.p.realized,1.4) && Near(m.p.remaining,.3),"H70 exact baseline "+(string)side);
      W3Pivot pivot;ZeroMemory(pivot);pivot.valid=true;pivot.kind=-side;pivot.formed=time/1000;pivot.known=time/1000+300;pivot.price=100+side*5;pivot.buffer=.1;
      q.t=time+300000;m.Trail(pivot,q,log);
      Check(m.p.trail_updates==0 && m.p.rejected_pre_entry==1,"reject formed before entry "+(string)side);
      pivot.formed=time/1000+1;pivot.known=(time+2000)/1000;m.Trail(pivot,q,log);
      Check(m.p.trail_updates==0,"reject known at TP2 "+(string)side);
      pivot.known=time/1000+300;m.Trail(pivot,q,log);
      double stop=100+side*4.9;
      Check(m.p.trail_updates==1 && Near(m.p.stop,stop),"post-entry runner "+(string)side);
      pivot.price=100;m.Trail(pivot,q,log);Check(Near(m.p.stop,stop),"never loosen "+(string)side);
      m.Quote(q,log);
      q=Quote(side,time+301000,100+side*4.8);m.Quote(q,log);
      Check(!m.p.active && m.p.status=="RUNNER_EXIT" && Near(m.p.r,1.544),"runner actual quote "+(string)side);
      StartPosition(m,log,side,time);q=Quote(side,time+120000,100-side*12);m.Quote(q,log);
      Check(m.p.status=="GAP_STOP" && Near(m.p.r,-1.2),"gap actual fill "+(string)side);
      StartPosition(m,log,side,time);q=Quote(side,time+86399999,100+side*5);m.Quote(q,log);
      Check(m.p.active,"not expired before 24h "+(string)side);
      q.t=time+86400000;m.Quote(q,log);
      Check(m.p.status=="TIMEOUT" && m.p.exit_ms==time+86400000 && Near(m.p.r,.5),"24h quote timeout "+(string)side);
      StartPosition(m,log,side,time);m.p.last_quote_ms=time+86399000;q=Quote(side,time+86400000,100+side*5);m.Quote(q,log);
      Check(m.p.status=="TIMEOUT" && Near(m.p.r,.5),"deadline without next high-low "+(string)side);
      StartPosition(m,log,side,time);q=Quote(side,time+86461000,100+side*4);m.Quote(q,log);
      Check(m.p.status=="TIMEOUT_GAP" && Near(m.p.r,.4),"market closed deadline "+(string)side);
      StartPosition(m,log,side,time);q=Quote(side,time+86400000,100-side*12);m.Quote(q,log);
      Check(m.p.status=="GAP_STOP" && Near(m.p.r,-1.2),"stop before timeout "+(string)side);
      StartPosition(m,log,side,time);W3Bar b;ZeroMemory(b);b.t=time/1000;b.l=side>0?89:79;b.h=side>0?121:111;b.c=100;b.spread=0;
      m.FinishM1(b,log);Check(m.p.unresolved && !m.p.r_valid && m.p.status=="AMBIGUOUS","M1 ambiguity "+(string)side);
      q=Quote(side,time+86399000,100);m.Reserve(q,log);Check(m.p.unresolved,"ambiguous reserves basket "+(string)side);
      q=Quote(side,time+86400000,100);m.Reserve(q,log);Check(!m.p.unresolved && m.p.release_ms==time+86459999,"ambiguous release "+(string)side);
     }
   Check(OBSERVE_ONLY && WAVE3_OBSERVE_ONLY==1,"observe guards");
  }
void PrefixTests()
  {
   W3Engine full,prefix;W3Journal disabled;
   if(!full.series.Load(InpSeed)){ Check(false,"prefix seed");return; }
   long comparisons=0;bool equal=true;
   for(int i=0;i<ArraySize(full.series.m1) && !IsStopped();i++)
     {
      W3Bar b=full.series.m1[i];prefix.series.Add(b);
      W3Quote q;q.t=b.t*1000;q.bid=b.o;q.ask=b.o+b.spread;
      full.Quote(q,disabled,true);prefix.Quote(q,disabled,true);
      if(W3Fingerprint(full)!=W3Fingerprint(prefix) || full.last_signal.id!=prefix.last_signal.id)
        { equal=false;Print("[WAVE3_TEST] PREFIX_MISMATCH ",i);break; }
      full.manager.FinishM1(b,disabled);prefix.manager.FinishM1(b,disabled);comparisons++;
     }
   Check(equal && comparisons==ArraySize(full.series.m1),"all M1 prefix signal/state");
   prefix_states=comparisons;
   PrintFormat("[WAVE3_TEST] PREFIX_STATES=%I64d",comparisons);
  }
void FailureTests()
  {
   long start=(long)D'2026.01.04 23:40:00'*1000;
   W3Session a;
   bool opened=a.Start(InpFolder+"\\missing_tick",InpSeed,start,false,false);Check(opened,"missing tick fixture");
   if(opened)
     {
      W3Quote q=Quote(1,start,4400);Check(a.Feed(q),"first quote");
      q.t=start+180000;Check(!a.Feed(q) && a.status=="MISSING_TICK","missing minute fails closed");
     }
   a.Close();
   W3State one,two;bool owner=one.Open(InpFolder+"\\owner1",InpSeed,start,true);
   Check(owner,"global owner first");
   if(owner) Check(!two.Open(InpFolder+"\\owner2",InpSeed,start,true),"global owner blocks second chart");
   two.Close();one.Close();
   string torn=InpFolder+"\\torn";W3Journal journal;
   Check(journal.Init(torn),"journal fresh");journal.Close();
   int f=FileOpen(torn+"\\events.csv",FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f!=INVALID_HANDLE){FileSeek(f,0,SEEK_END);FileWriteString(f,"broken;partial");FileClose(f);}
   Check(!journal.Init(torn),"torn row fails closed");journal.Close();
   W3Session changed;
   opened=changed.Start(InpFolder+"\\changed_tick",InpSeed,start,false,false);Check(opened,"changed quote fixture");
   if(opened)
     {
      W3Quote quotes[];ArrayResize(quotes,2);quotes[0]=Quote(1,start+1,4400);quotes[1]=Quote(1,start+1,4401);
      Check(changed.Ingest(quotes,start),"two quotes same millisecond");
      Check(changed.Ingest(quotes,start+1) && changed.state.processed==2,"same millisecond not duplicated");
      quotes[0].bid-=.01;Check(!changed.Ingest(quotes,start+1) && changed.status=="TICK_HISTORY_CHANGED","changed history fails closed");
     }
   changed.Close();
   W3Session truncated;string broken=InpFolder+"\\truncated_raw";
   opened=truncated.Start(broken,InpSeed,start,false,false);Check(opened,"truncated quote fixture");truncated.Close();
   f=FileOpen(broken+"\\quotes.bin",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(f!=INVALID_HANDLE){FileSeek(f,0,SEEK_END);FileWriteInteger(f,1,CHAR_VALUE);FileClose(f);}
   Check(!truncated.Start(broken,InpSeed,start,false,false),"truncated binary fails closed");truncated.Close();
   W3Session locked;string locked_folder=InpFolder+"\\locked_state";
   opened=locked.Start(locked_folder,InpSeed,start,false,false);Check(opened,"locked state fixture");
   if(opened)
     {
      f=FileOpen(locked_folder+"\\state.json",FILE_READ|FILE_BIN|FILE_COMMON);
      Check(f!=INVALID_HANDLE,"reader locks JSON");
      Check(!locked.Checkpoint(),"locked JSON reproduces save failure");
      Check(locked.healthy && !locked.state.healthy && locked.status=="WAITING_STATE_WRITE","temporary lock waits without losing session");
      if(f!=INVALID_HANDLE) FileClose(f);
      Check(locked.Checkpoint() && locked.state.healthy && locked.status=="OBSERVING","write succeeds after reader closes");
     }
   locked.Close();
  }
void OnStart()
  {
   ManagementTests();FailureTests();if(InpPrefix) PrefixTests();
   string result=StringFormat("{\"passed\":%d,\"failed\":%d,\"prefix_states\":%I64d,\"complete\":%s}",passed,failed,prefix_states,IsStopped()?"false":"true");
   int f=FileOpen(InpFolder+"\\selftest.json",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f!=INVALID_HANDLE){FileWriteString(f,result);FileClose(f);}
   Print("[WAVE3_TEST] ",result);if(InpCloseTerminal) TerminalClose(failed==0?0:1);
  }
