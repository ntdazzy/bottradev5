#property script_show_inputs
#define W3_DEMO_TEST
#include <BotVang/Wave3Demo/Health.mqh>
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
   Check(Near(W3RiskLots(100000,.25,101,100,s,100,reason),2.5),"risk 0.25 percent");
   Check(Near(W3RiskLots(100000,.25,101,100,s,200,reason),1.24),"broker loss and exact split round down");
   Check(W3RiskLots(500,.25,101,100,s,100,reason)==0 && reason=="TOTAL_VOLUME_BELOW_002","never raise lot to minimum H50");
   Check(W3RiskLots(10000,0,101,100,s,100,reason)==0,"zero percent invalid");
   Check(W3RiskLots(10000,-.25,101,100,s,100,reason)==0,"negative percent invalid");
   Check(W3RiskLots(10000,.25,100,100,s,100,reason)==0,"zero distance invalid");
   Check(W3RiskLots(10000,.25,101,100,s,0,reason)==0,"zero broker tick loss invalid");
   Check(W3H50Volumes(.1,s,partial,runner) && Near(partial,.05) && Near(runner,.05),"exact H50");
   Check(!W3H50Volumes(.11,s,partial,runner),"do not silently change H50");
   Check(!W3H50Volumes(.01,s,partial,runner),"runner below min refused");
   s.volume_limit=.7;Check(Near(W3RiskLots(100000,.25,101,100,s,100,reason),.7),"symbol aggregate volume limit");
   s=Spec();s.volume_step=.25;s.min_volume=.25;s.max_volume=20;
   Check(Near(W3RiskLots(100000,.25,101,100,s,100,reason),2.5),"non decimal power step");
   Check(W3H50Volumes(2.5,s,partial,runner) && Near(partial,1.25) && Near(runner,1.25),"non decimal step H50");
   s=Spec();Check(Near(W3RoundStop(1,99.997,s),99.99),"BUY outward rounding");
   Check(Near(W3RoundStop(-1,100.003,s),100.01),"SELL outward rounding");
   W3Quote q;q.t=1000;q.bid=100;q.ask=100.01;
   Check(W3ValidStop(1,99.98,q,s,false,reason),"valid BUY stop");
   Check(!W3ValidStop(1,100,q,s,false,reason),"crossed stop rejected");
   Check(!W3ValidStop(1,99.98,q,s,true,reason) && reason=="FREEZE_LEVEL","freeze distance checked");
   Check(W3ValidStop(-1,100.04,q,s,true,reason),"SELL stop mirror");
  }
void ReconcileTests()
  {
   W3DemoState s;W3DemoReset(s);s.account_key="test";s.signal_id="BUY|fixture";s.token="W3D1fixture";s.side=1;s.initial_sl=90;s.pending=ACT_ENTRY;s.pending_volume=.1;s.action_order=7;
   W3DemoPosition p;ZeroMemory(p);p.history_ok=true;p.exists=true;p.xau_positions=1;p.owned_positions=1;
   p.ticket=11;p.identifier=10;p.entry_order=7;p.last_deal=8;p.side=1;p.entry=100;p.sl=90;p.volume=.1;p.entry_volume=.1;p.fill_ms=100000;p.last_entry_ms=100020;p.comment=s.token+"-E";
   W3DemoSpec spec=Spec();string reason;
   Check(W3Reconcile(s,p,spec,reason)==REC_FILL,"actual fill adopts broker entry");
   Check(s.deadline_ms==86500000 && s.fill_complete_ms==100020 && Near(s.risk_price,10),"actual deadline and risk");
   Check(Near(s.runner_volume,.05),"initial exact runner volume");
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
   W3DemoSpec spec=Spec();string reason;double a,b;
   double raw[]={.009,.019,.02,.03,.039,.04,.05,.06,.07,.09,.1};
   double expected[]={0,0,.02,.02,.02,.04,.04,.06,.06,.08,.1};
   for(int i=0;i<ArraySize(raw);i++)
     {
      double balance=raw[i]*100/.0025;
      double lot=W3RiskLots(balance,.25,101,100,spec,100,reason);
      Check(Near(lot,expected[i]),"risk lot rounds down "+DoubleToString(raw[i],3));
      Check(lot<=raw[i]+1e-10 && lot*100<=balance*.0025+1e-8,"rounded lot never exceeds risk budget");
      if(lot>0) Check(W3H50Volumes(lot,spec,a,b) && Near(a,b) && Near(a+b,lot),"each half broker-valid");
     }
   Check(!W3H50Volumes(.03,spec,a,b) && !W3H50Volumes(.05,spec,a,b),"odd ACTUAL fill is rejected, never silently rounded away");
   spec.volume_limit=.05;
   Check(Near(W3RiskLots(100000,.25,101,100,spec,100,reason),.04),"odd broker limit rounds down");
   spec=Spec();spec.min_volume=.02;
   Check(W3RiskLots(800,.25,101,100,spec,100,reason)==0 && reason=="H50_VOLUME_UNAVAILABLE","each half must meet broker minimum");
   Check(Near(W3RiskLots(1600,.25,101,100,spec,100,reason),.04),"two broker-minimum halves accepted");
   spec=Spec();spec.volume_step=.001;spec.min_volume=.001;
   Check(W3RiskLots(760,.25,101,100,spec,100,reason)==0,"0.02 total minimum still applies with smaller broker step");
   Check(Near(W3RiskLots(800,.25,101,100,spec,100,reason),.02),"exact 0.02 accepted on smaller step");
   spec=Spec();
   for(int side=-1;side<=1;side+=2)
     {
      W3DemoState s;W3DemoReset(s);s.signal_id="half-small";s.account_key="unit";s.token="half-small";s.side=side;s.initial_sl=100-side*10;
      s.pending=ACT_ENTRY;s.pending_volume=.02;s.action_order=7;
      W3DemoPosition p;ZeroMemory(p);p.exists=true;p.history_ok=true;p.identifier=10;p.entry_order=7;p.side=side;p.entry=100;p.entry_volume=.02;p.volume=.02;p.sl=s.initial_sl;p.fill_ms=100000;p.last_entry_ms=100000;p.comment=s.token;
      Check(W3Reconcile(s,p,spec,reason)==REC_FILL && Near(s.runner_volume,.01),"0.02 fill reserves exact 0.01 runner");
      s.hit2_ms=200000;W3Quote q;q.t=200000;q.bid=side>0?120:79.99;q.ask=q.bid+.01;W3DemoAction action;
      W3DemoPlanAction(s,p,q,spec,false,action);
      Check(action.kind==ACT_PARTIAL && Near(action.volume,.01),"minimum order closes only one half");
      s.pending=ACT_PARTIAL;s.before_volume=.02;s.pending_volume=.01;p.volume=.01;p.exit_volume=.01;p.partial_volume=.01;p.last_exit_ms=200100;
      Check(W3Reconcile(s,p,spec,reason)==REC_PARTIAL && s.partial_done,"minimum partial is recognized for BUY and SELL");
      Check(W3Reconcile(s,p,spec,reason)==REC_OK,"repeat reconciliation cannot duplicate minimum partial");
      W3DemoStore disk;string folder=InpFolder+"\\half_"+(string)side;W3DemoState blank,again;
      Check(disk.Open(folder,"unit",blank) && disk.Save(s),"save minimum runner to disk");disk.Close();
      Check(disk.Open(folder,"unit",again) && Near(again.runner_volume,.01) && again.partial_done && W3Reconcile(again,p,spec,reason)==REC_OK,"restart keeps 0.01 runner and does not rechop");disk.Close();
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
   Check(restored.signal_id==s.signal_id && restored.hit1_ms==123 && restored.hit2_ms==456 && restored.action_sequence==17,"state fields exact");store.Close();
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
   RiskTests();ReconcileTests();ManagementTests();StoreTest();JournalRecoveryTests();HalfLotTests();
   Check(W3DemoAccountReason(ACCOUNT_TRADE_MODE_REAL)=="ACCOUNT_NOT_DEMO","mock REAL context reason");
   Check(W3DemoAccountReason(ACCOUNT_TRADE_MODE_CONTEST)=="ACCOUNT_NOT_DEMO","mock CONTEST context reason");
   Check(W3DemoAccountReason(99)=="ACCOUNT_NOT_DEMO","unknown account reason");
   string source="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
   string receipt="{\"version\":\""+W3_DEMO_VERSION+"\",\"account_key\":\"unit\",\"source_hash\":\""+source+"\",\"dataset_kind\":\"LIVE_DEMO_TEST\",\"symbol\":\"XAUUSDm\",\"passed\":true";
   string keys[]={"restart_A","restart_B","restart_C","restart_D","reconnect","missing_local","missing_broker","volume_mismatch","sl_mismatch","real_guard"};
   for(int i=0;i<ArraySize(keys);i++) receipt+=",\""+keys[i]+"\":true";
   receipt+="}";
   Check(!W3DemoQualification("","unit",source),"empty qualification blocks enabling");
   Check(W3DemoQualification(receipt,"unit",source),"complete isolated qualification accepted");
   Check(!W3DemoQualification(receipt,"other",source),"qualification bound to account");
   Check(!W3DemoQualification(receipt,"unit","other-source"),"qualification bound to source");
   string missing=receipt;StringReplace(missing,"\"restart_D\":true","\"restart_D\":false");
   Check(!W3DemoQualification(missing,"unit",source),"one missing live case blocks enabling");
   missing=receipt;StringReplace(missing,"LIVE_DEMO_TEST","TEST");
   Check(!W3DemoQualification(missing,"unit",source),"tester results never qualify live enabling");
   missing=receipt;StringReplace(missing,"XAUUSDm","BTCUSDm");
   Check(!W3DemoQualification(missing,"unit",source),"BTC recovery is not XAU qualification");
   StringReplace(missing,"\"passed\":true","\"target_symbol\":\"XAUUSDm\",\"user_authorized_btc_mechanical_test\":true,\"passed\":true");
   Check(W3DemoQualification(missing,"unit",source),"explicit authorized BTC mechanical evidence targets frozen XAU");
   StringReplace(missing,"\"target_symbol\":\"XAUUSDm\"","\"target_symbol\":\"BTCUSDm\"");
   Check(!W3DemoQualification(missing,"unit",source),"BTC evidence cannot enable BTC strategy");
   Check(!W3DemoSelectTestSymbol("BTCUSDm") && W3_DEMO_SYMBOL==W3_SYMBOL,"only controlled script can select BTC");
   string result=StringFormat("{\"passed\":%d,\"failed\":%d}",passed,failed);
   int f=FileOpen(InpFolder+"\\selftest.json",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f!=INVALID_HANDLE){FileWriteString(f,result);FileClose(f);}
   Print("[WAVE3_DEMO_TEST] ",result);if(InpCloseTerminal) TerminalClose(failed==0?0:1);
  }
