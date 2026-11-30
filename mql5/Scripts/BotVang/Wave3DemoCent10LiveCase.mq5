#property script_show_inputs
#include <BotVang/Wave3DemoCent10/Health.mqh>
input string InpRoot="Wave3\\demo_live_tests\\recovery53";
input string InpAction="SNAPSHOT";
input string InpSymbol="XAUUSDm";
input string InpLabel="snapshot";
input string InpSourceHash="";
input int InpTestSide=1;
input bool InpPermitControlledOrders=false;
input bool InpCloseTerminal=false;
input double InpRiskPercent=10;
input int InpUnitCap=0; // 0 = no cap; a cap can only LOWER the unit count (1 = WHOLE path, 2 = 0.01/0.01 H50 path)
W3DemoManager manager;
double planned_budget=0,planned_loss_per_lot=0,planned_min_volume=0,planned_risk_min=0;
bool fault_blocked=false,state_restored=false,no_new_requests=false;

bool Capture(const bool passed,const string reason)
  {
   W3DemoState s=manager.state;W3DemoPosition p=manager.position;
   string body="{\"version\":\""+W3_DEMO_VERSION+"\",\"dataset_kind\":\"LIVE_DEMO_TEST\",\"tester\":"+(string)(int)MQLInfoInteger(MQL_TESTER);
   body+=W3DemoString("source_hash",InpSourceHash);
   body+=",\"account_demo\":"+(string)(int)(AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO)+",\"account_key\":\""+W3AccountKey()+"\",\"utc_ms\":"+(string)W3DemoNow();
   body+=",\"symbol\":\""+W3_DEMO_SYMBOL+"\"";
   body+=",\"connected\":"+(string)(int)TerminalInfoInteger(TERMINAL_CONNECTED);
   body+=",\"fault_blocked\":"+(fault_blocked?"true":"false")+",\"state_restored\":"+(state_restored?"true":"false")+",\"no_new_requests\":"+(no_new_requests?"true":"false");
   body+=",\"action\":\""+InpAction+"\",\"passed\":"+(passed?"true":"false")+W3DemoString("reason",reason);
   body+=",\"risk_budget\":"+W3N(planned_budget)+",\"loss_per_lot\":"+W3N(planned_loss_per_lot)+",\"minimum_volume\":"+W3N(planned_min_volume)+",\"risk_at_minimum\":"+W3N(planned_risk_min);
   body+=",\"risk_percent\":"+W3N(InpRiskPercent)+",\"unit_cap\":"+(string)InpUnitCap+W3DemoString("management",s.whole?"WHOLE":"H50")+",\"whole\":"+(string)(int)s.whole;
   body+=W3DemoString("status",s.status)+",\"target_attempts\":"+(string)s.target_attempts+",\"initial_volume\":"+W3N(s.initial_volume);
   body+=",\"synchronized\":"+(string)(int)manager.synchronized+",\"blocked\":"+(string)(int)s.blocked+",\"active\":"+(string)(int)s.active;
   body+=",\"position_id\":"+(string)s.position_id+",\"deal_id\":"+(string)s.last_deal+",\"entry_order\":"+(string)s.entry_order+",\"side\":"+(string)s.side;
   body+=",\"volume\":"+W3N(p.volume)+",\"entry\":"+W3N(s.entry)+",\"initial_sl\":"+W3N(s.initial_sl)+",\"sl\":"+W3N(s.broker_sl)+",\"desired_sl\":"+W3N(s.desired_sl);
   body+=",\"fill_ms\":"+(string)s.fill_ms+",\"deadline_ms\":"+(string)s.deadline_ms+",\"hit1_ms\":"+(string)s.hit1_ms+",\"hit2_ms\":"+(string)s.hit2_ms+",\"partial_done\":"+(string)(int)s.partial_done+",\"runner_ms\":"+(string)s.runner_ms;
   body+=",\"runner_volume\":"+W3N(s.runner_volume)+",\"action_sequence\":"+(string)s.action_sequence+",\"broker_id\":"+(string)p.identifier+",\"broker_sl\":"+W3N(p.sl)+",\"broker_exists\":"+(string)(int)p.exists+",\"complete\":true}";
   bool written=W3DemoWriteJson(InpRoot+"\\"+InpLabel+".json",body);
   return written && passed;
  }
bool Run()
  {
   if((InpTestSide!=1 && InpTestSide!=-1) || StringLen(InpSourceHash)!=64 || MQLInfoInteger(MQL_TESTER) || AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO)
     {Print("[WAVE3_LIVE_CASE][ACCOUNT_NOT_DEMO_OR_TESTER]");return false;}
   if(StringFind(InpRoot,"Wave3\\demo_live_tests\\")!=0 || StringFind(InpRoot,"..")>=0 ||
      StringFind(InpLabel,"\\")>=0 || StringFind(InpLabel,"/")>=0 || StringFind(InpLabel,"..")>=0) return false;
   if(FileIsExist(InpRoot+"\\"+InpLabel+".json",FILE_COMMON)){Print("[WAVE3_LIVE_CASE] evidence already exists");return false;}
   ulong until=GetTickCount64()+20000;
   while(!TerminalInfoInteger(TERMINAL_CONNECTED) && GetTickCount64()<until && !IsStopped()) Sleep(250);
   if(!TerminalInfoInteger(TERMINAL_CONNECTED) && InpAction!="OFFLINE") return false;
   if(!W3DemoSelectTestSymbol(InpSymbol) || _Symbol!=InpSymbol) return false;
   if(InpAction=="OFFLINE")
     {
      // With no server connection, inspect only the checksum-protected local state.
      // No broker price/specification or reconciliation is asserted here.
      if(!manager.store.Open(InpRoot+"\\broker",W3AccountKey(),manager.state) || !manager.journal.Open(InpRoot+"\\broker")) return Capture(false,"OFFLINE_STATE_UNAVAILABLE");
      W3DemoAction a;W3NoAction(a);W3Quote stale;ZeroMemory(stale);
      manager.journal.Event("OFFLINE|"+InpLabel,"NO_CONNECTION",manager.state,a,stale,EMPTY_VALUE,0,0,0,"controlled terminal proxy outage; local state only; broker snapshot unavailable");
      return Capture(!TerminalInfoInteger(TERMINAL_CONNECTED) && manager.state.active,"OFFLINE_LOCAL_STATE_ONLY");
     }
   if(!SymbolSelect(InpSymbol,true)) return Capture(false,"SYMBOL_NOT_AVAILABLE");
   if(InpUnitCap<0 || !manager.Start(InpRoot+"\\broker",EXEC_DEMO_AUTO,InpRiskPercent,5)) return false;
   W3Quote q;if(!W3BrokerQuote(q)) return false;
   manager.Reconcile(q);
   if(InpAction=="RECONNECT")
     {
      W3DemoAction a;W3NoAction(a);manager.journal.Event("RECONNECT|"+InpLabel,"CONNECTION_RESTORED",manager.state,a,q,EMPTY_VALUE,0,0,0,"fresh broker reconciliation after outage");
     }
   bool mutation=InpAction=="OPEN" || InpAction=="HIT1" || InpAction=="PARTIAL" || InpAction=="TARGET" || InpAction=="TRAIL" || InpAction=="CLOSE";
   if(mutation && (!InpPermitControlledOrders || !W3TradingSession(W3DemoNow()/1000) || W3DemoNow()-q.t>5000))
      return Capture(false,"MARKET_CLOSED_OR_NO_CONTROLLED_PERMISSION");
   if(InpAction=="OPEN" || InpAction=="PLAN")
     {
      if(manager.state.active || !manager.synchronized || manager.state.blocked) return Capture(false,"NOT_FLAT_OR_RECONCILIATION_REQUIRED");
      W3Engine structure;structure.Reset();MqlRates rates[];ArraySetAsSeries(rates,false);
      int count=CopyRates(W3_DEMO_SYMBOL,PERIOD_M1,1,1500,rates);
      if(count<400) return Capture(false,"MISSING_CLOSED_BARS");
      for(int i=0;i<count;i++)
        {W3Bar b;b.t=(long)rates[i].time;b.o=rates[i].open;b.h=rates[i].high;b.l=rates[i].low;b.c=rates[i].close;b.volume=(double)rates[i].tick_volume;b.spread=rates[i].spread*manager.spec.point;structure.series.Add(b);}
      W3Journal unused;structure.Warm(W3DemoNow(),unused);
      int n=ArraySize(structure.series.m5),l=InpTestSide>0?ArraySize(structure.structure.lows):ArraySize(structure.structure.highs);
      if(n==0 || l<2) return Capture(false,"MISSING_CLOSED_STRUCTURE");
      W3Pivot anchor=InpTestSide>0?structure.structure.lows[l-2]:structure.structure.highs[l-2];
      double price=InpTestSide>0?q.ask:q.bid;
      double sl=W3RoundStop(InpTestSide,anchor.price-InpTestSide*.1*structure.series.m5[n-1].v.atr,manager.spec),money;
      string reason;
      if(!W3ValidStop(InpTestSide,sl,q,manager.spec,false,reason) || !OrderCalcProfit(InpTestSide>0?ORDER_TYPE_BUY:ORDER_TYPE_SELL,W3_DEMO_SYMBOL,1,price,sl,money)) return Capture(false,"INVALID_STRUCTURAL_STOP");
      bool whole;long raw_units;
      double volume=W3RiskLots(AccountInfoDouble(ACCOUNT_BALANCE),InpRiskPercent,price,sl,manager.spec,MathAbs(money),reason,whole,raw_units);
      long units=(long)MathRound(volume/manager.spec.volume_step);
      if(volume>0 && InpUnitCap>0 && units>InpUnitCap)
        {
         // Controlled test only: lowers the unit count to keep test risk minimal; never raises it.
         units=InpUnitCap==1?1:InpUnitCap-InpUnitCap%2;whole=units==1;
         volume=NormalizeDouble(units*manager.spec.volume_step,8);double half,rest;
         if(whole?!W3ValidVolume(volume,manager.spec):!W3H50Volumes(volume,manager.spec,half,rest)){volume=0;reason="UNIT_CAP_INVALID";}
        }
      planned_budget=AccountInfoDouble(ACCOUNT_BALANCE)*InpRiskPercent/100;planned_loss_per_lot=MathAbs(money);
      planned_min_volume=W3ValidVolume(manager.spec.volume_step,manager.spec)?manager.spec.volume_step:NormalizeDouble(MathCeil(manager.spec.min_volume/manager.spec.volume_step)*2*manager.spec.volume_step,8);
      planned_risk_min=planned_min_volume*MathMax(planned_loss_per_lot,MathAbs(price-sl)/manager.spec.tick_size*manager.spec.tick_value_loss);
      if(InpAction=="PLAN") return Capture(true,volume>0?"SIZE_AVAILABLE "+(whole?"WHOLE":"H50")+" raw_units="+(string)raw_units:reason);
      if(volume<=0) return Capture(false,reason);
      W3DemoState s;W3DemoReset(s);s.account_key=W3AccountKey();s.side=InpTestSide;s.signal_id="LIVE_TEST65_CENT10|"+(string)W3DemoNow();
      s.token="W3D1"+StringSubstr(W3HashText(s.signal_id),0,16);s.initial_sl=sl;s.broker_sl=sl;s.desired_sl=sl;s.requested_entry=price;s.status="ENTRY_READY";s.whole=whole;
      manager.state=s;
      if(!manager.store.Save(s)) return false;
      W3DemoAction a;W3NoAction(a);a.kind=ACT_ENTRY;a.side=InpTestSide;a.signal_id=s.signal_id;a.price=price;a.sl=sl;a.volume=volume;a.reason="CONTROLLED_TEST_NOT_SETUP1";
      manager.Dispatch(a,q,true);
     }
   else if(InpAction=="HIT1" || InpAction=="PARTIAL" || InpAction=="TARGET")
     {
      if(!manager.state.active || manager.state.blocked) return Capture(false,"NO_TRACKED_POSITION");
      if(InpAction=="TARGET" && !manager.state.whole) return Capture(false,"NOT_A_WHOLE_POSITION");
      if(InpAction=="PARTIAL" && manager.state.whole) return Capture(false,"WHOLE_POSITION_HAS_NO_PARTIAL");
      // Controlled recovery fixture only. Do NOT assert that the broker price hit these levels.
      W3Quote synthetic=q;int multiple=InpAction=="HIT1"?1:2;
      double target=manager.state.entry+manager.state.side*(multiple*manager.state.risk_price+manager.spec.tick_size);
      if(manager.state.side>0){synthetic.bid=target;synthetic.ask=target+(q.ask-q.bid);}
      else{synthetic.ask=target;synthetic.bid=target-(q.ask-q.bid);}manager.Touch(synthetic);
      if(InpAction!="HIT1") manager.Process(); // closes real volume (H50 half or WHOLE 100%) using the current broker quote
     }
   else if(InpAction=="TRAIL")
     {
      if(!manager.state.partial_done || manager.state.blocked) return Capture(false,"NO_RUNNER");
      double exit_price=manager.state.side>0?q.bid:q.ask;
      double sl=W3RoundStop(manager.state.side,(manager.state.broker_sl+exit_price)/2,manager.spec);
      string reason;if(!W3ValidStop(manager.state.side,sl,q,manager.spec,true,reason)) return Capture(false,reason);
      manager.state.desired_sl=sl;manager.state.last_pivot_id="CONTROLLED_STOP_FIXTURE_NOT_A_PIVOT";
      if(!manager.store.Save(manager.state)) return false;
      manager.Process();
     }
   else if(InpAction=="CLOSE")
     {
      if(!manager.state.active || !manager.synchronized) return Capture(false,"NO_TRACKED_POSITION");
      W3DemoAction a;W3NoAction(a);a.kind=ACT_EXIT;a.side=manager.state.side;a.signal_id=manager.state.signal_id;
      a.volume=manager.position.volume;a.price=a.side>0?q.bid:q.ask;a.reason="CONTROLLED_TEST_CLEANUP";
      manager.Dispatch(a,q,true);
     }
   else if(StringFind(InpAction,"MISMATCH_")==0)
     {
      if(InpAction!="MISMATCH_CLOSED" && (!manager.state.active || !manager.position.exists)) return Capture(false,"REAL_POSITION_REQUIRED");
      // Persist a controlled local fault, exercise the real manager admission gate,
      // then restore the exact saved state. Broker SL/volume are never altered here.
      W3DemoState original=manager.state,altered=manager.state;W3DemoPosition p=manager.position;
      if(!FileCopy(InpRoot+"\\broker\\execution_state.json",FILE_COMMON,InpRoot+"\\"+InpLabel+"_state_original.json",FILE_COMMON)) return Capture(false,"BACKUP_FAILED");
      if(InpAction=="MISMATCH_LOCAL"){W3DemoReset(altered);altered.account_key=original.account_key;altered.action_sequence=original.action_sequence;}
      else if(InpAction=="MISMATCH_VOLUME") altered.initial_volume+=manager.spec.volume_step;
      else if(InpAction=="MISMATCH_SL") altered.broker_sl-=manager.spec.tick_size;
      else if(InpAction=="MISMATCH_CLOSED")
        {
         if(manager.state.active || p.exists || p.exit_volume<=0) return Capture(false,"CONFIRMED_CLOSED_BROKER_POSITION_REQUIRED");
         altered.active=true;altered.pending=ACT_NONE;altered.status="OPEN";
        }
      else return Capture(false,"UNSUPPORTED_CASE");
      manager.state=altered;manager.Reconcile(q);
      fault_blocked=manager.state.blocked && !manager.synchronized;
      string reason=manager.state.blocked_reason;
      W3Signal rejected;ZeroMemory(rejected);rejected.id="CONTROLLED_FAULT_SIGNAL|"+InpLabel;
      rejected.side=1;rejected.known=q.t/1000;rejected.anchor.valid=true;rejected.sl=original.initial_sl;
      rejected.family_b=true;rejected.rsi_pass=true;rejected.ema_pass=true;rejected.bb_pass=true;rejected.width_pass=true;
      manager.Submit(rejected,q,true,0);
      no_new_requests=manager.state.action_sequence==original.action_sequence && manager.state.pending==ACT_NONE;
      manager.state=original;state_restored=manager.store.Save(original);
      manager.Reconcile(q);state_restored=state_restored && manager.synchronized && !manager.state.blocked;
      return Capture(fault_blocked && no_new_requests && state_restored,reason);
     }
   else if(InpAction!="SNAPSHOT" && InpAction!="RECONNECT") return Capture(false,"UNKNOWN_ACTION");
   manager.Reconcile(q);
   bool good=manager.synchronized && !manager.state.blocked && manager.healthy;
   if(InpAction=="OPEN") good=good && manager.state.active;
   if(InpAction=="PARTIAL") good=good && manager.state.partial_done;
   if(InpAction=="TARGET") good=good && !manager.state.active && manager.state.status=="TARGET_2R_WHOLE";
   if(InpAction=="CLOSE") good=good && !manager.state.active;
   return Capture(good,mutation?"CONTROLLED_CONDITION_NOT_FORWARD":"BROKER_SNAPSHOT");
  }
void OnStart()
  {
   bool good=Run();manager.Close();Print("[WAVE3_LIVE_CASE] ",good?"PASS":"NOT_PASSED");
   if(InpCloseTerminal) TerminalClose(good?0:1);
  }
