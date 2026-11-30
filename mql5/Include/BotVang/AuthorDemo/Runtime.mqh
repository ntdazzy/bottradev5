#ifndef BOTVANG_AUTHOR_DEMO_RUNTIME
#define BOTVANG_AUTHOR_DEMO_RUNTIME
#include <BotVang/AuthorObserver/Runtime.mqh>
#include <BotVang/AuthorDemo/Store.mqh>
#include <BotVang/AuthorDemo/Broker.mqh>

class DRuntime
{
private:
   DConfig m_config;
   DHeader m_header;
   DPlan m_plans[];
   RFrame m_frames[2];
   DStore m_store;
   DBroker m_broker;
   double m_tick;
   bool m_restored,m_failed,m_blocked;
   bool m_health_error;
   long m_last_quote,m_health_at;
   string m_reason;
   bool Save(void) { if(m_store.Save(m_header,m_plans)) return true; Fail("STATE_WRITE_FAILED"); return false; }
   void Fail(const string reason)
   { m_failed=true; m_reason=reason; PrintFormat("[AUTHOR_DEMO] module=Runtime event=FAILED type=%s new_entries=false",reason); }
   RBar Convert(const MqlRates &r,const ENUM_TIMEFRAMES tf)
   {
      RBar b; b.opened=(long)r.time*1000; b.known=b.opened+(long)PeriodSeconds(tf)*1000;
      b.o=r.open; b.h=r.high; b.l=r.low; b.c=r.close; b.volume=(double)r.tick_volume; return b;
   }
   bool Log(const string event,const DPlan &p,const MqlTick &q,const string detail)
   { if(m_store.Log(event,m_config,p,q,detail)) return true; Fail("JOURNAL_FAILED"); return false; }
   bool Warm(const int index,const MqlTick &q)
   {
      RFrame f=m_frames[index]; MqlRates bars[]; ArraySetAsSeries(bars,false); ResetLastError();
      bool recovering=m_header.seed[index]>=0;
      int count=recovering?CopyRates(m_config.symbol,f.tf,(datetime)(m_header.seed[index]/1000),(datetime)(q.time_msc/1000),bars):
                           CopyRates(m_config.symbol,f.tf,0,1501,bars);
      if(count<=0) { m_reason="HISTORY_NOT_READY"; return true; }
      if(recovering && (long)bars[0].time*1000!=m_header.seed[index]) { Fail("RECOVERY_SEED_HISTORY_MISSING"); return false; }
      uint hash=2166136261; int used=0; bool matched=false; RSample s; RClear(s);
      for(int i=0;i<count;i++)
      {
         RBar b=Convert(bars[i],f.tf); if(b.known>q.time_msc) break;
         if(recovering&&b.opened>m_header.last_open[index]) break;
         if(!recovering&&used==0) m_header.seed[index]=b.opened;
         f.Step(b,m_tick,s); hash=DBarHash(hash,b); used++;
         if(recovering&&b.opened==m_header.last_open[index])
         {
            if(hash!=m_header.hash[index]||s.seq!=m_header.seq[index]) { Fail("RECOVERY_CLOSED_HISTORY_CHANGED"); return false; }
            matched=true;
         }
      }
      if(used==0) { m_reason="NO_CLOSED_CANDLES"; return true; }
      if(recovering&&!matched) { Fail("RECOVERY_LAST_CANDLE_MISSING"); return false; }
      f.ready=true; m_frames[index]=f; m_header.last_open[index]=f.last_open; m_header.hash[index]=hash; m_header.seq[index]=s.seq;
      if(!Save()) return false;
      DPlan p; ZeroMemory(p); p.provider=f.provider; p.known=m_header.seed[index]; p.source_entry=p.fill=p.stop=p.target=EMPTY_VALUE;
      return Log(recovering?"SOURCE_RESTORED":"SOURCE_WARMED",p,q,"closed_history_only; no_old_entries; candles="+(string)used);
   }
   bool Add(const RProvider provider,const RSample &s,const MqlTick &q,const bool late)
   {
      if(!(s.buy||s.sell)) return true;
      for(int i=0;i<ArraySize(m_plans);i++) if(m_plans[i].provider==provider&&m_plans[i].known==s.known) return true;
      DPlan p; ZeroMemory(p); p.provider=provider; p.seq=s.seq; p.side=s.buy?1:-1; p.known=s.known;
      p.status=D_WAIT; p.source_entry=s.entry; p.atr=s.atr; p.stop=s.stop; p.target=s.target; p.volume=m_config.lot;
      p.fill=EMPTY_VALUE; p.expires=provider==R_GIMMEE?s.working_until:0;
      string reason="";
      if(s.buy&&s.sell) reason="AMBIGUOUS_SOURCE_DIRECTIONS";
      else if(late) reason="LATE_SOURCE_OBSERVATION_NO_RECONSTRUCTED_ENTRY";
      else if(q.time_msc<s.known||!RValid(s.atr)||s.atr<=0) reason="KNOWN_TIME_OR_ATR_UNAVAILABLE";
      else if(provider==R_GIMMEE)
      {
         if(p.expires<=q.time_msc) reason="PENDING_WINDOW_UNAVAILABLE_OR_EXPIRED";
         else if(p.side*(p.source_entry-(p.side==1?q.ask:q.bid))<=0) reason="PENDING_ALREADY_CROSSED_NO_MARKET_SUBSTITUTION";
         else if(!RValid(p.stop)||p.side*(p.source_entry-p.stop)<=0) reason="INVALID_AUTHORED_STOP";
      }
      if(RValid(p.atr)&&p.atr>0&&RValid(p.source_entry))
      { DLevels(p,provider==R_GIMMEE?p.source_entry:(p.side==1?q.ask:q.bid),m_tick); p.fill=EMPTY_VALUE; }
      if(reason!="") p.status=D_REJECTED;
      int size=ArraySize(m_plans); if(ArrayResize(m_plans,size+1)!=size+1) { Fail("PLAN_MEMORY_FAILED"); return false; }
      m_plans[size]=p;
      if(!Log("SOURCE_SIGNAL",p,q,reason==""?"closed_candle; source_rules_unchanged":reason)) return false;
      return Save();
   }
   bool Warning(const RSample &s,const MqlTick &q)
   {
      if(!s.false_break||s.known>q.time_msc) return true;
      for(int i=0;i<ArraySize(m_plans);i++)
      {
         DPlan p=m_plans[i];
         if(!DWarningFor(p,s,q.time_msc)) continue;
         p.exit_requested=true; p.exit_reason=D_WARNING; m_plans[i]=p;
         if(!Log("OWNED_SOURCE_WARNING",p,q,"warning_known_ms="+(string)s.known)) return false;
      }
      return Save();
   }
   bool Advance(const int index,const MqlTick &q)
   {
      RFrame f=m_frames[index]; MqlRates bars[]; ArraySetAsSeries(bars,false); ResetLastError();
      int count=CopyRates(m_config.symbol,f.tf,(datetime)(f.last_open/1000),(datetime)(q.time_msc/1000),bars);
      if(count<=0) { m_blocked=true; m_reason="NEW_CANDLES_UNAVAILABLE"; return true; }
      int latest=-1;
      for(int i=0;i<count;i++) if((long)bars[i].time*1000+(long)PeriodSeconds(f.tf)*1000<=q.time_msc) latest=i;
      for(int i=0;i<count;i++)
      {
         RBar b=Convert(bars[i],f.tf); if(b.opened<=f.last_open||b.known>q.time_msc) continue;
         RSample s; f.Step(b,m_tick,s); m_header.hash[index]=DBarHash(m_header.hash[index],b);
         m_header.last_open[index]=b.opened; m_header.seq[index]=s.seq; m_frames[index]=f;
         if(f.provider==R_GIMMEE)
         {
            RBar working=Convert(bars[count-1],f.tf);
            if(working.opened<=q.time_msc&&working.known>q.time_msc) s.working_until=working.known;
         }
         if(!Warning(s,q)||!Add(f.provider,s,q,i<latest)||!Save()) return false;
      }
      return true;
   }
   bool Reconcile(const MqlTick &q)
   {
      for(int i=0;i<ArraySize(m_plans);i++)
      {
         DPlan p=m_plans[i]; if(p.status!=D_ENTERING&&p.status!=D_OPEN&&p.status!=D_EXITING) continue;
         bool changed=false,settled=false; double net=0; string reason=""; int before=p.status;
         if(!m_broker.Snapshot(m_config,p,changed,settled,net,reason)) { m_blocked=true; m_reason=reason; continue; }
         if(changed)
         {
            m_plans[i]=p; if(!Save()) return false;
            if(!Log(settled?"BROKER_SETTLED":before==D_ENTERING?"BROKER_FILLED":"BROKER_RECONCILED",p,q,
                    settled?"net_including_broker_costs="+DoubleToString(net,8):"broker_position_not_assumed_from_reply")) return false;
         }
      }
      for(int i=PositionsTotal()-1;i>=0;i--)
      {
         ulong ticket=PositionGetTicket(i); if(ticket==0||PositionGetString(POSITION_SYMBOL)!=m_config.symbol) continue;
         ulong magic=(ulong)PositionGetInteger(POSITION_MAGIC); if(magic<DMagic(1)||magic>DMagic(3)) continue;
         ulong id=(ulong)PositionGetInteger(POSITION_IDENTIFIER); bool found=false;
         for(int j=0;j<ArraySize(m_plans);j++) if(m_plans[j].position_id==id&&m_plans[j].status!=D_DONE&&m_plans[j].status!=D_REJECTED) found=true;
         if(!found) { m_blocked=true; m_reason="UNTRACKED_OWNED_BROKER_POSITION"; }
      }
      return true;
   }
   bool Act(const int index,const int action,const MqlTick &q)
   {
      DPlan p=m_plans[index]; string reason=""; MqlTradeResult result;
      if(action==0) p.status=D_ENTERING;
      if(action==2) { p.status=D_EXITING; p.action_number++; p.exit_sent_volume=p.volume; p.action_order=p.action_deal=0; }
      p.request_ms=q.time_msc; p.last_action=action; p.request_rejected=false; m_plans[index]=p;
      if(!Save()||!Log("REQUEST_INTENT",p,q,"action="+(string)action)) return false;
      DReply reply=m_broker.Send(m_config,p,action,q,result,reason); p.retcode=result.retcode;
      if(action==0) p.entry_order=result.order;
      if(action==2) { p.action_order=result.order; p.action_deal=result.deal; }
      if(reply==D_NO_SEND)
      {
         p.request_rejected=true;
         p.status=action==0?D_REJECTED:D_OPEN;
         if(action!=0) { m_blocked=true; m_reason=reason; }
      }
      if(reply==D_UNCERTAIN) { m_blocked=true; m_reason=reason; }
      m_plans[index]=p; if(!Save()) return false;
      return Log("BROKER_REPLY",p,q,"action="+(string)action+"; "+reason);
   }
   bool Manage(const MqlTick &q,const bool entries)
   {
      for(int i=0;i<ArraySize(m_plans);i++)
      {
         DPlan p=m_plans[i];
         if(p.status==D_WAIT)
         {
            if(p.provider==R_GIMMEE&&q.time_msc>=p.expires)
            { p.status=D_REJECTED; m_plans[i]=p; if(!Save()||!Log("PENDING_EXPIRED",p,q,"exclusive_before_cross")) return false; continue; }
            if(!entries) continue;
            if(p.provider==R_GIMMEE&&p.side*((p.side==1?q.ask:q.bid)-p.source_entry)<0) continue;
            if(m_blocked||m_failed)
            { p.status=D_REJECTED; m_plans[i]=p; if(!Save()||!Log("ENTRY_NOT_SENT",p,q,"execution_unavailable; "+m_reason)) return false; continue; }
            p.request_price=p.side==1?q.ask:q.bid; DLevels(p,p.request_price,m_tick); p.fill=EMPTY_VALUE;
            m_plans[i]=p; if(!Act(i,0,q)) return false;
         }
         else if(p.status==D_OPEN)
         {
            int exit=DPriceExit(p,q);
            if(exit!=D_NONE) { p.exit_requested=true; p.exit_reason=exit; m_plans[i]=p; }
            if(p.request_rejected&&q.time_msc-p.request_ms<5000) continue;
            if(p.exit_requested) { if(!Act(i,2,q)) return false; }
            else if(!p.protection_ready) { if(!Act(i,1,q)) return false; }
         }
      }
      return true;
   }
   void Health(const MqlTick &q)
   {
      long heartbeat=(long)(MQLInfoInteger(MQL_TESTER)?TimeCurrent():TimeTradeServer())*1000;
      if(heartbeat<=0&&!MQLInfoInteger(MQL_TESTER)) heartbeat=(long)TimeLocal()*1000;
      long cadence=MQLInfoInteger(MQL_TESTER)?60000:1000;
      if(heartbeat-m_health_at<cadence) return; m_health_at=heartbeat;
      int active=0,waiting=0; for(int i=0;i<ArraySize(m_plans);i++) { if(m_plans[i].status==D_OPEN||m_plans[i].status==D_EXITING) active++; if(m_plans[i].status==D_WAIT) waiting++; }
      string text=StringFormat("version=12301\nmode=%d\nlast4=%d\nsymbol=%s\nconnected=%d\nfailed=%d\nblocked=%d\nquote_ms=%I64d\nactive=%d\nwaiting=%d\nreason=%s\nbalance=%.2f\nequity=%.2f\nheartbeat_ms=%I64d\n",
         m_config.mode,m_config.last4,m_config.symbol,(int)TerminalInfoInteger(TERMINAL_CONNECTED),(int)m_failed,(int)m_blocked,q.time_msc,active,waiting,m_reason,
         AccountInfoDouble(ACCOUNT_BALANCE),AccountInfoDouble(ACCOUNT_EQUITY),heartbeat);
      string temp=m_config.folder+"\\health.new",dest=m_config.folder+"\\health.txt";
      int file=FileOpen(temp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
      if(file==INVALID_HANDLE)
      {
         if(!m_health_error) PrintFormat("[AUTHOR_DEMO] module=Health event=WRITE_RETRY type=open code=%d",GetLastError());
         m_health_error=true; return;
      }
      bool ok=FileWriteString(file,text)>0; FileFlush(file); FileClose(file);
      if(!ok||!FileMove(temp,FILE_COMMON,dest,FILE_COMMON|FILE_REWRITE))
      {
         if(!m_health_error) PrintFormat("[AUTHOR_DEMO] module=Health event=WRITE_RETRY type=replace code=%d",GetLastError());
         m_health_error=true;
      }
      else m_health_error=false;
      Comment("BOT DEMO - ",m_config.mode==0?"VÀNG":"BTC","\n",q.time_msc<=0?"ĐANG CHỜ GIÁ":m_failed||m_blocked?"ĐANG DỪNG VÀO MỚI":"ĐANG THEO DÕI GIÁ",
         "\nLệnh đang mở: ",active," | Chờ giá: ",waiting,"\nLot 0,01 | ",m_config.mode==0?"Gimmee / Ba nến":"Channel, không có dừng giá cố định",
         "\n",m_reason==""?"Các mức thử được ghi riêng.":"Mã lỗi: "+m_reason);
   }
public:
   DRuntime(void) { m_failed=m_blocked=m_health_error=false; m_last_quote=-1; m_health_at=0; m_reason=""; }
   bool Init(const int mode,const string symbol,const int last4,const bool enabled,const string account_key,const double start_balance,const string tester_run)
   {
      m_config.mode=mode; m_config.symbol=symbol; m_config.last4=last4; m_config.lot=.01; m_config.enabled=enabled;
      m_config.start_balance=start_balance; m_config.account_key=account_key;
      if(MQLInfoInteger(MQL_TESTER)) m_config.account_key=DHash((string)AccountInfoInteger(ACCOUNT_LOGIN)+"|"+AccountInfoString(ACCOUNT_SERVER));
      m_config.folder="ResearchSignals\\demo123\\accounts\\"+m_config.account_key+"\\"+symbol;
      if(MQLInfoInteger(MQL_TESTER))
      {
         if(!DSafeName(tester_run)) { Fail("TEST_RUN_NAME_REQUIRED"); return false; }
         m_config.folder="ResearchSignals\\demo123\\tester\\"+tester_run+"\\"+symbol;
      }
      string reason="";
      if((mode!=0&&mode!=1)||!DSafeName(symbol)||m_config.account_key==""||!m_broker.Allowed(m_config,reason)) { Fail(reason==""?"INVALID_CONFIGURATION":reason); return false; }
      if((mode==0&&StringFind(symbol,"XAUUSD")!=0)||(mode==1&&StringFind(symbol,"BTCUSD")!=0)) { Fail("WRONG_ASSET"); return false; }
      DSpec spec; if(!DReadSpec(symbol,spec)||!DVolume(.01,spec)) { Fail("LOT_001_NOT_SUPPORTED"); return false; }
      m_tick=spec.tick;
      if(!m_store.Open(m_config,m_header,m_plans,m_restored)) { Fail("STORE_OPEN_FAILED"); m_store.Close(); return false; }
      if(!m_restored&&(!MathIsValidNumber(start_balance)||start_balance<=0||MathAbs(AccountInfoDouble(ACCOUNT_BALANCE)-start_balance)>.01))
      { Fail("START_BALANCE_NOT_AS_AUTHORIZED"); m_store.Close(); return false; }
      m_frames[0].Init(mode==0?R_GIMMEE:R_CHANNEL); m_frames[1].Init(R_THREE_BAR);
      MqlTick q; ZeroMemory(q); SymbolInfoTick(symbol,q); DPlan p; ZeroMemory(p); p.source_entry=p.fill=p.stop=p.target=EMPTY_VALUE;
      if(!Log("DEMO_STARTED",p,q,"lot=0.01; source_defaults_unchanged; native_tradingview_parity=false")||!Save()) return false;
      PrintFormat("[AUTHOR_DEMO] event=READY mode=%d last4=%d symbol=%s restored=%d",mode,last4,symbol,(int)m_restored); return true;
   }
   void Tick(void)
   {
      MqlTick q; ZeroMemory(q);
      if(!SymbolInfoTick(m_config.symbol,q)||q.bid<=0||q.ask<q.bid||q.time_msc<m_last_quote) { m_reason="INVALID_OR_OLD_QUOTE"; Health(q); return; }
      m_last_quote=q.time_msc; m_blocked=false; if(!m_failed) m_reason="";
      if(!Reconcile(q)) { Health(q); return; }
      if(!Manage(q,false)) { Health(q); return; }
      if(!m_failed)
      {
         for(int i=0;i<(m_config.mode==0?2:1);i++)
            if(!m_frames[i].ready) { if(!Warm(i,q)) break; } else if(!Advance(i,q)) break;
         if(!m_failed) { Manage(q,true); Reconcile(q); Manage(q,false); }
      }
      Health(q);
   }
   void Close(void) { m_store.Close(); Comment(""); }
};
#endif
