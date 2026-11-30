#property strict
#property version "1.03"
#property description "Tester only: destroy/rebuild runtime from disk while tester broker keeps its position (H50 or WHOLE path; optional pre-send refusals of the +2R WHOLE close, the H50 50% close or the runner-stop raise, or a stop right after the +2R OrderSend)."
#define W3_DEMO_TEST
#include <BotVang/Wave3DemoCent10/Runtime.mqh>
input string InpFolder="Wave3\\demo_tests\\recovery52_v1";
input string InpSeed="Wave3\\observer\\seed_m1_pre20260104.bin";
input double InpRiskPercent=10;
input bool InpWholePath=false; // true: deposit sized to one step; stages 0 open, 1 +1R, 2 after the +2R whole close
input int InpTargetRefusals=0; // WHOLE path: refuse the first N +2R closes before OrderSend (no attempt used, retried every second)
input bool InpCrashAfterTargetSend=false; // WHOLE path: stop the runtime right after the +2R OrderSend, before the ticket is saved
input int InpPartialRefusals=0; // H50 path: refuse the first N 50% closes before OrderSend (no try used, retried every second)
input int InpStopRefusals=0; // H50 path: refuse the first N runner-stop raises before OrderSend (no try used, retried every second)
W3DemoRuntime *runtime=NULL;
bool processing=false,done[4];
int passed=0,failed=0;
string whole_signal="",h50_signal="";
ulong whole_position=0,h50_position=0;
int final_target_attempts=-1;
void Check(const bool ok,const string label)
  {if(ok) passed++;else {failed++;Print("[WAVE3_RECOVERY] FAIL ",label);}}
int Stages(){return InpWholePath?3:4;}
int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER)) return INIT_FAILED;
   if(InpTargetRefusals<0 || InpTargetRefusals>20 || (!InpWholePath && (InpTargetRefusals>0 || InpCrashAfterTargetSend))) return INIT_PARAMETERS_INCORRECT;
   if(InpPartialRefusals<0 || InpPartialRefusals>20 || InpStopRefusals<0 || InpStopRefusals>20 || (InpWholePath && (InpPartialRefusals>0 || InpStopRefusals>0))) return INIT_PARAMETERS_INCORRECT;
   w3_test_target_refusals=InpTargetRefusals;w3_test_crash_after_target_send=InpCrashAfterTargetSend;
   w3_test_partial_refusals=InpPartialRefusals;w3_test_stop_refusals=InpStopRefusals;
   runtime=new W3DemoRuntime;
   if(!runtime.Start(InpFolder,InpSeed,EXEC_DEMO_AUTO,InpRiskPercent,5)) return INIT_FAILED;
   EventSetTimer(1);return INIT_SUCCEEDED;
  }
void Restore(const int stage)
  {
   done[stage]=true;
   W3DemoState before=runtime.execution.state;
   double volume=runtime.execution.position.volume;
   string fingerprint=W3Fingerprint(runtime.engine);
   runtime.Close();delete runtime;runtime=new W3DemoRuntime;
   bool started=runtime.Start(InpFolder,InpSeed,EXEC_DEMO_AUTO,InpRiskPercent,5);
   Check(started,"start from disk stage "+(string)stage);
   if(!started) return;
   W3DemoState after=runtime.execution.state;
   bool flat_stage=InpWholePath && stage==2;
   if(flat_stage) Check(!after.active && !after.blocked && runtime.execution.synchronized && after.status=="TARGET_2R_WHOLE" && after.status==before.status,"closed whole basket recovered flat "+(string)stage);
   else Check(after.active && !after.blocked && runtime.execution.synchronized,"owned broker position recovered "+(string)stage);
   Check(after.position_id==before.position_id && after.entry_order==before.entry_order && after.entry==before.entry && after.initial_volume==before.initial_volume,"identity and fill unchanged "+(string)stage);
   Check(after.fill_ms==before.fill_ms && after.deadline_ms==before.deadline_ms && after.risk_price==before.risk_price,"risk and deadline unchanged "+(string)stage);
   Check(after.hit1_ms==before.hit1_ms && after.hit2_ms==before.hit2_ms && after.partial_done==before.partial_done && after.broker_sl==before.broker_sl && after.desired_sl==before.desired_sl && after.whole==before.whole,"management unchanged "+(string)stage);
   Check(after.action_sequence==before.action_sequence && MathAbs(runtime.execution.position.volume-volume)<1e-8,"no new request or duplicate close "+(string)stage);
   Check(W3Fingerprint(runtime.engine)==fingerprint,"frozen simulation restored exactly "+(string)stage);
   if(InpWholePath)
      Check(after.whole && after.target_attempts==before.target_attempts && after.runner_volume==0 && !after.partial_done && after.broker_sl==after.initial_sl,"whole mode, target counter and initial stop restored "+(string)stage);
   Print("[WAVE3_RECOVERY] stage=",stage," pass=",passed," fail=",failed);
  }
// Stage 2 of the crash fixture: the runtime stopped after the +2R OrderSend and before the
// order ticket was saved. The restart must label our token-X close TARGET_2R_WHOLE.
void CrashRestore()
  {
   done[2]=true;
   W3DemoState before=runtime.execution.state;string fingerprint=W3Fingerprint(runtime.engine);
   Check(before.active && before.pending==ACT_EXIT && before.status=="CLOSING" && before.action_order==0 && before.target_attempts==0 && before.pending_reason=="TARGET_2R_WHOLE","crash fixture stopped after OrderSend, before the ticket was saved");
   runtime.Close();delete runtime;runtime=new W3DemoRuntime;
   bool started=runtime.Start(InpFolder,InpSeed,EXEC_DEMO_AUTO,InpRiskPercent,5);
   Check(started,"start from disk after the crash");
   if(!started) return;
   W3DemoState after=runtime.execution.state;
   Check(!after.active && !after.blocked && runtime.execution.synchronized && after.status=="TARGET_2R_WHOLE","restart labels the token-X close TARGET_2R_WHOLE (action_order was 0)");
   Check(after.position_id==before.position_id && after.action_sequence==before.action_sequence && after.whole && after.pending==ACT_NONE,"restart: same position, no new request");
   Check(W3Fingerprint(runtime.engine)==fingerprint,"frozen simulation restored exactly after the crash");
   Print("[WAVE3_RECOVERY] crash stage pass=",passed," fail=",failed);
  }
void Run()
  {
   if(processing || runtime==NULL || failed>0) return;processing=true;
   runtime.Pump();W3DemoState s=runtime.execution.state;
   if(InpCrashAfterTargetSend && done[1] && !done[2] && !runtime.execution.healthy && s.pending==ACT_EXIT && s.pending_reason=="TARGET_2R_WHOLE")
     {CrashRestore();processing=false;return;}
   if(s.active && s.pending==ACT_NONE)
     {
      if(!done[0])
        {
         Check(s.whole==InpWholePath,"first position uses the requested management path");
         if(s.whole){whole_signal=s.signal_id;whole_position=s.position_id;}
         else {h50_signal=s.signal_id;h50_position=s.position_id;}
         Restore(0);
        }
      else if(!done[1] && s.hit1_ms>=0 && s.hit2_ms<0) Restore(1);
      else if(!InpWholePath && !done[2] && s.partial_done) Restore(2);
      else if(!InpWholePath && !done[3] && s.partial_done && s.side*(s.broker_sl-s.initial_sl)>0) Restore(3);
     }
   else if(InpWholePath && !InpCrashAfterTargetSend && done[1] && !done[2] && !s.active && s.pending==ACT_NONE && s.signal_id==whole_signal && s.status=="TARGET_2R_WHOLE") Restore(2);
   processing=false;
  }
void OnTick(){Run();}
void OnTimer(){Run();}
void OnTradeTransaction(const MqlTradeTransaction &transaction,const MqlTradeRequest &request,const MqlTradeResult &result)
  {
   if(processing || runtime==NULL || transaction.symbol!=W3_SYMBOL) return;
   W3Quote q;if(W3BrokerQuote(q)) runtime.execution.Reconcile(q);
  }
// Reads one ';' row of a closed journal whose third field equals the signal id.
bool JournalRow(const string path,const string signal,const string event,string &fields[])
  {
   int f=FileOpen(path,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE,0,CP_UTF8);
   if(f==INVALID_HANDLE) return false;
   bool found=false;
   while(!FileIsEnding(f) && !found)
     {
      string row=FileReadString(f),cells[];
      if(StringSplit(row,';',cells)<7) continue;
      if(event=="" && cells[2]==signal){ArrayCopy(fields,cells);found=true;}
      if(event!="" && cells[5]==event && cells[6]==signal){ArrayCopy(fields,cells);found=true;}
     }
   FileClose(f);return found;
  }
// Counts journal rows of one event for the signal; detail_prefix filters field 23.
int JournalCount(const string path,const string signal,const string event,const string detail_prefix="")
  {
   int f=FileOpen(path,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE,0,CP_UTF8);
   if(f==INVALID_HANDLE) return -1;
   int count=0;
   while(!FileIsEnding(f))
     {
      string row=FileReadString(f),cells[];
      if(StringSplit(row,';',cells)==25 && cells[5]==event && cells[6]==signal && (detail_prefix=="" || StringFind(cells[23],detail_prefix)==0)) count++;
     }
   FileClose(f);return count;
  }
string WholeEvidence()
  {
   string folder=InpFolder+"\\broker\\",basket[],partial[],exit_event[];
   bool has_basket=JournalRow(folder+"actual_baskets.csv",whole_signal,"",basket);
   Check(has_basket && ArraySize(basket)==26 && basket[24]=="WHOLE" && basket[22]=="TARGET_2R_WHOLE","whole basket row: management WHOLE, status TARGET_2R_WHOLE");
   if(InpTargetRefusals==0) Check(has_basket && basket[15]!="-1" && basket[17]==basket[15],"whole close at the +2R tick (exit_ms == hit2_ms)");
   else Check(has_basket && basket[15]!="-1" && StringToInteger(basket[17])-StringToInteger(basket[15])>=(InpTargetRefusals-1)*1000,"whole close after the refused tries, about one per second");
   string log=folder+"execution.csv";
   int refusal_rows=JournalCount(log,whole_signal,"TARGET_CLOSE_REFUSED"),intent_rows=JournalCount(log,whole_signal,"INTENT");
   int target_intents=JournalCount(log,whole_signal,"INTENT","TARGET_2R_WHOLE"),reject_rows=JournalCount(log,whole_signal,"ORDER_REJECT");
   int after_refusals=JournalCount(log,whole_signal,"INTENT","TARGET_2R_WHOLE after_refusals="+(string)InpTargetRefusals+" ");
   Check(refusal_rows==(InpTargetRefusals>0?1:0) && intent_rows==2 && target_intents==1 && reject_rows==0,"refused +2R tries write one TARGET_CLOSE_REFUSED row, no INTENT and no ORDER_REJECT");
   if(InpTargetRefusals>0) Check(after_refusals==1,"the +2R INTENT records the number of refused tries");
   Check(final_target_attempts==(InpCrashAfterTargetSend?0:1),"only the request that reached OrderSend used a target attempt");
   Check(has_basket && basket[16]=="-1","whole position never activates a runner");
   Check(!JournalRow(folder+"execution.csv",whole_signal,"REAL_PARTIAL",partial) && !JournalRow(folder+"execution.csv",whole_signal,"REAL_STOP_MODIFIED",partial),"no partial and no stop modification for the whole position");
   Check(JournalRow(folder+"execution.csv",whole_signal,"REAL_EXIT",exit_event) && exit_event[23]=="TARGET_2R_WHOLE","REAL_EXIT reason TARGET_2R_WHOLE");
   int outs=0,partial_orders=0,stop_orders=0;double out_volume=0;string comment="";
   if(whole_position>0 && HistorySelectByPosition(whole_position))
     {
      for(int i=0;i<HistoryDealsTotal();i++)
        {
         ulong deal=HistoryDealGetTicket(i);if(deal==0) continue;
         long entry=HistoryDealGetInteger(deal,DEAL_ENTRY);
         if(entry==DEAL_ENTRY_OUT || entry==DEAL_ENTRY_OUT_BY){outs++;out_volume+=HistoryDealGetDouble(deal,DEAL_VOLUME);comment=HistoryDealGetString(deal,DEAL_COMMENT);}
        }
      for(int i=0;i<HistoryOrdersTotal();i++)
        {
         ulong order=HistoryOrderGetTicket(i);if(order==0) continue;
         string text=HistoryOrderGetString(order,ORDER_COMMENT);
         if(StringFind(text,"-P")>=0) partial_orders++;
         if(StringFind(text,"-S")>=0) stop_orders++;
        }
     }
   Check(outs==1 && MathAbs(out_volume-SymbolInfoDouble(W3_SYMBOL,SYMBOL_VOLUME_STEP))<1e-8 && StringFind(comment,"-X")>=0 && partial_orders==0 && stop_orders==0,"broker history: one full -X close of one step, no -P/-S order");
   string text=",\"whole_signal\":\""+whole_signal+"\",\"whole_position\":"+(string)whole_position;
   if(has_basket) text+=",\"whole_initial_volume\":\""+basket[11]+"\",\"whole_hit2_ms\":"+basket[15]+",\"whole_exit_ms\":"+basket[17]+",\"whole_status\":\""+basket[22]+"\",\"whole_price_R\":\""+basket[19]+"\",\"whole_net_money\":\""+basket[20]+"\"";
   text+=",\"target_refusals_injected\":"+(string)InpTargetRefusals+",\"crash_after_target_send\":"+(InpCrashAfterTargetSend?"true":"false");
   text+=",\"refusal_rows\":"+(string)refusal_rows+",\"intent_rows\":"+(string)intent_rows+",\"order_reject_rows\":"+(string)reject_rows+",\"final_target_attempts\":"+(string)final_target_attempts;
   return text+",\"whole_exit_deals\":"+(string)outs+",\"whole_exit_comment\":\""+comment+"\"";
  }
// H50 path: the 50% close and the runner-stop raises of the first position. A refused request
// writes one *_REFUSED row per reason and no INTENT/ORDER_REJECT/*_FAIL row; only the request
// that reached OrderSend has an INTENT (so it used the only try).
string H50Evidence()
  {
   string folder=InpFolder+"\\broker\\",basket[],partial[];
   bool has_basket=JournalRow(folder+"actual_baskets.csv",h50_signal,"",basket);
   Check(has_basket && ArraySize(basket)==26 && basket[24]=="H50" && basket[15]!="-1" && basket[16]!="-1","H50 basket row: 50% close done after +2R");
   string log=folder+"execution.csv";
   int partial_refused=JournalCount(log,h50_signal,"PARTIAL_CLOSE_REFUSED"),stop_refused=JournalCount(log,h50_signal,"STOP_MODIFY_REFUSED");
   int partial_intents=JournalCount(log,h50_signal,"INTENT","H50"),stop_modified=JournalCount(log,h50_signal,"REAL_STOP_MODIFIED");
   int rejects=JournalCount(log,h50_signal,"ORDER_REJECT"),partial_fail=JournalCount(log,h50_signal,"PARTIAL_CLOSE_FAIL"),stop_fail=JournalCount(log,h50_signal,"STOP_MODIFY_FAIL");
   Check(partial_refused==(InpPartialRefusals>0?1:0) && partial_intents==1 && JournalRow(log,h50_signal,"REAL_PARTIAL",partial),"refused 50% closes: one PARTIAL_CLOSE_REFUSED row, one 50% INTENT, one REAL_PARTIAL");
   if(InpPartialRefusals>0)
     {
      Check(JournalCount(log,h50_signal,"INTENT","H50 after_refusals="+(string)InpPartialRefusals+" ")==1,"the 50% INTENT records the number of refused tries");
      Check(has_basket && StringToInteger(basket[16])-StringToInteger(basket[15])>=(InpPartialRefusals-1)*1000,"50% close after the refused tries, about one per second");
     }
   Check(stop_refused==(InpStopRefusals>0?1:0) && stop_modified>=1 && rejects==0 && partial_fail==0 && stop_fail==0,"refused stop raises: one STOP_MODIFY_REFUSED row, the stop was raised later, no ORDER_REJECT/FAIL");
   int stop_after=0;
   if(InpStopRefusals>0)
     {
      int f=FileOpen(log,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE,0,CP_UTF8);
      while(f!=INVALID_HANDLE && !FileIsEnding(f))
        {string row=FileReadString(f),cells[];if(StringSplit(row,';',cells)==25 && cells[5]=="INTENT" && cells[6]==h50_signal && cells[7]=="STOP_MODIFY" && StringFind(cells[23],"after_refusals="+(string)InpStopRefusals+" ")>0) stop_after++;}
      if(f!=INVALID_HANDLE) FileClose(f);
      Check(stop_after==1,"the first sent stop-raise INTENT records the number of refused tries");
     }
   int partial_orders=0;
   if(h50_position>0 && HistorySelectByPosition(h50_position))
      for(int i=0;i<HistoryOrdersTotal();i++){ulong order=HistoryOrderGetTicket(i);if(order>0 && StringFind(HistoryOrderGetString(order,ORDER_COMMENT),"-P")>=0) partial_orders++;}
   Check(partial_orders==1,"broker history: exactly one -P order");
   string text=",\"h50_signal\":\""+h50_signal+"\",\"partial_refusals_injected\":"+(string)InpPartialRefusals+",\"stop_refusals_injected\":"+(string)InpStopRefusals;
   if(has_basket) text+=",\"h50_hit2_ms\":"+basket[15]+",\"h50_runner_ms\":"+basket[16]+",\"h50_exit_ms\":"+basket[17]+",\"h50_status\":\""+basket[22]+"\",\"h50_price_R\":\""+basket[19]+"\"";
   text+=",\"partial_refused_rows\":"+(string)partial_refused+",\"stop_refused_rows\":"+(string)stop_refused+",\"partial_intents\":"+(string)partial_intents+",\"stop_modified\":"+(string)stop_modified;
   return text+",\"order_reject_rows\":"+(string)rejects+",\"partial_orders\":"+(string)partial_orders;
  }
void OnDeinit(const int reason)
  {
   EventKillTimer();
   for(int i=0;i<Stages();i++) Check(done[i],"stage reached "+(string)i);
   if(runtime!=NULL)
     {
      Check(!runtime.execution.state.active && !runtime.execution.state.blocked,"position fully closed after recoveries");
      Check(W3EntriesToday(W3DemoNow())<=5,"daily count reads broker history");
      final_target_attempts=runtime.execution.state.target_attempts;
      runtime.Close();delete runtime;runtime=NULL;
     }
   string extra=InpWholePath?WholeEvidence():H50Evidence();
   int f=FileOpen(InpFolder+"\\recovery_test.json",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   string report=StringFormat("{\"passed\":%d,\"failed\":%d,\"stages\":%d,\"whole_path\":%s,\"risk_percent\":%s",passed,failed,Stages(),InpWholePath?"true":"false",W3N(InpRiskPercent))+extra+"}";
   if(f!=INVALID_HANDLE){FileWriteString(f,report);FileClose(f);}
   Print("[WAVE3_RECOVERY] ",report);
  }
