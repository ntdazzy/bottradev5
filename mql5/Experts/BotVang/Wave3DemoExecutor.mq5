#property strict
#property version "1.03"
#property description "Wave3 demo execution. Defaults to observation; real/contest accounts cannot dispatch."
#include <BotVang/Wave3Demo/Health.mqh>

input W3ExecutionMode ExecutionMode=EXEC_OBSERVE_ONLY;
input double RiskPercent=0.25;
input int MaxConcurrentBasket=1;
input int MaxNewBasketPerDay=5;
input string InpFolder="Wave3\\demo\\WAVE3-SETUP1-DEMO-4-H50";
input string InpSeed="Wave3\\observer\\seed_m1.bin";
input string InpSourceHash="";
input string InpConfigHash="";
input string InpQualification="";
W3DemoRuntime runtime;
W3DemoHealth health;
bool processing=false;

int OnInit()
  {
   if(MaxConcurrentBasket!=1){Print("[WAVE3_DEMO] one basket is frozen; MaxConcurrentBasket must be 1");return INIT_PARAMETERS_INCORRECT;}
   if(!runtime.Start(InpFolder,InpSeed,ExecutionMode,RiskPercent,MaxNewBasketPerDay))
     {runtime.Close();Print("[WAVE3_DEMO] START_FAILED ",runtime.status);return INIT_FAILED;}
   if(!health.Start(runtime,InpFolder,InpSourceHash,InpConfigHash,InpQualification))
     {runtime.Close();Print("[WAVE3_DEMO] MONITOR_OR_QUALIFICATION_FAILED");return INIT_FAILED;}
   PrintFormat("[WAVE3_DEMO] START mode=%s demo_account=%d tester=%d",W3ModeName(ExecutionMode),(int)(AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO),(int)MQLInfoInteger(MQL_TESTER));
   EventSetTimer(1);return INIT_SUCCEEDED;
  }
void Run()
  {
   if(processing) return;processing=true;runtime.Pump();
   if(!health.Poll(runtime)){runtime.healthy=false;runtime.status="HEALTH_WRITE_FAILED";}
    string issue=W3DemoManagementIssue(runtime.execution.state,runtime.execution.spec);
    string warning=issue=="PARTIAL_RETRY_LIMIT"?"LỖI: Chưa chốt được 50% sau 3 lần thử":issue=="STOP_RETRY_LIMIT"?"LỖI: Chưa nâng được dừng lỗ sau 3 lần thử":"";
   Comment("WAVE3 — "+W3ModeName(ExecutionMode)+"\n"+runtime.status+
           "\nTài khoản demo: "+(AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO?"CÓ":"KHÔNG — CẤM GỬI LỆNH")+
            "\nRủi ro yêu cầu: "+DoubleToString(RiskPercent,2)+"%\nChốt 50% ở +2R; giữ theo sóng 50%\nVị thế demo: "+(runtime.execution.state.active?"ĐANG MỞ":"KHÔNG")+
            "\n"+runtime.execution.state.blocked_reason+
            "\n"+warning);
   processing=false;
  }
void OnTick(){Run();}
void OnTimer(){Run();}
void OnTradeTransaction(const MqlTradeTransaction &transaction,const MqlTradeRequest &request,const MqlTradeResult &result)
  {
   if(transaction.symbol!=W3_SYMBOL || processing) return;
   W3Quote q;if(W3BrokerQuote(q)) runtime.execution.Reconcile(q);
  }
void OnDeinit(const int reason){EventKillTimer();health.Poll(runtime,true,false);runtime.Close();Comment("");Print("[WAVE3_DEMO] CLOSE reason=",reason);}
