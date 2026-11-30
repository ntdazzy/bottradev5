#property strict
#include <BotVang/AuthorPortfolio/Store.mqh>
#include <BotVang/AuthorPortfolio/Broker.mqh>
input string InpRun="";
input string InpSymbol="";
input int InpAsset=0;
input int InpAccountLast4=0;
input string InpAccountKey="";
input double InpStartBalance=200;
input bool InpAllowMechanicalDemoTest=false;
input bool InpCloseTerminal=true;
bool Case(DConfig &c,const int provider,const int side,const int output)
{
   DStore store; DHeader h; DPlan plans[]; bool restored=false;
   if(!store.Open(c,h,plans,restored)||restored) { store.Close(); return false; }
   MqlTick q; ZeroMemory(q); DSpec spec;
   for(int i=0;i<120;i++) { if(SymbolInfoTick(c.symbol,q)&&q.bid>0&&q.ask>=q.bid&&q.time_msc>0) break; Sleep(500); }
   if(q.time_msc<=0||q.bid<=0||q.ask<q.bid||!DReadSpec(c.symbol,spec)||!DVolume(.01,spec)) { store.Close(); return false; }
   DPlan p; ZeroMemory(p); p.provider=provider; p.side=side; p.seq=0; p.known=q.time_msc/1000*1000; p.status=D_ENTERING;
   p.source_entry=side==1?q.ask:q.bid; p.atr=MathMax(100*spec.tick,2*spec.stop_distance+(q.ask-q.bid)*10);
   p.stop=PDefinitions[provider-1].stop_mode==2?EMPTY_VALUE:DRound(p.source_entry-side*2*p.atr,spec.tick,side==-1);
   p.target=p.source_entry+side*100*p.atr; p.volume=.01; DLevels(p,p.source_entry,spec.tick); p.fill=EMPTY_VALUE;
   ArrayResize(plans,1); plans[0]=p;
   bool ok=store.Save(h,plans)&&store.Log("MECHANICAL_REQUEST_INTENT",c,p,q,"not_source_signal; no_strategy_profit_claim; synthetic_test_levels");
   MqlTradeResult result; ZeroMemory(result); string reason=""; DBroker broker;
   DReply reply=D_NO_SEND; if(ok) reply=broker.Send(c,p,0,q,result,reason);
   p.retcode=result.retcode; p.entry_order=result.order; if(reply==D_NO_SEND) p.status=D_REJECTED;
   plans[0]=p; ok=store.Save(h,plans)&&store.Log("MECHANICAL_REPLY",c,p,q,reason)&&ok;
   bool filled=false,closed=false,protection_verified=false,protection_attempted=false; double net=0;
   for(int i=0;i<1200&&!IsStopped();i++)
   {
      SymbolInfoTick(c.symbol,q); if(p.status==D_REJECTED) break;
      bool changed=false,settled=false;
      if(broker.Snapshot(c,p,changed,settled,net,reason))
      {
         plans[0]=p; if(!store.Save(h,plans)) { ok=false; break; }
         if(p.status==D_DONE)
         { closed=true; ok=store.Log("MECHANICAL_SETTLED",c,p,q,"net_including_broker_costs="+DoubleToString(net,8))&&ok; break; }
         if(p.status==D_OPEN)
         {
            if(!filled) { filled=true; ok=store.Log("MECHANICAL_FILLED",c,p,q,"not_source_signal")&&ok; }
            if(p.protection_ready)
            {
               protection_verified=PDefinitions[p.provider-1].stop_mode!=2||
                  (PositionSelectByTicket(p.ticket)&&PositionGetDouble(POSITION_SL)==0&&PositionGetDouble(POSITION_TP)==0);
               if(!protection_attempted||p.last_action==1) ok=store.Log("MECHANICAL_PROTECTION_VERIFIED",c,p,q,"actual_server_levels_match_actual_fill; no_added_levels_for_original_no_stop")&&ok;
            }
            if(!protection_attempted&&!p.protection_ready)
            {
               protection_attempted=true; p.last_action=1; p.request_ms=q.time_msc; plans[0]=p;
               if(!store.Save(h,plans)||!store.Log("MECHANICAL_PROTECTION_INTENT",c,p,q,"actual_fill_levels_only")) { ok=false; break; }
               reply=broker.Send(c,p,1,q,result,reason); p.retcode=result.retcode; plans[0]=p;
               ok=store.Save(h,plans)&&store.Log("MECHANICAL_PROTECTION_REPLY",c,p,q,reason)&&ok;
               if(reply!=D_NO_SEND) { Sleep(100); continue; }
            }
            if(!p.request_rejected||q.time_msc-p.request_ms>=5000)
            {
               p.status=D_EXITING; p.last_action=2; p.action_number++; p.exit_requested=true; p.exit_reason=D_PROBE_CLOSE;
               p.exit_sent_volume=p.volume; p.action_order=p.action_deal=0; p.request_ms=q.time_msc; plans[0]=p;
               if(!store.Save(h,plans)||!store.Log("MECHANICAL_CLOSE_INTENT",c,p,q,"close_only_own_ticket")) { ok=false; break; }
               reply=broker.Send(c,p,2,q,result,reason); p.retcode=result.retcode; p.action_order=result.order; p.action_deal=result.deal;
               p.request_rejected=reply==D_NO_SEND; if(p.request_rejected) p.status=D_OPEN;
               plans[0]=p; ok=store.Save(h,plans)&&store.Log("MECHANICAL_CLOSE_REPLY",c,p,q,reason)&&ok;
            }
         }
      }
      Sleep(100);
   }
   FileWrite(output,true,c.last4,c.symbol,provider,side,.01,filled,protection_verified,closed,PositionsTotal(),OrdersTotal(),DoubleToString(net,8),"MECHANICAL_DEMO_TEST_NOT_STRATEGY_PROFIT"); FileFlush(output);
   store.Close(); return ok&&filled&&protection_verified&&closed&&PositionsTotal()==0&&OrdersTotal()==0;
}
void OnStart(void)
{
   if(!DSafeName(InpRun)||!InpAllowMechanicalDemoTest||MQLInfoInteger(MQL_TESTER)) return;
   PInitCatalogue(); for(int i=0;i<120&&(!TerminalInfoInteger(TERMINAL_CONNECTED)||AccountInfoDouble(ACCOUNT_BALANCE)<=0);i++) Sleep(500);
   DConfig c; c.symbol=InpSymbol; c.mode=InpAsset; c.last4=InpAccountLast4; c.account_key=InpAccountKey; c.lot=.01; c.enabled=true; c.start_balance=InpStartBalance;
   DBroker broker; string why="";
   bool ok=((c.mode==0&&StringFind(c.symbol,"XAUUSD")==0)||(c.mode==1&&StringFind(c.symbol,"BTCUSD")==0))&&broker.Allowed(c,why)&&AccountInfoString(ACCOUNT_CURRENCY)=="USD"&&
      MathAbs(AccountInfoDouble(ACCOUNT_BALANCE)-InpStartBalance)<=.01&&PositionsTotal()==0&&OrdersTotal()==0;
   if(!ok) { PrintFormat("[PORTFOLIO_SMOKE] event=NOT_STARTED type=%s account_or_balance_or_nonempty=true",why); if(InpCloseTerminal) TerminalClose(1); return; }
   string root="ResearchSignals\\portfolio126\\smoke\\"+InpRun;
   if(FileIsExist(root+"\\result.csv",FILE_COMMON)) { if(InpCloseTerminal) TerminalClose(1); return; }
   int f=FileOpen(root+"\\result.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(f==INVALID_HANDLE) { PrintFormat("[PORTFOLIO_SMOKE] event=FAILED type=file code=%d",GetLastError()); if(InpCloseTerminal) TerminalClose(1); return; }
   FileWrite(f,"demo","last4","symbol","provider","side","lot","filled","protected","closed","positions_remaining","orders_remaining","net","authority");
   int providers[3]; providers[0]=c.mode==0?3:6; providers[1]=c.mode==0?9:8; providers[2]=c.mode==0?19:20;
   for(int i=0;i<3&&ok;i++) { c.folder=root+"\\case_"+(string)providers[i]; ok=Case(c,providers[i],i==1?-1:1,f); }
   FileFlush(f); FileClose(f); PrintFormat("[PORTFOLIO_SMOKE] event=FINISHED pass=%d not_strategy_profit=true",(int)ok);
   if(InpCloseTerminal&&PositionsTotal()==0&&OrdersTotal()==0) TerminalClose(ok?0:1);
   else Print("[PORTFOLIO_SMOKE] event=ATTENTION type=not_flat_or_unknown no_entry_resend=true");
}
