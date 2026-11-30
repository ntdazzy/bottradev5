#ifndef BOTVANG_AUTHOR_PORTFOLIO_RUNTIME
#define BOTVANG_AUTHOR_PORTFOLIO_RUNTIME
#include <BotVang/AuthorPortfolio/Sources.mqh>
#include <BotVang/AuthorPortfolio/Store.mqh>
#include <BotVang/AuthorPortfolio/Broker.mqh>
#include <BotVang/AuthorPortfolio/Control.mqh>

bool DRecoveryRejects(const DPlan &p) { return p.status==D_WAIT&&DSource(p.provider)!=12; }
long DColdFrom(const long quote_ms,const int minutes,const int source)
{
   long span=source==13?604800000:(long)minutes*60000*6000;
   return MathMax(DHistoryFloor(quote_ms),quote_ms-span);
}
class DRuntime
{
private:
   DConfig m_config;
   DHeader m_header;
   DPlan m_plans[];
   PFrame m_frames[26];
   DStore m_store;
   DBroker m_broker;
   DControl m_control;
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
   bool Refresh(MqlTick &q)
   {
      MqlTick latest; ZeroMemory(latest);
      if((!MQLInfoInteger(MQL_TESTER)&&!TerminalInfoInteger(TERMINAL_CONNECTED))||!SymbolInfoTick(m_config.symbol,latest)||
         latest.bid<=0||latest.ask<latest.bid||latest.time_msc<m_last_quote)
      { m_blocked=true; m_reason="LATEST_QUOTE_UNAVAILABLE"; return false; }
      q=latest; m_last_quote=q.time_msc; return true;
   }
   bool Warm(const int index,const MqlTick &q)
   {
      PFrame f=m_frames[index]; MqlRates bars[]; ArraySetAsSeries(bars,false); ResetLastError();
      bool recovering=m_header.seed[index]>=0;
      long floor=MQLInfoInteger(MQL_TESTER)?0:DHistoryFloor(q.time_msc);
      if(recovering&&floor>0&&m_header.seed[index]<floor) { Fail("RECOVERY_SEED_OUTSIDE_ALLOWED_HISTORY"); return false; }
      int count=recovering?CopyRates(m_config.symbol,f.tf,(datetime)(m_header.seed[index]/1000),(datetime)(q.time_msc/1000),bars):
         floor>0?CopyRates(m_config.symbol,f.tf,(datetime)(DColdFrom(q.time_msc,f.minutes,f.source)/1000),(datetime)(q.time_msc/1000),bars):CopyRates(m_config.symbol,f.tf,0,1501,bars);
      if(count<=0) { m_reason="HISTORY_NOT_READY"; return true; }
      if(recovering && (long)bars[0].time*1000!=m_header.seed[index]) { Fail("RECOVERY_SEED_HISTORY_MISSING"); return false; }
      int closed=count;
      while(closed>0&&(long)bars[closed-1].time*1000+(long)PeriodSeconds(f.tf)*1000>q.time_msc) closed--;
      int first=recovering||f.source==13?0:MathMax(0,closed-1500);
      uint hash=2166136261; int used=0; bool matched=false; RSample s; RClear(s);
      for(int i=first;i<closed;i++)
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
      return Log(recovering?"SOURCE_RESTORED":"SOURCE_WARMED",p,q,"closed_history_only; no_old_entries; candles="+(string)used+"; history_floor_ms="+(string)floor);
   }
   bool AddDirection(const int provider,const RSample &s,const MqlTick &q,const bool late,const int side)
   {
      for(int i=0;i<ArraySize(m_plans);i++) if(m_plans[i].provider==provider&&m_plans[i].known==s.known&&m_plans[i].side==side) return true;
      DPlan p; ZeroMemory(p); p.provider=provider; p.seq=s.seq; p.side=side; p.known=s.known;
      p.status=D_WAIT; p.source_entry=s.entry; p.atr=s.atr; p.stop=s.stop; p.target=s.target; p.volume=m_config.lot;
      p.fill=EMPTY_VALUE; p.expires=DSource(provider)==12?s.working_until:0;
      string reason="";
      if(late) reason="LATE_SOURCE_OBSERVATION_NO_RECONSTRUCTED_ENTRY";
      else if(q.time_msc<s.known||!RValid(s.atr)||s.atr<=0) reason="KNOWN_TIME_OR_ATR_UNAVAILABLE";
      else if(DSource(provider)==12)
      {
         if(p.expires<=q.time_msc) reason="PENDING_WINDOW_UNAVAILABLE_OR_EXPIRED";
         else if(p.side*(p.source_entry-(p.side==1?q.ask:q.bid))<=0) reason="PENDING_ALREADY_CROSSED_NO_MARKET_SUBSTITUTION";
         else if(!RValid(p.stop)||p.side*(p.source_entry-p.stop)<=0) reason="INVALID_AUTHORED_STOP";
      }
      if(RValid(p.atr)&&p.atr>0&&RValid(p.source_entry))
      {
         double price=DSource(provider)==12?p.source_entry:(p.side==1?q.ask:q.bid);
         if(PDefinitions[provider-1].stop_mode==0&&(!RValid(p.stop)||p.side*(price-p.stop)<=0)) reason="INVALID_AUTHORED_STOP_GEOMETRY";
         DLevels(p,price,m_tick); p.fill=EMPTY_VALUE;
      }
      if(reason!="") p.status=D_REJECTED;
      int size=ArraySize(m_plans); if(ArrayResize(m_plans,size+1)!=size+1) { Fail("PLAN_MEMORY_FAILED"); return false; }
      m_plans[size]=p;
      if(!Log("SOURCE_SIGNAL",p,q,reason==""?"closed_candle; source_rules_unchanged":reason)) return false;
      return Save();
   }
   bool Add(const int provider,const RSample &s,const MqlTick &q,const bool late)
   {
      if(m_control.Pending()||!DSelected(m_control.Mask(),provider)) return true;
      if(s.buy&&!AddDirection(provider,s,q,late,1)) return false;
      if(s.sell&&!AddDirection(provider,s,q,late,-1)) return false;
      return true;
   }
   bool Warning(const int provider,const RSample &s,const MqlTick &q)
   {
      if(!s.false_break||s.known>q.time_msc) return true;
      for(int i=0;i<ArraySize(m_plans);i++)
      {
         DPlan p=m_plans[i];
         if(!DWarningFor(p,s,q.time_msc,provider)) continue;
         p.exit_requested=true; p.exit_reason=D_WARNING; m_plans[i]=p;
         if(!Log("OWNED_SOURCE_WARNING",p,q,"warning_known_ms="+(string)s.known+"; owner="+(string)s.warning_owner)) return false;
      }
      return Save();
   }
   bool Advance(const int index,const MqlTick &q)
   {
      if(!DCandleDue(m_frames[index].last_open,m_frames[index].minutes,q.time_msc)) return true;
      PFrame f=m_frames[index]; MqlRates bars[]; ArraySetAsSeries(bars,false); ResetLastError();
      int count=CopyRates(m_config.symbol,f.tf,(datetime)(f.last_open/1000),(datetime)(q.time_msc/1000),bars);
      if(count<=0) { m_blocked=true; m_reason="NEW_CANDLES_UNAVAILABLE"; return true; }
      int latest=-1;
      for(int i=0;i<count;i++) if((long)bars[i].time*1000+(long)PeriodSeconds(f.tf)*1000<=q.time_msc) latest=i;
      for(int i=0;i<count;i++)
      {
         RBar b=Convert(bars[i],f.tf); if(b.opened<=f.last_open||b.known>q.time_msc) continue;
         RSample s; f.Step(b,m_tick,s); m_header.hash[index]=DBarHash(m_header.hash[index],b);
         m_header.last_open[index]=b.opened; m_header.seq[index]=s.seq; m_frames[index]=f;
         if(f.source==12)
         {
            RBar working=Convert(bars[count-1],f.tf);
            if(working.opened<=q.time_msc&&working.known>q.time_msc) s.working_until=working.known;
         }
         if(!Warning(f.provider,s,q)||!Add(f.provider,s,q,i<latest)||!Save()) return false;
      }
      return true;
   }
   bool Reconcile(MqlTick &q)
   {
      for(int i=0;i<ArraySize(m_plans);i++)
      {
         if(m_plans[i].status!=D_ENTERING&&m_plans[i].status!=D_OPEN&&m_plans[i].status!=D_EXITING) continue;
         DPlan p=m_plans[i];
         bool changed=false,settled=false; double net=0; string reason=""; int before=p.status;
         if(!m_broker.Snapshot(m_config,p,changed,settled,net,reason)) { m_blocked=true; m_reason=reason; continue; }
         if(changed)
         {
            if(!Refresh(q)) continue;
            m_plans[i]=p; if(!Save()) return false;
            if(!Log(settled?"BROKER_SETTLED":before==D_ENTERING?"BROKER_FILLED":"BROKER_RECONCILED",p,q,
                    settled?"net_including_broker_costs="+DoubleToString(net,8):"broker_position_not_assumed_from_reply"+(reason==""?"":"; "+reason))) return false;
         }
      }
      for(int i=PositionsTotal()-1;i>=0;i--)
      {
         ulong ticket=PositionGetTicket(i); if(ticket==0||PositionGetString(POSITION_SYMBOL)!=m_config.symbol) continue;
         ulong magic=(ulong)PositionGetInteger(POSITION_MAGIC); if(magic<DMagic(1)||magic>DMagic(26)) continue;
         ulong id=(ulong)PositionGetInteger(POSITION_IDENTIFIER); bool found=false;
         for(int j=0;j<ArraySize(m_plans);j++) if(m_plans[j].position_id==id&&m_plans[j].status!=D_DONE&&m_plans[j].status!=D_REJECTED) found=true;
         if(!found) { m_blocked=true; m_reason="UNTRACKED_OWNED_BROKER_POSITION"; }
      }
      return true;
   }
   bool Act(const int index,int action,MqlTick &q)
   {
      if(!Refresh(q))
      {
         if(action==0)
         { DPlan skipped=m_plans[index]; skipped.status=D_REJECTED; m_plans[index]=skipped; return Save()&&Log("ENTRY_NOT_SENT",skipped,q,"latest_quote_unavailable; no_later_reconstructed_entry"); }
         return true;
      }
      DPlan p=m_plans[index]; string reason=""; MqlTradeResult result;
#ifdef BOTVANG_AUTHOR_PROTECTION
      if(action==3)
      {
         int exit=DPriceExit(p,q);
         if(exit!=D_NONE) { p.exit_requested=true; p.exit_reason=exit; action=2; }
         else
         {
            if(!DPartialDue(m_config,p,q,!m_blocked&&!m_failed)||DEntryStillActive(p)) return true;
            DSpec spec; if(!DReadSpec(m_config.symbol,spec)) { m_blocked=true; m_reason="INVALID_SPEC"; return true; }
            p.partial_volume=DPartialVolume(p.initial_volume,p.volume,m_config.partial_percent,spec);
            if(p.partial_volume<=0)
            {
               p.partial_done=true; m_plans[index]=p;
               return Save()&&Log("PARTIAL_SKIPPED",p,q,"broker_minimum_or_step; original_lot_not_increased");
            }
         }
      }
#endif
      if(action==0)
      {
         if(DSource(p.provider)==12&&q.time_msc>=p.expires)
         { p.status=D_REJECTED; m_plans[index]=p; return Save()&&Log("PENDING_EXPIRED",p,q,"expired_before_actual_send"); }
         p.request_price=p.side==1?q.ask:q.bid; DLevels(p,p.request_price,m_tick); p.fill=EMPTY_VALUE;
      }
      if(action==1)
      {
         int exit=DPriceExit(p,q);
         if(exit!=D_NONE)
         {
            p.exit_requested=true; p.exit_reason=exit; m_plans[index]=p; action=2;
            if(!Log("PRICE_EXIT_OBSERVED",p,q,"latest_quote_before_protection")) return false;
         }
      }
      if(action==0) p.status=D_ENTERING;
      if(action==2) { p.status=D_EXITING; p.action_number++; p.exit_sent_volume=p.volume; p.action_order=p.action_deal=0; }
#ifdef BOTVANG_AUTHOR_PROTECTION
      if(action==3) { p.status=D_EXITING; p.action_number++; p.exit_sent_volume=p.volume; p.action_order=p.action_deal=0; }
#endif
      p.request_ms=q.time_msc; p.last_action=action; p.request_rejected=false; m_plans[index]=p;
      if(!Save()||!Log("REQUEST_INTENT",p,q,"action="+(string)action)) return false;
      DReply reply=m_broker.Send(m_config,p,action,q,result,reason); p.retcode=result.retcode;
      if(action==0) p.entry_order=result.order;
      if(action==2) { p.action_order=result.order; p.action_deal=result.deal; }
#ifdef BOTVANG_AUTHOR_PROTECTION
      if(action==3) { p.action_order=result.order; p.action_deal=result.deal; }
#endif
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
   bool Manage(MqlTick &q,const bool entries)
   {
      for(int i=0;i<ArraySize(m_plans);i++)
      {
         if(m_plans[i].status!=D_WAIT&&m_plans[i].status!=D_OPEN) continue;
         DPlan p=m_plans[i];
         bool touched=p.status==D_WAIT&&DSource(p.provider)==12&&p.side*((p.side==1?q.ask:q.bid)-p.source_entry)>=0;
         if((p.status==D_WAIT||p.status==D_OPEN)&&!Refresh(q))
         {
            if(entries&&p.status==D_WAIT&&(DSource(p.provider)!=12||touched))
            { p.status=D_REJECTED; m_plans[i]=p; if(!Save()||!Log("ENTRY_NOT_SENT",p,q,"latest_quote_unavailable; no_later_reconstructed_entry")) return false; }
            continue;
         }
         if(p.status==D_WAIT)
         {
            if(DSource(p.provider)==12&&q.time_msc>=p.expires)
            { p.status=D_REJECTED; m_plans[i]=p; if(!Save()||!Log("PENDING_EXPIRED",p,q,"exclusive_before_cross")) return false; continue; }
            if(!entries) continue;
            if(DSource(p.provider)==12&&p.side*((p.side==1?q.ask:q.bid)-p.source_entry)<0) continue;
            if(m_blocked||m_failed)
            { p.status=D_REJECTED; m_plans[i]=p; if(!Save()||!Log("ENTRY_NOT_SENT",p,q,"execution_unavailable; "+m_reason)) return false; continue; }
            if(!Act(i,0,q)) return false;
         }
         else if(p.status==D_OPEN)
         {
            int exit=DPriceExit(p,q);
            if(exit!=D_NONE&&(!p.exit_requested||p.exit_reason!=exit))
            {
               p.exit_requested=true; p.exit_reason=exit; m_plans[i]=p;
               if(!Log("PRICE_EXIT_OBSERVED",p,q,"latest_quote_after_broker_reconciliation")) return false;
            }
            if(p.request_rejected&&q.time_msc-p.request_ms<5000) continue;
            if(p.exit_requested) { if(!Act(i,2,q)) return false; }
#ifdef BOTVANG_AUTHOR_PROTECTION
            else if(!DEntryStillActive(p)&&DBreakevenDue(m_config,p,q,!m_blocked&&!m_failed))
            {
               double at_entry=DRound(p.fill,m_tick,p.side==1);
               p.stop=p.side==1?MathMax(p.stop,at_entry):MathMin(p.stop,at_entry);
               p.breakeven_armed=true; p.protection_ready=false; m_plans[i]=p;
               if(!Save()||!Log("BREAKEVEN_ARMED",p,q,"initial_stop="+RNumber(p.initial_stop)+"; initial_target="+RNumber(p.initial_target))||!Act(i,1,q)) return false;
            }
            else if(!DEntryStillActive(p)&&DPartialDue(m_config,p,q,!m_blocked&&!m_failed)) { if(!Act(i,3,q)) return false; }
#endif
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
      string text=StringFormat("version=12601\nmode=%d\nlast4=%d\nsymbol=%s\nconnected=%d\nfailed=%d\nblocked=%d\nquote_ms=%I64d\nactive=%d\nwaiting=%d\nreason=%s\nbalance=%.2f\nequity=%.2f\nheartbeat_ms=%I64d\n",
         m_config.mode,m_config.last4,m_config.symbol,(int)TerminalInfoInteger(TERMINAL_CONNECTED),(int)m_failed,(int)m_blocked,q.time_msc,active,waiting,m_reason,
         AccountInfoDouble(ACCOUNT_BALANCE),AccountInfoDouble(ACCOUNT_EQUITY),heartbeat);
      text+="control_version=1\nlot="+DoubleToString(m_control.Lot(),2)+"\nmethods_mask="+(string)m_control.Mask()+
         "\nsettings_revision="+(string)m_control.Revision()+"\nsettings_pending="+(string)(int)m_control.Pending()+"\nsettings_error="+m_control.Issue()+"\n";
      text+="account_profit="+DoubleToString(AccountInfoDouble(ACCOUNT_PROFIT),2)+"\naccount_credit="+DoubleToString(AccountInfoDouble(ACCOUNT_CREDIT),2)+"\n";
#ifdef BOTVANG_AUTHOR_PROTECTION
      text+="profit_management=14401\nuse_breakeven="+(string)(int)m_config.use_breakeven+"\nbreakeven_r="+DoubleToString(m_config.breakeven_r,4)+
         "\npartial_r="+DoubleToString(m_config.partial_r,4)+"\npartial_percent="+(string)m_config.partial_percent+"\n";
#endif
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
   }
public:
   DRuntime(void) { m_failed=m_blocked=m_health_error=false; m_last_quote=-1; m_health_at=0; m_reason=""; }
   bool Init(const int mode,const string symbol,const int last4,const bool enabled,const string account_key,const double start_balance,const string tester_run,
             const double lot=.01,const uint methods=0xFFFFFFFF
#ifdef BOTVANG_AUTHOR_PROTECTION
             ,const bool use_breakeven=true,const double breakeven_r=1,const int partial_percent=50,const double partial_r=1
#endif
             )
   {
      PInitCatalogue();
      m_config.mode=mode; m_config.symbol=symbol; m_config.last4=last4; m_config.lot=.01; m_config.enabled=enabled;
      m_config.start_balance=start_balance; m_config.account_key=account_key;
#ifdef BOTVANG_AUTHOR_PROTECTION
      m_config.use_breakeven=use_breakeven; m_config.breakeven_r=breakeven_r;
      m_config.partial_r=partial_r; m_config.partial_percent=partial_percent;
      if(!DProfitSettings(m_config)) { Fail("INVALID_PROFIT_SETTINGS"); return false; }
#endif
      if(MQLInfoInteger(MQL_TESTER)) m_config.account_key=DHash((string)AccountInfoInteger(ACCOUNT_LOGIN)+"|"+AccountInfoString(ACCOUNT_SERVER));
      m_config.folder="ResearchSignals\\portfolio126\\accounts\\"+m_config.account_key+"\\"+symbol;
      if(MQLInfoInteger(MQL_TESTER))
      {
         if(!DSafeName(tester_run)) { Fail("TEST_RUN_NAME_REQUIRED"); return false; }
         m_config.folder="ResearchSignals\\portfolio126\\tester\\"+tester_run+"\\"+symbol;
      }
#ifdef BOTVANG_AUTHOR_PROTECTION
      StringReplace(m_config.folder,"portfolio126","portfolio144");
#endif
      string reason="";
      if((mode!=0&&mode!=1)||!DSafeName(symbol)||m_config.account_key==""||!m_broker.Allowed(m_config,reason)) { Fail(reason==""?"INVALID_CONFIGURATION":reason); return false; }
      if((mode==0&&StringFind(symbol,"XAUUSD")!=0)||(mode==1&&StringFind(symbol,"BTCUSD")!=0)) { Fail("WRONG_ASSET"); return false; }
      DSpec spec; if(!DReadSpec(symbol,spec)||!DVolume(.01,spec)) { Fail("LOT_001_NOT_SUPPORTED"); return false; }
      m_tick=spec.tick;
      if(!m_store.Open(m_config,m_header,m_plans,m_restored)) { Fail("STORE_OPEN_FAILED"); m_store.Close(); return false; }
      if(!m_restored&&(!MathIsValidNumber(start_balance)||start_balance<=0||MathAbs(AccountInfoDouble(ACCOUNT_BALANCE)-start_balance)>.01))
      { Fail("START_BALANCE_NOT_AS_AUTHORIZED"); m_store.Close(); return false; }
      uint selected=methods==0xFFFFFFFF?DAllMethods(mode):methods;
      if(!DControlsValid(mode,lot,selected)||!DVolume(lot,spec)||!m_control.Open(m_config,lot,selected)||!DVolume(m_control.Lot(),spec))
      { Fail("SETTINGS_INIT_FAILED"); m_store.Close(); return false; }
      m_config.lot=m_control.Lot();
      for(int i=0;i<26;i++) if(PDefinitions[i].mode==mode) m_frames[i].Init(PDefinitions[i]);
      MqlTick q; ZeroMemory(q); SymbolInfoTick(symbol,q); DPlan p; ZeroMemory(p); p.source_entry=p.fill=p.stop=p.target=EMPTY_VALUE;
      if(!Log("DEMO_STARTED",p,q,"lot="+DoubleToString(m_config.lot,2)+"; source_defaults_unchanged; native_tradingview_parity=false")||!Save()) return false;
      if(m_restored)
      {
         for(int i=0;i<ArraySize(m_plans);i++) if(DRecoveryRejects(m_plans[i]))
         {
            DPlan skipped=m_plans[i]; skipped.status=D_REJECTED; m_plans[i]=skipped;
            if(!Save()||!Log("ENTRY_NOT_SENT",skipped,q,"restored_unsent_market_signal; no_backdated_entry")) return false;
         }
      }
      PrintFormat("[AUTHOR_DEMO] event=READY mode=%d last4=%d symbol=%s restored=%d",mode,last4,symbol,(int)m_restored); return true;
   }
   void Tick(void)
   {
      MqlTick q; ZeroMemory(q);
      if(!SymbolInfoTick(m_config.symbol,q)||q.bid<=0||q.ask<q.bid||q.time_msc<m_last_quote) { m_reason="INVALID_OR_OLD_QUOTE"; Health(q); return; }
      m_last_quote=q.time_msc; m_blocked=false; if(!m_failed) m_reason="";
      string permission="";
      if(!m_broker.Allowed(m_config,permission)) { m_blocked=true; m_reason=permission; Health(q); return; }
      if(!Reconcile(q)) { Health(q); return; }
      if(!Manage(q,false)) { Health(q); return; }
      if(!MQLInfoInteger(MQL_TESTER)) m_control.Poll();
      if(m_control.Pending())
      { DSpec spec; if(!DReadSpec(m_config.symbol,spec)||!DVolume(m_control.RequestedLot(),spec)) m_control.Reject("LOT_NOT_SUPPORTED_BY_BROKER"); }
      bool changed=false;
      if(!m_failed&&!m_blocked&&m_control.Pending()&&m_control.Apply(DUnfinished(m_plans),changed)&&changed)
      {
         m_config.lot=m_control.Lot();
         DPlan control; ZeroMemory(control); control.source_entry=control.fill=control.stop=control.target=EMPTY_VALUE;
         if(!Log("SETTINGS_APPLIED",control,q,"revision="+(string)m_control.Revision()+"; lot="+DoubleToString(m_config.lot,2)+"; methods="+(string)m_control.Mask())) { Health(q); return; }
      }
      if(!m_failed)
      {
         for(int i=0;i<26;i++)
         {
            if(PDefinitions[i].mode!=m_config.mode) continue;
            if(!m_frames[i].ready) { if(!Warm(i,q)) break; } else if(!Advance(i,q)) break;
         }
         if(!m_failed) { Manage(q,true); Reconcile(q); Manage(q,false); }
      }
      Health(q);
   }
   void Close(void) { m_store.Close(); Comment(""); }
   bool ChangeSettings(const double lot,const uint methods)
   {
      DSpec spec;
      if(m_failed||!DReadSpec(m_config.symbol,spec)||!DVolume(lot,spec))
      { Print("[AUTHOR_DEMO] module=Control event=REQUEST_BLOCKED type=runtime_or_broker_volume_not_ready"); return false; }
      return m_control.Request(lot,methods);
   }
   double Lot(void) { return m_control.Lot(); }
   uint Methods(void) { return m_control.Mask(); }
   bool SettingsPending(void) { return m_control.Pending(); }
#ifdef BOTVANG_AUTHOR_PROTECTION
   string ProfitSettingsText(void)
   {
      return "Dời dừng: "+(m_config.use_breakeven?DoubleToString(m_config.breakeven_r,1)+"R":"tắt")+
         " | Chốt trước: "+(m_config.partial_percent>0?(string)m_config.partial_percent+"% / "+DoubleToString(m_config.partial_r,1)+"R":"tắt");
   }
#endif
   string StatusText(void)
   {
      if(m_failed) return "Lỗi - cần kiểm tra nhật ký";
      if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return "Mất kết nối MT5";
      if(m_blocked) return "Tạm dừng mở lệnh mới";
      if(m_control.Issue()!="") return "Cài đặt chưa nhận - xem nhật ký";
      if(m_control.Pending()) return "Chờ lệnh cũ xong để đổi cài đặt";
      if(m_control.Mask()==0) return "Đã tắt mở lệnh mới";
      return "Đang theo dõi giá";
   }
   void Totals(double &closed,double &floating,int &wins,int &losses,int &done,int &active,int &waiting)
   {
      closed=floating=0; wins=losses=done=active=waiting=0;
      for(int i=0;i<ArraySize(m_plans);i++)
      {
         if(m_plans[i].status==D_DONE)
         { double net=m_plans[i].closed_net; closed+=net; done++; if(net>0) wins++; if(net<0) losses++; }
         if(m_plans[i].status==D_WAIT||m_plans[i].status==D_ENTERING) waiting++;
         if(m_plans[i].status==D_OPEN||m_plans[i].status==D_EXITING)
         {
            active++;
#ifdef BOTVANG_AUTHOR_PROTECTION
            closed+=m_plans[i].closed_net;
#endif
            if(PositionSelectByTicket(m_plans[i].ticket)&&PositionGetString(POSITION_SYMBOL)==m_config.symbol&&
               (ulong)PositionGetInteger(POSITION_IDENTIFIER)==m_plans[i].position_id)
               floating+=PositionGetDouble(POSITION_PROFIT)+PositionGetDouble(POSITION_SWAP);
         }
      }
   }
};
#endif
