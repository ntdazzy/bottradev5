#property script_show_inputs
#define W3_DEMO_TEST
#include <BotVang/Wave3DemoCent10/Health.mqh>
input string InpFolder="Wave3\\demo_tests\\unit52_v1";
input bool InpCloseTerminal=false;
int passed=0,failed=0;
void Check(const bool ok,const string name)
  {if(ok) passed++;else{failed++;Print("[WAVE3_DEMO_TEST] FAIL ",name);}}
bool Near(const double a,const double b){return MathAbs(a-b)<1e-8;}
W3DemoSpec Spec()
  {
   W3DemoSpec s;ZeroMemory(s);s.point=.001;s.tick_size=.01;s.tick_value_loss=1;
   s.min_volume=.01;s.max_volume=100;s.volume_step=.01;s.digits=3;s.stops_level=10;s.freeze_level=20;return s;
  }
// XAUUSDm as reported by the broker probe: 3 digits, tick 0.001, step/min 0.01; 100 oz so 0.1 USD per tick per lot.
W3DemoSpec XauSpec()
  {
   W3DemoSpec s;ZeroMemory(s);s.point=.001;s.tick_size=.001;s.tick_value_loss=.1;
   s.min_volume=.01;s.max_volume=200;s.volume_step=.01;s.digits=3;return s;
  }
double Lots(const double balance,const double percent,const double entry,const double stop,const W3DemoSpec &s,const double broker_loss,string &reason)
  {bool whole;long raw;return W3RiskLots(balance,percent,entry,stop,s,broker_loss,reason,whole,raw);}
bool Sized(const double balance,const double percent,const double entry,const double stop,const W3DemoSpec &s,const double broker_loss,const double lot,const bool whole,const long raw,const string reason)
  {
   string got_reason;bool got_whole;long got_raw;
   double got=W3RiskLots(balance,percent,entry,stop,s,broker_loss,got_reason,got_whole,got_raw);
   bool ok=Near(got,lot) && got_whole==whole && got_raw==raw && got_reason==reason;
   if(!ok) PrintFormat("[WAVE3_DEMO_TEST] sizing balance=%.4f percent=%.4f stop=%.5f got lot=%.4f whole=%d raw=%d reason=%s",balance,percent,MathAbs(entry-stop),got,(int)got_whole,(int)got_raw,got_reason);
   return ok;
  }
void RiskTests()
  {
   W3DemoSpec s=Spec();string reason;double partial,runner;
   Check(!W3DemoPermission(EXEC_OBSERVE_ONLY,ACCOUNT_TRADE_MODE_DEMO),"observe mode never dispatches");
   Check(W3DemoPermission(EXEC_DEMO_AUTO,ACCOUNT_TRADE_MODE_DEMO),"demo allowed");
   Check(!W3DemoPermission(EXEC_DEMO_AUTO,ACCOUNT_TRADE_MODE_REAL),"real account blocked");
   Check(!W3DemoPermission(EXEC_DEMO_AUTO,ACCOUNT_TRADE_MODE_CONTEST),"contest blocked");
   Check(!W3DemoPermission(EXEC_DEMO_AUTO,99),"unknown account blocked");
   W3DemoState identity;W3DemoReset(identity);identity.token="W3D1example";
   Check(W3IsPartialOrder(identity,3,"","W3D1example-P"),"deal comment survives missing order comment");
   identity.partial_orders[0]=3;Check(W3IsPartialOrder(identity,3,"",""),"persisted partial order survives missing comments");
   Check(!W3IsPartialOrder(identity,4,"","other-P"),"foreign partial comment not accepted");
   Check(Near(Lots(2500,10,101,100,s,100,reason),2.5),"risk 10 percent");
   Check(Near(Lots(2500,10,101,100,s,200,reason),1.24),"broker loss and exact split round down");
   Check(Lots(9,10,101,100,s,100,reason)==0 && reason=="LOT_BELOW_ONE_STEP","below one step is skipped, never raised");
   Check(Lots(10000,0,101,100,s,100,reason)==0,"zero percent invalid");
   Check(Lots(10000,-10,101,100,s,100,reason)==0,"negative percent invalid");
   Check(Lots(10000,10,100,100,s,100,reason)==0,"zero distance invalid");
   Check(Lots(10000,10,101,100,s,0,reason)==0,"zero broker tick loss invalid");
   Check(Lots(10000,10.01,101,100,s,100,reason)==0 && reason=="INVALID_VOLUME","risk above the 10 percent cap is rejected");
   Check(Lots(10000,100,101,100,s,100,reason)==0 && reason=="INVALID_VOLUME","risk 100 percent is rejected");
   Check(Lots(10000,10,101,100,s,100,reason)>0 && reason=="PASS","risk exactly 10 percent is accepted");
   W3DemoManager cap;Check(!cap.Start(InpFolder+"\\cap",EXEC_OBSERVE_ONLY,10.01,5) && !cap.Start(InpFolder+"\\cap",EXEC_OBSERVE_ONLY,0,5),"manager refuses risk above cap or zero before opening files");
   Check(!FileIsExist(InpFolder+"\\cap\\execution_state.json",FILE_COMMON),"refused manager wrote no state");
   Check(W3H50Volumes(.1,s,partial,runner) && Near(partial,.05) && Near(runner,.05),"exact H50");
   Check(!W3H50Volumes(.11,s,partial,runner),"do not silently change H50");
   Check(!W3H50Volumes(.01,s,partial,runner),"one step cannot be split into H50");
   Check(W3H50Volumes(.02,s,partial,runner) && Near(partial,.01) && Near(runner,.01) && !W3H50Volumes(.03,s,partial,runner),"0.02 splits 0.01/0.01; 0.03 refused");
   s.volume_limit=.7;Check(Near(Lots(2500,10,101,100,s,100,reason),.7),"symbol aggregate volume limit");
   s=Spec();s.volume_step=.25;s.min_volume=.25;s.max_volume=20;
   Check(Near(Lots(2500,10,101,100,s,100,reason),2.5),"non decimal power step");
   Check(W3H50Volumes(2.5,s,partial,runner) && Near(partial,1.25) && Near(runner,1.25),"non decimal step H50");
   s=Spec();Check(Near(W3RoundStop(1,99.997,s),99.99),"BUY outward rounding");
   Check(Near(W3RoundStop(-1,100.003,s),100.01),"SELL outward rounding");
   W3Quote q;q.t=1000;q.bid=100;q.ask=100.01;
   Check(W3ValidStop(1,99.98,q,s,false,reason),"valid BUY stop");
   Check(!W3ValidStop(1,100,q,s,false,reason),"crossed stop rejected");
   Check(!W3ValidStop(1,99.98,q,s,true,reason) && reason=="FREEZE_LEVEL","freeze distance checked");
   Check(W3ValidStop(-1,100.04,q,s,true,reason),"SELL stop mirror");
  }
void UnitRuleTests()
  {
   W3DemoSpec s=Spec();
   // Generic fixture: loss 100 per lot, so budget B gives B/100 lots = B units of 0.01.
   Check(Sized(9.999,10,101,100,s,100,0,false,0,"LOT_BELOW_ONE_STEP"),"raw 0.9999 unit skips");
   Check(Sized(10,10,101,100,s,100,.01,true,1,"PASS"),"raw exactly 1 unit is WHOLE");
   Check(Sized(19.999,10,101,100,s,100,.01,true,1,"PASS"),"raw 1.9999 units stays WHOLE 0.01");
   Check(Sized(20,10,101,100,s,100,.02,false,2,"PASS"),"raw exactly 2 units is H50 0.02");
   Check(Sized(25,10,101,100,s,200,.01,true,1,"PASS"),"larger broker loss lowers 2 units to 1 WHOLE");
   W3DemoSpec m=Spec();m.min_volume=.02;
   Check(Sized(10,10,101,100,m,100,0,false,1,"WHOLE_VOLUME_UNAVAILABLE"),"min 0.02: one unit cannot be traded whole");
   Check(Sized(30,10,101,100,m,100,0,false,3,"H50_VOLUME_UNAVAILABLE"),"min 0.02: three units cannot form broker-valid halves");
   Check(Sized(40,10,101,100,m,100,.04,false,4,"PASS"),"min 0.02: four units give 0.02/0.02");
   m=Spec();m.volume_limit=.01;
   Check(Sized(100000,10,101,100,m,100,.01,true,1,"PASS"),"volume limit 0.01 forces WHOLE");
   m=Spec();m.volume_step=.001;m.min_volume=.001;
   Check(Sized(19,10,101,100,m,100,.018,false,19,"PASS"),"smaller broker step counts broker units: 19 -> 0.018 H50");
   Check(Sized(1,10,101,100,m,100,.001,true,1,"PASS"),"smaller broker step: one unit is WHOLE");
   // XAUUSDm, balance 5,000 at 10%: budget 500; one 0.01 lot loses the stop distance in USD.
   W3DemoSpec x=XauSpec();double entry=4371.102;
   double distance[]={600,300,200,150,95,49};
   long raw[]={0,1,2,3,5,10};
   double lot[]={0,.01,.02,.02,.04,.10};
   for(int i=0;i<ArraySize(distance);i++)
     {
      double stop=NormalizeDouble(entry-distance[i],3);
      bool whole=raw[i]==1;string reason=raw[i]==0?"LOT_BELOW_ONE_STEP":"PASS";
      Check(Sized(5000,10,entry,stop,x,distance[i]*100,lot[i],whole,raw[i],reason),"XAU 5,000 at 10% raw "+(string)raw[i]+" units");
      string r;bool w;long u;double sell=W3RiskLots(5000,10,entry-distance[i],entry,x,distance[i]*100,r,w,u);
      Check(Near(sell,lot[i]) && w==whole && u==raw[i],"XAU SELL mirror raw "+(string)raw[i]+" units");
     }
   // Real first trade fixture BUY 4371.102 / SL 4326.685: 44.417 USD per 0.01 lot.
   double balances[]={5000,1500,600,300};double expected[]={.10,.02,.01,0};long units[]={11,3,1,0};
   for(int i=0;i<ArraySize(balances);i++)
      Check(Sized(balances[i],10,4371.102,4326.685,x,4441.7,expected[i],units[i]==1,units[i],units[i]==0?"LOT_BELOW_ONE_STEP":"PASS"),"first-trade fixture balance "+DoubleToString(balances[i],0));
   // Grid property: 100 balances x 100 stop distances on XAUUSDm at 10%.
   int combos=0,bad_raw=0,bad_lot=0,bad_mode=0,above_raw=0,above_budget=0,bad_python=0;
   int modes[3];ArrayInitialize(modes,0);
   for(int b=1;b<=100;b++) for(int d=0;d<100;d++)
     {
      double balance=b*100.0,dist=.5+3*d,stop=NormalizeDouble(4000-dist,3),loss=MathAbs(4000-stop)/x.tick_size*x.tick_value_loss,budget=balance*.1;
      string r;bool w;long u;double got=W3RiskLots(balance,10,4000,stop,x,loss,r,w,u);combos++;
      long expect=(long)MathFloor(MathMin(x.max_volume,budget/loss)/x.volume_step+1e-9);
      long python=(long)MathFloor(balance*.1/(MathAbs(4000-stop)*100*x.volume_step)+1e-9); // wave3_shortstop.lot_units
      long used=expect>=2?expect-expect%2:expect;
      if(u!=expect) bad_raw++;
      if(python!=expect) bad_python++;
      if(!Near(got,used*x.volume_step)) bad_lot++;
      if(w!=(expect==1) || (expect==0 && r!="LOT_BELOW_ONE_STEP") || (expect>0 && r!="PASS")) bad_mode++;
      if(got>u*x.volume_step+1e-9) above_raw++;
      if(got*loss>budget+1e-7) above_budget++;
      modes[expect==0?0:expect==1?1:2]++;
     }
   PrintFormat("[WAVE3_DEMO_TEST] grid combos=%d skip=%d whole=%d h50=%d",combos,modes[0],modes[1],modes[2]);
   Check(combos==10000 && modes[0]>0 && modes[1]>0 && modes[2]>0,"grid covers 10,000 combos with SKIP, WHOLE and H50");
   Check(bad_raw==0 && bad_python==0,"grid raw units equal floor(budget/loss/step) and the Python lot_units mapping");
   Check(bad_lot==0 && bad_mode==0,"grid lot and mode follow the unit rule");
   Check(above_raw==0 && above_budget==0,"grid never rounds up and never exceeds the risk budget");
  }
void WholeFill(const int side,W3DemoState &s,W3DemoPosition &p,const double fill)
  {
   W3DemoReset(s);s.account_key="unit";s.signal_id=(side>0?"BUY|":"SELL|")+"whole-fill";s.token="W3D1wholefill";s.side=side;s.initial_sl=100-side*10;
   s.pending=ACT_ENTRY;s.pending_volume=.01;s.action_order=7;s.whole=true;
   ZeroMemory(p);p.exists=true;p.history_ok=true;p.xau_positions=1;p.owned_positions=1;p.ticket=11;p.identifier=10;p.entry_order=7;p.last_deal=8;
   p.side=side;p.entry=100;p.entry_volume=fill;p.volume=fill;p.sl=s.initial_sl;p.fill_ms=100000;p.last_entry_ms=100000;p.comment=s.token+"-E";
  }
W3Quote PriceAt(const int side,const double price,const long t)
  {W3Quote q;q.t=t;if(side>0){q.bid=price;q.ask=price+.01;}else{q.ask=price;q.bid=price-.01;}return q;}
void WholeTests()
  {
   W3DemoSpec spec=Spec();string reason;
   for(int side=-1;side<=1;side+=2)
     {
      string tag=side>0?" BUY":" SELL";
      W3DemoState s;W3DemoPosition p;W3DemoAction a;
      WholeFill(side,s,p,.01);
      Check(W3Reconcile(s,p,spec,reason)==REC_FILL && s.whole && s.runner_volume==0 && s.status=="OPEN","whole 0.01 fill is adopted, not protected"+tag);
      Check(s.deadline_ms==100000+86400000 && Near(s.risk_price,10) && Near(s.initial_volume,.01),"whole fill keeps actual deadline and risk"+tag);
      s.hit1_ms=150000;
      Check(W3Reconcile(s,p,spec,reason)==REC_OK && s.hit1_ms==150000 && s.deadline_ms==86500000,"restart of open whole position reconciles"+tag);
      W3DemoPlanAction(s,p,PriceAt(side,100+side*15,160000),spec,false,a);
      Check(a.kind==ACT_NONE,"whole before +2R plans nothing"+tag);
      s.hit2_ms=200000;W3DemoPlanAction(s,p,PriceAt(side,100+side*21,200000),spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="TARGET_2R_WHOLE" && Near(a.volume,.01),"whole at +2R closes 100 percent, never a partial"+tag);
      Check(W3DemoTargetAttempt(s,a),"fresh +2R close counts as a target attempt"+tag);
      W3DemoPlanAction(s,p,PriceAt(side,100-side*11,200000),spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="STOP","stop through the initial SL has priority over the target"+tag);
      s.hit2_ms=-1;W3DemoPlanAction(s,p,PriceAt(side,100+side*5,s.deadline_ms),spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="TIMEOUT","whole without +2R closes at the 24h deadline"+tag);
      s.hit2_ms=200000;s.target_attempts=3;W3DemoPlanAction(s,p,PriceAt(side,100+side*21,210000),spec,false,a);
      Check(a.kind==ACT_NONE && W3DemoManagementIssue(s,spec)=="TARGET_RETRY_LIMIT","three failed target closes stop retrying and stay visible"+tag);
      W3DemoPlanAction(s,p,PriceAt(side,100+side*21,s.deadline_ms),spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="TIMEOUT" && s.exit_attempts==0 && !W3DemoTargetAttempt(s,a),"timeout still closes after the target retry limit"+tag);
      W3DemoPlanAction(s,p,PriceAt(side,100-side*11,210000),spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="STOP","initial SL still works after the target retry limit"+tag);
      s.target_attempts=0;
      W3Pivot pivot;ZeroMemory(pivot);pivot.kind=side>0?-1:1;pivot.formed=101;pivot.known=250;pivot.price=100+side*5;pivot.buffer=.1;
      W3Quote late=PriceAt(side,100+side*21,300000);
      Check(Near(W3DemoRunnerStop(s,pivot,late,spec),s.desired_sl),"whole position never trails"+tag);
      s.partial_done=true;Check(Near(W3DemoRunnerStop(s,pivot,late,spec),s.desired_sl),"whole guard holds even if partial flag is set"+tag);s.partial_done=false;
      // Retry policy: a rejected target restores OPEN and never blocks; other exits stay CLOSING.
      W3DemoAction t;W3NoAction(t);t.kind=ACT_EXIT;t.reason="TARGET_2R_WHOLE";t.volume=.01;
      bool target=W3DemoTargetAttempt(s,t);W3DemoBeginAction(s,t,target,.01,1000);
      Check(target && s.status=="CLOSING" && s.pending==ACT_EXIT && s.target_attempts==0 && s.exit_attempts==0 && s.pending_reason=="TARGET_2R_WHOLE","saved target intent counts no attempt before OrderSend"+tag);
      s.target_attempts++; // Dispatch: the request reached OrderSend and the broker rejected it
      W3DemoAfterReject(s,t,target,1000);
      Check(target && s.status=="OPEN" && s.pending==ACT_NONE && s.next_retry_ms==2000 && !s.blocked && s.target_attempts==1 && s.exit_attempts==0,"rejected target restores OPEN and only counts target_attempts"+tag);
      s.status="CLOSING";Check(!W3DemoTargetAttempt(s,t),"a close already in CLOSING keeps ordinary exit retry rules"+tag);
      W3DemoAction x;W3NoAction(x);x.kind=ACT_EXIT;x.reason="TIMEOUT";s.pending=ACT_EXIT;
      W3DemoAfterReject(s,x,false,1000);Check(s.status=="CLOSING" && s.pending==ACT_NONE,"refused ordinary exit stays CLOSING"+tag);
      W3DemoState h;W3DemoReset(h);h.status="OPEN";Check(!W3DemoTargetAttempt(h,t),"an H50 position never uses the whole target counter"+tag);
      // Fill mismatches.
      WholeFill(side,s,p,.02);
      Check(W3Reconcile(s,p,spec,reason)==REC_BLOCK && reason=="ENTRY_IDENTITY_MISMATCH","whole intent overfilled with 0.02 blocks"+tag);
      WholeFill(side,s,p,.01);s.whole=false;s.pending_volume=.02;
      Check(W3Reconcile(s,p,spec,reason)==REC_PROTECTION && reason=="INVALID_FILLED_RISK_OR_H50" && s.status=="CRITICAL_PROTECTION","H50 intent filled with one step keeps the protective close"+tag);
      WholeFill(side,s,p,.03);s.whole=false;s.pending_volume=.04;
      Check(W3Reconcile(s,p,spec,reason)==REC_PROTECTION,"odd 0.03 fill of a 0.04 intent keeps the protective close"+tag);
      WholeFill(side,s,p,.02);s.pending_volume=.02;
      Check(W3Reconcile(s,p,spec,reason)==REC_PROTECTION && reason=="INVALID_FILLED_WHOLE","whole intent with a non one-step fill is closed protectively"+tag);
      WholeFill(side,s,p,.02);s.pending=ACT_NONE;s.active=true;s.position_id=10;s.entry_order=7;s.entry=100;s.initial_volume=.02;s.fill_ms=100000;s.broker_sl=s.initial_sl;s.status="OPEN";
      Check(W3Reconcile(s,p,spec,reason)==REC_BLOCK && reason=="WHOLE_STATE_INVALID","active whole state that is not one step blocks"+tag);
     }
  }
void ActiveState(W3DemoState &s)
  {
   W3DemoReset(s);s.account_key="unit";s.active=true;s.side=1;s.signal_id="BUY|store";s.position_id=10;s.entry_order=7;s.entry=100;s.initial_sl=90;s.broker_sl=90;s.desired_sl=90;
   s.risk_price=10;s.fill_ms=100000;s.fill_complete_ms=100000;s.deadline_ms=86500000;s.status="OPEN";
  }
bool StoreAccepts(const string name,const W3DemoState &s)
  {
   W3DemoStore store;W3DemoState fresh,restored;string folder=InpFolder+"\\store_"+name;
   bool ok=store.Open(folder,"unit",fresh) && store.Save(s);store.Close();
   if(!ok){Print("[WAVE3_DEMO_TEST] store fixture failed ",name);return false;}
   ok=store.Open(folder,"unit",restored);store.Close();return ok;
  }
void WholeStoreTests()
  {
   W3DemoState s;ActiveState(s);s.whole=true;s.initial_volume=.01;s.runner_volume=0;s.target_attempts=2;s.hit1_ms=150000;s.hit2_ms=200000;
   W3DemoStore store;W3DemoState fresh,restored;string folder=InpFolder+"\\store_whole";
   Check(store.Open(folder,"unit",fresh) && store.Save(s),"save whole state");store.Close();
   Check(store.Open(folder,"unit",restored) && restored.whole && restored.target_attempts==2 && restored.hit2_ms==200000 && Near(restored.initial_volume,.01) && restored.runner_volume==0,"whole flag and target attempts survive restart");store.Close();
   string path=folder+"\\execution_state.json",json=W3DemoRead(path);int at=StringFind(json,",\"payload_sha256\":");
   string body=StringSubstr(json,0,at);StringReplace(body,",\"whole\":1","");
   string forged=body+W3DemoString("payload_sha256",W3HashText(body))+",\"complete\":true}";
   int f=FileOpen(path,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);if(f!=INVALID_HANDLE){FileWriteString(f,forged);FileClose(f);}
   Check(StringFind(forged,"\"whole\"")<0 && !store.Open(folder,"unit",restored),"state without the management field is refused even with a valid checksum");store.Close();
   W3DemoState bad=s;bad.runner_volume=.01;Check(!StoreAccepts("whole_runner",bad),"active whole with a runner is refused");
   bad=s;bad.partial_done=true;Check(!StoreAccepts("whole_partial",bad),"active whole with a partial is refused");
   bad=s;bad.target_attempts=4;Check(!StoreAccepts("whole_attempts",bad),"target attempts above the limit are refused");
   W3DemoState h;ActiveState(h);h.initial_volume=.04;h.runner_volume=.03;Check(!StoreAccepts("h50_runner",h),"active H50 runner not half of the fill is refused");
   h.runner_volume=.02;Check(StoreAccepts("h50_ok",h),"active H50 with exact half runner is accepted");
   h.target_attempts=1;Check(!StoreAccepts("h50_target",h),"H50 state with target attempts is refused");
   ActiveState(h);h.initial_volume=.03;h.runner_volume=0;h.status="CLOSING";h.blocked=true;h.execution_issue="INVALID_FILLED_RISK_OR_H50";
   Check(StoreAccepts("h50_protective",h),"protective H50 fill in CLOSING with runner 0 is accepted");
  }
void WholeFixture(W3DemoManager &m,const string name,const int side)
  {
   string folder=InpFolder+"\\"+name;
   Check(m.store.Open(folder,"unit",m.state) && m.journal.Open(folder),"fixture files "+name);
   m.spec=Spec();m.state.active=true;m.state.whole=true;m.state.side=side;m.state.signal_id=(side>0?"BUY|":"SELL|")+name;m.state.token="W3D1"+name;
   m.state.position_id=10;m.state.entry_order=7;m.state.entry=100;m.state.requested_entry=100;
   m.state.initial_volume=.01;m.state.runner_volume=0;m.state.initial_sl=100-side*10;m.state.broker_sl=m.state.initial_sl;m.state.desired_sl=m.state.initial_sl;m.state.risk_price=10;m.state.risk_money=10;
   m.state.fill_ms=100000;m.state.fill_complete_ms=100000;m.state.deadline_ms=86500000;m.state.status="OPEN";
   ZeroMemory(m.position);m.position.exists=true;m.position.history_ok=true;m.position.partial_request_known=true;m.position.xau_positions=1;m.position.owned_positions=1;
   m.position.identifier=10;m.position.entry_order=7;m.position.entry_deal=8;m.position.side=side;m.position.entry=100;m.position.entry_volume=.01;m.position.fill_ms=100000;m.position.sl=m.state.initial_sl;m.position.volume=.01;
   Check(m.store.Save(m.state),"fixture checkpoint "+name);
  }
void CloseWhole(W3DemoManager &m,const double price,const long reason,const ulong order)
  {
   m.position.exists=false;m.position.volume=0;m.position.xau_positions=0;m.position.owned_positions=0;m.position.exit_volume=.01;
   m.position.last_exit_ms=200000;m.position.last_exit_reason=reason;m.position.last_exit_order=order;m.position.last_deal=12;
   m.position.last_exit_price=price;m.position.last_exit_volume=.01;m.position.exit_price_weighted=price*.01;
   m.position.managed_exit_volume=reason==DEAL_REASON_SL?0:.01;m.position.net_money=m.state.side*(price-100);
   m.position.last_exit_managed=reason!=DEAL_REASON_SL; // our token-X close
  }
int JournalCount(const string folder,const string signal,const string event,const string detail_part="")
  {
   int f=FileOpen(folder+"\\execution.csv",FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE,0,CP_UTF8);
   if(f==INVALID_HANDLE) return -1;int count=0;
   while(!FileIsEnding(f))
     {
      string row=FileReadString(f),cells[];
      if(StringSplit(row,';',cells)==25 && cells[5]==event && cells[6]==signal && (detail_part=="" || StringFind(cells[23],detail_part)>=0)) count++;
     }
   FileClose(f);return count;
  }
// Side by side: the owner-lock probe (a test path here; the live lock is never touched by tests).
void OwnerProbeTests()
  {
   string path=InpFolder+"\\owner_probe.lock";
   Check(W3DemoOwnerFree(path),"owner probe: a free lock file is free");
   int held=FileOpen(path,FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
   Check(held!=INVALID_HANDLE && !W3DemoOwnerFree(path),"owner probe: a held lock is detected before any state is opened");
   if(held!=INVALID_HANDLE) FileClose(held);
   Check(W3DemoOwnerFree(path),"owner probe: a released lock is free again");
   Check(W3_DEMO_OWNER_LOCK=="Wave3\\forward\\XAUUSDm.owner","owner probe uses the same lock as the H50 runtime");
  }
// Finding (a): the protective close of a WHOLE fill that is not one step must reconcile.
void WholeProtectiveTests()
  {
   W3DemoSpec spec=Spec();string reason;
   for(int side=-1;side<=1;side+=2)
     {
      string tag=side>0?" BUY":" SELL";
      W3DemoState s;W3DemoPosition p;W3DemoAction a;
      WholeFill(side,s,p,.02);s.pending_volume=.02;
      Check(W3Reconcile(s,p,spec,reason)==REC_PROTECTION && reason=="INVALID_FILLED_WHOLE" && s.status=="CRITICAL_PROTECTION","(a) whole fill of 0.02 is closed protectively"+tag);
      Check(W3Reconcile(s,p,spec,reason)==REC_OK,"(a) protective whole state reconciles before its close"+tag);
      W3DemoPlanAction(s,p,PriceAt(side,100+side,150000),spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="CRITICAL_UNPROTECTED" && Near(a.volume,.02),"(a) protective close plans the full broker volume"+tag);
      W3DemoBeginAction(s,a,W3DemoTargetAttempt(s,a),p.volume,150000);
      Check(s.status=="CLOSING" && s.pending==ACT_EXIT && s.exit_attempts==1 && s.target_attempts==0,"(a) protective close uses the ordinary exit counter"+tag);
      Check(W3Reconcile(s,p,spec,reason)==REC_WAIT && reason=="EXIT_CONFIRMATION_PENDING","(a) in-flight protective close waits, never WHOLE_STATE_INVALID"+tag);
      W3DemoAfterReject(s,a,false,151000);
      Check(W3Reconcile(s,p,spec,reason)==REC_OK && s.status=="CLOSING","(a) refused protective close stays CLOSING and reconciles"+tag);
      W3DemoPlanAction(s,p,PriceAt(side,100+side,152000),spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="CRITICAL_UNPROTECTED","(a) CLOSING state (also after a restart) retries the protective close"+tag);
      W3DemoBeginAction(s,a,false,p.volume,152000);s.action_order=9;
      p.exists=false;p.volume=0;p.xau_positions=0;p.owned_positions=0;p.exit_volume=.02;p.managed_exit_volume=.02;
      p.last_exit_ms=152100;p.last_exit_reason=DEAL_REASON_EXPERT;p.last_exit_order=9;p.last_exit_managed=true;
      Check(W3Reconcile(s,p,spec,reason)==REC_CLOSED && !s.active,"(a) broker close of the protective whole fill is recorded"+tag);
      // A WHOLE state that is not protective and not one step still blocks.
      WholeFill(side,s,p,.02);s.pending=ACT_NONE;s.active=true;s.position_id=10;s.entry_order=7;s.entry=100;s.initial_volume=.02;s.fill_ms=100000;s.broker_sl=s.initial_sl;
      s.status="CLOSING";s.pending_reason="TARGET_2R_WHOLE";
      Check(W3Reconcile(s,p,spec,reason)==REC_BLOCK && reason=="WHOLE_STATE_INVALID","(a) non-protective CLOSING whole state of 0.02 still blocks"+tag);
     }
   W3DemoManager m;string folder=InpFolder+"\\whole_protective";
   Check(m.store.Open(folder,"unit",m.state) && m.journal.Open(folder),"(a) protective manager fixture files");
   m.spec=Spec();m.state.whole=true;m.state.side=1;m.state.signal_id="BUY|whole_protective";m.state.token="W3D1wholeprot";
   m.state.initial_sl=90;m.state.broker_sl=90;m.state.desired_sl=90;m.state.requested_entry=100;m.state.status="ENTRY_READY";
   m.state.pending=ACT_ENTRY;m.state.pending_volume=.02;m.state.action_order=7;
   ZeroMemory(m.position);m.position.exists=true;m.position.history_ok=true;m.position.partial_request_known=true;m.position.xau_positions=1;m.position.owned_positions=1;
   m.position.ticket=11;m.position.identifier=10;m.position.entry_order=7;m.position.entry_deal=8;m.position.side=1;m.position.entry=100;
   m.position.entry_volume=.02;m.position.volume=.02;m.position.sl=90;m.position.fill_ms=100000;m.position.last_entry_ms=100000;m.position.comment="W3D1wholeprot-E";
   W3Quote q=PriceAt(1,100.5,100500);m.ReconcileSnapshot(q);
   Check(m.state.active && m.state.blocked && m.state.status=="CRITICAL_PROTECTION" && m.state.execution_issue=="INVALID_FILLED_WHOLE" && m.journal.Has("BUY|whole_protective|REAL_ENTRY"),"(a) manager protects the invalid whole fill");
   W3DemoAction a;W3DemoPlanAction(m.state,m.position,q,m.spec,false,a);
   W3DemoBeginAction(m.state,a,W3DemoTargetAttempt(m.state,a),m.position.volume,W3DemoNow());
   Check(a.reason=="CRITICAL_UNPROTECTED" && m.store.Save(m.state),"(a) protective close intent saved");
   m.ReconcileSnapshot(q);
   Check(m.healthy && m.state.active && m.state.blocked_reason=="INVALID_FILLED_WHOLE","(a) in-flight protective close does not self-block as WHOLE_STATE_INVALID");
   m.state.action_order=9;
   m.position.exists=false;m.position.volume=0;m.position.xau_positions=0;m.position.owned_positions=0;m.position.exit_volume=.02;m.position.managed_exit_volume=.02;
   m.position.last_exit_ms=100600;m.position.last_exit_reason=DEAL_REASON_EXPERT;m.position.last_exit_order=9;m.position.last_exit_managed=true;m.position.last_deal=12;
   m.position.last_exit_price=100.5;m.position.last_exit_volume=.02;m.position.exit_price_weighted=100.5*.02;m.position.net_money=1;
   m.ReconcileSnapshot(q);
   Check(m.healthy && !m.state.active && m.state.status=="CRITICAL_UNPROTECTED" && m.journal.Has("B|BUY|whole_protective"),"(a) broker close of the protective fill is recorded, state not stuck");
   Check(m.state.blocked,"(a) bot stays blocked for owner review after a protective close (same as H50)");
   m.Close();string row[];
   Check(BasketRow(folder,"BUY|whole_protective",row) && row[22]=="CRITICAL_UNPROTECTED" && row[23]=="INVALID_FILLED_WHOLE" && row[24]=="WHOLE","(a) basket row keeps the protective label");
  }
// Finding (b): only +2R closes that reached OrderSend use one of the 3 attempts.
void TargetRefusalTests()
  {
   Check(W3DemoLogRefusal("",0,"MARKET_CLOSED",1000),"(b) first refusal is journaled");
   Check(!W3DemoLogRefusal("MARKET_CLOSED",1000,"MARKET_CLOSED",1000+W3_DEMO_REFUSAL_LOG_MS-1),"(b) same refusal inside the quiet interval is not journaled");
   Check(W3DemoLogRefusal("MARKET_CLOSED",1000,"MARKET_CLOSED",1000+W3_DEMO_REFUSAL_LOG_MS),"(b) a lasting refusal is journaled again after the interval");
   Check(W3DemoLogRefusal("MARKET_CLOSED",1000,"NO_CONNECTION",1001),"(b) a new refusal reason is journaled at once");
   W3DemoSpec spec=Spec();
   for(int side=-1;side<=1;side+=2)
     {
      string tag=side>0?" BUY":" SELL",reason;W3DemoState s;W3DemoPosition p;W3DemoAction a;
      WholeFill(side,s,p,.01);W3Reconcile(s,p,spec,reason);s.hit2_ms=200000;
      bool planned=true;
      for(int k=0;k<3;k++){s.target_attempts=k;W3DemoPlanAction(s,p,PriceAt(side,100+side*21,200000+k),spec,false,a);planned=planned && a.kind==ACT_EXIT && a.reason=="TARGET_2R_WHOLE";}
      Check(planned,"(b) target is planned while fewer than 3 requests reached OrderSend"+tag);
      s.target_attempts=0;W3DemoPlanAction(s,p,PriceAt(side,100+side*21,s.deadline_ms),spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="TIMEOUT","(b) at the 24h deadline the timeout owns a still-open +2R close"+tag);
      s.hit2_ms=s.deadline_ms;W3DemoPlanAction(s,p,PriceAt(side,100+side*21,s.deadline_ms),spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="TARGET_2R_WHOLE","(b) +2R first reached on the deadline quote still closes as the target"+tag);
      s.hit2_ms=200000;W3DemoPlanAction(s,p,PriceAt(side,100-side*11,300000),spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="STOP","(b) the initial stop keeps priority over a refused target"+tag);
     }
   // Manager with refusals injected before any terminal call (test build; no OrderSend is possible).
   W3DemoManager m;WholeFixture(m,"whole_refusal",1);m.state.hit1_ms=150000;m.state.hit2_ms=190000;m.mode=EXEC_DEMO_AUTO;
   w3_test_target_refusals=1000000;w3_test_refusal_reason="MARKET_CLOSED";
   long sequence=m.state.action_sequence;W3Quote q=PriceAt(1,121,190000);int refused=0;
   for(int i=0;i<200;i++)
     {
      W3DemoAction a;W3DemoPlanAction(m.state,m.position,q,m.spec,false,a);
      if(a.kind==ACT_EXIT && a.reason=="TARGET_2R_WHOLE" && W3DemoTargetAttempt(m.state,a) && !m.Dispatch(a,q,true)) refused++;
     }
   Check(refused==200,"(b) 200 refused +2R closes keep being retried");
   Check(m.state.target_attempts==0 && m.state.exit_attempts==0 && m.state.status=="OPEN" && m.state.pending==ACT_NONE && m.state.action_sequence==sequence && !m.state.blocked && m.healthy,"(b) refusals use no attempt, save no intent and never block");
   long now=W3DemoNow();
   Check(m.state.next_retry_ms>now-5000 && m.state.next_retry_ms<=now+1000,"(b) next try is one second after the refusal");
   Check(m.Refusal()=="MARKET_CLOSED" && m.RefusalKind()==ACT_EXIT,"(b) refusal reason is visible on the panel");
   w3_test_refusal_reason="TRADE_DISABLED";W3DemoAction b;W3DemoPlanAction(m.state,m.position,q,m.spec,false,b);
   Check(b.reason=="TARGET_2R_WHOLE" && !m.Dispatch(b,q,true) && m.Refusal()=="TRADE_DISABLED" && m.state.target_attempts==0,"(b) a new refusal reason is still not counted");
   w3_test_target_refusals=0;w3_test_refusal_reason="MARKET_CLOSED";
   string signal=m.state.signal_id,folder=InpFolder+"\\whole_refusal";m.Close();
   int logged=JournalCount(folder,signal,"TARGET_CLOSE_REFUSED"),intents=JournalCount(folder,signal,"INTENT"),rejects=JournalCount(folder,signal,"ORDER_REJECT");
   PrintFormat("[WAVE3_DEMO_TEST] refusal rows=%d intents=%d rejects=%d",logged,intents,rejects);
   Check(logged==2 && JournalCount(folder,signal,"TARGET_CLOSE_REFUSED","MARKET_CLOSED")==1 && JournalCount(folder,signal,"TARGET_CLOSE_REFUSED","TRADE_DISABLED")==1,"(b) 201 refusals write only 2 journal rows (first and new reason)");
   Check(intents==0 && rejects==0,"(b) refusals write no INTENT and no ORDER_REJECT rows");
  }
// Finding 65e-1: before the 24h deadline a 50% close or a runner-stop raise refused before
// OrderSend uses no attempt (same rule as the +2R WHOLE close); from the deadline a refused
// 50% close counts every try again (H50 rule), so the timeout takes over after 3 tries.
void H50RefusalTests()
  {
   W3DemoSpec spec=Spec();
   W3DemoState s;ActiveState(s);s.initial_volume=.1;s.runner_volume=.05;s.hit1_ms=150000;s.hit2_ms=190000;
   W3DemoPosition p;ZeroMemory(p);p.sl=90;p.volume=.1;W3DemoAction a;
   W3DemoPlanAction(s,p,PriceAt(1,121,190000),spec,false,a);
   Check(a.kind==ACT_PARTIAL && W3DemoFreeRetry(s,a),"(65e) 50% close before the deadline is a free retry");
   W3DemoPlanAction(s,p,PriceAt(1,121,s.deadline_ms),spec,false,a);
   Check(a.kind==ACT_PARTIAL && !W3DemoFreeRetry(s,a),"(65e) 50% close from the deadline counts every try (H50 rule)");
   for(int k=0;k<3;k++){W3DemoBeginAction(s,a,false,.1,s.deadline_ms);W3DemoAfterReject(s,a,false,s.deadline_ms);}
   W3DemoPlanAction(s,p,PriceAt(1,121,s.deadline_ms+3000),spec,false,a);
   Check(s.partial_attempts==3 && a.kind==ACT_EXIT && a.reason=="TIMEOUT","(65e) after 3 refused 50% closes at the deadline the timeout closes");
   W3DemoState r;ActiveState(r);r.initial_volume=.1;r.runner_volume=.05;r.hit2_ms=160000;r.partial_done=true;r.status="RUNNER";r.desired_sl=105;r.last_pivot_id="L|unit";
   p.volume=.05;W3DemoPlanAction(r,p,PriceAt(1,110,200000),spec,false,a);
   Check(a.kind==ACT_STOP && W3DemoFreeRetry(r,a),"(65e) runner-stop raise is a free retry");
   W3DemoAction e;W3NoAction(e);e.kind=ACT_ENTRY;e.trigger_ms=1000;Check(!W3DemoFreeRetry(r,e),"(65e) an entry is never a free retry");
   e.kind=ACT_EXIT;e.reason="TIMEOUT";Check(!W3DemoFreeRetry(r,e),"(65e) an ordinary close is never a free retry");
   W3DemoBeginAction(r,a,false,.05,200000);Check(r.stop_attempts==1 && r.pending==ACT_STOP,"(65e) a stop intent saved before OrderSend counts one try");
   W3DemoRefundAttempt(r,a);Check(r.stop_attempts==0,"(65e) a refusal inside Send gives the stop try back");
   W3DemoAction h;W3NoAction(h);h.kind=ACT_PARTIAL;h.volume=.05;h.price=121;W3DemoState q=s;q.partial_attempts=1;
   W3DemoRefundAttempt(q,h);Check(q.partial_attempts==0,"(65e) a refusal inside Send gives the 50% try back");
   W3DemoRefundAttempt(q,h);Check(q.partial_attempts==0,"(65e) a refund never goes below zero");
   Check(W3DemoRefusalEvent(ACT_PARTIAL)=="PARTIAL_CLOSE_REFUSED" && W3DemoRefusalEvent(ACT_STOP)=="STOP_MODIFY_REFUSED" && W3DemoRefusalEvent(ACT_EXIT)=="TARGET_CLOSE_REFUSED","(65e) each refused request has its own journal event");
   // Manager: 50% close refused 200 times before OrderSend (test build; no OrderSend is possible).
   W3DemoManager m;SnapshotFixture(m,"h50_partial_refusal");m.state.hit1_ms=150000;m.state.hit2_ms=190000;m.mode=EXEC_DEMO_AUTO;
   w3_test_partial_refusals=1000000;w3_test_refusal_reason="MARKET_CLOSED";
   long sequence=m.state.action_sequence;W3Quote quote=PriceAt(1,121,190000);int refused=0;
   for(int i=0;i<200;i++)
     {W3DemoAction b;W3DemoPlanAction(m.state,m.position,quote,m.spec,false,b);if(b.kind==ACT_PARTIAL && W3DemoFreeRetry(m.state,b) && !m.Dispatch(b,quote,true)) refused++;}
   Check(refused==200,"(65e) 200 refused 50% closes keep being retried");
   Check(m.state.partial_attempts==0 && m.state.pending==ACT_NONE && m.state.action_sequence==sequence && !m.state.blocked && m.healthy && W3DemoManagementIssue(m.state,m.spec)=="","(65e) refused 50% closes use no try, save no intent, raise no PARTIAL_RETRY_LIMIT");
   long now=W3DemoNow();
   Check(m.state.next_retry_ms>now-5000 && m.state.next_retry_ms<=now+1000,"(65e) next 50% try one second after the refusal");
   Check(m.Refusal()=="MARKET_CLOSED" && m.RefusalKind()==ACT_PARTIAL,"(65e) panel shows the waiting 50% close and its reason");
   w3_test_refusal_reason="ORDER_CHECK_REJECT";W3DemoAction c;W3DemoPlanAction(m.state,m.position,quote,m.spec,false,c);
   Check(c.kind==ACT_PARTIAL && !m.Dispatch(c,quote,true) && m.Refusal()=="ORDER_CHECK_REJECT" && m.state.partial_attempts==0,"(65e) a new 50% refusal reason is still not counted");
   w3_test_partial_refusals=0;w3_test_refusal_reason="MARKET_CLOSED";
   string signal=m.state.signal_id,folder=InpFolder+"\\h50_partial_refusal";m.Close();
   Check(JournalCount(folder,signal,"PARTIAL_CLOSE_REFUSED")==2 && JournalCount(folder,signal,"PARTIAL_CLOSE_REFUSED","MARKET_CLOSED")==1 &&
         JournalCount(folder,signal,"PARTIAL_CLOSE_REFUSED","ORDER_CHECK_REJECT")==1,"(65e) 201 refused 50% closes write only 2 journal rows");
   Check(JournalCount(folder,signal,"INTENT")==0 && JournalCount(folder,signal,"ORDER_REJECT")==0 && JournalCount(folder,signal,"PARTIAL_CLOSE_FAIL")==0,"(65e) refused 50% closes write no INTENT, ORDER_REJECT or PARTIAL_CLOSE_FAIL");
   // Manager: runner-stop raise refused 200 times before OrderSend.
   W3DemoManager t;SnapshotFixture(t,"h50_stop_refusal");t.mode=EXEC_DEMO_AUTO;
   t.state.hit1_ms=150000;t.state.hit2_ms=160000;t.state.partial_done=true;t.state.status="RUNNER";t.state.runner_ms=160000;t.state.partial_attempts=1;
   t.position.volume=.05;t.position.exit_volume=.05;t.position.partial_volume=.05;t.state.desired_sl=105;t.state.last_pivot_id="L|unit";
   w3_test_stop_refusals=1000000;sequence=t.state.action_sequence;quote=PriceAt(1,110,200000);refused=0;
   for(int i=0;i<200;i++)
     {W3DemoAction b;W3DemoPlanAction(t.state,t.position,quote,t.spec,false,b);if(b.kind==ACT_STOP && W3DemoFreeRetry(t.state,b) && !t.Dispatch(b,quote,true)) refused++;}
   Check(refused==200,"(65e) 200 refused stop raises keep being retried");
   Check(t.state.stop_attempts==0 && t.state.pending==ACT_NONE && t.state.action_sequence==sequence && !t.state.blocked && t.healthy && W3DemoManagementIssue(t.state,t.spec)=="","(65e) refused stop raises use no try, save no intent, raise no STOP_RETRY_LIMIT");
   Check(t.Refusal()=="MARKET_CLOSED" && t.RefusalKind()==ACT_STOP && Near(t.state.desired_sl,105) && Near(t.state.broker_sl,90),"(65e) panel shows the waiting stop raise; the wanted stop is kept");
   w3_test_stop_refusals=0;
   signal=t.state.signal_id;folder=InpFolder+"\\h50_stop_refusal";t.Close();
   Check(JournalCount(folder,signal,"STOP_MODIFY_REFUSED")==1 && JournalCount(folder,signal,"INTENT")==0 && JournalCount(folder,signal,"ORDER_REJECT")==0 && JournalCount(folder,signal,"STOP_MODIFY_FAIL")==0,"(65e) 200 refused stop raises write one journal row and no INTENT/ORDER_REJECT/STOP_MODIFY_FAIL");
  }
// Finding 65e-3: a reader holding a live JSON file open makes FileMove fail; the store and
// the health writer retry the replace before they turn unhealthy.
bool WriteText(const string path,const string text)
  {int f=FileOpen(path,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);if(f==INVALID_HANDLE) return false;FileWriteString(f,text);FileClose(f);return true;}
void ReplaceFileTests()
  {
   string folder=InpFolder+"\\replace",target=folder+"\\live.json",tmp=target+".tmp";int tries=0;
   FolderCreate(folder,FILE_COMMON);
   Check(WriteText(target,"v0") && WriteText(tmp,"v1") && W3DemoReplaceFile(tmp,target,tries) && tries==1 && W3DemoRead(target)=="v1" && !FileIsExist(tmp,FILE_COMMON),"(65e) free target is replaced on the first try");
   uint start=GetTickCount();
   Check(!W3DemoReplaceFile(tmp,target,tries) && tries==W3_DEMO_MOVE_TRIES && W3DemoRead(target)=="v1","(65e) a missing tmp fails after the bounded tries, target unchanged");
   uint waited=GetTickCount()-start;
   Check(waited>=(uint)((W3_DEMO_MOVE_TRIES-1)*W3_DEMO_MOVE_WAIT_MS)-50 && waited<=(uint)((W3_DEMO_MOVE_TRIES-1)*W3_DEMO_MOVE_WAIT_MS)+2000,"(65e) the retry wait is bounded ("+(string)waited+" ms)");
   int held=FileOpen(target,FILE_READ|FILE_BIN|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE);
   bool moved=WriteText(tmp,"v2") && W3DemoReplaceFile(tmp,target,tries);
   PrintFormat("[WAVE3_DEMO_TEST] replace while this script holds the target: moved=%d tries=%d",(int)moved,tries);
   if(held!=INVALID_HANDLE) FileClose(held);
   Check(held!=INVALID_HANDLE && !moved && tries==W3_DEMO_MOVE_TRIES && W3DemoRead(target)=="v1" && FileIsExist(tmp,FILE_COMMON),"(65e) an open reader blocks the replace; target and tmp stay intact");
   Check(W3DemoReplaceFile(tmp,target,tries) && tries==1 && W3DemoRead(target)=="v2","(65e) after the reader closes the replace succeeds");
   W3DemoState s;W3DemoStore store;string sf=InpFolder+"\\replace_store";
   Check(store.Open(sf,"unit",s),"(65e) store for the replace test");s.signal_id="BUY|replace";
   held=FileOpen(sf+"\\execution_state.json",FILE_READ|FILE_BIN|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE);
   bool saved=store.Save(s);if(held!=INVALID_HANDLE) FileClose(held);
   Check(held!=INVALID_HANDLE && !saved && !store.healthy,"(65e) a state save still fails when the reader never lets go (store turns unhealthy, as before)");
   Check(store.Save(s) && store.healthy,"(65e) the next state save after the reader closes succeeds");
   int calls=w3_test_replace_calls;bool saved_again=store.Save(s);store.Close();
   Check(saved_again && w3_test_replace_calls==calls+1,"(65e) the state save replaces its file through the retrying helper");
   calls=w3_test_replace_calls;
   Check(W3DemoWriteJson(folder+"\\health_probe.json","{\"complete\":true}") && w3_test_replace_calls==calls+1 && StringFind(W3DemoRead(folder+"\\health_probe.json"),"complete")>0,"(65e) the health/metadata writer replaces its file through the retrying helper");
   Check(W3_DEMO_MOVE_TRIES>=3 && W3_DEMO_MOVE_WAIT_MS>=50 && (W3_DEMO_MOVE_TRIES-1)*W3_DEMO_MOVE_WAIT_MS<=1000,"(65e) the replace retries at least 3 times, 50 ms or more apart, at most 1 s in all");
  }
// Finding (c): a crash between OrderSend and saving the ticket keeps the managed close label.
void CrashLabelTests()
  {
   for(int side=-1;side<=1;side+=2)
     {
      string tag=side>0?"BUY":"SELL";
      for(int variant=0;variant<2;variant++)
        {
         string name=(variant==0?"whole_crash_":"whole_crash_foreign_")+tag,folder=InpFolder+"\\"+name;
         W3DemoManager m;WholeFixture(m,name,side);m.state.hit1_ms=150000;m.state.hit2_ms=190000;
         W3DemoAction a;W3DemoPlanAction(m.state,m.position,PriceAt(side,100+side*21,190000),m.spec,false,a);
         W3DemoBeginAction(m.state,a,W3DemoTargetAttempt(m.state,a),m.position.volume,W3DemoNow());
         Check(a.reason=="TARGET_2R_WHOLE" && m.store.Save(m.state) && m.state.action_order==0,"(c) crash fixture: close intent saved, ticket not saved "+tag);
         W3DemoPosition broker=m.position;string signal=m.state.signal_id;m.Close(); // the process stops here
         W3DemoManager r;r.spec=Spec();
         Check(r.store.Open(folder,"unit",r.state) && r.journal.Open(folder) && r.state.pending==ACT_EXIT && r.state.status=="CLOSING" && r.state.action_order==0,"(c) restart reads the persisted close intent "+tag);
         r.position=broker;CloseWhole(r,100+side*20,DEAL_REASON_EXPERT,9);
         if(variant==1) r.position.last_exit_managed=false; // a close without our token-X comment
         r.ReconcileSnapshot(PriceAt(side,100+side*20,200000));
         string expect=variant==0?"TARGET_2R_WHOLE":"BROKER_EXIT";
         Check(r.healthy && !r.state.active && r.state.status==expect,variant==0?"(c) token-X close after a crash is labeled TARGET_2R_WHOLE "+tag:"(c) a close without our token stays BROKER_EXIT, never guessed "+tag);
         r.Close();string row[];
         Check(BasketRow(folder,signal,row) && row[22]==expect && row[24]=="WHOLE","(c) basket row label after the crash "+tag);
        }
     }
   W3DemoManager h;SnapshotFixture(h,"h50_crash_timeout");string folder=InpFolder+"\\h50_crash_timeout";
   W3Quote late;late.t=h.state.deadline_ms;late.bid=105;late.ask=105.01;
   W3DemoAction a;W3DemoPlanAction(h.state,h.position,late,h.spec,false,a);
   W3DemoBeginAction(h.state,a,W3DemoTargetAttempt(h.state,a),h.position.volume,W3DemoNow());
   Check(a.reason=="TIMEOUT" && h.store.Save(h.state),"(c) H50 timeout crash fixture saved");
   W3DemoPosition broker=h.position;h.Close();
   W3DemoManager r;r.spec=Spec();
   Check(r.store.Open(folder,"unit",r.state) && r.journal.Open(folder),"(c) H50 restart after crash");
   r.position=broker;ClosedSnapshot(r);r.position.last_exit_reason=DEAL_REASON_EXPERT;r.position.last_exit_managed=true;r.position.managed_exit_volume=.1;
   r.position.last_exit_price=105;r.position.exit_price_weighted=105*.1;r.position.net_money=50;
   r.ReconcileSnapshot(late);
   Check(r.healthy && !r.state.active && r.state.status=="TIMEOUT","(c) H50 token-X close after a crash keeps its TIMEOUT label");r.Close();
  }
bool BasketRow(const string folder,const string signal,string &fields[])
  {
   int f=FileOpen(folder+"\\actual_baskets.csv",FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE,0,CP_UTF8);
   if(f==INVALID_HANDLE) return false;bool found=false;
   while(!FileIsEnding(f) && !found){string row=FileReadString(f),cells[];if(StringSplit(row,';',cells)>3 && cells[2]==signal){ArrayCopy(fields,cells);found=true;}}
   FileClose(f);return found;
  }
void WholeManagerTests()
  {
   for(int side=-1;side<=1;side+=2)
     {
      string tag=side>0?"BUY":"SELL",name="whole_target_"+tag;
      W3DemoManager m;WholeFixture(m,name,side);
      m.store.Close(); // release execution.lock so a second instance can reopen the saved state
      W3DemoManager restart;restart.spec=Spec();
      Check(restart.store.Open(InpFolder+"\\"+name,"unit",restart.state) && restart.state.whole && restart.state.active,"restart reopens whole state "+tag);
      string reason;Check(W3Reconcile(restart.state,m.position,restart.spec,reason)==REC_OK,"restarted whole position reconciles with broker "+tag);
      W3DemoAction a;W3DemoPlanAction(restart.state,m.position,PriceAt(side,100+side*15,150000),restart.spec,false,a);
      Check(a.kind==ACT_NONE,"restarted whole plans nothing before +2R "+tag);
      restart.state.hit2_ms=190000;W3DemoPlanAction(restart.state,m.position,PriceAt(side,100+side*21,190000),restart.spec,false,a);
      Check(a.kind==ACT_EXIT && a.reason=="TARGET_2R_WHOLE","restarted whole plans the +2R full close "+tag);restart.store.Close();
      m.state.hit1_ms=150000;m.state.hit2_ms=190000;m.state.pending=ACT_EXIT;m.state.pending_reason="TARGET_2R_WHOLE";m.state.status="CLOSING";
      m.state.action_order=9;m.state.target_attempts=1;m.state.before_volume=.01;m.state.pending_price=100+side*20;
      CloseWhole(m,100+side*20,DEAL_REASON_EXPERT,9);
      W3Quote q=PriceAt(side,100+side*20,200000);m.ReconcileSnapshot(q);
      Check(m.healthy && !m.state.active && m.state.status=="TARGET_2R_WHOLE","requested whole close reconciles as TARGET_2R_WHOLE "+tag);
      Check(m.journal.Has(m.state.signal_id+"|REAL_EXIT") && !m.journal.Has(m.state.signal_id+"|REAL_PARTIAL") && m.journal.Has("B|"+m.state.signal_id),"whole close journals exit and basket, no partial "+tag);
      string signal=m.state.signal_id;m.Close();
      string row[];bool found=BasketRow(InpFolder+"\\"+name,signal,row);
      Check(found && ArraySize(row)==26 && row[24]=="WHOLE" && row[22]=="TARGET_2R_WHOLE" && Near(StringToDouble(row[19]),2) && row[25]=="END","basket row records management WHOLE and +2R "+tag);
      name="whole_stop_"+tag;W3DemoManager stop;WholeFixture(stop,name,side);
      CloseWhole(stop,100-side*10,DEAL_REASON_SL,0);stop.ReconcileSnapshot(PriceAt(side,100-side*10,200000));
      Check(!stop.state.active && stop.state.status=="STOP","whole closed by the broker SL is STOP "+tag);
      signal=stop.state.signal_id;stop.Close();
      found=BasketRow(InpFolder+"\\"+name,signal,row);
      Check(found && row[24]=="WHOLE" && row[22]=="STOP" && Near(StringToDouble(row[19]),-1),"whole stop basket is -1R with management WHOLE "+tag);
     }
   W3DemoJournal j;string folder=InpFolder+"\\basket26";
   Check(j.Open(folder),"26-field basket journal opens");j.Close();
   int f=FileOpen(folder+"\\actual_baskets.csv",FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
   string header=f!=INVALID_HANDLE?FileReadString(f):"";if(f!=INVALID_HANDLE) FileClose(f);
   Check(StringFind(header,";status;execution_issue;management;END")>0,"basket header has the management column");
   f=FileOpen(folder+"\\actual_baskets.csv",FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f!=INVALID_HANDLE){FileSeek(f,0,SEEK_END);FileWriteString(f,"v;k;BUY|old;BUY;1;2;3;4;5;6;7;8;9;10;11;12;13;14;15;16;17;18;STOP;;END\r\n");FileClose(f);}
   Check(!j.Open(folder) && !j.healthy,"old 25-field basket row is refused");j.Close();
  }
void ReconcileTests()
  {
   W3DemoState s;W3DemoReset(s);s.account_key="test";s.signal_id="BUY|fixture";s.token="W3D1fixture";s.side=1;s.initial_sl=90;s.pending=ACT_ENTRY;s.pending_volume=.1;s.action_order=7;
   W3DemoPosition p;ZeroMemory(p);p.history_ok=true;p.exists=true;p.xau_positions=1;p.owned_positions=1;
   p.ticket=11;p.identifier=10;p.entry_order=7;p.last_deal=8;p.side=1;p.entry=100;p.sl=90;p.volume=.1;p.entry_volume=.1;p.fill_ms=100000;p.last_entry_ms=100020;p.comment=s.token+"-E";
   W3DemoSpec spec=Spec();string reason;
   Check(W3Reconcile(s,p,spec,reason)==REC_FILL,"actual fill adopts broker entry");
   Check(s.deadline_ms==86500000 && s.fill_complete_ms==100020 && Near(s.risk_price,10),"actual deadline and risk");
   Check(Near(s.runner_volume,.05) && !s.whole,"initial exact runner volume");
   long deadline=s.deadline_ms;s.hit1_ms=200000;
   Check(W3Reconcile(s,p,spec,reason)==REC_OK && s.deadline_ms==deadline && s.hit1_ms==200000,"restart preserves +1R and deadline");
   s.hit2_ms=300000;s.pending=ACT_PARTIAL;s.before_volume=.1;s.pending_volume=.05;
   p.volume=.05;p.exit_volume=.05;p.partial_volume=.05;p.last_exit_ms=300100;
   Check(W3Reconcile(s,p,spec,reason)==REC_PARTIAL && s.partial_done && s.pending==ACT_NONE,"broker partial reconciles");
   Check(W3Reconcile(s,p,spec,reason)==REC_OK && s.deadline_ms==deadline,"no second partial on repeated reconciliation");
   s.desired_sl=105;s.pending_sl=105;s.pending=ACT_STOP;p.sl=105;
   Check(W3Reconcile(s,p,spec,reason)==REC_OK && Near(s.broker_sl,105) && s.pending==ACT_NONE,"modify acknowledgement recovered");
   p.sl=0;Check(W3Reconcile(s,p,spec,reason)==REC_PROTECTION,"missing broker stop is critical");p.sl=105;
   p.volume=.04;Check(W3Reconcile(s,p,spec,reason)==REC_BLOCK,"unexpected volume blocked");p.volume=.05;
   p.foreign_deal=true;Check(W3Reconcile(s,p,spec,reason)==REC_BLOCK,"foreign deal blocked");p.foreign_deal=false;
   p.exists=false;p.volume=0;p.exit_volume=.1;p.last_exit_ms=400000;
   p.last_exit_reason=DEAL_REASON_CLIENT;
   Check(W3Reconcile(s,p,spec,reason)==REC_BLOCK && reason=="UNEXPECTED_BROKER_CLOSE","unrequested full close blocks, no guessed outcome");
   p.last_exit_reason=DEAL_REASON_SL;
   Check(W3Reconcile(s,p,spec,reason)==REC_CLOSED && !s.active && s.release_ms==400000,"closed position needs exit deals");
   W3DemoReset(s);p.exists=true;p.volume=.1;
   Check(W3Reconcile(s,p,spec,reason)==REC_BLOCK,"broker position without state blocked");
   W3DemoReset(s);ZeroMemory(p);p.history_ok=true;s.pending=ACT_ENTRY;
   Check(W3Reconcile(s,p,spec,reason)==REC_WAIT,"ambiguous entry intent never auto retried");
   Check(s.pending==ACT_ENTRY && !s.active,"uncertain entry keeps the intent");
   p.xau_orders=1;Check(W3Reconcile(s,p,spec,reason)==REC_WAIT,"in-flight order waits");p.xau_orders=0;
   s.pending=ACT_NONE;p.history_ok=false;Check(W3Reconcile(s,p,spec,reason)==REC_BLOCK,"missing history blocks new entry");p.history_ok=true;
   p.xau_positions=1;Check(W3Reconcile(s,p,spec,reason)==REC_BLOCK,"external XAU basket blocks entry");
   W3DemoReset(s);ZeroMemory(p);s.active=true;s.side=1;s.position_id=10;s.entry_order=7;s.entry=100;s.initial_volume=.1;s.fill_ms=100000;s.broker_sl=90;s.runner_volume=.05;s.hit2_ms=300000;
   p.exists=true;p.history_ok=true;p.identifier=10;p.entry_order=7;p.side=1;p.entry=100;p.entry_volume=.1;p.fill_ms=100000;p.sl=90;p.volume=.06;p.exit_volume=.04;p.partial_volume=.04;
   s.pending=ACT_PARTIAL;s.before_volume=.1;s.status="OPEN";
   Check(W3Reconcile(s,p,spec,reason)==REC_OK && s.pending==ACT_NONE && !s.partial_done,"smaller H50 fill retries residual only");
   Check(W3Reconcile(s,p,spec,reason)==REC_OK && Near(p.volume-s.runner_volume,.01),"confirmed partial remainder is 0.01");
   s.status="CLOSING";s.pending=ACT_EXIT;s.before_volume=.06;s.pending_reason="TIMEOUT";
   p.volume=.02;p.exit_volume=.08;p.managed_exit_volume=.04;
   Check(W3Reconcile(s,p,spec,reason)==REC_OK && s.pending==ACT_NONE,"smaller final fill clears confirmed intent");
   Check(W3Reconcile(s,p,spec,reason)==REC_OK && s.status=="CLOSING","final remainder stays in closing state");
   p.managed_exit_volume=0;
   Check(W3Reconcile(s,p,spec,reason)==REC_BLOCK,"unrecognized final deal never guessed");
   Check(!W3KnownRejection(TRADE_RETCODE_TIMEOUT),"timeout response is uncertain, not a confirmed rejection");
   Check(W3KnownRejection(TRADE_RETCODE_INVALID_STOPS),"explicit invalid stop is a known rejection");
  }
void HalfLotTests()
  {
   W3DemoSpec spec=Spec();string reason;double a,b;bool whole;long raw_units;
   double raw[]={.009,.01,.019,.02,.03,.039,.04,.05,.06,.07,.09,.1};
   double expected[]={0,.01,.01,.02,.02,.02,.04,.04,.06,.06,.08,.1};
   for(int i=0;i<ArraySize(raw);i++)
     {
      double balance=raw[i]*1000; // 10% of balance = raw lots x loss 100
      double lot=W3RiskLots(balance,10,101,100,spec,100,reason,whole,raw_units);
      Check(Near(lot,expected[i]),"risk lot rounds down "+DoubleToString(raw[i],3));
      Check(lot<=raw[i]+1e-10 && lot*100<=balance*.1+1e-8,"rounded lot never exceeds risk budget "+DoubleToString(raw[i],3));
      if(lot>0 && !whole) Check(W3H50Volumes(lot,spec,a,b) && Near(a,b) && Near(a+b,lot),"each half broker-valid "+DoubleToString(raw[i],3));
      if(lot>0 && whole) Check(Near(lot,spec.volume_step) && raw_units==1,"one-step lot is WHOLE "+DoubleToString(raw[i],3));
     }
   Check(!W3H50Volumes(.03,spec,a,b) && !W3H50Volumes(.05,spec,a,b),"odd ACTUAL fill is rejected, never silently rounded away");
   spec.volume_limit=.05;
   Check(Near(Lots(2500,10,101,100,spec,100,reason),.04),"odd broker limit rounds down");
   spec=Spec();spec.min_volume=.02;
   Check(Lots(20,10,101,100,spec,100,reason)==0 && reason=="H50_VOLUME_UNAVAILABLE","each half must meet broker minimum");
   Check(Near(Lots(40,10,101,100,spec,100,reason),.04),"two broker-minimum halves accepted");
   spec=Spec();
   for(int side=-1;side<=1;side+=2)
     {
      W3DemoState s;W3DemoReset(s);s.signal_id="half-small";s.account_key="unit";s.token="half-small";s.side=side;s.initial_sl=100-side*10;
      s.pending=ACT_ENTRY;s.pending_volume=.02;s.action_order=7;
      W3DemoPosition p;ZeroMemory(p);p.exists=true;p.history_ok=true;p.identifier=10;p.entry_order=7;p.side=side;p.entry=100;p.entry_volume=.02;p.volume=.02;p.sl=s.initial_sl;p.fill_ms=100000;p.last_entry_ms=100000;p.comment=s.token;
      Check(W3Reconcile(s,p,spec,reason)==REC_FILL && Near(s.runner_volume,.01) && !s.whole,"0.02 fill reserves exact 0.01 runner");
      s.hit2_ms=200000;W3Quote q;q.t=200000;q.bid=side>0?120:79.99;q.ask=q.bid+.01;W3DemoAction action;
      W3DemoPlanAction(s,p,q,spec,false,action);
      Check(action.kind==ACT_PARTIAL && action.reason=="H50" && Near(action.volume,.01),"minimum order closes only one half");
      s.pending=ACT_PARTIAL;s.before_volume=.02;s.pending_volume=.01;p.volume=.01;p.exit_volume=.01;p.partial_volume=.01;p.last_exit_ms=200100;
      Check(W3Reconcile(s,p,spec,reason)==REC_PARTIAL && s.partial_done,"minimum partial is recognized for BUY and SELL");
      Check(W3Reconcile(s,p,spec,reason)==REC_OK,"repeat reconciliation cannot duplicate minimum partial");
      W3DemoStore disk;string folder=InpFolder+"\\half_"+(string)side;W3DemoState blank,again;
      Check(disk.Open(folder,"unit",blank) && disk.Save(s),"save minimum runner to disk");disk.Close();
      Check(disk.Open(folder,"unit",again) && Near(again.runner_volume,.01) && again.partial_done && !again.whole && W3Reconcile(again,p,spec,reason)==REC_OK,"restart keeps 0.01 runner and does not rechop");disk.Close();
     }
   W3Journal log;Check(log.Init(InpFolder+"\\payout"),"payout journal ready");W3Quote q;q.t=200000;q.bid=120;q.ask=120.01;
   W3Manager legacy,half;legacy.p.signal_id="legacy";half.p.signal_id="half";legacy.p.entry=100;half.p.entry=100;legacy.p.risk=10;half.p.risk=10;legacy.p.side=1;half.p.side=1;
   half.half_exit=true;legacy.Partial(q.t,q,log);half.Partial(q.t,q,log);
   Check(Near(legacy.p.realized,1.4) && Near(legacy.p.remaining,.3),"default frozen observer remains H70");
   Check(Near(half.p.realized,1) && Near(half.p.remaining,.5),"H50 simulation realizes 1R and keeps half");log.Close();
  }
void ManagementTests()
  {
   W3DemoState s;W3DemoReset(s);s.active=true;s.side=1;s.entry=100;s.initial_sl=90;s.broker_sl=90;s.desired_sl=90;s.risk_price=10;s.initial_volume=.1;s.runner_volume=.05;s.fill_ms=100000;s.deadline_ms=86500000;s.status="OPEN";
   W3DemoPosition p;ZeroMemory(p);p.sl=90;p.volume=.1;W3DemoSpec spec=Spec();
   W3Quote q;q.t=200000;q.bid=110;q.ask=110.01;W3DemoAction a;
   s.hit1_ms=q.t;W3DemoPlanAction(s,p,q,spec,false,a);
   Check(a.kind==ACT_NONE && s.broker_sl==90,"+1R observation does not protect or close P0");
   s.hit2_ms=q.t;q.bid=120;W3DemoPlanAction(s,p,q,spec,false,a);
   Check(a.kind==ACT_PARTIAL && Near(a.volume,.05),"actual +2R plans exact 50 percent");
   p.volume=.06;W3DemoPlanAction(s,p,q,spec,false,a);Check(Near(a.volume,.01),"partial retry closes only residual");
   s.partial_attempts=3;W3DemoPlanAction(s,p,q,spec,false,a);Check(a.kind==ACT_NONE,"partial retry limit is bounded");
   Check(W3DemoManagementIssue(s,spec)=="PARTIAL_RETRY_LIMIT","unresolved H50 failure remains visible");
   q.t=s.deadline_ms+172800000;q.bid=109;W3DemoPlanAction(s,p,q,spec,false,a);
   Check(a.kind==ACT_EXIT && a.reason=="TIMEOUT" && Near(a.price,109),"weekend timeout closes at available quote");
   q.bid=88;W3DemoPlanAction(s,p,q,spec,false,a);
   Check(a.kind==ACT_EXIT && a.reason=="STOP" && Near(a.price,88),"gap stop uses executable price, not old stop");
   p.sl=0;W3DemoPlanAction(s,p,q,spec,false,a);Check(a.kind==ACT_EXIT && a.reason=="CRITICAL_UNPROTECTED","missing SL plans emergency close");p.sl=90;
   s.pending=ACT_PARTIAL;W3DemoPlanAction(s,p,q,spec,true,a);Check(a.kind==ACT_NONE,"pending partial cannot be double-closed");
   s.pending=ACT_NONE;s.status="CLOSING";s.pending_reason="TIMEOUT";q.t=200000;q.bid=110;
   W3DemoPlanAction(s,p,q,spec,false,a);Check(a.kind==ACT_EXIT && a.reason=="TIMEOUT" && Near(a.volume,.06),"closing retry preserves cause and residual");
   s.status="OPEN";s.partial_done=true;s.hit2_ms=150000;
   s.desired_sl=105;s.stop_attempts=3;
   Check(W3DemoManagementIssue(s,spec)=="STOP_RETRY_LIMIT","unresolved runner stop failure remains visible");
   s.broker_sl=105;Check(W3DemoManagementIssue(s,spec)=="","confirmed runner stop clears issue");s.broker_sl=90;s.desired_sl=90;s.stop_attempts=0;
   W3Pivot pivot;ZeroMemory(pivot);pivot.kind=-1;pivot.formed=101;pivot.known=199;pivot.price=105;pivot.buffer=.1;
   Check(Near(W3DemoRunnerStop(s,pivot,q,spec),104.9),"runner accepts formed-after-entry confirmed-after-TP2 pivot");
   pivot.formed=99;Check(Near(W3DemoRunnerStop(s,pivot,q,spec),90),"runner rejects pre-entry formation");
   pivot.formed=101;pivot.known=150;Check(Near(W3DemoRunnerStop(s,pivot,q,spec),90),"runner rejects confirmation at or before TP2");
   pivot.known=201;Check(Near(W3DemoRunnerStop(s,pivot,q,spec),90),"runner rejects future confirmation");
   pivot.known=199;s.desired_sl=106;Check(Near(W3DemoRunnerStop(s,pivot,q,spec),106),"runner never loosens BUY stop");
   s.side=-1;s.desired_sl=110;pivot.kind=1;
   Check(Near(W3DemoRunnerStop(s,pivot,q,spec),105.1),"SELL runner mirror");
   s.partial_done=false;Check(Near(W3DemoRunnerStop(s,pivot,q,spec),110),"runner inactive before actual H50 confirmation");
   W3DemoManager m;Check(m.store.Open(InpFolder+"\\touch","unit",m.state) && m.journal.Open(InpFolder+"\\touch"),"touch journal ready");
   m.state=s;m.state.account_key="unit";m.state.side=1;m.state.entry=100;m.state.hit1_ms=-1;m.state.hit2_ms=-1;m.state.fill_complete_ms=100100;
   q.t=100050;q.bid=130;m.Touch(q);Check(m.state.hit2_ms<0,"no target touch before completed fill");
   q.t=m.state.deadline_ms;q.bid=109;m.Touch(q);
   q.t+=1000;q.bid=130;m.Touch(q);
   Check(m.state.hit2_ms<0 && m.state.first_timeout_quote_ms==m.state.deadline_ms,"future quote after timeout cannot manufacture TP2");m.Close();
  }
void StoreTest()
  {
   W3DemoState s;W3DemoStore store;
   Check(store.Open(InpFolder,"unit-account-hash",s),"fresh state");s.signal_id="BUY|unit";s.hit1_ms=123;s.hit2_ms=456;s.action_sequence=17;
   s.partial_orders[1]=321;s.exit_orders[2]=654;s.pending_price=100.25;
   s.partial_request_prices[1]=120.25;
   Check(store.Save(s),"save state");store.Close();
   W3DemoState restored;Check(store.Open(InpFolder,"unit-account-hash",restored),"restore state");
   Check(restored.signal_id==s.signal_id && restored.hit1_ms==123 && restored.hit2_ms==456 && restored.action_sequence==17 && !restored.whole && restored.target_attempts==0,"state fields exact");store.Close();
   Check(restored.partial_orders[1]==321 && restored.exit_orders[2]==654 && Near(restored.pending_price,100.25),"request identities survive disk restore");
   Check(Near(restored.partial_request_prices[1],120.25),"partial requested price survives disk restore");
   Check(!store.Open(InpFolder,"other-account-hash",restored),"account binding");store.Close();
   string path=InpFolder+"\\execution_state.json",original=W3DemoRead(path),corrupt=original;
   StringReplace(corrupt,"\"hit1_ms\":123","\"hit1_ms\":999");
   int file=FileOpen(path,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(file!=INVALID_HANDLE){FileWriteString(file,corrupt);FileClose(file);}
   Check(!store.Open(InpFolder,"unit-account-hash",restored),"corrupt state fails checksum");store.Close();
   file=FileOpen(path,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(file!=INVALID_HANDLE){FileWriteString(file,original);FileClose(file);}
  }
void SnapshotFixture(W3DemoManager &m,const string name)
  {
   string folder=InpFolder+"\\"+name;
   Check(m.store.Open(folder,"unit",m.state) && m.journal.Open(folder),"fixture files "+name);
   m.spec=Spec();m.state.active=true;m.state.side=1;m.state.signal_id="BUY|"+name;m.state.token="W3D1"+name;
   m.state.position_id=10;m.state.entry_order=7;m.state.entry=100;m.state.requested_entry=100;
   m.state.initial_volume=.1;m.state.runner_volume=.05;m.state.initial_sl=90;m.state.broker_sl=90;m.state.desired_sl=90;m.state.risk_price=10;m.state.risk_money=100;
   m.state.fill_ms=100000;m.state.fill_complete_ms=100000;m.state.deadline_ms=86500000;m.state.status="OPEN";
   ZeroMemory(m.position);m.position.exists=true;m.position.history_ok=true;m.position.partial_request_known=true;
   m.position.identifier=10;m.position.entry_order=7;m.position.entry_deal=8;m.position.side=1;m.position.entry=100;m.position.entry_volume=.1;m.position.fill_ms=100000;m.position.sl=90;m.position.volume=.1;
   Check(m.store.Save(m.state),"fixture checkpoint "+name);
  }
void ClosedSnapshot(W3DemoManager &m)
  {
   m.position.exists=false;m.position.volume=0;m.position.exit_volume=m.position.entry_volume;
   m.position.last_exit_ms=200000;m.position.last_exit_reason=DEAL_REASON_SL;
   m.position.last_exit_order=9;m.position.last_deal=12;m.position.last_exit_price=90;
   m.position.last_exit_volume=m.position.entry_volume;m.position.exit_price_weighted=90*m.position.exit_volume;m.position.net_money=-100;
  }
void JournalRecoveryTests()
  {
   W3Quote q;q.t=200000;q.bid=90;q.ask=90.01;
   W3DemoManager m;SnapshotFixture(m,"close_write");ClosedSnapshot(m);
   m.journal.TestBreakBasketWrite();m.ReconcileSnapshot(q);
   Check(!m.healthy && m.state.active,"failed basket append does not commit closed state");
   Check(m.journal.Has("BUY|close_write|REAL_EXIT"),"exit event written before injected basket failure");m.Close();
   W3DemoManager restored;restored.spec=Spec();
   Check(restored.store.Open(InpFolder+"\\close_write","unit",restored.state) && restored.journal.Open(InpFolder+"\\close_write"),"restart after failed basket append");
   Check(restored.state.active,"disk keeps reconciliation pending after failed append");restored.position=m.position;
   restored.ReconcileSnapshot(q);
   Check(restored.healthy && !restored.state.active && restored.journal.Has("B|BUY|close_write"),"restart completes missing basket from broker evidence");
   long written=restored.journal.writes;restored.ReconcileSnapshot(q);
   Check(restored.journal.writes==written,"repeated reconciliation does not duplicate closed basket");restored.Close();
   W3DemoManager partial;SnapshotFixture(partial,"partial_price");
   partial.state.hit2_ms=150000;partial.state.pending=ACT_PARTIAL;partial.state.before_volume=.1;
   partial.state.partial_orders[0]=11;partial.state.partial_orders[1]=12;
   partial.state.partial_request_prices[0]=121;partial.state.partial_request_prices[1]=123;
   W3RecordPartialFill(partial.state,partial.position,11,.02);W3RecordPartialFill(partial.state,partial.position,12,.03);
   Check(Near(partial.position.partial_request_weighted,(121*.02+123*.03)),"actual filled volume weights each requested price");
   partial.position.volume=.05;partial.position.exit_volume=.05;partial.position.exit_price_weighted=122*.05;partial.position.last_exit_ms=160000;
   partial.ReconcileSnapshot(q);Check(partial.state.partial_done && partial.journal.Has("BUY|partial_price|REAL_PARTIAL"),"partial event uses broker-confirmed 50 percent");partial.Close();
   W3DemoPosition unknown;ZeroMemory(unknown);unknown.partial_request_known=true;
   W3RecordPartialFill(partial.state,unknown,999,.01);Check(!unknown.partial_request_known,"unmatched request price is missing, never target price");
   W3DemoManager critical;SnapshotFixture(critical,"critical_fill");
   critical.state.active=false;critical.state.pending=ACT_ENTRY;critical.state.pending_volume=.2;critical.state.action_order=7;critical.state.risk_money=0;
   critical.position.entry_volume=.11;critical.position.volume=.11;
   critical.ReconcileSnapshot(q);
   Check(critical.state.blocked && critical.state.status=="CRITICAL_PROTECTION","non H50 fill still requires protective close");
   Check(critical.journal.Has("BUY|critical_fill|REAL_ENTRY") && critical.state.risk_money>0,"protective fill preserves entry evidence and actual risk");
   Check(critical.state.execution_issue=="INVALID_FILLED_RISK_OR_H50","protective fill keeps its technical exclusion label");
   W3DemoAction action;W3DemoPlanAction(critical.state,critical.position,q,critical.spec,false,action);
   Check(action.kind==ACT_EXIT && action.reason=="CRITICAL_UNPROTECTED","critical status still closes after in-memory flag is reset");
   ClosedSnapshot(critical);critical.ReconcileSnapshot(q);
   Check(critical.journal.Has("B|BUY|critical_fill") && !critical.state.active,"protective fill exit remains in completed cash evidence");critical.Close();
  }
void OnStart()
  {
   RiskTests();UnitRuleTests();ReconcileTests();WholeTests();ManagementTests();StoreTest();WholeStoreTests();JournalRecoveryTests();WholeManagerTests();HalfLotTests();
   WholeProtectiveTests();TargetRefusalTests();H50RefusalTests();CrashLabelTests();OwnerProbeTests();ReplaceFileTests();
   Check(W3DemoAccountReason(ACCOUNT_TRADE_MODE_REAL)=="ACCOUNT_NOT_DEMO","mock REAL context reason");
   Check(W3DemoAccountReason(ACCOUNT_TRADE_MODE_CONTEST)=="ACCOUNT_NOT_DEMO","mock CONTEST context reason");
   Check(W3DemoAccountReason(99)=="ACCOUNT_NOT_DEMO","unknown account reason");
   string source="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
   string receipt="{\"version\":\""+W3_DEMO_VERSION+"\",\"account_key\":\"unit\",\"source_hash\":\""+source+"\",\"dataset_kind\":\"LIVE_DEMO_TEST\",\"symbol\":\"XAUUSDm\",\"passed\":true";
   string keys[]={"restart_A","restart_B","restart_C","restart_D","restart_W","whole_target","reconnect","missing_local","missing_broker","volume_mismatch","sl_mismatch","real_guard"};
   for(int i=0;i<ArraySize(keys);i++) receipt+=",\""+keys[i]+"\":true";
   receipt+="}";
   Check(!W3DemoQualification("","unit",source),"empty qualification blocks enabling");
   Check(W3DemoQualification(receipt,"unit",source),"complete isolated qualification accepted");
   Check(!W3DemoQualification(receipt,"other",source),"qualification bound to account");
   Check(!W3DemoQualification(receipt,"unit","other-source"),"qualification bound to source");
   string missing=receipt;StringReplace(missing,"\"restart_D\":true","\"restart_D\":false");
   Check(!W3DemoQualification(missing,"unit",source),"one missing live case blocks enabling");
   missing=receipt;StringReplace(missing,",\"restart_W\":true","");
   Check(!W3DemoQualification(missing,"unit",source),"missing whole restart case blocks enabling");
   missing=receipt;StringReplace(missing,"\"whole_target\":true","\"whole_target\":false");
   Check(!W3DemoQualification(missing,"unit",source),"failed whole target case blocks enabling");
   missing=receipt;StringReplace(missing,W3_DEMO_VERSION,"WAVE3-SETUP1-DEMO-4-H50");
   Check(!W3DemoQualification(missing,"unit",source),"H50 receipt cannot enable CENT10");
   missing=receipt;StringReplace(missing,"LIVE_DEMO_TEST","TEST");
   Check(!W3DemoQualification(missing,"unit",source),"tester results never qualify live enabling");
   missing=receipt;StringReplace(missing,"XAUUSDm","BTCUSDm");
   Check(!W3DemoQualification(missing,"unit",source),"BTC recovery is not XAU qualification");
   StringReplace(missing,"\"passed\":true","\"target_symbol\":\"XAUUSDm\",\"user_authorized_btc_mechanical_test\":true,\"passed\":true");
   Check(W3DemoQualification(missing,"unit",source),"explicit authorized BTC mechanical evidence targets frozen XAU");
   StringReplace(missing,"\"target_symbol\":\"XAUUSDm\"","\"target_symbol\":\"BTCUSDm\"");
   Check(!W3DemoQualification(missing,"unit",source),"BTC evidence cannot enable BTC strategy");
   Check(!W3DemoSelectTestSymbol("BTCUSDm") && W3_DEMO_SYMBOL==W3_SYMBOL,"only controlled script can select BTC");
   string result=StringFormat("{\"passed\":%d,\"failed\":%d,\"version\":\"%s\"}",passed,failed,W3_DEMO_VERSION);
   int f=FileOpen(InpFolder+"\\selftest.json",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f!=INVALID_HANDLE){FileWriteString(f,result);FileClose(f);}
   Print("[WAVE3_DEMO_TEST] ",result);if(InpCloseTerminal) TerminalClose(failed==0?0:1);
  }
