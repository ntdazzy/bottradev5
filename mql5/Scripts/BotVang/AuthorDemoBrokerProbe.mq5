#property strict
#include <BotVang/AuthorDemo/Store.mqh>
#include <BotVang/AuthorDemo/Broker.mqh>
input string InpRun="";
input string InpSymbol="";
input int InpAsset=0;
input int InpAccountLast4=0;
input string InpAccountKey="";
input double InpStartBalance=200;
input bool InpAllowMechanicalDemoTest=false;
input bool InpCloseTerminal=true;

void OnStart(void)
{
   if(!DSafeName(InpRun)||!InpAllowMechanicalDemoTest||MQLInfoInteger(MQL_TESTER)) return;
   for(int i=0;i<120&&(!TerminalInfoInteger(TERMINAL_CONNECTED)||AccountInfoDouble(ACCOUNT_BALANCE)<=0);i++) Sleep(500);
   DConfig c; c.symbol=InpSymbol; c.mode=InpAsset; c.last4=InpAccountLast4; c.account_key=InpAccountKey; c.lot=.01;
   c.start_balance=InpStartBalance; c.enabled=true; c.folder="ResearchSignals\\demo123\\smoke\\"+InpRun;
   DBroker broker; string why=""; bool ok=broker.Allowed(c,why)&&
      MathAbs(AccountInfoDouble(ACCOUNT_BALANCE)-InpStartBalance)<=.01&&PositionsTotal()==0&&OrdersTotal()==0;
   if(!ok) { PrintFormat("[AUTHOR_DEMO_SMOKE] event=NOT_STARTED type=%s balance_or_nonempty_account_check=true",why); if(InpCloseTerminal) TerminalClose(1); return; }
   DStore store; DHeader h; DPlan plans[]; bool restored=false;
   if(!store.Open(c,h,plans,restored)||restored) { store.Close(); if(InpCloseTerminal) TerminalClose(1); return; }
   MqlTick q; ZeroMemory(q); SymbolSelect(c.symbol,true);
   for(int i=0;i<120;i++)
   {
      if(SymbolInfoTick(c.symbol,q)&&q.bid>0&&q.ask>=q.bid&&q.time_msc>0) break;
      Sleep(500);
   }
   DSpec spec;
   if(q.time_msc<=0||q.bid<=0||q.ask<q.bid||!DReadSpec(c.symbol,spec)||!DVolume(.01,spec))
   { Print("[AUTHOR_DEMO_SMOKE] event=NOT_STARTED type=quote_or_spec"); store.Close(); if(InpCloseTerminal) TerminalClose(1); return; }
   ArrayResize(plans,1); DPlan p; ZeroMemory(p); p.provider=c.mode==0?R_THREE_BAR:R_CHANNEL; p.seq=0; p.side=1;
   p.known=q.time_msc/1000*1000; p.status=D_ENTERING; p.source_entry=q.ask; p.atr=MathMax(100*spec.tick,(q.ask-q.bid)*10);
   p.stop=EMPTY_VALUE; p.target=q.ask+100*p.atr; p.volume=.01; p.fill=EMPTY_VALUE;
   if(c.mode==0) { DLevels(p,q.ask,spec.tick); p.fill=EMPTY_VALUE; }
   plans[0]=p;
   ok=store.Save(h,plans)&&store.Log("MECHANICAL_REQUEST_INTENT",c,p,q,"not_source_signal; not_strategy_profit; lot0.01");
   MqlTradeResult result; ZeroMemory(result);
   DReply reply=D_NO_SEND; if(ok) reply=broker.Send(c,p,0,q,result,why);
   p.retcode=result.retcode; p.entry_order=result.order; if(reply==D_NO_SEND) p.status=D_REJECTED;
   plans[0]=p; ok=store.Save(h,plans)&&store.Log("MECHANICAL_REPLY",c,p,q,why)&&ok;
   bool filled=false,closed=false; double net=0;
   for(int i=0;i<1200&&!IsStopped();i++)
   {
      SymbolInfoTick(c.symbol,q); bool changed=false,settled=false; string reason="";
      if(p.status==D_REJECTED) break;
      if(broker.Snapshot(c,p,changed,settled,net,reason))
      {
         plans[0]=p;
         if(!store.Save(h,plans)) { ok=false; break; }
         if(p.status==D_DONE) { closed=true; store.Log("MECHANICAL_SETTLED",c,p,q,"net_including_broker_costs="+DoubleToString(net,8)); break; }
         if(p.status==D_OPEN)
         {
            if(!filled) { filled=true; store.Log("MECHANICAL_FILLED",c,p,q,"not_strategy_signal_or_profit"); }
            if(!p.request_rejected||q.time_msc-p.request_ms>=5000)
            {
               p.status=D_EXITING; p.action_number++; p.exit_requested=true; p.exit_reason=D_PROBE_CLOSE; p.exit_sent_volume=p.volume;
               p.action_order=p.action_deal=0; p.request_ms=q.time_msc; plans[0]=p;
               if(!store.Save(h,plans)||!store.Log("MECHANICAL_CLOSE_INTENT",c,p,q,"close_only_own_ticket")) { ok=false; break; }
               reply=broker.Send(c,p,2,q,result,reason); p.retcode=result.retcode; p.action_order=result.order; p.action_deal=result.deal;
               p.request_rejected=reply==D_NO_SEND; if(p.request_rejected) p.status=D_OPEN;
               plans[0]=p; if(!store.Save(h,plans)||!store.Log("MECHANICAL_CLOSE_REPLY",c,p,q,reason)) { ok=false; break; }
            }
         }
      }
      Sleep(100);
   }
   int output=FileOpen(c.folder+"\\result.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(output!=INVALID_HANDLE)
   {
      FileWrite(output,"demo","last4","symbol","lot","filled","closed","positions_remaining","orders_remaining","net","authority");
      FileWrite(output,true,c.last4,c.symbol,.01,filled,closed,PositionsTotal(),OrdersTotal(),DoubleToString(net,8),"MECHANICAL_DEMO_TEST_NOT_STRATEGY_PROFIT");
      FileFlush(output); FileClose(output);
   }
   ok=ok&&filled&&closed&&PositionsTotal()==0&&OrdersTotal()==0;
   PrintFormat("[AUTHOR_DEMO_SMOKE] event=FINISHED pass=%d filled=%d closed=%d authority=MECHANICAL_NOT_STRATEGY_PROFIT",(int)ok,(int)filled,(int)closed);
   store.Close();
   if(InpCloseTerminal&&PositionsTotal()==0&&OrdersTotal()==0) TerminalClose(ok?0:1);
   else Print("[AUTHOR_DEMO_SMOKE] event=ATTENTION type=account_not_flat_or_unknown_result no_entry_resend=true");
}
